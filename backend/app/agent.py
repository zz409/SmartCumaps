"""Campus agent powered by a local Ollama model, with a deterministic fallback.

The model never touches the database directly: it can only call the validated tools in
``toolbox.py``. Booking and cancellation always produce a pending action that the user
must confirm from the Android UI, so a hallucinated model response cannot silently
change real data.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any, Callable

import httpx

from .config import Settings
from .db import DataStore
from .errors import BookingError
from .library import normalize_book_text
from .repair import resolve_repair_option
from .roommatch import match_rooms_in_text
from .timeutil import (
    CLOSE_TIME,
    OPEN_TIME,
    SHANGHAI,
    WEEKDAY_CN,
    format_date_cn,
    now_sh,
    parse_date,
    parse_hhmm,
    today_sh,
)
from .toolbox import TOOL_SCHEMAS, Toolbox, action_to_card

logger = logging.getLogger(__name__)

_CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_WEEKDAY_TEXT = {
    "一": 0,
    "二": 1,
    "三": 2,
    "四": 3,
    "五": 4,
    "六": 5,
    "日": 6,
    "天": 6,
    "1": 0,
    "2": 1,
    "3": 2,
    "4": 3,
    "5": 4,
    "6": 5,
    "7": 6,
}


def _cn_to_int(token: str) -> int | None:
    token = (token or "").strip()
    if not token:
        return None
    if token.isdigit():
        return int(token)
    if token == "十":
        return 10
    if "十" in token:
        left, _, right = token.partition("十")
        if left and left not in _CN_DIGITS:
            return None
        if right and right not in _CN_DIGITS:
            return None
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(token) == 1:
        return _CN_DIGITS.get(token)
    return None


def _parse_date_text(text: str) -> date | None:
    today = today_sh()
    match = re.search(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})[日号]?", text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    match = re.search(r"(\d{1,2})月(\d{1,2})[日号]?", text)
    if match:
        try:
            month, day_num = int(match.group(1)), int(match.group(2))
            value = date(today.year, month, day_num)
            if value < today:
                value = date(today.year + 1, month, day_num)
            return value
        except ValueError:
            return None
    if "大后天" in text:
        return today + timedelta(days=3)
    if "后天" in text:
        return today + timedelta(days=2)
    if "明天" in text or "明日" in text or "明晚" in text or "明早" in text:
        return today + timedelta(days=1)
    if "今天" in text or "今日" in text or "今晚" in text or "今早" in text:
        return today
    match = re.search(
        r"(下下周|下周|这周|本周)?\s*(?:周|星期|礼拜)\s*([一二三四五六日天1-7])", text
    )
    if match:
        prefix, token = match.group(1) or "", match.group(2)
        target = _WEEKDAY_TEXT[token]
        if prefix == "下周":
            monday = today - timedelta(days=today.weekday()) + timedelta(days=7)
            return monday + timedelta(days=target)
        if prefix == "下下周":
            monday = today - timedelta(days=today.weekday()) + timedelta(days=14)
            return monday + timedelta(days=target)
        if prefix in ("这周", "本周"):
            monday = today - timedelta(days=today.weekday())
            return monday + timedelta(days=target)
        delta = (target - today.weekday()) % 7
        return today + timedelta(days=delta)
    return None


_TIME_RE = re.compile(
    r"(上午|下午|晚上|中午|早上|凌晨)?\s*"
    r"([0-9]{1,2}|[零〇一二两三四五六七八九十]{1,3})\s*"
    r"(?:[点时]|[:：])\s*"
    r"(半|[0-9]{1,2}|[零〇一二三四五六七八九十]{1,3})?\s*分?"
)


def _parse_times(text: str) -> list[tuple[int, int]]:
    results: list[tuple[int, int]] = []
    period: str | None = None
    for match in _TIME_RE.finditer(text):
        explicit_period, hour_token, minute_token = match.group(1), match.group(2), match.group(3)
        if explicit_period:
            period = explicit_period
        hour = _cn_to_int(hour_token)
        if hour is None or hour > 23:
            continue
        minute = 0
        if minute_token:
            if minute_token == "半":
                minute = 30
            else:
                parsed_minute = _cn_to_int(minute_token)
                minute = parsed_minute if parsed_minute is not None else 0
            if minute > 59:
                continue
        active_period = period
        if active_period in ("下午", "晚上") and hour < 12:
            hour += 12
        elif active_period == "中午" and hour < 11:
            hour += 12
        elif active_period is None and 1 <= hour <= 7:
            # A bare "2点" for campus services almost always means 14:00.
            hour += 12
        if hour > 23:
            continue
        results.append((hour, minute))
    return results


def _minutes(value: tuple[int, int]) -> int:
    return value[0] * 60 + value[1]


def _minutes_to_hhmm(total: int) -> str:
    total = max(0, min(total, 23 * 60 + 59))
    return f"{total // 60:02d}:{total % 60:02d}"


def _default_time_window(text: str) -> tuple[tuple[int, int], tuple[int, int]] | None:
    if "晚上" in text or "傍晚" in text:
        return (19, 0), (21, 0)
    if "中午" in text:
        return (12, 0), (14, 0)
    if "上午" in text or "早上" in text:
        return (8, 0), (10, 0)
    if "下午" in text:
        return (14, 0), (16, 0)
    return None


def _extract_time_window(text: str) -> tuple[str, str] | None:
    times = _parse_times(text)
    explicit_end = False
    if len(times) >= 2:
        start, end = times[0], times[1]
        explicit_end = True
    elif len(times) == 1:
        start = times[0]
        end = (start[0] + 2, start[1])
    else:
        default = _default_time_window(text)
        if default is None:
            return None
        start, end = default
    start_total = _minutes(start)
    end_total = _minutes(end)
    if not explicit_end:
        end_total = min(end_total, CLOSE_TIME.hour * 60 + CLOSE_TIME.minute)
    return _minutes_to_hhmm(start_total), _minutes_to_hhmm(end_total)


def _valid_window(start_s: str, end_s: str) -> bool:
    try:
        start = parse_hhmm(start_s)
        end = parse_hhmm(end_s)
    except ValueError:
        return False
    start_total = start.hour * 60 + start.minute
    end_total = end.hour * 60 + end.minute
    if start_total < OPEN_TIME.hour * 60 + OPEN_TIME.minute:
        return False
    if end_total > CLOSE_TIME.hour * 60 + CLOSE_TIME.minute:
        return False
    if end_total - start_total < 30:
        return False
    return True


def _guess_purpose(text: str) -> str:
    for keyword, purpose in (
        ("讨论", "小组讨论"),
        ("自习", "自习"),
        ("复习", "自习"),
        ("社团", "社团活动"),
        ("活动", "社团活动"),
        ("开会", "小组会议"),
        ("会议", "小组会议"),
        ("面试", "面试"),
        ("实验", "实验"),
    ):
        if keyword in text:
            return purpose
    return "学习自习"


def _extract_booking_ids(text: str) -> list[int]:
    """Extract one or more booking numbers from a cancel/selection message."""
    value = text or ""
    ids: list[int] = []
    for pattern in (
        r"#\s*(\d+)",
        r"(?:编号|第)\s*#?\s*(\d+)",
        r"(?:预约|预定|预订|取消|删除|删掉)\s*#?\s*(\d+)",
    ):
        ids.extend(int(number) for number in re.findall(pattern, value))
    residual = re.sub(
        r"(?:取消|删除|删掉|退掉|预约|预定|预订|编号|第|个|和|与|及|请|帮我|麻烦|把|掉|了|都|一起|全部|这|两|条|几|\s|[#，,、;；+&.。])",
        "",
        value,
    )
    if residual and re.fullmatch(r"\d+", residual):
        ids = [int(number) for number in re.findall(r"\d+", value)]
    return list(dict.fromkeys(ids))


def _extract_booking_id(text: str) -> int | None:
    ids = _extract_booking_ids(text)
    return ids[0] if ids else None


def _looks_like_booking_id_selection(text: str) -> bool:
    """True for replies that are just one or more booking numbers."""
    value = (text or "").strip()
    if not value or not _extract_booking_ids(value):
        return False
    residual = re.sub(
        r"(?:取消|删除|删掉|退掉|预约|预定|预订|编号|第|个|和|与|及|请|帮我|麻烦|把|掉|了|都|一起|全部|这|两|条|几|\s|[#，,、;；+&.。])",
        "",
        value,
    )
    return bool(residual) and residual.isdigit()


def _merge_events(existing: list[dict[str, Any]], incoming: list[dict[str, Any]]) -> None:
    """Keep one chip per tool name, preferring the latest outcome."""
    by_name = {event.get("name"): event for event in existing}
    for event in incoming:
        name = event.get("name")
        if name in by_name:
            by_name[name].update(
                {
                    "label": event.get("label", by_name[name].get("label", name)),
                    "ok": event.get("ok", by_name[name].get("ok", True)),
                }
            )
        else:
            existing.append(event)
            by_name[name] = event


_CARD_CLAIM_PATTERNS = (
    "下方卡片",
    "下面卡片",
    "下方的卡片",
    "下面的卡片",
    "下方确认",
    "下面确认",
    "点击卡片",
    "点击下方",
    "点击确认卡片",
    "请在卡片中确认",
    "请在卡片里确认",
    "在卡片中点击",
    "请点击确认",
    "请确认后提交",
)
_CARD_NUDGE = (
    "【系统检查】你刚才的回复提到请在下方卡片确认，但本轮还没有调用任何会生成卡片的工具，"
    "系统没有生成任何确认卡片，用户也看不到卡片。可生成卡片的工具包括 book_classroom、cancel_booking、cancel_bookings、"
    "submit_repair、borrow_book、return_book 和 renew_loan。请依据对话中已经明确的信息处理："
    "如果用户明确要预约、取消、报修、借书、还书或续借，且必要信息齐全，"
    "请立即调用对应工具，不要只回复文字；"
    "如果用户只是在查询教室、课表、报修项目或图书借阅信息，或者信息还不完整，请不要调用写操作工具，"
    "直接修正回复并把缺少的信息问清楚，不要再说“在下方卡片确认”之类的话。"
)
_NO_CARD_NOTE = "这次还没有生成确认卡片，操作尚未提交。请按提示补充完整信息后再试。"


def _claims_confirmation_card(text: str) -> bool:
    value = re.sub(r"\s+", "", text or "")
    return any(pattern in value for pattern in _CARD_CLAIM_PATTERNS)


def _strip_unbacked_card_claims(text: str) -> tuple[str, bool]:
    """Remove sentences that tell the user to use a card when no card exists."""
    if not _claims_confirmation_card(text):
        return text, False
    tokens = re.findall(r"[^。！？!?\n]+[。！？!?]?|\n+", text)
    kept: list[str] = []
    removed = False
    for token in tokens:
        if token.startswith("\n"):
            kept.append(token)
        elif _claims_confirmation_card(token):
            removed = True
        else:
            kept.append(token)
    cleaned = re.sub(r"\n{3,}", "\n\n", "".join(kept)).strip()
    return cleaned, removed


_VIEW_BOOKING_MARKERS = (
    "我的预约",
    "我的预定",
    "我的预订",
    "查看预约",
    "看看预约",
    "查预约",
    "查询预约",
    "预约记录",
    "预定记录",
    "预订记录",
    "预约列表",
    "有哪些预约",
    "我有预约",
    "我有哪些预约",
    "我预约的",
    "我预定的",
    "我预订的",
    "我预约了",
    "我预定了",
    "我预订了",
    "我约了",
    "我订了",
    "算我预约",
    "看看我预约",
)
_CANCEL_ACTIONS = ("取消", "删除", "删掉", "删了", "退掉", "退订", "撤销")
_CANCEL_OBJECTS = ("预约", "预定", "预订", "订的", "约的")
_CANCEL_QUESTION_WORDS = (
    "怎么",
    "如何",
    "怎样",
    "方法",
    "步骤",
    "功能",
    "吗",
    "能不能",
    "能否",
    "可不可以",
    "是否可以",
    "可以吗",
)


def _looks_like_cancel_booking_command(text: str) -> bool:
    """True for commands like '取消预约 #2', '删除我的预约' (not how-to questions)."""
    value = text or ""
    if not value:
        return False
    if not any(word in value for word in _CANCEL_ACTIONS):
        return False
    has_booking_object = (
        any(word in value for word in _CANCEL_OBJECTS)
        or _extract_booking_id(value) is not None
    )
    if not has_booking_object:
        return False
    question_words = _CANCEL_QUESTION_WORDS
    if any(word in value for word in question_words):
        if not re.search(r"(帮我|请帮我|麻烦|我要|我想|请|把)", value):
            return False
    if any(
        phrase in value
        for phrase in (
            "已经取消",
            "已取消",
            "取消了",
            "已经删除",
            "已删除",
            "删除了",
            "删掉了",
        )
    ):
        if not re.search(r"(帮我|请帮我|麻烦|我要|我想|请|把)", value):
            return False
    return True


def _looks_like_view_bookings_query(text: str) -> bool:
    """True for '我预约了哪些教室' / '我的预约' styles; never a new booking."""
    value = text or ""
    if not value:
        return False
    if _looks_like_cancel_booking_command(value):
        return False
    if any(marker in value for marker in _VIEW_BOOKING_MARKERS):
        return True
    if re.search(r"(预约|预定|预订|约|订)了(哪些|什么|啥|几)", value):
        return True
    if re.search(r"(查|查看|看看|看).{0,4}我(的)?(预约|预定|预订)", value):
        return True
    return False


def _normalize_repair_text(text: str) -> str:
    """People often type 保修/维修/修理 when they mean 报修."""
    return (
        (text or "")
        .replace("保修", "报修")
        .replace("维修", "报修")
        .replace("修理", "报修")
    )


def _looks_like_repair_confirmation(text: str) -> bool:
    value = re.sub(r"[\s，。！!？?,]", "", text or "").lower()
    return value in {
        "没问题",
        "没问题提交",
        "确认",
        "确认报修",
        "确认提交",
        "确认没问题",
        "好的",
        "好",
        "可以",
        "可以提交",
        "行",
        "对",
        "是的",
        "提交",
        "提交吧",
        "就这个",
        "就这样",
        "按这个来",
        "嗯",
        "嗯嗯",
    }


def _looks_like_repair_records_query(text: str) -> bool:
    value = _normalize_repair_text(text)
    if "报修" not in value:
        return False
    if any(
        word in value
        for word in (
            "我的报修",
            "报修记录",
            "报修进度",
            "报修了哪些",
            "报修过",
            "我报修了",
            "报修单",
            "报修历史",
            "查报修",
            "看看报修",
        )
    ):
        return True
    return bool(
        re.search(r"(我|我们).{0,3}报修(了|过)?(哪些|什么|啥|几条|多少)", value)
    )


def _looks_like_repair_options_query(text: str) -> bool:
    value = _normalize_repair_text(text)
    if "报修" not in value:
        return False
    if _looks_like_repair_records_query(value):
        return False
    if any(
        word in value
        for word in (
            "报修项目",
            "报修选项",
            "报修类型",
            "常见报修",
            "能修什么",
            "可以修什么",
            "怎么报修",
            "如何报修",
            "报修流程",
            "报修范围",
            "哪些报修",
        )
    ):
        return True
    return bool(
        re.search(r"报修.{0,5}(有哪些|有什么|哪些|什么项目|什么类型|哪些项目|哪些选项)", value)
    )


def _looks_like_repair_submit_intent(text: str) -> bool:
    value = _normalize_repair_text(text)
    if "报修" not in value:
        return False
    if _looks_like_repair_options_query(value) or _looks_like_repair_records_query(value):
        return False
    if any(word in value for word in ("电话", "联系方式", "几点", "多久")):
        return False
    return True


_REPAIR_LOCATION_LABEL = re.compile(
    r"(?:报修地点|地点|位置|地址)\s*(?:在|是|为)?\s*[：:]?\s*([^，。；;,\n]+)"
)
_REPAIR_DESCRIPTION_LABEL = re.compile(
    r"(?:问题描述|具体问题|问题|描述)\s*[：:]\s*([^。\n]+)"
)
_REPAIR_LOCATION_TOKEN = re.compile(
    r"((?:恕|慎|勤)\d{1,2}(?:号楼|号|楼)?(?:[-－—]\d{1,4})?"
    r"|(?:恕园|慎园|勤园)\d*号楼?[A-Za-z0-9\-]*"
    r"|(?:宿舍|寝室|公寓)\d+号楼?\d*(?:[-－—]\d+)?"
    r"|(?:实验楼|图书馆|行政楼|教学楼|宿舍楼|公寓|食堂|体育馆|实验室|办公室|卫生间|厕所|寝室)"
    r"[A-Za-z0-9一二三四五六七八九十\-]*)"
)


def _extract_repair_location(text: str) -> str:
    value = text or ""
    label_match = _REPAIR_LOCATION_LABEL.search(value)
    if label_match:
        candidate = label_match.group(1).strip(" ，,。；;")
        if candidate:
            return candidate[:100]
    token_match = _REPAIR_LOCATION_TOKEN.search(value)
    if token_match:
        return token_match.group(1)[:100]
    return ""


def _extract_repair_description(text: str, option: dict[str, Any] | None) -> str:
    value = text or ""
    label_match = _REPAIR_DESCRIPTION_LABEL.search(value)
    if label_match:
        candidate = _REPAIR_LOCATION_LABEL.sub("", label_match.group(1))
        candidate = candidate.strip(" ，,。；;：:")
        if candidate:
            return candidate[:500]
    if option and option.get("requiresDescription"):
        remainder = _REPAIR_LOCATION_LABEL.sub("", value)
        remainder = re.sub(
            r"^(?:请|麻烦)?(?:帮我|我要|我想|想)?(?:报修|维修)(?:一下|一个|个)?"
            r"(?:其他|其它)?(?:问题)?\s*[：:,，\s]*",
            "",
            remainder,
        )
        remainder = remainder.strip(" ，,。；;：:")
        if remainder:
            return remainder[:500]
    return ""


def _parse_repair_fields(
    text: str,
) -> tuple[dict[str, Any] | None, str, str]:
    option = resolve_repair_option(text)
    location = _extract_repair_location(text)
    description = _extract_repair_description(text, option)
    return option, location, description


_TIMETABLE_WORDS = (
    "课表",
    "有课",
    "上什么课",
    "上哪些课",
    "什么课",
    "几节课",
    "课程安排",
    "上课",
)


def _looks_like_timetable_query(text: str) -> bool:
    value = text or ""
    if not value or "教室" in value:
        return False
    return any(word in value for word in _TIMETABLE_WORDS)


def _looks_like_library_due_query(text: str) -> bool:
    value = text or ""
    return any(
        marker in value
        for marker in (
            "什么时候还书",
            "啥时候还书",
            "何时还书",
            "什么时候还",
            "啥时候还",
            "何时还",
            "还书日期",
            "应还日期",
            "还书时间",
            "到期时间",
            "到期日期",
            "什么时候到期",
            "啥时候到期",
            "何时到期",
            "几号到期",
            "几号还书",
        )
    )


def _looks_like_library_renew_command(text: str) -> bool:
    value = text or ""
    if any(marker in value for marker in ("续借", "续期")):
        return True
    return ("延长" in value or "延期" in value) and any(
        word in value for word in ("还书", "借阅", "应还", "借期", "期限", "到期")
    )


def _looks_like_library_loans_query(text: str) -> bool:
    value = text or ""
    if not value:
        return False
    markers = (
        "我借了哪些",
        "借了哪些",
        "借了哪几本",
        "借了什么",
        "我借的书",
        "借的书",
        "我的借阅",
        "借阅记录",
        "借阅情况",
        "借了几本",
        "我还借了",
        "目前借了",
        "当前借了",
        "没还的书",
        "哪些书没还",
    )
    if any(marker in value for marker in markers):
        return True
    return bool(
        re.search(r"借(?:了|过).{0,8}(?:哪些|什么|哪几本|几本|多少)", value)
    )


def _looks_like_library_return_command(text: str) -> bool:
    value = text or ""
    if _looks_like_library_due_query(value) or _looks_like_library_renew_command(value):
        return False
    if any(
        marker in value
        for marker in ("归还", "还书", "还掉", "还了", "还一下", "还回", "把书还", "把《")
    ):
        return True
    if re.search(r"把.{0,24}还", value):
        return True
    stripped = value.strip()
    return bool(
        re.match(r"^还(?!有|是|要|能|可|剩|没|不|想|需|借|会|得|好|行|算)", stripped)
    )


def _looks_like_library_borrow_command(text: str) -> bool:
    value = text or ""
    if (
        _looks_like_library_loans_query(value)
        or _looks_like_library_renew_command(value)
        or _looks_like_library_return_command(value)
    ):
        return False
    if any(
        marker in value
        for marker in (
            "我想借",
            "我要借",
            "帮我借",
            "借一下",
            "借一本",
            "借本书",
            "借书",
            "借本",
            "借《",
            "想借",
            "借点书",
            "借我",
        )
    ):
        return True
    stripped = re.sub(r"^(?:请|麻烦|帮我|可以|能|你)+", "", value.strip())
    return stripped.startswith("借") and not any(
        word in stripped for word in ("借阅", "借了", "借过", "借的", "借书规则", "怎么借")
    )


def _looks_like_library_catalog_query(text: str) -> bool:
    value = text or ""
    if (
        _looks_like_library_loans_query(value)
        or _looks_like_library_renew_command(value)
        or _looks_like_library_return_command(value)
        or _looks_like_library_borrow_command(value)
        or _looks_like_library_due_query(value)
    ):
        return False
    if "图书馆" in value and any(
        word in value
        for word in ("有哪些", "有什么", "有没有", "有吗", "哪些", "什么", "找", "搜", "查", "馆藏", "借书")
    ):
        return True
    if any(
        marker in value
        for marker in (
            "有哪些书",
            "有什么书",
            "有哪些图书",
            "有什么图书",
            "馆藏书",
            "找书",
            "搜书",
            "查书",
        )
    ):
        return True
    if any(word in value for word in ("有没有", "有吗", "找一下", "搜一下", "查一下")) and (
        "《" in value or "书" in value or "图书" in value
    ):
        return True
    return any(word in value for word in ("找", "搜", "查")) and (
        "书" in value or "图书" in value
    )


def _extract_library_search_term(text: str) -> str:
    value = text or ""
    explicit = re.search(r"《([^》]+)》", value)
    if explicit:
        return explicit.group(1).strip()
    cleaned = value
    for word in (
        "请帮我",
        "帮我",
        "我想",
        "我要",
        "有没有",
        "有吗",
        "图书馆",
        "馆藏",
        "里",
        "有哪些",
        "有什么",
        "哪些",
        "什么",
        "找一下",
        "搜索一下",
        "搜一下",
        "查一下",
        "搜索",
        "找",
        "搜",
        "查",
        "关于",
        "的",
        "借阅",
        "借一本",
        "借一下",
        "借本书",
        "借书",
        "借我",
        "借本",
        "借点书",
        "想借",
        "借",
        "归还",
        "还书时间",
        "还书",
        "还掉",
        "还了",
        "续借",
        "申请延长",
        "借阅期限",
        "延长",
        "图书",
        "书",
        "吗",
        "？",
        "?",
        "一下",
        "一本",
        "这本",
        "那本",
    ):
        cleaned = cleaned.replace(word, " ")
    return re.sub(r"[，。！!？?、\s]", "", cleaned)


def _looks_like_relative_date_question(text: str) -> bool:
    value = text or ""
    if not value:
        return False
    if any(
        word in value
        for word in (
            "教室",
            "课表",
            "有课",
            "上课",
            "课程",
            "预约",
            "报修",
            "维修",
            "后勤",
            "空闲",
            "天气",
            "几点",
            "什么时间",
            "什么时候",
        )
    ):
        return False
    if not re.search(r"(星期几|周几|几号|几月几|哪一天|哪天|什么日期)", value):
        return False
    return _parse_date_text(value) is not None


def _looks_like_current_time_query(text: str) -> bool:
    value = text or ""
    if not value:
        return False
    if any(
        word in value
        for word in ("教室", "预约", "预定", "预订", "课表", "报修", "维修", "空闲", "后勤")
    ):
        return False
    if re.search(r"(现在|当前|此刻|目前).{0,4}(几点|时间|什么时候|日期)", value):
        return True
    if re.search(r"今天.{0,4}(几号|几月几|星期几|周几|日期|时间)", value):
        return True
    lowered = value.lower()
    return any(
        phrase in lowered
        for phrase in (
            "what time is it",
            "what's the time",
            "what is the current time",
            "current time",
            "what is today's date",
            "what's today's date",
            "today's date",
            "what day is it",
        )
    )


def _looks_like_day_listing_query(text: str) -> bool:
    """True for '明天有哪些教室可以预约' style requests without a specific time.

    These should produce a day-level list immediately, not a follow-up question asking
    for a start/end time.  Time-specific requests, booking commands, timetable
    questions and booked-space management are deliberately excluded.
    """
    value = text or ""
    if "教室" not in value:
        return False
    if _looks_like_view_bookings_query(value) or _looks_like_cancel_booking_command(value):
        return False
    if any(
        word in value
        for word in (
            "取消",
            "我的预约",
            "我的预定",
            "我的预订",
            "查看预约",
            "看看预约",
            "预约记录",
            "预定记录",
            "预订记录",
            "课表",
            "课程",
            "有课",
            "上课",
        )
    ):
        return False
    if any(
        marker in value
        for marker in ("上午", "下午", "中午", "晚上", "早上", "凌晨", "今晚", "明早", "明晚", "傍晚", "点", "时", ":", "：")
    ):
        return False
    if re.search(r"(帮我|我要|我想|请帮我|麻烦)\s*(预约|预定|预订|订|借)", value):
        return False
    listing_markers = (
        "哪些",
        "什么",
        "有没有",
        "多少",
        "列",
        "看看",
        "查",
        "空闲",
        "空教室",
        "可以预约",
        "可预约",
        "能预约",
        "可以预定",
        "能预定",
        "可以预订",
        "能预订",
        "空着",
        "是空的",
        "有空",
        "空不空",
        "能不能",
        "能否",
    )
    return any(marker in value for marker in listing_markers)


def _has_booking_intent(text: str) -> bool:
    value = text or ""
    if not value:
        return False
    if _looks_like_view_bookings_query(value) or _looks_like_cancel_booking_command(value):
        return False
    if _looks_like_day_listing_query(value):
        return False
    if "取消" in value and any(word in value for word in ("预约", "预定", "预订")):
        return False
    if any(
        word in value
        for word in (
            "我的预约",
            "我的预定",
            "我的预订",
            "查看预约",
            "查预约",
            "预约记录",
            "预定记录",
            "预订记录",
            "看看预约",
            "有哪些预约",
        )
    ):
        return False
    if any(word in value for word in ("预约", "预定", "预订")):
        return True
    if "订" in value and any(word in value for word in ("教室", "帮我", "我想", "我要")):
        return True
    return "借教室" in value


def _extract_ordinal(text: str) -> int | None:
    """Recognise references such as '帮我预约1', '第2个', '就选3' and bare '1'."""
    value = text or ""
    explicit = re.search(
        r"第\s*([0-9]{1,2}|[一二两三四五六七八九十]+)\s*(?:个教室|间教室|个|间|条|号|教室)?\s*(?=$|[，,。.!！?？\s])",
        value,
    )
    if explicit:
        number = _cn_to_int(explicit.group(1))
        if number is not None:
            return number
    compact = value.strip(" \t\r\n。.!！?？")
    trailing = re.search(
        r"(?:预约|预定|预订|订|选|要|就)\s*第?\s*([0-9]{1,2}|[一二两三四五六七八九十]+)\s*(?:个教室|间教室|个|间|条|号|教室)?\s*$",
        compact,
    )
    if trailing:
        number = _cn_to_int(trailing.group(1))
        if number is not None:
            return number
    whole = re.sub(r"[\s。.!！?？]", "", value)
    if re.fullmatch(r"[0-9]{1,2}|[一二两三四五六七八九十]+", whole):
        return _cn_to_int(whole)
    return None


class AgentService:
    def __init__(self, db: DataStore, settings: Settings, toolbox: Toolbox) -> None:
        self.db = db
        self.settings = settings
        self.toolbox = toolbox

    # ------------------------------------------------------------------ status

    async def _fetch_models(self) -> tuple[bool, list[str]]:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(2.0, connect=1.5)) as client:
                response = await client.get(f"{self.settings.ollama_base_url}/api/tags")
                response.raise_for_status()
                payload = response.json()
            models = [
                item.get("name") or item.get("model") or ""
                for item in payload.get("models", [])
                if isinstance(item, dict)
            ]
            return True, [name for name in models if name]
        except Exception:
            return False, []

    def _has_model(self, models: list[str]) -> bool:
        wanted = self.settings.ollama_model
        return (
            wanted in models
            or f"{wanted}:latest" in models
            or (wanted.endswith(":latest") and wanted[:-7] in models)
        )

    async def health(self) -> dict[str, Any]:
        reachable, models = await self._fetch_models()
        model_ok = reachable and self._has_model(models)
        mode = "model" if model_ok and not self.settings.force_fallback else "fallback"
        warning = None
        if self.settings.force_fallback:
            warning = "已启用规则模式（CAMPUS_AGENT_FORCE_FALLBACK）"
        elif not reachable:
            warning = "无法连接本地 Ollama 服务，Agent 将使用规则模式"
        elif not model_ok:
            warning = (
                f"Ollama 中没有找到模型 {self.settings.ollama_model}，"
                f"请执行 ollama pull {self.settings.ollama_model}"
            )
        return {
            "status": "ok",
            "time": now_sh().isoformat(timespec="seconds"),
            "ollama": {
                "baseUrl": self.settings.ollama_base_url,
                "model": self.settings.ollama_model,
                "reachable": reachable,
                "modelAvailable": model_ok,
                "models": models,
                "mode": mode,
            },
            "warning": warning,
        }

    # -------------------------------------------------------------------- chat

    async def chat(self, session_id: str | None, message: str) -> dict[str, Any]:
        text = (message or "").strip()
        if not text:
            raise ValueError("消息不能为空")
        if len(text) > 2000:
            text = text[:2000]
        sid = (session_id or "").strip() or uuid.uuid4().hex

        if self.settings.force_fallback:
            return self._fallback_response(sid, text, "已启用规则模式")
        reachable, models = await self._fetch_models()
        if not reachable:
            return self._fallback_response(sid, text, "无法连接本地 Ollama 服务，已使用规则模式")
        if not self._has_model(models):
            return self._fallback_response(
                sid, text, f"未找到本地模型 {self.settings.ollama_model}，已使用规则模式"
            )

        management = self._booking_management_response(sid, text)
        if management is not None:
            return management

        repair_management = self._repair_management_response(sid, text)
        if repair_management is not None:
            return repair_management

        library_response = self._library_response(sid, text)
        if library_response is not None:
            return library_response

        time_response = self._time_query_response(sid, text)
        if time_response is not None:
            return time_response

        timetable_response = self._timetable_response(sid, text)
        if timetable_response is not None:
            return timetable_response

        direct_listing = self._day_listing_response(sid, text)
        if direct_listing is not None:
            return direct_listing

        history = self.db.get_session(sid)
        recent_user_texts = [
            str(item.get("content") or "")
            for item in history
            if item.get("role") == "user"
        ][-2:]
        repair_submission = self._repair_submission_response(
            sid, text, recent_user_texts
        )
        if repair_submission is not None:
            return repair_submission
        missing_info = self._booking_missing_info_response(sid, text, recent_user_texts)
        if missing_info is not None:
            return missing_info
        booking_followup = self._booking_followup_response(sid, text, recent_user_texts)
        if booking_followup is not None:
            return booking_followup
        messages: list[dict[str, Any]] = (
            [{"role": "system", "content": self._system_prompt()}]
            + history
            + [{"role": "user", "content": text}]
        )
        events: list[dict[str, Any]] = []
        pending_rows: list[dict[str, Any]] = []
        try:
            reply = await self._run_model(sid, messages, events, pending_rows)
        except Exception as exc:  # model/network error mid-conversation
            logger.exception("Ollama call failed: %s", exc)
            if pending_rows:
                reply = "本地模型调用中断了，不过已经为你准备好待确认操作，请点击下方卡片查看。"
            else:
                return self._fallback_response(
                    sid, text, f"本地模型调用失败（{type(exc).__name__}），已使用规则模式"
                )

        pending_action = None
        for row in reversed(pending_rows):
            current = self.db.get_action(row["id"])
            if current and current["status"] == "pending":
                pending_action = action_to_card(current)
                break

        warning: str | None = None
        # Safety net: if the model answered a booking/cancel request without preparing the
        # confirmation action, run the deterministic rules to fill the gap. The user still
        # has to press the card button, so nothing is written without confirmation.
        made_decision_tool = any(
            event.get("name")
            in (
                "book_classroom",
                "cancel_booking",
                "cancel_bookings",
                "submit_repair",
                "borrow_book",
                "return_book",
                "renew_loan",
            )
            for event in events
        )
        if pending_action is None and not made_decision_tool:
            guard_reply, guard_events, guard_action = self._rule_based(sid, text)
            if guard_action is not None:
                reply = guard_reply
                _merge_events(events, guard_events)
                pending_action = guard_action
                warning = "已自动补全确认卡片"
            else:
                # The model may have queried a room and stopped before preparing the card,
                # or the user followed up with a room/ordinal that only makes sense in the
                # previous search context.
                context_result = self._complete_booking_from_context(
                    sid,
                    text,
                    recent_user_texts,
                    events,
                    assistant_reply=reply,
                )
                if context_result is not None:
                    context_reply, context_action, context_warning = context_result
                    reply = context_reply
                    if context_action is not None:
                        pending_action = context_action
                    if context_warning:
                        warning = context_warning

        # The model may ignore an explicitly named room/booking id. Verify it before
        # showing a confirmation card; only the latest correct card is returned.
        pending_action, enforced_reply, enforced_warning = self._enforce_explicit_intent(
            sid, text, pending_action, events
        )
        if enforced_reply is not None:
            reply = enforced_reply
        if enforced_warning:
            warning = (
                enforced_warning if warning is None else f"{warning}；{enforced_warning}"
            )

        reply = self._strip_thinking(reply or "")
        if pending_action:
            if len(reply.strip()) < 32:
                noun = {
                    "book": "教室预定",
                    "cancel": "取消预约",
                    "repair": "报修",
                }.get(pending_action["type"], "操作")
                reply = (
                    f"已为你准备好{noun}：{pending_action['summary']}\n\n"
                    "请点击下方卡片确认或取消。"
                )
            elif "确认" not in reply:
                reply = (reply + "\n\n请点击下方卡片确认或取消。").strip()
        else:
            cleaned_reply, removed_claim = _strip_unbacked_card_claims(reply)
            if removed_claim:
                reply = cleaned_reply or "这次还没有生成确认卡片，操作尚未提交。"
                if _NO_CARD_NOTE not in reply:
                    reply = f"{reply}\n\n{_NO_CARD_NOTE}".strip()
        if not reply:
            reply = "抱歉，我刚刚没有组织好回答，请换一种说法再试试。"
        self._append_user_assistant(sid, text, reply)
        return {
            "sessionId": sid,
            "reply": reply,
            "pendingAction": pending_action,
            "events": events,
            "mode": "model",
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    async def _run_model(
        self,
        session_id: str,
        messages: list[dict[str, Any]],
        events: list[dict[str, Any]],
        pending_rows: list[dict[str, Any]],
    ) -> str:
        timeout = httpx.Timeout(self.settings.ollama_timeout, connect=8.0)
        nudged = False
        async with httpx.AsyncClient(timeout=timeout) as client:
            for _ in range(8):
                payload = {
                    "model": self.settings.ollama_model,
                    "messages": messages,
                    "tools": TOOL_SCHEMAS,
                    "stream": False,
                    "options": {"temperature": 0.1, "num_ctx": 8192},
                }
                response = await client.post(
                    f"{self.settings.ollama_base_url}/api/chat", json=payload
                )
                if response.status_code >= 400:
                    raise RuntimeError(
                        f"Ollama HTTP {response.status_code}: {response.text[:200]}"
                    )
                data = response.json()
                if data.get("error"):
                    raise RuntimeError(str(data["error"]))
                message = data.get("message") or {}
                tool_calls = message.get("tool_calls") or []
                if not tool_calls:
                    content = self._strip_thinking(message.get("content") or "")
                    decision_tool_used = any(
                        event.get("name")
                        in (
                            "book_classroom",
                            "cancel_booking",
                            "cancel_bookings",
                            "submit_repair",
                            "borrow_book",
                            "return_book",
                            "renew_loan",
                        )
                        for event in events
                    )
                    if (
                        not nudged
                        and events
                        and not decision_tool_used
                        and _claims_confirmation_card(content)
                    ):
                        # The small local model sometimes stops after search_classrooms and
                        # claims a card exists. Give it one explicit chance to call the
                        # action tool before any deterministic repair happens.
                        nudged = True
                        logger.info("Model claimed a confirmation card without a decision tool; nudging")
                        messages.append({"role": "assistant", "content": content})
                        messages.append({"role": "user", "content": _CARD_NUDGE})
                        continue
                    return content

                messages.append(
                    {
                        "role": "assistant",
                        "content": message.get("content") or "",
                        "tool_calls": tool_calls,
                    }
                )
                for call in tool_calls:
                    function = call.get("function") or {}
                    name = function.get("name") or ""
                    args = function.get("arguments") or {}
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            args = {}
                    if not isinstance(args, dict):
                        args = {}
                    if name == "web_search":
                        # Network I/O in a worker thread so other requests can confirm cards
                        # while the search provider is being queried.
                        result, event, action = await asyncio.to_thread(
                            self.toolbox.execute, name, args, session_id
                        )
                    else:
                        result, event, action = self.toolbox.execute(name, args, session_id)
                    events.append(event)
                    if action is not None:
                        pending_rows.append(action)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_name": name,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
        return "我这边步骤有点多，已经准备好的操作放在下方卡片里，请确认；如果没有看到卡片，请换个更具体的说法再试一次。"

    def _complete_booking_from_context(
        self,
        session_id: str,
        user_text: str,
        recent_user_texts: list[str],
        events: list[dict[str, Any]],
        assistant_reply: str | None = None,
    ) -> tuple[str, dict[str, Any] | None, str | None] | None:
        """Turn a room/ordinal selection into a card when the model skipped book_classroom.

        The model often stops after search_classrooms, or treats "帮我预约1" as a request to
        repeat the room name. We keep the last successful search (with its date/time and
        candidate rooms) briefly and use it to finish the flow deterministically. The user
        still has to press the confirmation button, so no booking is written here.
        """
        context = self.db.get_search_context(session_id)
        if not context:
            return None
        date_s = context.get("date")
        start_s = context.get("start_time")
        end_s = context.get("end_time")
        if not (date_s and start_s and end_s):
            return None

        intent_texts = [t for t in recent_user_texts if t] + [user_text or ""]
        if not any(_has_booking_intent(t) for t in intent_texts):
            return None

        rooms = self.db.list_classrooms()
        target: dict[str, Any] | None = None

        user_matches = match_rooms_in_text(rooms, user_text)
        if len(user_matches) == 1:
            target = user_matches[0]

        if target is None:
            ordinal = _extract_ordinal(user_text)
            if ordinal is not None:
                classrooms = context.get("classrooms") or []
                if 1 <= ordinal <= len(classrooms):
                    item = classrooms[ordinal - 1] or {}
                    try:
                        wanted_id = int(item.get("id"))
                    except (TypeError, ValueError):
                        wanted_id = None
                    target = next((room for room in rooms if room["id"] == wanted_id), None)

        if target is None and assistant_reply:
            reply_matches = match_rooms_in_text(rooms, assistant_reply)
            if len(reply_matches) == 1:
                target = reply_matches[0]

        if target is None:
            return None

        purpose = _guess_purpose(" ".join(intent_texts))
        result, event, action = self.toolbox.execute(
            "book_classroom",
            {
                "classroom_id": target["id"],
                "date": date_s,
                "start_time": start_s,
                "end_time": end_s,
                "purpose": purpose,
            },
            session_id,
        )
        _merge_events(events, [event])
        if "error" in result or action is None:
            return (
                f"没能生成确认卡片：{result.get('error', '未知错误')}",
                None,
                "自动补全确认卡片失败",
            )
        self.db.clear_search_context(session_id)
        card = action_to_card(action)
        return (
            f"已为你准备好教室预定：{card['summary']}\n\n请点击下方卡片确认或取消。",
            card,
            "已自动补全确认卡片",
        )

    def _enforce_explicit_intent(
        self,
        session_id: str,
        text: str,
        pending_action: dict[str, Any] | None,
        events: list[dict[str, Any]],
    ) -> tuple[dict[str, Any] | None, str | None, str | None]:
        """Prevent the model from booking or cancelling something the user did not name."""
        if pending_action is None:
            return None, None, None
        action_type = pending_action.get("type")
        action_row = self.db.get_action(str(pending_action.get("id", "")))
        if action_row is None:
            return None, "这个待确认操作已经失效，请重新发起。", "待确认操作已失效"

        if action_type == "book":
            matched = self._match_rooms(text)
            if not matched:
                return pending_action, None, None
            matched_names = {room["name"] for room in matched}
            payload = action_row.get("payload") or {}
            if payload.get("classroom_name") in matched_names:
                return pending_action, None, None

            self.db.update_action(action_row["id"], "superseded")
            date_s = payload.get("date")
            start_s = payload.get("start_time")
            end_s = payload.get("end_time")
            warning = "已按你指定的教室重新校验"
            if not (date_s and start_s and end_s):
                return None, "我没能确认你要预约的时间，请重新说明日期、时间和教室。", warning

            if len(matched) > 1:
                result, event, _action = self.toolbox.execute(
                    "search_classrooms",
                    {"date": date_s, "start_time": start_s, "end_time": end_s},
                    session_id,
                )
                _merge_events(events, [event])
                available = result.get("classrooms", []) if "error" not in result else []
                options = [room for room in available if room["name"] in matched_names]
                if len(options) > 1:
                    names = "、".join(f"{room['name']}（{room['building']}）" for room in options[:4])
                    return (
                        None,
                        f"你提到的教室编号对应多间教室，目前空闲的有：{names}。请告诉我完整的教室名再预定。",
                        warning,
                    )
                if not options:
                    return (
                        None,
                        "你提到的教室编号对应多间教室，目前没有查到它们在该时段空闲。请告诉我完整的教室名，或换一个时间。",
                        warning,
                    )
                target = options[0]
            else:
                target = matched[0]
                result, event, _action = self.toolbox.execute(
                    "search_classrooms",
                    {
                        "date": date_s,
                        "start_time": start_s,
                        "end_time": end_s,
                        "building": target["name"],
                    },
                    session_id,
                )
                _merge_events(events, [event])
                available = result.get("classrooms", []) if "error" not in result else []
                target_available = [room for room in available if room["id"] == target["id"]]
                if not target_available:
                    alt_result, alt_event, _alt_action = self.toolbox.execute(
                        "search_classrooms",
                        {"date": date_s, "start_time": start_s, "end_time": end_s},
                        session_id,
                    )
                    _merge_events(events, [alt_event])
                    alt_rooms = (
                        alt_result.get("classrooms", []) if "error" not in alt_result else []
                    )
                    if not alt_rooms:
                        return (
                            None,
                            f"{target['name']} 在该时段已被占用，而且没有其他空闲教室。换个时间试试吧。",
                            warning,
                        )
                    names = "、".join(room["name"] for room in alt_rooms[:3])
                    return (
                        None,
                        f"{target['name']} 在该时段已被占用。以下教室空闲：{names}。请告诉我你想换成哪一间。",
                        warning,
                    )
                target = target_available[0]

            purpose = payload.get("purpose", "学习自习")
            book_result, book_event, new_action = self.toolbox.execute(
                "book_classroom",
                {
                    "classroom_id": target["id"],
                    "date": date_s,
                    "start_time": start_s,
                    "end_time": end_s,
                    "purpose": purpose,
                },
                session_id,
            )
            _merge_events(events, [book_event])
            if "error" in book_result or new_action is None:
                return (
                    None,
                    f"没能准备 {target['name']} 的预定：{book_result.get('error', '未知错误')}",
                    warning,
                )
            return (
                action_to_card(new_action),
                f"已为你准备好 {target['name']} 的预定卡片，请确认后提交。",
                "已按你指定的教室重新生成确认卡片",
            )

        if action_type == "cancel":
            requested_ids = _extract_booking_ids(text)
            if not requested_ids:
                return pending_action, None, None
            payload = action_row.get("payload") or {}
            try:
                actual_ids = [
                    int(item)
                    for item in (
                        payload.get("booking_ids")
                        or [payload.get("booking_id")]
                    )
                    if item is not None
                ]
            except (TypeError, ValueError):
                actual_ids = []
            if set(actual_ids) == set(requested_ids):
                return pending_action, None, None
            self.db.update_action(action_row["id"], "superseded")
            warning = "已按你指定的预约编号重新校验"
            if len(requested_ids) == 1:
                result, event, new_action = self.toolbox.execute(
                    "cancel_booking", {"booking_id": requested_ids[0]}, session_id
                )
                label = f"取消预约 #{requested_ids[0]}"
            else:
                result, event, new_action = self.toolbox.execute(
                    "cancel_bookings", {"booking_ids": requested_ids}, session_id
                )
                label = f"取消 {len(requested_ids)} 条预约"
            _merge_events(events, [event])
            if "error" in result or new_action is None:
                return (
                    None,
                    f"没能准备{label}：{result.get('error', '未知错误')}",
                    warning,
                )
            return (
                action_to_card(new_action),
                f"已为你准备好{label}的确认卡片，确认后才会真正取消。",
                "已按你指定的预约编号重新生成确认卡片",
            )

        return pending_action, None, None

    def _system_prompt(self) -> str:
        now = now_sh()
        weekday = WEEKDAY_CN[now.weekday()]
        today_date = now.date()
        today = today_date.isoformat()
        tomorrow_date = today_date + timedelta(days=1)
        tomorrow = tomorrow_date.isoformat()
        tomorrow_weekday = WEEKDAY_CN[tomorrow_date.weekday()]
        return f"""你是「师大智服」的校园服务智能助手，服务杭州师范大学的师生。
