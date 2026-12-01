"""账单服务：订单状态机与钱包余额流水（阶段一：余额 / 模拟支付）。

本模块合并原 ``order_service`` 与 ``wallet_service``：订单侧负责预约付费锁定、
超时关闭、退款与扫单，钱包侧负责余额查询、充值、扣减与流水记账。两侧共用同一
``AsyncSession``，事务边界保持不变——钱包函数只 ``flush``，订单函数在约定处
``commit``，由调用方统一承担其余提交。

金额单位统一为「分」；余额变动走原子条件更新并以 ``version`` 乐观锁递增，
流水只增不改。
"""

import os
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.billing.models import Order, Payment, Refund, Wallet, WalletTransaction
from app.coaching.models import Appointment, AppointmentEvent, CoachSlot
from app.identity.models import User
from app.notifications.service import notify
from app.platform.clock import to_iso, utcnow_naive
from app.platform.errors import AppError

ORDER_PAY_TIMEOUT_MIN = int(os.environ.get("ORDER_PAY_TIMEOUT_MIN", "15"))
PAYMENT_MODE = os.environ.get("PAYMENT_MODE", "mock").lower()
APPT_REFUND_NEAR_PERCENT = int(os.environ.get("APPT_REFUND_NEAR_PERCENT", "50"))


# ============================================================
#  钱包（原 wallet_service）
# ============================================================
async def get_wallet(db: AsyncSession, user_id: int) -> Wallet | None:
    return await db.scalar(select(Wallet).where(Wallet.user_id == user_id))


async def get_or_create_wallet(db: AsyncSession, user_id: int) -> Wallet:
    wallet = await get_wallet(db, user_id)
    if wallet is not None:
        return wallet
    wallet = Wallet(user_id=user_id, balance_in_cents=0, version=0)
    db.add(wallet)
    await db.flush()
    return wallet


async def _append_tx(
    db: AsyncSession,
    wallet: Wallet,
    change: int,
    biz_type: str,
    order_id: int | None,
    note: str | None,
) -> None:
    db.add(WalletTransaction(
        wallet_id=wallet.id,
        change_in_cents=change,
        balance_after=wallet.balance_in_cents,
        biz_type=biz_type,
        order_id=order_id,
        note=note,
    ))


async def credit_wallet(
    db: AsyncSession,
    user_id: int,
    amount_in_cents: int,
    biz_type: str,
    order_id: int | None = None,
    note: str | None = None,
) -> Wallet:
    """余额入账（充值/退款/后台发放）。"""
    wallet = await get_or_create_wallet(db, user_id)
    await db.execute(
        update(Wallet)
        .where(Wallet.id == wallet.id)
        .values(
            balance_in_cents=Wallet.balance_in_cents + amount_in_cents,
            version=Wallet.version + 1,
        )
    )
    await db.refresh(wallet)
    await _append_tx(db, wallet, amount_in_cents, biz_type, order_id, note)
    return wallet


async def debit_wallet(
    db: AsyncSession,
    user_id: int,
    amount_in_cents: int,
    biz_type: str,
    order_id: int | None = None,
    note: str | None = None,
) -> Wallet:
    """余额扣减（原子条件更新，防并发透支）。"""
    wallet = await get_or_create_wallet(db, user_id)
    if wallet.balance_in_cents < amount_in_cents:
        raise AppError(400, "INSUFFICIENT_BALANCE", "余额不足，请先充值")
    result = await db.execute(
        update(Wallet)
        .where(Wallet.id == wallet.id, Wallet.balance_in_cents >= amount_in_cents)
        .values(
            balance_in_cents=Wallet.balance_in_cents - amount_in_cents,
            version=Wallet.version + 1,
        )
    )
    if result.rowcount == 0:
        raise AppError(409, "BALANCE_CONFLICT", "余额变动冲突，请重试")
    await db.refresh(wallet)
    await _append_tx(db, wallet, -amount_in_cents, biz_type, order_id, note)
    return wallet


def wallet_to_out(wallet: Wallet) -> dict:
    return {"balance_in_cents": wallet.balance_in_cents}


