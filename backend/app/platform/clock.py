"""时间约定：具体时刻存 naive UTC，业务日期按 Asia/Shanghai 解释。

两类值不能混用：``utcnow_naive()`` 用于落库，``business_*`` 用于排班、
月历与打卡日期。
"""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

BUSINESS_TIMEZONE = ZoneInfo("Asia/Shanghai")


def utcnow_naive() -> datetime:
    """MySQL DATETIME 无时区，统一返回 naive UTC。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def business_now() -> datetime:
    """当前上海业务时间（带时区）。"""
    return datetime.now(BUSINESS_TIMEZONE)


def business_now_naive() -> datetime:
    """当前上海墙上时间，仅用于与 date + time 的排班值比较。"""
    return business_now().replace(tzinfo=None)


def business_today() -> date:
    return business_now().date()


def to_iso(value: datetime | None) -> str | None:
    """输出 ISO 8601：naive 值视为 UTC 并补 ``Z``，带时区值按自身偏移输出。"""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    return value.isoformat()


def business_local_to_utc_naive(value: datetime) -> datetime:
    """上海墙上时间 → naive UTC。naive 输入按上海时区解释。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=BUSINESS_TIMEZONE)
    else:
        value = value.astimezone(BUSINESS_TIMEZONE)
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def business_day_start_utc_naive(day: date) -> datetime:
    return business_local_to_utc_naive(datetime.combine(day, time.min))


def business_day_range_utc_naive(day: date) -> tuple[datetime, datetime]:
    """上海某个自然日的半开区间 ``[开始, 次日开始)``，值为 naive UTC。"""
    start = business_day_start_utc_naive(day)
    return start, business_day_start_utc_naive(day + timedelta(days=1))


def business_month_range_utc_naive(year: int, month: int) -> tuple[date, datetime, datetime]:
    """返回月首日与该月对应的 UTC 半开区间。"""
    start_day = date(year, month, 1)
    next_day = (start_day + timedelta(days=32)).replace(day=1)
    return (
        start_day,
        business_day_start_utc_naive(start_day),
        business_day_start_utc_naive(next_day),
    )


def utc_naive_to_business(value: datetime) -> datetime:
    """naive UTC → 带时区的上海业务时间。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BUSINESS_TIMEZONE)