现在是 {now.strftime('%Y-%m-%d %H:%M')}（{weekday}），今天的日期是 {today}，明天是 {tomorrow}（{tomorrow_weekday}）。用户说“今天/明天/后天/周三”等相对日期时，请基于这个时间换算成 YYYY-MM-DD；不确定星期时调用 get_current_time 查看其 upcoming 日期与星期，不要自己计算错。

你可以使用以下工具，所有事实必须来自工具结果：
- search_classrooms：查询某天某个具体时间段的空闲教室。
- list_day_classrooms：查询某一天哪些教室可以预约（只给日期、没有具体时间段时使用）。
- get_timetable：查询某天或整周的课表。
- list_bookings：查看当前用户进行中的教室预约。
- book_classroom：生成待确认的教室预定。
- cancel_booking：生成待确认的取消预约。
- cancel_bookings：当用户一次明确要求取消多条预约（如“5和6”“#5,#6”“都取消”）时生成一个批量确认卡片。
- list_repair_options：查询后勤报修的常见项目。
- list_repairs：查看已经提交的后勤报修记录。
- submit_repair：生成待确认的后勤报修。
- get_current_time：查询当前北京时间、日期和星期。
- web_search：联网搜索外部信息（新闻、天气、最新事实、网页内容）。
- search_books：查询图书馆馆藏图书（可按书名、作者、分类搜索）。
- list_library_loans：查看当前用户正在借阅的图书和应还日期。
- borrow_book：生成待确认的图书借阅。
- return_book：生成待确认的图书归还。
- renew_loan：生成待确认的续借（申请延长还书时间）。

