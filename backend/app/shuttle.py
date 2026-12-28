"""Campus shuttle timetable data for the workbench shuttle lookup service."""

from __future__ import annotations

from typing import Any

from .timeutil import WEEKDAY_CN, now_sh, today_sh

SHUTTLE_ROUTES: list[dict[str, Any]] = [
    {
        "id": "cangqian_xiasha",
        "name": "仓前校区 ⇄ 下沙校区",
        "stops": ["仓前校区北门", "文一西路地铁站", "下沙校区南门"],
        "durationMinutes": 55,
        "weekdayOutbound": ["07:00", "08:00", "10:00", "12:30", "16:30", "17:30"],
        "weekdayInbound": ["08:00", "09:00", "11:00", "13:30", "17:30", "18:30"],
        "weekendOutbound": ["08:30", "10:30", "13:30", "16:30"],
        "weekendInbound": ["09:30", "11:30", "14:30", "17:30"],
    },
    {
        "id": "cangqian_yuhuangshan",
        "name": "仓前校区 ⇄ 玉皇山校区",
        "stops": ["仓前校区北门", "文三路", "玉皇山校区东门"],
        "durationMinutes": 60,
        "weekdayOutbound": ["07:30", "09:30", "13:00", "16:00", "17:30"],
        "weekdayInbound": ["08:30", "10:30", "14:00", "17:00", "18:30"],
        "weekendOutbound": ["09:00", "13:30", "16:30"],
        "weekendInbound": ["10:00", "14:30", "17:30"],
    },
]


def shuttle_overview() -> dict[str, Any]:
    now = now_sh()
    today = today_sh()
    is_weekend = now.weekday() >= 5
    routes: list[dict[str, Any]] = []
    for route in SHUTTLE_ROUTES:
        routes.append(
            {
                "id": route["id"],
                "name": route["name"],
                "stops": list(route["stops"]),
                "durationMinutes": route["durationMinutes"],
                "outboundTimes": list(
                    route["weekendOutbound"] if is_weekend else route["weekdayOutbound"]
                ),
                "inboundTimes": list(
                    route["weekendInbound"] if is_weekend else route["weekdayInbound"]
                ),
                "scheduleLabel": "周末时刻" if is_weekend else "工作日时刻",
            }
        )
    return {
        "now": now.isoformat(timespec="minutes"),
        "date": today.isoformat(),
        "weekday": WEEKDAY_CN[today.weekday()],
        "isWeekend": is_weekend,
        "routes": routes,
    }