async def list_wallet_transactions(
    db: AsyncSession,
    user_id: int,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    wallet = await get_or_create_wallet(db, user_id)
    stmt = select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        await db.scalars(
            stmt.order_by(WalletTransaction.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    items = [
        {
            "change_in_cents": r.change_in_cents,
            "balance_after": r.balance_after,
            "biz_type": r.biz_type,
            "note": r.note,
            "created_at": to_iso(r.created_at),
        }
        for r in rows
    ]
    return items, total


# ============================================================
#  订单（原 order_service）
# ============================================================
def generate_order_no(prefix: str = "OR") -> str:
    return prefix + datetime.now().strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:6].upper()


def order_pay_expire_at() -> datetime:
    return utcnow_naive() + timedelta(minutes=ORDER_PAY_TIMEOUT_MIN)


async def _load_order_for_update(db: AsyncSession, order_no: str, user_id: int) -> Order:
    order = await db.scalar(
        select(Order)
        .where(Order.order_no == order_no)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None or order.user_id != user_id:
        raise AppError(404, "ORDER_NOT_FOUND", "订单不存在")
    return order


async def _load_order_by_id_for_update(db: AsyncSession, order_id: int) -> Order | None:
    return await db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def get_order_or_404(db: AsyncSession, order_no: str, user: User) -> Order:
    order = await db.scalar(select(Order).where(Order.order_no == order_no))
    if order is None or order.user_id != user.id:
        raise AppError(404, "ORDER_NOT_FOUND", "订单不存在")
    return order


async def get_appointment_order(db: AsyncSession, appointment: Appointment) -> Order | None:
    if appointment.order_id is None:
        return None
    return await db.get(Order, appointment.order_id)


async def order_to_out(db: AsyncSession, order: Order) -> dict:
    appointment = None
    if order.appointment_id is not None:
        a = await db.get(Appointment, order.appointment_id)
        if a is not None:
            appointment = {"id": a.id, "appointment_no": a.appointment_no}
    return {
        "order_no": order.order_no,
        "type": order.type,
        "status": order.status,
        "amount_in_cents": order.amount_in_cents,
        "pay_expire_at": to_iso(order.expire_at),
        "paid_at": to_iso(order.paid_at),
        "refunded_at": to_iso(order.refunded_at),
        "appointment": appointment,
        "created_at": to_iso(order.created_at),
    }


async def pay_order(
    db: AsyncSession,
    user: User,
    order_no: str,
    method: str,
) -> Order:
    """支付订单：BALANCE 扣余额，MOCK 模拟渠道成功；成功后订单 PAID。"""
    order = await _load_order_for_update(db, order_no, user.id)
    if order.status != "CREATED":
        raise AppError(409, "INVALID_STATE_TRANSITION", "订单状态不允许支付")
    now = utcnow_naive()
    if order.expire_at is not None and now > order.expire_at:
        await close_expired_order(db, order, commit=False)
        await db.commit()
        raise AppError(410, "ORDER_EXPIRED", "订单已超时关闭，请重新预约")
    if PAYMENT_MODE == "disabled":
        raise AppError(400, "PAYMENT_DISABLED", "支付功能暂未开放")
    if method == "BALANCE":
        await debit_wallet(
            db,
            user.id,
            order.amount_in_cents,
            "APPOINTMENT_PAY",
            order_id=order.id,
            note=f"预约支付 {order.order_no}",
        )
    order.status = "PAID"
    order.paid_at = now
    db.add(Payment(
        order_id=order.id,
        pay_channel=method,
        transaction_id=generate_order_no("PAY"),
        status="SUCCESS",
        paid_at=now,
    ))
    if order.appointment_id is not None:
        appointment = await db.scalar(
            select(Appointment)
            .where(Appointment.id == order.appointment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if appointment is not None and appointment.status == "PENDING":
            await notify(
                db,
                appointment.user_id,
                "APPOINTMENT",
                "预约已支付",
                f"订单 {order.order_no} 支付成功，等待教练确认。",
            )
    await db.commit()
    await db.refresh(order)
    return order


async def close_expired_order(db: AsyncSession, order: Order, commit: bool = True) -> None:
    """超时未支付：订单 CLOSED + 预约取消 + 释放时段。"""
    current = await _load_order_by_id_for_update(db, order.id)
    if current is None:
        raise AppError(404, "ORDER_NOT_FOUND", "订单不存在")
    order = current
    if order.status != "CREATED":
        return
    order.status = "CLOSED"
    if order.appointment_id is not None:
        appointment = await db.scalar(
            select(Appointment)
            .where(Appointment.id == order.appointment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if appointment is not None and appointment.status == "PENDING":
            appointment.status = "CANCELLED"
            appointment.cancel_reason = "超时未支付，订单已关闭"
            db.add(AppointmentEvent(
                appointment_id=appointment.id,
                actor_id=None,
                actor_role="SYSTEM",
                event="CANCEL_SYSTEM",
                note="超时未支付自动取消",
            ))
            slot = await db.scalar(
                select(CoachSlot)
                .where(CoachSlot.id == appointment.slot_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if slot is not None and slot.status == "BOOKED":
                slot.status = "AVAILABLE"
            await notify(
                db,
                appointment.user_id,
                "APPOINTMENT",
                "预约已取消",
                "预约超时未支付，已自动取消并释放时段，可重新预约。",
            )
    if commit:
        await db.commit()


async def close_unpaid_order(db: AsyncSession, order: Order) -> Order:
    """用户主动取消未支付订单。"""
    current = await _load_order_by_id_for_update(db, order.id)
    if current is None:
        raise AppError(404, "ORDER_NOT_FOUND", "订单不存在")
    order = current
    if order.status != "CREATED":
        raise AppError(409, "INVALID_STATE_TRANSITION", "订单状态不允许关闭")
    order.status = "CLOSED"
    return order


async def refund_paid_order(
    db: AsyncSession,
    order: Order,
    amount_in_cents: int,
    reason: str,
) -> Order:
    """已支付订单退款：退款单 + 余额退回 + 支付流水标记 REFUNDED。"""
    current = await _load_order_by_id_for_update(db, order.id)
    if current is None:
        raise AppError(404, "ORDER_NOT_FOUND", "订单不存在")
    order = current
    if order.status != "PAID":
        raise AppError(409, "INVALID_STATE_TRANSITION", "仅已支付订单可退款")
    if amount_in_cents <= 0 or amount_in_cents > order.amount_in_cents:
        raise AppError(400, "REFUND_AMOUNT_INVALID", "退款金额不合法")
    order.status = "REFUNDED"
    order.refunded_at = utcnow_naive()
    db.add(Refund(
        order_id=order.id,
        appointment_id=order.appointment_id,
        amount_in_cents=amount_in_cents,
        reason=reason,
    ))
    await credit_wallet(
        db,
        order.user_id,
        amount_in_cents,
        "REFUND",
        order_id=order.id,
        note=f"预约退款 {order.order_no}",
    )
    payment = await db.scalar(
        select(Payment)
        .where(Payment.order_id == order.id, Payment.status == "SUCCESS")
        .order_by(Payment.id.desc())
    )
    if payment is not None:
        payment.status = "REFUNDED"
    return order


async def expire_pending_orders(db: AsyncSession) -> int:
    """系统扫单：关闭所有超时未支付订单。"""
    now = utcnow_naive()
    rows = list(
        await db.scalars(
            select(Order)
            .where(
                Order.status == "CREATED",
                Order.expire_at.is_not(None),
                Order.expire_at < now,
            )
            .with_for_update()
        )
    )
    for order in rows:
        await close_expired_order(db, order, commit=False)
    if rows:
        await db.commit()
    return len(rows)


async def list_my_orders(
    db: AsyncSession,
    user_id: int,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    from sqlalchemy import func

    stmt = select(Order).where(Order.user_id == user_id)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        await db.scalars(
            stmt.order_by(Order.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    items = [await order_to_out(db, o) for o in rows]
    return items, total