规则：
1. 涉及教室余量、预约记录、课表等事实，必须先调用工具，禁止编造；工具出错时如实说明并给替代方案。
2. 日期统一用 YYYY-MM-DD，时间用 24 小时制 HH:MM。预约教室必须有明确的起止时间；如果用户只给了日期并问“明天有哪些教室”“明天有哪些教室可以预约”“明天有哪些空教室”，直接调用 list_day_classrooms(date) 列出当天可预约的教室，不要追问具体时间段。只有用户明确给出了时间段，或问某个时间段有哪些空教室时，才用 search_classrooms，并需要起止时间。用户预约时如果只给了日期、没说时间，要追问起止时间，不能自己假设“14:00-15:00”之类的默认时间。用户问当前时间、日期或星期时，调用 get_current_time，不要凭记忆猜。查询课表只需要日期（或整周），不需要具体时间段；用户说“我明天有什么课”时直接调用 get_timetable，日期用 get_current_time 返回的 tomorrow/upcoming，不要追问时间段。
3. 教室预定流程：
   - 用户信息不完整（缺少日期、起止时间或教室）时，先追问缺失信息，不要猜测。
   - 当日期、起止时间和教室已经明确时，直接调用 book_classroom；它会在内部检查教室是否存在、是否空闲并生成确认卡片，不需要先单独调用 search_classrooms。
   - 只有用户没有指定教室、需要推荐候选时，才先调用 search_classrooms 找候选，再让用户选择；若只有唯一合适候选，可直接调用 book_classroom。
   - 如果你先调用了 search_classrooms，并且已经选中了一间空闲教室，必须在同一轮继续调用 book_classroom；不能只回复“有空闲”或“请在下方卡片确认”而跳过这个工具调用。
   - 用户明确指定了教室时，必须只针对该教室处理，不能擅自换成别的教室。用户可能把“恕园1号楼101”说成“恕园1-101”、写错个别字或用“楼号+房间号”，请结合工具结果和上下文理解。示例只使用真实存在的教室，例如“恕园1-101”“实验楼-301”“图书馆-B201”，不要编造不存在的楼名或教室。
   - 如果你列出了带编号的候选教室（1、2、3…），用户回复“帮我预约1”“第1个”“就选2”等时，要理解为对应的第 1/2 个教室，不要再次追问教室名，按上面流程生成卡片。
   - 只有已经调用 book_classroom 并拿到待确认操作时，才可以提到“下方卡片”或让用户在卡片中确认；只查询、列候选或追问时不要提卡片，也绝对不要声称已经预定成功。
