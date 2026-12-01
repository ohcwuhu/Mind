"""账单接口：用户订单 / 钱包 / 管理端订单与余额发放。

原 ``orders`` / ``wallet`` / ``admin_orders`` 三个路由模块合并到本文件，路由前缀、
标签、路径、方法与响应结构逐条保持不变。``router`` 变量按域内命名约定改名：
``orders_router``（原 orders.router）、``wallet_router``（原 wallet.router）、
``admin_orders_router``（原 admin_orders.router）、``admin_wallet_router``
（原 admin_orders.wallet_router）。
"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin.service import record_audit
from app.billing.models import Order
from app.billing.schemas import (
    OrderOut,
    PayOrderIn,
    TopupIn,
    WalletGrantIn,
    WalletOut,
    WalletTransactionOut,
)
from app.billing.service import (
    credit_wallet,
    expire_pending_orders,
    get_or_create_wallet,
    get_order_or_404,
    list_my_orders,
    list_wallet_transactions,
    order_to_out,
    pay_order,
    refund_paid_order,
    wallet_to_out,
)
from app.coaching.models import Appointment, AppointmentEvent, CoachSlot
from app.identity.deps import get_current_user, require_role
from app.identity.models import User
from app.notifications.service import notify
from app.platform.api import ApiModel, ok, paginated
from app.platform.cache import rate_limit
from app.platform.clock import to_iso
from app.platform.deps import get_async_db
from app.platform.errors import AppError
from app.platform.text import mask_phone

orders_router = APIRouter(prefix="/orders", tags=["orders"])
wallet_router = APIRouter(prefix="/wallet", tags=["wallet"])


# ============================================================
#  用户订单（原 orders.py）
# ============================================================
@orders_router.post("/{order_no}/pay")
async def pay_order_route(
    order_no: str,
    body: PayOrderIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("order_pay", 10, 60)),
) -> dict:
    order = await pay_order(db, user, order_no, body.method)
    return ok(OrderOut(**await order_to_out(db, order)).model_dump(by_alias=True), trace_id=request.state.trace_id)


@orders_router.get("/{order_no}")
async def order_detail(
    order_no: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    order = await get_order_or_404(db, order_no, user)
    return ok(OrderOut(**await order_to_out(db, order)).model_dump(by_alias=True), trace_id=request.state.trace_id)


@orders_router.get("")
async def my_orders(
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items, total = await list_my_orders(db, user.id, page, pageSize)
    out = [OrderOut(**item).model_dump(by_alias=True) for item in items]
    return ok(paginated(out, total, page, pageSize), trace_id=request.state.trace_id)


@orders_router.post("/expire-sweep")
async def expire_sweep_route(
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    closed = await expire_pending_orders(db)
    return ok({"closed": closed}, trace_id=request.state.trace_id)


# ============================================================
#  用户钱包（原 wallet.py）
# ============================================================
@wallet_router.get("")
async def my_wallet(
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    wallet = await get_or_create_wallet(db, user.id)
    return ok(WalletOut(**wallet_to_out(wallet)).model_dump(by_alias=True), trace_id=request.state.trace_id)


@wallet_router.get("/transactions")
async def wallet_transactions(
    request: Request,
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=50, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    items, total = await list_wallet_transactions(db, user.id, page, pageSize)
    out = [WalletTransactionOut(**item).model_dump(by_alias=True) for item in items]
    return ok(paginated(out, total, page, pageSize), trace_id=request.state.trace_id)


@wallet_router.post("/topup", status_code=201)
async def topup_wallet(
    body: TopupIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_async_db),
    _limiter: None = Depends(rate_limit("wallet_topup", 5, 60)),
) -> dict:
    """阶段一：模拟充值，直接到账余额（后续接真支付后改为创建充值单）。"""
    wallet = await credit_wallet(
        db,
        user.id,
        body.amount_in_cents,
        "TOPUP",
        note="模拟充值",
    )
    await db.commit()
    return ok(
        {"balanceInCents": wallet.balance_in_cents, "credited": True},
        trace_id=request.state.trace_id,
    )


# ============================================================
#  管理端订单 / 余额发放（原 admin_orders.py）
# ============================================================
class AdminRefundIn(ApiModel):
    reason: str | None = None


admin_orders_router = APIRouter(prefix="/admin/orders", tags=["admin-orders"])
admin_wallet_router = APIRouter(prefix="/admin/wallet", tags=["admin-wallet"])


@admin_orders_router.get("")
async def admin_list_orders(
    request: Request,
    status: str | None = Query(default=None, pattern="^(CREATED|PAID|CLOSED|REFUNDED)$"),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=10, ge=1, le=50, alias="pageSize"),
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    stmt = select(Order)
    if status:
        stmt = stmt.where(Order.status == status)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        await db.scalars(
            stmt.order_by(Order.created_at.desc())
            .offset((page - 1) * pageSize)
            .limit(pageSize)
        )
    )
    users = {
        u.id: u
        for u in await db.scalars(select(User).where(User.id.in_([o.user_id for o in rows])))
    }
    items = [
        {
            "id": o.id,
            "order_no": o.order_no,
            "type": o.type,
            "status": o.status,
            "amount_in_cents": o.amount_in_cents,
            "user": {
                "id": users[o.user_id].id if o.user_id in users else 0,
                "nickname": users[o.user_id].nickname if o.user_id in users else "",
                "phone": mask_phone(users[o.user_id].phone) if o.user_id in users else "",
            },
            "paid_at": to_iso(o.paid_at),
            "refunded_at": to_iso(o.refunded_at),
            "created_at": to_iso(o.created_at),
        }
        for o in rows
    ]
    return ok(paginated(items, total, page, pageSize), trace_id=request.state.trace_id)


@admin_orders_router.post("/{order_id}/refund")
async def admin_refund_order(
    order_id: int,
    body: AdminRefundIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    order = await db.get(Order, order_id)
    if order is None:
        raise AppError(404, "ORDER_NOT_FOUND", "订单不存在")
    order = await refund_paid_order(db, order, order.amount_in_cents, body.reason or "管理员手动退款")
    await record_audit(
        db,
        actor_user_id=admin.id,
        actor_role="ADMIN",
        action="ADMIN_ORDER_REFUND",
        target_type="ORDER",
        target_id=order.id,
        detail={"order_no": order.order_no, "amount_in_cents": order.amount_in_cents},
        ip=request.client.host if request.client else None,
    )
    if order.appointment_id is not None:
        appointment = await db.scalar(
            select(Appointment)
            .where(Appointment.id == order.appointment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if appointment is not None and appointment.status in ("PENDING", "CONFIRMED"):
            appointment.status = "CANCELLED"
            appointment.cancel_reason = "管理员退款取消"
            appointment.cancel_by = admin.id
            db.add(AppointmentEvent(
                appointment_id=appointment.id,
                actor_id=admin.id,
                actor_role="ADMIN",
                event="CANCEL_SYSTEM",
                note="管理员退款取消",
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
                "退款已到账",
                f"订单 {order.order_no} 已退款到余额。",
            )
    await db.commit()
    return ok({"order_no": order.order_no, "status": order.status}, trace_id=request.state.trace_id)


@admin_wallet_router.post("/grant", status_code=201)
async def admin_grant_wallet(
    body: WalletGrantIn,
    request: Request,
    admin: User = Depends(require_role("ADMIN")),
    db: AsyncSession = Depends(get_async_db),
) -> dict:
    wallet = await credit_wallet(
        db,
        body.user_id,
        body.amount_in_cents,
        "ADMIN_GRANT",
        note=body.note or "管理员发放",
    )
    await record_audit(
        db,
        actor_user_id=admin.id,
        actor_role="ADMIN",
        action="ADMIN_WALLET_GRANT",
        target_type="USER",
        target_id=body.user_id,
        detail={"amount_in_cents": body.amount_in_cents, "balance_in_cents": wallet.balance_in_cents},
        ip=request.client.host if request.client else None,
    )
    await db.commit()
    return ok(
        {"user_id": body.user_id, "balance_in_cents": wallet.balance_in_cents},
        trace_id=request.state.trace_id,
    )
