"""Time helpers. The demo campus is always on Asia/Shanghai time."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

SHANGHAI = timezone(timedelta(hours=8))
WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
OPEN_TIME = time(8, 0)
CLOSE_TIME = time(21, 0)
MIN_BOOKING_MINUTES = 30
MAX_BOOKING_MINUTES = 240
MAX_BOOKING_DAYS_AHEAD = 30


def now_sh() -> datetime:
    return datetime.now(SHANGHAI)


def today_sh() -> date:
    return now_sh().date()


def parse_date(value: str) -> date:
    text = (value or "").strip()
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("日期格式应为 YYYY-MM-DD") from exc


def parse_hhmm(value: str) -> time:
    text = (value or "").strip()
    try:
        return datetime.strptime(text, "%H:%M").time()
    except ValueError as exc:
        raise ValueError("时间格式应为 HH:MM（24 小时制）") from exc


def ensure_date_in_range(day: date) -> None:
    today = today_sh()
    if day < today:
        raise ValueError("不能查询或预约已经过去的日期")
    if day > today + timedelta(days=MAX_BOOKING_DAYS_AHEAD):
        raise ValueError(f"只能查询或预约未来 {MAX_BOOKING_DAYS_AHEAD} 天内的日期")


def minutes_between(start: time, end: time) -> int:
    return (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)


def format_date_cn(day: date) -> str:
    return f"{day.month}月{day.day}日 {WEEKDAY_CN[day.weekday()]}"


def format_time_range(start: time, end: time) -> str:
    return f"{start.strftime('%H:%M')}–{end.strftime('%H:%M')}"