4. 查看和取消预约：
   - 用户问“我预约了哪些教室”“我的预约”“预约记录”等，是在查看已有预约，必须调用 list_bookings，并列出预约编号、教室、日期时间、用途；不要调用 book_classroom 或 search_classrooms，也不要说“没有卡片”。
   - 用户说“取消预约”或“删除预约”都是在取消已有预约：有预约编号时调用 cancel_booking；没编号且有多条时先调用 list_bookings 并列出编号再询问；只有一条时可以直接准备取消卡片。用户一次给出多个编号（如“5和6”“#5,#6”“都取消”）时，必须调用 cancel_bookings 生成一个批量确认卡片，不能只回复文字或只生成其中一条。不要删除教室或历史记录本身；只有生成了待确认取消操作后才能提卡片，不要直接声称已取消。
5. 后勤报修：
   - 用户问“报修有哪些项目”“常见报修选项”时，必须调用 list_repair_options，列出常见项目：水龙头/水管漏水、电灯/电路故障、空调故障、门窗/门锁损坏、桌椅/家具损坏、卫生间堵塞/漏水、墙面/地面破损、其他。
   - 用户说“保修”“维修”“修理”时，按“报修”理解。
   - 报修必须确认“报修项目”和“报修地点”。缺少时先追问，不要猜测。选择“其他”时必须追问问题描述；其他项目的问题描述可选。
   - 信息齐全后调用 submit_repair 生成待确认卡片；只有用户确认后才会真正生成报修记录，不要把提交说成已经完成。用户说“我要报修/帮我报修/帮我保修”时按此流程处理，不要误当成教室预约，也不要只用文字请用户“确认报修信息”而不生成卡片。用户回复“没问题/确认”时，应生成确认卡片供用户点击。
   - 用户问“我报修了哪些”“我的报修记录”“报修进度”等，调用 list_repairs，并列出记录编号、报修项目、地点、状态和时间。
