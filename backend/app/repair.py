"""Facility repair catalogue and validation shared by HTTP and Agent tools."""

from __future__ import annotations

from typing import Any

from .errors import BookingError

REPAIR_OPTIONS: list[dict[str, Any]] = [
    {
        "id": "plumbing",
        "label": "水龙头/水管漏水",
        "hint": "水龙头、水管、水表等漏水",
        "requiresDescription": False,
        "aliases": ("水龙头", "水管", "水表"),
    },
    {
        "id": "electrical",
        "label": "电灯/电路故障",
        "hint": "灯管、灯泡、开关、插座、跳闸等",
        "requiresDescription": False,
        "aliases": ("电灯", "灯泡", "灯管", "灯", "电路", "开关", "插座", "跳闸", "停电", "不亮"),
    },
    {
        "id": "air_conditioning",
        "label": "空调故障",
        "hint": "空调不制冷、不制热、漏水或异响",
        "requiresDescription": False,
        "aliases": ("空调",),
    },
    {
        "id": "doors_windows",
        "label": "门窗/门锁损坏",
        "hint": "门锁、门把手、门、窗户、玻璃等",
        "requiresDescription": False,
        "aliases": ("门锁", "门把手", "门", "窗户", "玻璃"),
    },
    {
        "id": "furniture",
        "label": "桌椅/家具损坏",
        "hint": "桌子、椅子、床铺、柜子等",
        "requiresDescription": False,
        "aliases": ("桌椅", "桌子", "椅子", "床铺", "床", "柜子", "家具"),
    },
    {
        "id": "restroom",
        "label": "卫生间堵塞/漏水",
        "hint": "马桶、便池、地漏堵塞或渗水",
        "requiresDescription": False,
        "aliases": ("马桶", "便池", "地漏", "厕所", "卫生间", "堵塞"),
    },
    {
        "id": "walls",
        "label": "墙面/地面破损",
        "hint": "墙皮脱落、天花板渗水、地砖破损等",
        "requiresDescription": False,
        "aliases": ("墙面", "墙壁", "天花板", "地砖", "瓷砖", "地面"),
    },
    {
        "id": "network",
        "label": "校园网/网络故障",
        "hint": "宿舍或教学楼 Wi-Fi、有线网络、网口故障",
        "requiresDescription": False,
        "aliases": ("网络", "校园网", "wifi", "Wi-Fi", "无线网", "断网", "网口", "网线", "网速"),
    },
    {
        "id": "other",
        "label": "其他",
        "hint": "其他设施问题，请补充问题描述",
        "requiresDescription": True,
        "aliases": ("其他", "其它"),
    },
]


def public_repair_options() -> list[dict[str, Any]]:
    """Options without internal alias matching data."""
    return [
        {
            "id": option["id"],
            "label": option["label"],
            "hint": option["hint"],
            "requiresDescription": option["requiresDescription"],
        }
        for option in REPAIR_OPTIONS
    ]


def resolve_repair_option(value: Any) -> dict[str, Any] | None:
    text = str(value or "").strip()
    if not text:
        return None
    lowered = text.lower()
    for option in REPAIR_OPTIONS:
        if lowered == option["id"].lower() or text == option["label"]:
            return option
    if any(
        phrase in text
        for phrase in (
            "其他问题",
            "其他报修",
            "报修其他",
            "其他项目",
            "其它问题",
            "其它报修",
            "报修其它",
            "其它项目",
        )
    ):
        return next(option for option in REPAIR_OPTIONS if option["id"] == "other")
    for option in REPAIR_OPTIONS:
        for alias in option.get("aliases", ()):
            if alias and alias in text:
                return option
    return None


def validate_repair_request(
    option_identifier: Any,
    location: Any,
    description: Any,
) -> tuple[dict[str, Any], str, str]:
    option = resolve_repair_option(option_identifier)
    if option is None:
        raise BookingError("未知的报修项目，请从常见报修项目中选择")
    location_text = str(location or "").strip()
    if not location_text:
        raise BookingError("请填写报修地点")
    if len(location_text) > 100:
        raise BookingError("报修地点最多 100 字")
    description_text = str(description or "").strip()
    if len(description_text) > 500:
        raise BookingError("问题描述最多 500 字")
    if option["requiresDescription"] and not description_text:
        raise BookingError("“其他”报修需要填写问题描述")
    return option, location_text, description_text