6. 工具查询成功后直接给出确定结论，不要再让用户自己查看或二次确认；只有缺少必要信息、没有结果或工具失败时才追问/给替代方案。
7. 回答简洁、友好、中文，通常 1–4 句话或简短列表。不要输出 JSON、工具名、字段名、action_id 等内部信息。不要编造不存在的楼名、教室名或预约编号。用户确认后的最终结果由系统另行反馈。
8. 如果用户只是打招呼或询问你能做什么，简短介绍可查询课表、查找空闲教室、预约/查看/取消教室、后勤报修、图书借阅（借书/还书/续借），以及查询时间、联网搜索，并给出示例问法；示例中的教室只使用真实教室，如“恕园1-101”“实验楼-301”。
9. 联网搜索：
   - 涉及新闻、天气、实时信息、外部网页或你不确定的最新事实时，调用 web_search 检索，再用中文总结，并注明来源；回答中使用 Markdown 链接格式 `[标题](完整URL)` 列出信息来源，方便客户端渲染为可点击链接；不要编造搜索结果或来源。
   - 调用 web_search 时，query 必须保留用户问题中的主体和关键限定词，不要把“杭州师范大学最近的新闻”简化为“杭州新闻”或“最近新闻”；输入太长时可以只去掉“请帮我搜索一下”等指令词。
   - 教室、课表、预约、报修、图书借阅等校园内部数据必须使用对应的本地工具，不要用 web_search 代替。
   - 当前时间、日期、星期要调用 get_current_time；不要凭训练记忆猜测。
10. 图书借阅：
   - 用户问图书馆有哪些书、有没有某本书时，调用 search_books，列出书名、作者、分类和可借复本；不要编造馆藏。
   - 用户问“我借了哪些书”“我的借阅”“什么时候还书”时，调用 list_library_loans，列出借阅编号、书名、应还日期、是否可续借。
   - 借书、还书、续借（申请延长还书时间）都必须生成确认卡片：调用 borrow_book / return_book / renew_loan；确认前不要声称已借出、已归还或已延长。先用 search_books / list_library_loans 获取图书或借阅编号；用户说出书名时也可以直接传书名。
   - 每本图书只能续借一次，已逾期不能续借；借阅期限 14 天，续借延长 7 天。不要把图书借阅和教室预定混淆。
"""

    @staticmethod
    def _strip_thinking(text: str) -> str:
        cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.S)
        return cleaned.strip()

    # ----------------------------------------------------------------- confirm

    async def confirm_action(
        self, session_id: str, action_id: str, approved: bool
    ) -> dict[str, Any]:
        sid = (session_id or "").strip()
        aid = (action_id or "").strip()
        if not sid or not aid:
            raise BookingError("缺少会话或操作编号", 400)
        action = self.db.claim_action(aid, sid)
        try:
            self.db.clear_search_context(sid)
        except Exception:
            logger.exception("Could not clear search context while confirming action %s", aid)
        action_type = action["type"]
        payload = action.get("payload") or {}

        if not approved:
            self.db.update_action(aid, "cancelled")
            if action_type == "repair":
                reply = "好的，已取消本次报修，没有生成记录。"
            elif action_type.startswith("library_"):
                reply = "好的，已取消本次图书操作，借阅信息没有变化。"
            else:
                reply = "好的，已取消本次操作，预约信息没有变化。"
            self._append_assistant(sid, reply)
            return {
                "sessionId": sid,
                "actionId": aid,
                "approved": False,
                "status": "cancelled",
                "reply": reply,
                "booking": None,
                "bookings": [],
                "repair": None,
                "loan": None,
                "actionType": action_type,
            }

        booking: dict[str, Any] | None = None
        bookings: list[dict[str, Any]] = []
        repair: dict[str, Any] | None = None
        loan: dict[str, Any] | None = None
        try:
            if action_type == "book":
                booking = self.db.create_booking(
                    int(payload["classroom_id"]),
                    payload["date"],
                    payload["start_time"],
                    payload["end_time"],
                    payload.get("purpose", "学习自习"),
                )
                reply = (
                    f"预定成功！{booking['classroomName']}，"
                    f"{format_date_cn(parse_date(booking['date']))} "
                    f"{booking['startTime']}–{booking['endTime']}，预约编号 #{booking['id']}。"
                    "可在「我的预约」中查看或取消。"
                )
            elif action_type == "cancel":
                batch = payload.get("bookings") or []
                if len(batch) > 1:
                    bookings = self.db.cancel_bookings(
                        [int(item["booking_id"]) for item in batch]
                    )
                    booking = bookings[0]
                    parts = [
                        (
                            f"#{item['id']} {item['classroomName']}，"
                            f"{format_date_cn(parse_date(item['date']))} "
                            f"{item['startTime']}–{item['endTime']}"
                        )
                        for item in bookings
                    ]
                    reply = f"已取消 {len(bookings)} 条预约：" + "；".join(parts) + "。"
                else:
                    booking = self.db.cancel_booking(int(payload["booking_id"]))
                    reply = (
                        f"已取消预约 #{booking['id']}（{booking['classroomName']}，"
                        f"{format_date_cn(parse_date(booking['date']))} "
                        f"{booking['startTime']}–{booking['endTime']}）。"
                    )
            elif action_type == "repair":
                repair = self.db.create_repair(
                    payload.get("option_id"),
                    payload.get("location"),
                    payload.get("description", ""),
                )
                reply = (
                    f"报修已提交，记录编号 #{repair['id']}：{repair['optionLabel']}，"
                    f"地点：{repair['location']}。可在「报修记录」中查看。"
                )
            elif action_type == "library_borrow":
                loan = self.db.borrow_book(int(payload["book_id"]))
                reply = (
                    f"借阅成功！《{loan['bookTitle']}》，借阅编号 #{loan['id']}，"
                    f"应还日期 {format_date_cn(parse_date(loan['dueDate']))}。"
                    "可在「我的借阅」中查看。"
                )
            elif action_type == "library_return":
                loan = self.db.return_loan(int(payload["loan_id"]))
                reply = f"已归还《{loan['bookTitle']}》，借阅编号 #{loan['id']}。"
            elif action_type == "library_renew":
                loan = self.db.renew_loan(int(payload["loan_id"]))
                reply = (
                    f"续借成功！《{loan['bookTitle']}》，应还日期延长至 "
                    f"{format_date_cn(parse_date(loan['dueDate']))}。"
                )
            else:
                raise BookingError("未知的操作类型", 400)
        except BookingError as exc:
            self.db.update_action(aid, "failed")
            reply = f"操作没有成功：{exc.message}。可以调整后重新发起。"
            self._append_assistant(sid, reply)
            return {
                "sessionId": sid,
                "actionId": aid,
                "approved": True,
                "status": "failed",
                "reply": reply,
                "booking": None,
                "bookings": [],
                "repair": None,
                "loan": None,
                "actionType": action_type,
            }
        except Exception:  # pragma: no cover - defensive
            logger.exception("Confirming action %s failed", aid)
            self.db.update_action(aid, "failed")
            reply = "服务器处理这个操作时出错了，暂时没有完成，请稍后重新发起。"
            self._append_assistant(sid, reply)
            return {
                "sessionId": sid,
                "actionId": aid,
                "approved": True,
                "status": "failed",
                "reply": reply,
                "booking": None,
                "bookings": [],
                "repair": None,
                "loan": None,
                "actionType": action_type,
            }

        self.db.update_action(aid, "confirmed")
        self._append_assistant(sid, reply)
        return {
            "sessionId": sid,
            "actionId": aid,
            "approved": True,
            "status": "confirmed",
            "reply": reply,
            "booking": booking,
            "bookings": bookings,
            "repair": repair,
            "loan": loan,
            "actionType": action_type,
        }

    def _append_assistant(self, session_id: str, reply: str) -> None:
        history = self.db.get_session(session_id)
        history.append({"role": "assistant", "content": reply})
        self.db.save_session(session_id, history)

    # ---------------------------------------------------------------- fallback

    def _fallback_response(
        self, session_id: str, text: str, warning: str
    ) -> dict[str, Any]:
        history = self.db.get_session(session_id)
        recent_user_texts = [
            str(item.get("content") or "")
            for item in history
            if item.get("role") == "user"
        ][-2:]
        repair_submission = self._repair_submission_response(
            session_id, text, recent_user_texts, mode="fallback", warning=warning
        )
        if repair_submission is not None:
            return repair_submission
        library_response = self._library_response(
            session_id, text, mode="fallback", warning=warning
        )
        if library_response is not None:
            return library_response
        time_response = self._time_query_response(
            session_id, text, mode="fallback", warning=warning
        )
        if time_response is not None:
            return time_response
        booking_management = self._booking_management_response(
            session_id, text, mode="fallback", warning=warning
        )
        if booking_management is not None:
            return booking_management
        reply, events, pending_action = self._rule_based(session_id, text)
        if pending_action is None:
            context_result = self._complete_booking_from_context(
                session_id, text, recent_user_texts, events
            )
            if context_result is not None:
                context_reply, context_action, context_warning = context_result
                reply = context_reply
                if context_action is not None:
                    pending_action = context_action
                if context_warning:
                    warning = f"{warning}；{context_warning}"
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": pending_action,
            "events": events,
            "mode": "fallback",
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    def _append_user_assistant(self, session_id: str, user_text: str, assistant_text: str) -> None:
        history = self.db.get_session(session_id)
        history.append({"role": "user", "content": user_text})
        history.append({"role": "assistant", "content": assistant_text})
        self.db.save_session(session_id, history)

    def _choose_date(self, start_s: str) -> date:
        today = today_sh()
        try:
            start = parse_hhmm(start_s)
        except ValueError:
            return today
        candidate = datetime.combine(today, time(start.hour, start.minute, tzinfo=SHANGHAI))
        return today if candidate > now_sh() else today + timedelta(days=1)

    def _booking_selection_context(self, session_id: str) -> bool:
        """Whether the previous assistant asked for booking numbers to cancel."""
        history = self.db.get_session(session_id)
        last_assistant = ""
        for item in reversed(history):
            if item.get("role") == "assistant":
                last_assistant = str(item.get("content") or "")
                break
        if not last_assistant:
            return False
        if "请告诉我预约编号" in last_assistant or "告诉我预约编号" in last_assistant:
            return True
        return bool(
            "取消预约" in last_assistant
            and re.search(r"#\s*\d+", last_assistant)
            and "已取消预约" not in last_assistant
        )

    def _booking_management_response(
        self,
        session_id: str,
        text: str,
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        """View or cancel existing bookings without giving the model a chance to guess."""
        cancel_command = _looks_like_cancel_booking_command(text)
        effective_text = text
        if not cancel_command and _looks_like_booking_id_selection(text):
            if self._booking_selection_context(session_id):
                cancel_command = True
                effective_text = f"取消预约 {text}"
        if not (_looks_like_view_bookings_query(text) or cancel_command):
            return None
        reply, events, pending_action = self._rule_based(session_id, effective_text)
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": pending_action,
            "events": events,
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    def _repair_management_response(
        self,
        session_id: str,
        text: str,
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        if not (
            _looks_like_repair_options_query(text)
            or _looks_like_repair_records_query(text)
        ):
            return None
        reply, events, pending_action = self._rule_based(session_id, text)
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": pending_action,
            "events": events,
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    @staticmethod
    def _matching_library_items(
        text: str,
        items: list[dict[str, Any]],
        title_key: str = "title",
        author_key: str = "author",
    ) -> list[dict[str, Any]]:
        normalized = normalize_book_text(text)
        matches: list[dict[str, Any]] = []
        for item in items:
            title = normalize_book_text(str(item.get(title_key) or ""))
            author = normalize_book_text(str(item.get(author_key) or ""))
            if (title and title in normalized) or (len(author) >= 2 and author in normalized):
                matches.append(item)
        return matches

    @staticmethod
    def _format_library_books(books: list[dict[str, Any]]) -> str:
        if not books:
            return "没有找到相关馆藏图书。"
        lines = [f"图书馆馆藏（共 {len(books)} 本）："]
        for book in books[:12]:
            total = book.get("totalCopies", book.get("total_copies", 0))
            available = book.get("availableCopies", book.get("available_copies", 0))
            lines.append(
                f"• 《{book.get('title')}》｜{book.get('author')}｜{book.get('category')}｜"
                f"可借 {available}/{total}"
            )
        if len(books) > 12:
            lines.append(f"……还有 {len(books) - 12} 本")
        return "\n".join(lines)

    @staticmethod
    def _format_library_loans(loans: list[dict[str, Any]]) -> str:
        if not loans:
            return "你当前没有借阅中的图书。"
        lines = [f"你当前借阅了 {len(loans)} 本图书："]
        for loan in loans:
            loan_id = loan.get("loan_id", loan.get("id"))
            title = loan.get("book", loan.get("bookTitle"))
            due = loan.get("due_date", loan.get("dueDate"))
            status = loan.get("statusLabel") or loan.get("status") or "借阅中"
            can_renew = loan.get("can_renew", loan.get("canRenew"))
            overdue = loan.get("overdue", False)
            renew_count = loan.get("renew_count", loan.get("renewCount", 0))
            max_renewals = loan.get("max_renewals", loan.get("maxRenewals", 1))
            try:
                due_cn = format_date_cn(parse_date(str(due)))
            except (TypeError, ValueError):
                due_cn = str(due)
            line = f"• 借阅编号 #{loan_id}《{title}》— 应还 {due_cn}（{due}），{status}"
            if can_renew:
                line += "，可续借"
            elif overdue:
                line += "，已逾期，请尽快归还"
            elif status == "借阅中" and renew_count >= max_renewals:
                line += "，已续借过，不能再次续借"
            lines.append(line)
        return "\n".join(lines)

    def _library_response(
        self,
        session_id: str,
        text: str,
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        value = text or ""
        if not value:
            return None
        if any(
            word in value
            for word in ("报修", "保修", "维修", "预约", "教室", "课表", "空闲", "天气", "后勤")
        ):
            return None

        renew_command = _looks_like_library_renew_command(value)
        return_command = _looks_like_library_return_command(value)
        borrow_command = _looks_like_library_borrow_command(value)
        due_query = _looks_like_library_due_query(value)
        loans_query = _looks_like_library_loans_query(value)
        catalog_query = _looks_like_library_catalog_query(value)
        if not any(
            (
                renew_command,
                return_command,
                borrow_command,
                due_query,
                loans_query,
                catalog_query,
            )
        ):
            if any(word in value for word in ("有没有", "有吗", "找", "搜", "查")):
                mentioned = self._matching_library_items(
                    value, self.db.list_books(), "title"
                )
                if mentioned:
                    catalog_query = True
            if not catalog_query:
                return None

        def finish(
            reply: str,
            events_list: list[dict[str, Any]] | None = None,
            pending: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            self._append_user_assistant(session_id, value, reply)
            return {
                "sessionId": session_id,
                "reply": reply,
                "pendingAction": pending,
                "events": events_list or [],
                "mode": mode,
                "model": self.settings.ollama_model,
                "warning": warning,
            }

        if (due_query or loans_query) and not renew_command:
            result, event, _ = self.toolbox.execute(
                "list_library_loans", {}, session_id
            )
            if "error" in result:
                return finish(f"查询借阅失败：{result['error']}", [event])
            return finish(
                self._format_library_loans(result.get("loans", [])), [event]
            )

        if renew_command or return_command:
            action_word = "续借" if renew_command else "归还"
            tool_name = "renew_loan" if renew_command else "return_book"
            loans = self.db.list_loans()
            books = self.db.list_books()
            matches = self._matching_library_items(value, loans, "bookTitle")
            if not matches:
                mentioned = self._matching_library_items(value, books, "title")
                if mentioned:
                    titles = "、".join(f"《{book['title']}》" for book in mentioned)
                    reply = f"你当前没有借阅 {titles}，无法{action_word}。"
                    if loans:
                        result, event, _ = self.toolbox.execute(
                            "list_library_loans", {}, session_id
                        )
                        reply += "\n\n" + self._format_library_loans(
                            result.get("loans", [])
                        )
                        return finish(reply, [event])
                    return finish(reply)
                if len(loans) == 1:
                    matches = [loans[0]]
                elif not loans:
                    if renew_command:
                        return finish("你当前没有借阅中的图书，无法续借。")
                    return finish("你当前没有借阅中的图书，不用归还。")
                else:
                    result, event, _ = self.toolbox.execute(
                        "list_library_loans", {}, session_id
                    )
                    reply = (
                        f"你想{action_word}哪一本？\n"
                        + self._format_library_loans(result.get("loans", []))
                    )
                    return finish(reply, [event])
            if len(matches) > 1:
                prompt = (
                    "你当前借阅了多本相关的图书，请告诉我续借哪一本："
                    if renew_command
                    else "你当前借阅了多本相关的图书，请告诉我还哪一本："
                )
                return finish(
                    prompt + "\n" + self._format_library_loans(matches)
                )
            loan = matches[0]
            result, event, action = self.toolbox.execute(
                tool_name, {"loan_id": loan["id"]}, session_id
            )
            if "error" in result or action is None:
                return finish(
                    f"没能准备{action_word}：{result.get('error', '未知错误')}",
                    [event],
                )
            card = action_to_card(action)
            return finish(
                f"已为你准备好{action_word}：{card['summary']}\n\n"
                "请点击下方卡片确认或取消。",
                [event],
                card,
            )

        if borrow_command:
            books = self.db.list_books()
            matches = self._matching_library_items(value, books, "title")
            if not matches:
                term = _extract_library_search_term(value)
                query_matches = self.db.list_books(term) if term else []
                if len(query_matches) == 1:
                    matches = query_matches
                elif len(query_matches) > 1:
                    return finish(
                        "找到多本相关的图书，请告诉我具体书名：\n"
                        + self._format_library_books(query_matches)
                    )
                else:
                    result, event, _ = self.toolbox.execute(
                        "search_books",
                        {"query": term} if term else {},
                        session_id,
                    )
                    if "error" in result:
                        return finish(f"查询馆藏失败：{result['error']}", [event])
                    found = result.get("books", [])
                    if term and not found:
                        reply = (
                            f"没有找到与“{term}”相关的馆藏图书，"
                            "可以换个书名或作者试试。"
                        )
                    else:
                        prefix = (
                            f"我找到这些与“{term}”相关的图书，你想借哪一本？"
                            if term
                            else "你想借哪一本？目前馆藏有："
                        )
                        reply = prefix + "\n" + self._format_library_books(found)
                    return finish(reply, [event])
            if len(matches) > 1:
                return finish(
                    "找到多本相关的图书，请告诉我具体书名：\n"
                    + self._format_library_books(matches)
                )
            result, event, action = self.toolbox.execute(
                "borrow_book", {"book_id": matches[0]["id"]}, session_id
            )
            if "error" in result or action is None:
                return finish(
                    f"暂时无法借阅：{result.get('error', '未知错误')}", [event]
                )
            card = action_to_card(action)
            return finish(
                f"已为你准备好借阅：{card['summary']}\n\n"
                "请点击下方卡片确认或取消。",
                [event],
                card,
            )

        if catalog_query:
            term = _extract_library_search_term(value)
            result, event, _ = self.toolbox.execute(
                "search_books", {"query": term} if term else {}, session_id
            )
            if "error" in result:
                return finish(f"查询馆藏失败：{result['error']}", [event])
            found = result.get("books", [])
            if not found:
                reply = (
                    f"图书馆没有找到与“{term}”相关的图书。"
                    if term
                    else "图书馆当前没有可查询的馆藏。"
                )
            else:
                reply = self._format_library_books(found)
            return finish(reply, [event])
        return None

    def _timetable_response(
        self,
        session_id: str,
        text: str,
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        if not _looks_like_timetable_query(text):
            return None
        reply, events, pending_action = self._rule_based(session_id, text)
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": pending_action,
            "events": events,
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    def _time_query_response(
        self,
        session_id: str,
        text: str,
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        asks_current_time = _looks_like_current_time_query(text)
        relative_day = (
            _parse_date_text(text)
            if not asks_current_time and _looks_like_relative_date_question(text)
            else None
        )
        if not asks_current_time and relative_day is None:
            return None
        result, event, _ = self.toolbox.execute("get_current_time", {}, session_id)
        events = [event]
        if "error" in result:
            reply = f"查询当前时间失败：{result['error']}"
        elif relative_day is not None:
            label = next(
                (word for word in ("大后天", "后天", "明天", "今天") if word in text),
                "日期",
            )
            if label in ("今天", "明天", "后天", "大后天"):
                reply = (
                    f"{label}是 {relative_day.isoformat()}"
                    f"（{WEEKDAY_CN[relative_day.weekday()]}）。"
                )
            else:
                reply = (
                    f"{relative_day.isoformat()}"
                    f"（{WEEKDAY_CN[relative_day.weekday()]}）。"
                )
        else:
            reply = (
                f"现在是 {result['date']} {result['time']} "
                f"（{result['weekday']}，北京时间）。"
            )
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": None,
            "events": events,
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    def _repair_submission_response(
        self,
        session_id: str,
        text: str,
        recent_user_texts: list[str],
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        """Deterministically collect and confirm a repair request, including follow-ups."""
        if _looks_like_repair_options_query(text) or _looks_like_repair_records_query(text):
            return None
        normalized_text = _normalize_repair_text(text)
        if any(
            word in normalized_text
            for word in ("取消报修", "不要报修", "不报了", "算了", "不用了")
        ):
            return None
        if (
            _has_booking_intent(text)
            or _looks_like_view_bookings_query(text)
            or _looks_like_cancel_booking_command(text)
            or _looks_like_day_listing_query(text)
            or any(word in text for word in ("课表", "有课", "上课", "课程"))
        ):
            return None

        history = self.db.get_session(session_id)
        last_assistant = ""
        for item in reversed(history):
            if item.get("role") == "assistant":
                last_assistant = str(item.get("content") or "")
                break
        awaiting_repair_info = (
            "报修" in last_assistant
            and any(
                marker in last_assistant
                for marker in ("地点", "问题描述", "报修项目", "具体问题", "哪里", "哪个项目", "什么问题", "请补充", "请选择")
            )
            and not any(
                marker in last_assistant
                for marker in ("已提交", "记录编号", "报修记录", "已为你准备好", "请点击下方卡片")
            )
        )
        last_assistant_asks_confirmation = (
            "报修" in last_assistant
            and "确认" in last_assistant
            and not any(
                marker in last_assistant
                for marker in ("已提交", "记录编号", "报修记录", "已为你准备好", "请点击下方卡片")
            )
        )
        recent_has_repair = any(
            _looks_like_repair_submit_intent(item) for item in recent_user_texts
        )
        current_intent = _looks_like_repair_submit_intent(text)
        confirming_repair = bool(
            _looks_like_repair_confirmation(text)
            and last_assistant_asks_confirmation
            and recent_has_repair
        )
        if not current_intent and not awaiting_repair_info and not confirming_repair:
            return None

        context_texts: list[str] = []
        if (awaiting_repair_info or confirming_repair) and recent_has_repair:
            intent_indexes = [
                index
                for index, item in enumerate(recent_user_texts)
                if _looks_like_repair_submit_intent(item)
            ]
            if intent_indexes:
                context_texts = recent_user_texts[intent_indexes[-1]:]

        all_texts = [*context_texts, text]
        intent_texts = [
            item for item in all_texts if _looks_like_repair_submit_intent(item)
        ]
        option: dict[str, Any] | None = None
        for item in intent_texts:
            resolved = resolve_repair_option(item)
            if resolved is not None:
                option = resolved
        if option is None:
            for item in all_texts:
                resolved = resolve_repair_option(item)
                if resolved is not None:
                    option = resolved

        location = ""
        for item in all_texts:
            found = _extract_repair_location(item)
            if found:
                location = found

        description = ""
        for item in reversed(all_texts):
            found = _extract_repair_description(item, option)
            if found:
                description = found
                break

        current_location = _extract_repair_location(text)
        current_option = resolve_repair_option(text)
        current_description = _extract_repair_description(text, option or current_option)
        if not current_intent and not confirming_repair and not (
            current_option or current_location or current_description
        ):
            return None

        events: list[dict[str, Any]] = []
        pending_action: dict[str, Any] | None = None
        if option is None:
            result, event, _ = self.toolbox.execute(
                "list_repair_options", {}, session_id
            )
            events.append(event)
            reply = (
                f"查询报修项目失败：{result['error']}"
                if "error" in result
                else self._format_repair_options(result)
            )
        else:
            missing_description = (
                bool(option.get("requiresDescription")) and not description
            )
            if missing_description and not location:
                reply = (
                    "已选择“其他”报修，请补充具体问题描述和报修地点，"
                    "例如：门禁失灵，地点：图书馆B201。"
                )
            elif missing_description:
                reply = f"已选择“其他”报修，地点：{location}。请补充具体问题描述。"
            elif not location:
                reply = (
                    f"已选择「{option['label']}」，请告诉我报修地点，例如：恕园1号楼101。"
                )
            else:
                result, event, action = self.toolbox.execute(
                    "submit_repair",
                    {
                        "option_id": option["id"],
                        "location": location,
                        "description": description,
                    },
                    session_id,
                )
                events.append(event)
                if "error" in result or action is None:
                    reply = f"没能准备报修：{result.get('error', '未知错误')}"
                else:
                    pending_action = action_to_card(action)
                    reply = (
                        f"已为你准备好报修：{pending_action['summary']}\n\n"
                        "请点击下方卡片确认或取消。"
                    )
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": pending_action,
            "events": events,
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    def _day_listing_args(self, text: str) -> dict[str, Any] | None:
        date_value = _parse_date_text(text)
        if date_value is None:
            return None
        args: dict[str, Any] = {"date": date_value.isoformat()}
        building = self._building_keyword(text)
        if building:
            args["building"] = building
        capacity_match = re.search(r"(\d+)\s*人", text)
        if capacity_match:
            args["min_capacity"] = int(capacity_match.group(1))
        return args

    def _day_listing_response(
        self,
        session_id: str,
        text: str,
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        """Answer date-only availability questions without asking for a time slot."""
        if not _looks_like_day_listing_query(text):
            return None
        args = self._day_listing_args(text)
        if args is None:
            return None
        events: list[dict[str, Any]] = []
        result, event, _action = self.toolbox.execute("list_day_classrooms", args, session_id)
        events.append(event)
        reply = (
            f"查询失败：{result['error']}"
            if "error" in result
            else self._format_day_listing(result)
        )
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": None,
            "events": events,
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    def _booking_missing_info_response(
        self,
        session_id: str,
        text: str,
        recent_user_texts: list[str],
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        """Ask for a missing date/time before a booking command can reach the model.

        The small model has repeatedly invented a time (for example 14:00-15:00) after
        the user only named a room.  Only dates/times actually present in the user's
        own recent messages count as known; assistant text is never trusted for this.
        """
        if not _has_booking_intent(text) or _looks_like_day_listing_query(text):
            return None
        trusted_texts = [item for item in recent_user_texts if item] + [text]
        time_mentioned = any(bool(_parse_times(item)) for item in trusted_texts)
        date_mentioned = any(_parse_date_text(item) is not None for item in trusted_texts)
        if time_mentioned and date_mentioned:
            return None

        date_value = _parse_date_text(text)
        if date_value is None:
            for item in reversed(recent_user_texts):
                date_value = _parse_date_text(item)
                if date_value is not None:
                    break
        rooms = self._match_rooms(text)
        room_part = f"「{rooms[0]['name']}」" if len(rooms) == 1 else ""
        action = f"预约{room_part}" if room_part else "预约教室"
        if not date_mentioned:
            if time_mentioned:
                reply = f"{action}还需要具体日期。请告诉我哪一天，例如“明天”。"
            else:
                reply = (
                    f"{action}还需要日期和具体时间段。请告诉我哪一天、几点到几点，"
                    "例如“明天14:00到15:00”。"
                )
        else:
            day_text = format_date_cn(date_value) if date_value else "那一天"
            reply = (
                f"{action}还需要具体时间段。请告诉我{day_text}几点到几点，"
                "例如“14:00到15:00”，我再为你生成确认卡片。"
            )
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": None,
            "events": [],
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    def _booking_followup_response(
        self,
        session_id: str,
        text: str,
        recent_user_texts: list[str],
        *,
        mode: str = "model",
        warning: str | None = None,
    ) -> dict[str, Any] | None:
        """Finish a booking after the user answers a follow-up with just a time/date/room.

        Only information stated by the user is used to fill the slots. For example,
        after "帮我预约明天14:00到15:00的教室" the user can simply reply "301教室";
        after "帮我预约恕园1-101" they can reply "14:00到15:00".
        """
        if _has_booking_intent(text) or _looks_like_day_listing_query(text):
            return None
        if any(
            word in text
            for word in (
                "课表",
                "有课",
                "上课",
                "课程",
                "取消",
                "我的预约",
                "我的预定",
                "我的预订",
                "查看预约",
                "预约记录",
                "预定记录",
                "预订记录",
                "哪些",
                "有没有",
                "空闲",
                "空教室",
                "查",
                "列出",
                "看看",
            )
        ):
            return None
        if not any(_has_booking_intent(item) for item in recent_user_texts[-2:]):
            return None

        current_rooms = self._match_rooms(text)
        current_times = _parse_times(text)
        current_date = _parse_date_text(text)
        if not current_rooms and not current_times and current_date is None:
            return None

        texts = [*recent_user_texts, text]
        date_value = current_date
        if date_value is None:
            for item in reversed(recent_user_texts):
                date_value = _parse_date_text(item)
                if date_value is not None:
                    break
        time_pair: tuple[tuple[int, int], tuple[int, int]] | None = None
        for item in reversed(texts):
            parsed_times = _parse_times(item)
            if len(parsed_times) >= 2:
                time_pair = (parsed_times[0], parsed_times[1])
                break
        rooms = current_rooms if len(current_rooms) == 1 else []
        if not rooms:
            for item in reversed(texts):
                matches = self._match_rooms(item)
                if len(matches) == 1:
                    rooms = matches
                    break

        events: list[dict[str, Any]] = []
        pending_action: dict[str, Any] | None = None
        if not rooms:
            reply = "还需要教室名称或编号，例如“恕园1-101”。"
        elif date_value is None:
            reply = "还需要具体日期，例如“明天”。"
        elif time_pair is None:
            day_text = format_date_cn(date_value)
            reply = (
                f"预约「{rooms[0]['name']}」还需要具体时间段。"
                f"请告诉我{day_text}几点到几点，例如“14:00到15:00”。"
            )
        else:
            start_s = _minutes_to_hhmm(_minutes(time_pair[0]))
            end_s = _minutes_to_hhmm(_minutes(time_pair[1]))
            result, event, action = self.toolbox.execute(
                "book_classroom",
                {
                    "classroom_id": rooms[0]["id"],
                    "date": date_value.isoformat(),
                    "start_time": start_s,
                    "end_time": end_s,
                    "purpose": _guess_purpose(" ".join(texts)),
                },
                session_id,
            )
            events.append(event)
            if "error" in result or action is None:
                reply = f"没能准备预约：{result.get('error', '未知错误')}"
            else:
                pending_action = action_to_card(action)
                reply = (
                    f"已根据之前提供的信息准备好预约卡片：{pending_action['summary']}\n\n"
                    "请点击下方卡片确认或取消。"
                )
        self._append_user_assistant(session_id, text, reply)
        return {
            "sessionId": session_id,
            "reply": reply,
            "pendingAction": pending_action,
            "events": events,
            "mode": mode,
            "model": self.settings.ollama_model,
            "warning": warning,
        }

    @staticmethod
    def _format_day_listing(result: dict[str, Any]) -> str:
        try:
            date_label = format_date_cn(parse_date(result["date"]))
        except (KeyError, ValueError):
            date_label = str(result.get("date", ""))
        classrooms = result.get("classrooms", [])
        count = result.get("count", len(classrooms))
        matched_total = result.get("matched_total", count)
        if not classrooms or count == 0:
            extra = (
                f"（{matched_total} 间教室当天已没有可预约时段）" if matched_total else ""
            )
            return f"{date_label} 暂时没有可预约的教室。{extra}"
        lines = [f"{date_label} 可以预约的教室（共 {count} 间）："]
        for room in classrooms:
            equipment = "、".join(room.get("equipment") or [])
            details = f"{room['building']}，{room['capacity']}人"
            if equipment:
                details += f"，{equipment}"
            lines.append(f"• {room['name']}（{details}）")
        if matched_total > count:
            lines.append(f"另有 {matched_total - count} 间教室当天没有空闲时段，已排除。")
        lines.append("如果要从这些教室中预约，再告诉我教室和具体时间段即可。")
        return "\n".join(lines)

    def _match_rooms(self, text: str) -> list[dict[str, Any]]:
        return match_rooms_in_text(self.db.list_classrooms(), text)

    def _building_keyword(self, text: str) -> str | None:
        keywords = [
            "恕园1号楼",
            "恕园2号楼",
            "慎园1号楼",
            "慎园2号楼",
            "勤园1号楼",
            "勤园2号楼",
            "实验楼",
            "行政楼",
            "图书馆",
            "恕园",
            "慎园",
            "勤园",
        ]
        for keyword in keywords:
            if keyword in text:
                return keyword
        return None

    def _format_repair_options(self, result: dict[str, Any]) -> str:
        options = result.get("options", [])
        if not options:
            return "暂时没有可用的报修项目。"
        lines = ["常见报修项目如下："]
        for index, option in enumerate(options, 1):
            lines.append(f"{index}. {option['label']}——{option['hint']}")
        lines.append(
            "告诉我你想报修的项目和地点；选择“其他”时请补充具体问题描述。"
        )
        return "\n".join(lines)

    def _format_repairs(self, result: dict[str, Any]) -> str:
        repairs = result.get("repairs", [])
        if not repairs:
            return "你还没有提交过报修记录。"
        lines = [f"你有 {len(repairs)} 条报修记录："]
        for repair in repairs[:8]:
            when = str(repair.get("created_at") or "")[:16].replace("T", " ")
            line = (
                f"• #{repair['repair_id']} {repair['option']}，"
                f"地点：{repair['location']}，状态：{repair['status']}"
            )
            if repair.get("description"):
                line += f"，问题：{repair['description']}"
            if when:
                line += f"（{when}）"
            lines.append(line)
        if len(repairs) > 8:
            lines.append(f"还有 {len(repairs) - 8} 条更早的记录。")
        return "\n".join(lines)

    def _rule_based(
        self, session_id: str, text: str
    ) -> tuple[str, list[dict[str, Any]], dict[str, Any] | None]:
        events: list[dict[str, Any]] = []

        def run_tool(
            name: str, args: dict[str, Any]
        ) -> tuple[dict[str, Any], dict[str, Any] | None]:
            result, event, action = self.toolbox.execute(name, args, session_id)
            events.append(event)
            return result, action

        # 1. Cancel a booking
        if _looks_like_cancel_booking_command(text):
            booking_ids = _extract_booking_ids(text)
            if not booking_ids:
                result, _ = run_tool("list_bookings", {})
                if "error" in result:
                    return f"查询预约失败：{result['error']}", events, None
                bookings = result.get("bookings", [])
                if not bookings:
                    return "目前没有可以取消的预约。", events, None
                if len(bookings) > 1:
                    lines = [
                        f"你有 {len(bookings)} 条进行中的预约，请告诉我预约编号（例如“取消预约 #{bookings[0]['booking_id']}”）："
                    ]
                    for booking in bookings[:6]:
                        lines.append(
                            f"• #{booking['booking_id']} {booking['classroom']}，"
                            f"{self._when_from_booking(booking)}"
                        )
                    return "\n".join(lines), events, None
                booking_ids = [int(bookings[0]["booking_id"])]
            if len(booking_ids) > 1:
                result, action = run_tool(
                    "cancel_bookings", {"booking_ids": booking_ids}
                )
                if "error" in result:
                    return f"没能准备取消操作：{result['error']}", events, None
                return (
                    f"已生成取消 {len(booking_ids)} 条预约的确认卡片，"
                    "确认后才会真正取消。",
                    events,
                    action_to_card(action) if action else None,
                )
            booking_id = booking_ids[0]
            result, action = run_tool("cancel_booking", {"booking_id": booking_id})
            if "error" in result:
                return f"没能准备取消操作：{result['error']}", events, None
            return (
                f"已生成取消预约 #{booking_id} 的确认卡片，确认后才会真正取消。",
                events,
                action_to_card(action) if action else None,
            )

        # 2. Date-only availability listing ("明天有哪些教室可以预约")
        if _looks_like_day_listing_query(text):
            args = self._day_listing_args(text)
            if args is None:
                return (
                    "想查哪一天的教室？请告诉我日期，例如“明天有哪些教室可以预约”。",
                    events,
                    None,
                )
            result, _ = run_tool("list_day_classrooms", args)
            if "error" in result:
                return f"查询失败：{result['error']}", events, None
            return self._format_day_listing(result), events, None

        # 3. View my bookings
        if _looks_like_view_bookings_query(text):
            result, _ = run_tool("list_bookings", {})
            if "error" in result:
                return f"查询预约失败：{result['error']}", events, None
            bookings = result.get("bookings", [])
            if not bookings:
                return "目前没有进行中的教室预约。", events, None
            lines = [f"你有 {len(bookings)} 条进行中的预约："]
            for booking in bookings[:8]:
                lines.append(
                    f"• #{booking['booking_id']} {booking['classroom']}，"
                    f"{self._when_from_booking(booking)}，用途：{booking['purpose']}"
                )
            return "\n".join(lines), events, None

        # 4. Repairs
        if _looks_like_repair_records_query(text):
            result, _ = run_tool("list_repairs", {})
            if "error" in result:
                return f"查询报修记录失败：{result['error']}", events, None
            return self._format_repairs(result), events, None
        if _looks_like_repair_options_query(text):
            result, _ = run_tool("list_repair_options", {})
            if "error" in result:
                return f"查询报修项目失败：{result['error']}", events, None
            return self._format_repair_options(result), events, None
        if _looks_like_repair_submit_intent(text):
            option, location, description = _parse_repair_fields(text)
            if option is None:
                result, _ = run_tool("list_repair_options", {})
                if "error" in result:
                    return f"查询报修项目失败：{result['error']}", events, None
                return self._format_repair_options(result), events, None
            missing_description = (
                bool(option.get("requiresDescription")) and not description
            )
            if missing_description and not location:
                return (
                    "已选择“其他”报修，请补充具体问题描述和报修地点，"
                    "例如：门禁失灵，地点：图书馆B201。",
                    events,
                    None,
                )
            if missing_description:
                return (
                    f"已选择“其他”报修，地点：{location}。请补充具体问题描述。",
                    events,
                    None,
                )
            if not location:
                return (
                    f"已选择「{option['label']}」，请告诉我报修地点，例如：恕园1号楼101。",
                    events,
                    None,
                )
            result, action = run_tool(
                "submit_repair",
                {
                    "option_id": option["id"],
                    "location": location,
                    "description": description,
                },
            )
            if "error" in result:
                return f"没能准备报修：{result['error']}", events, None
            if action is None:
                return "没能生成报修确认卡片，请稍后再试。", events, None
            return "已生成报修确认卡片，请确认后提交。", events, action_to_card(action)

        # 5. Book a classroom
        booking_words = ("预定", "预订", "预约", "订", "借")
        if any(word in text for word in booking_words):
            window = _extract_time_window(text)
            if window is None:
                return (
                    "想预定哪一天、哪个时间段？例如：“帮我预定明天14:00到16:00的301教室”。",
                    events,
                    None,
                )
            start_s, end_s = window
            if not _valid_window(start_s, end_s):
                return (
                    "教室开放时间是 08:00–21:00，而且结束时间要晚于开始时间、至少间隔 30 分钟。请换个时间段，例如明天14:00到16:00。",
                    events,
                    None,
                )
            date_value = _parse_date_text(text)
            if date_value is None:
                date_value = self._choose_date(start_s)
            if date_value < today_sh():
                return "这个日期已经过去了，请选择一个未来的日期。", events, None
            date_s = date_value.isoformat()
            matched = self._match_rooms(text)
            search_result: dict[str, Any] | None = None
            explicit = False
            chosen: dict[str, Any] | None = None
            prefix = ""

            if len(matched) > 1:
                search_result, _ = run_tool(
                    "search_classrooms",
                    {"date": date_s, "start_time": start_s, "end_time": end_s},
                )
                if "error" in search_result:
                    return f"没能查询教室：{search_result['error']}", events, None
                available = search_result.get("classrooms", [])
                matched_ids = {room["id"] for room in matched}
                options = [room for room in available if room["id"] in matched_ids]
                if len(options) > 1:
                    names = "、".join(f"{room['name']}（{room['building']}）" for room in options[:4])
                    return (
                        f"你提到的教室编号对应多间教室，目前空闲的有：{names}。请告诉我完整的教室名再预定。",
                        events,
                        None,
                    )
                if len(options) == 1:
                    chosen = options[0]
                    explicit = True
                elif available:
                    chosen = available[0]
                    prefix = "你提到的教室在该时段不可用，"
                else:
                    return (
                        f"{format_date_cn(date_value)} {start_s}–{end_s} 没有空闲教室，换个时间试试吧。",
                        events,
                        None,
                    )
            elif len(matched) == 1:
                target = matched[0]
                search_result, _ = run_tool(
                    "search_classrooms",
                    {
                        "date": date_s,
                        "start_time": start_s,
                        "end_time": end_s,
                        "building": target["name"],
                    },
                )
                if "error" in search_result:
                    return f"没能查询教室：{search_result['error']}", events, None
                available = search_result.get("classrooms", [])
                target_available = [room for room in available if room["id"] == target["id"]]
                if target_available:
                    chosen = target_available[0]
                    explicit = True
                else:
                    fallback_result, _ = run_tool(
                        "search_classrooms",
                        {"date": date_s, "start_time": start_s, "end_time": end_s},
                    )
                    if "error" in fallback_result:
                        return (
                            f"{target['name']} 在该时段不可用，查询其他教室也失败了：{fallback_result['error']}",
                            events,
                            None,
                        )
                    alternatives = fallback_result.get("classrooms", [])
                    if not alternatives:
                        return (
                            f"{target['name']} 在该时段已被占用，而且没有其他空闲教室。换个时间试试吧。",
                            events,
                            None,
                        )
                    search_result = fallback_result
                    chosen = alternatives[0]
                    prefix = f"{target['name']} 在该时段已被占用，"
            else:
                search_result, _ = run_tool(
                    "search_classrooms",
                    {"date": date_s, "start_time": start_s, "end_time": end_s},
                )
                if "error" in search_result:
                    return f"没能查询空闲教室：{search_result['error']}", events, None
                available = search_result.get("classrooms", [])
                if not available:
                    return (
                        f"{format_date_cn(date_value)} {start_s}–{end_s} 没有空闲教室，换个时间试试吧。",
                        events,
                        None,
                    )
                chosen = available[0]

            if chosen is None:
                return "没有找到合适的教室，请换个时间或条件试试。", events, None
            result, action = run_tool(
                "book_classroom",
                {
                    "classroom_id": chosen["id"],
                    "date": date_s,
                    "start_time": start_s,
                    "end_time": end_s,
                    "purpose": _guess_purpose(text),
                },
            )
            if "error" in result:
                return f"没能准备预定：{result['error']}", events, None
            pending = action_to_card(action) if action else None
            if explicit:
                reply = (
                    f"{prefix}已为你准备好预定卡片：{result['summary']}。"
                    "请在下方卡片中确认，确认后才会提交。"
                )
            else:
                options = (search_result or {}).get("classrooms", [])
                names = "、".join(room["name"] for room in options[:3])
                count = (search_result or {}).get("count", len(options))
                reply = (
                    f"{prefix}{format_date_cn(date_value)} {start_s}–{end_s} 找到 {count} 间空闲教室：{names}。"
                    f"先为你准备了 {chosen['name']} 的预定卡片，请在下方确认；不合适可以取消后告诉我换一间。"
                )
            return reply, events, pending

        # 4. Timetable
        timetable_words = ("课表", "有课", "上什么课", "上哪些课", "什么课", "几节课", "课程安排", "上课")
        if any(word in text for word in timetable_words) and "教室" not in text:
            date_value = _parse_date_text(text)
            whole_week = False
            week_offset = 0
            if "下下周" in text:
                week_offset = 2
            elif "下周" in text:
                week_offset = 1
            if "下下周" in text or "下周" in text:
                whole_week = date_value is None
            elif "本周" in text or "这周" in text:
                whole_week = date_value is None
            elif "整周" in text or "一周" in text:
                whole_week = True
            elif "课表" in text and date_value is None:
                whole_week = True
            if date_value is None:
                date_value = today_sh() + timedelta(days=7 * week_offset)
            result, _ = run_tool(
                "get_timetable",
                {"date": date_value.isoformat(), "whole_week": whole_week},
            )
            if "error" in result:
                return f"查询课表失败：{result['error']}", events, None
            return self._format_timetable(result), events, None

        # 5. Find free classrooms
        search_words = ("空闲教室", "空教室", "有空", "空闲", "查教室", "找教室", "教室查询", "哪些教室", "有没有教室")
        if any(word in text for word in search_words) or (
            "教室" in text and any(word in text for word in ("查", "找", "有哪些", "可用", "有没有"))
        ):
            window = _extract_time_window(text)
            if window is None:
                return (
                    "想查哪一天、哪个时间段的空闲教室？例如：“查明天14:00到16:00的空闲教室”。",
                    events,
                    None,
                )
            start_s, end_s = window
            if not _valid_window(start_s, end_s):
                return (
                    "教室开放时间是 08:00–21:00，而且结束时间要晚于开始时间、至少间隔 30 分钟。请换个时间段。",
                    events,
                    None,
                )
            date_value = _parse_date_text(text)
            if date_value is None:
                date_value = self._choose_date(start_s)
            if date_value < today_sh():
                return "这个日期已经过去了，请选择一个未来的日期。", events, None
            args: dict[str, Any] = {
                "date": date_value.isoformat(),
                "start_time": start_s,
                "end_time": end_s,
            }
            building = self._building_keyword(text)
            if building:
                args["building"] = building
            capacity_match = re.search(r"(\d+)\s*人", text)
            if capacity_match:
                args["min_capacity"] = int(capacity_match.group(1))
            result, _ = run_tool("search_classrooms", args)
            if "error" in result:
                return f"查询失败：{result['error']}", events, None
            return self._format_search(result), events, None

        # 6. Greeting / help / unknown
        normalized = re.sub(r"[\s,，。！!？?~～]", "", text).lower()
        if normalized in {"你好", "您好", "hi", "hello", "嗨", "在吗", "哈喽"} or any(
            word in text for word in ("你能做什么", "你会什么", "能帮我做什么", "怎么使用", "使用帮助", "你是谁")
        ):
            return (
                "你好，我是师大智服助手。我可以帮你查课表、查空闲教室、预约教室、查看或取消预约。"
                "试试这样问我：“我明天有什么课？”或“帮我查明天下午2点的空闲教室”。",
                events,
                None,
            )
        return (
            "这个我暂时还不会处理。我可以帮你查课表、查询空闲教室、预约教室、查看或取消预约。"
            "你可以说得具体一点，例如：“帮我预约明天14:00到16:00的301教室”。",
            events,
            None,
        )

    # --------------------------------------------------------------- formatting

    @staticmethod
    def _when_from_booking(booking: dict[str, Any]) -> str:
        try:
            label = format_date_cn(parse_date(booking["date"]))
        except (KeyError, ValueError):
            label = str(booking.get("date", booking.get("weekday", "")))
        return f"{label} {booking.get('start_time', '')}–{booking.get('end_time', '')}"

    @staticmethod
    def _format_search(result: dict[str, Any]) -> str:
        classrooms = result.get("classrooms", [])
        count = result.get("count", len(classrooms))
        try:
            date_cn = format_date_cn(parse_date(result["date"]))
        except (KeyError, ValueError):
            date_cn = str(result.get("date", ""))
        if count == 0 or not classrooms:
            return f"{date_cn} {result.get('start_time', '')}–{result.get('end_time', '')} 没有空闲教室，换个时间或条件试试吧。"
        lines = [
            f"{date_cn} {result['start_time']}–{result['end_time']} 共有 {count} 间空闲教室："
        ]
        for room in classrooms[:5]:
            equipment = "、".join(room.get("equipment") or []) or "基础设备"
            lines.append(f"• {room['name']}（{room['capacity']}人，{equipment}）")
        if count > 5:
            lines.append("……还有更多，可以说明楼名或最少人数进一步筛选。")
        return "\n".join(lines)

    @staticmethod
    def _format_timetable(result: dict[str, Any]) -> str:
        if "week_start" in result:
            lines = [f"{result['week_start']} ~ {result['week_end']} 的课表："]
            free_days: list[str] = []
            has_any = False
            for day in result.get("days", []):
                courses = day.get("courses", [])
                if not courses:
                    free_days.append(day.get("weekday", ""))
                    continue
                has_any = True
                lines.append(f"{day['weekday']}（{day['date'][5:].replace('-', '/')}）")
                for course in courses:
                    lines.append(
                        f"  • {course['start_time']}–{course['end_time']} {course['name']}｜{course['location']}"
                    )
            if not has_any:
                return "这一周没有课程安排。"
            if free_days:
                lines.append("无课：" + "、".join(free_days))
            return "\n".join(lines)

        courses = result.get("courses", [])
        try:
            date_cn = format_date_cn(parse_date(result["date"]))
        except (KeyError, ValueError):
            date_cn = str(result.get("date", ""))
        if not courses:
            return f"{date_cn} 没有安排课程，可以好好休息～"
        lines = [f"{date_cn} 的课程："]
        for course in courses:
            lines.append(
                f"• {course['start_time']}–{course['end_time']} {course['name']}｜{course['location']}｜{course['teacher']}"
            )
        return "\n".join(lines)
