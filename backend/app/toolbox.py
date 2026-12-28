"""Agent tools: the narrow, validated interface between the LLM and campus data."""

from __future__ import annotations

import json
import logging
import re
from datetime import timedelta
from typing import Any

from .db import DataStore
from .errors import BookingError
from .identity import current_username
from .library import LOAN_DAYS, RENEW_DAYS, normalize_book_text
from .repair import public_repair_options, validate_repair_request
from .roommatch import match_rooms_in_text
from .search import search_web
from .timeutil import WEEKDAY_CN, format_date_cn, now_sh, parse_date, parse_hhmm

logger = logging.getLogger(__name__)

TOOL_LABELS = {
    "search_classrooms": "查询空闲教室",
    "list_day_classrooms": "查询当天可预约教室",
    "get_timetable": "查询课表",
    "list_bookings": "查看我的预约",
    "book_classroom": "准备教室预定",
    "cancel_booking": "准备取消预约",
    "cancel_bookings": "准备取消多条预约",
    "list_repair_options": "查询报修项目",
    "submit_repair": "准备提交报修",
    "list_repairs": "查看报修记录",
    "get_current_time": "查询当前时间",
    "web_search": "联网搜索",
    "search_books": "查询馆藏图书",
    "list_library_loans": "查看我的借阅",
    "borrow_book": "准备借阅图书",
    "return_book": "准备归还图书",
    "renew_loan": "准备续借图书",
}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_classrooms",
            "description": (
                "查询指定日期和时间段内空闲的教室。日期必须是 YYYY-MM-DD，"
                "时间是 24 小时制 HH:MM（例如 14:00）。可选的 building 用于按楼名或教室名筛选，"
                "min_capacity 用于按最小容纳人数筛选。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "日期，格式 YYYY-MM-DD"},
                    "start_time": {"type": "string", "description": "开始时间，HH:MM"},
                    "end_time": {"type": "string", "description": "结束时间，HH:MM"},
                    "building": {"type": "string", "description": "楼名或教室名关键字，可选"},
                    "min_capacity": {"type": "integer", "description": "最小容纳人数，可选"},
                },
                "required": ["date", "start_time", "end_time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_day_classrooms",
            "description": (
                "查询某一天哪些教室可以预约，不需要指定时间段。返回当天至少有一个空闲时段的教室，"
                "以及每间教室的空闲时段。用户只给出日期并问“明天有哪些教室”“明天有哪些教室可以预约”"
                "“明天有哪些空教室”时使用本工具，不要追问具体时间段。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "日期，格式 YYYY-MM-DD"},
                    "building": {"type": "string", "description": "楼名或教室名关键字，可选"},
                    "min_capacity": {"type": "integer", "description": "最小容纳人数，可选"},
                },
                "required": ["date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_timetable",
            "description": (
                "查询课表。不传 date 时查今天；传 date（YYYY-MM-DD）查那一天。"
                "whole_week=true 时返回 date 所在周的周一到周日全部课程。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "日期，格式 YYYY-MM-DD，可选"},
                    "whole_week": {"type": "boolean", "description": "是否返回整周课表"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_books",
            "description": (
                "查询图书馆馆藏图书。query 可选，按书名、作者或分类搜索；不传时列出全部图书。"
                "返回 book_id、书名、作者、分类、馆藏编号和可借复本数。"
                "用户问图书馆有哪些书、想借某本书前先调用。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "书名、作者或分类关键词，可选"},
                    "category": {"type": "string", "description": "分类筛选，可选"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_library_loans",
            "description": (
                "查看当前用户正在借阅的图书，返回借阅编号、书名、应还日期、"
                "是否已续借、是否可续借。"
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "borrow_book",
            "description": (
                "为借阅一本图书生成待确认卡片。book_id 可来自 search_books，也可直接传书名。"
                "这个工具不会立即借出图书，用户必须在界面中点击确认后才会真正生成借阅记录。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "book_id": {
                        "anyOf": [{"type": "integer"}, {"type": "string"}],
                        "description": "图书编号，或完整书名",
                    },
                },
                "required": ["book_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "return_book",
            "description": (
                "为归还一本当前借阅中的图书生成待确认卡片。loan_id 来自 list_library_loans，"
                "也可直接传书名。确认前不会真正归还。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "loan_id": {
                        "anyOf": [{"type": "integer"}, {"type": "string"}],
                        "description": "借阅编号，或完整书名",
                    },
                },
                "required": ["loan_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "renew_loan",
            "description": (
                "为续借（申请延长还书时间）生成待确认卡片。loan_id 来自 list_library_loans，"
                "也可直接传书名。每本图书只能续借一次，已逾期不能续借。确认前不会修改应还日期。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "loan_id": {
                        "anyOf": [{"type": "integer"}, {"type": "string"}],
                        "description": "借阅编号，或完整书名",
                    },
                },
                "required": ["loan_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": (
                "查询当前时间（北京时间），返回日期、时间、星期、时区，"
                "以及明天和未来 7 天的日期/星期。"
                "用户问现在几点、今天几号、星期几、明天星期几，或任务需要当前日期时调用；"
                "不要依赖训练记忆猜测或自行计算星期。"
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "联网搜索实时或外部信息，例如新闻、天气、最新事实、外部网页内容。"
                "query 填搜索关键词，必须保留用户问题中的主体名称和关键限定词"
                "（例如用户问“杭州师范大学最近新闻”时，query 应为“杭州师范大学 最新新闻”，"
                "不要简化成“杭州 新闻”）。"
                "count 可选 1–5（默认 3）。返回标题、链接和摘要；回答时请注明来源。"
                "校园内部数据（教室、课表、预约、报修）要使用对应的本地工具，不要用本工具。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索关键词"},
                    "count": {
                        "type": "integer",
                        "description": "返回结果数量，1–5，默认 3",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_bookings",
            "description": "查看当前用户进行中的教室预约列表。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repair_options",
            "description": (
                "查询后勤报修的常见项目（如水龙头/水管漏水、电灯/电路故障、空调故障、"
                "门窗/门锁损坏、桌椅/家具损坏、卫生间堵塞、墙面/地面破损、其他）。"
                "用户问报修有哪些项目或不知道选什么时调用。"
            ),
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_repairs",
            "description": "查看当前用户已经提交的报修记录。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "submit_repair",
            "description": (
                "为一次后勤报修生成待确认卡片。需要报修项目、报修地点；选择“其他”时"
                "还必须提供问题描述。报修项目编号须来自 list_repair_options。"
                "这个工具不会立即生成报修记录，用户必须在界面中点击确认后才会真正提交。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "option_id": {
                        "type": "string",
                        "description": "报修项目编号，如 plumbing、electrical、other",
                    },
                    "location": {"type": "string", "description": "报修地点，例如 恕园1号楼101"},
                    "description": {"type": "string", "description": "问题描述；选择其他时必填"},
                },
                "required": ["option_id", "location"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_classroom",
            "description": (
                "为一个教室和时间段生成待确认的预定。当用户明确要预定且日期、起止时间、教室已经确定时，"
                "应直接调用本工具；它会在内部校验教室、开放时间、时长和冲突并生成确认卡片，"
                "不需要先单独调用 search_classrooms。只有需要查找或推荐教室时才先调用搜索。"
                "这个工具不会立即完成预定，用户必须在界面中点击确认后才会真正提交。"
                "日期格式 YYYY-MM-DD，时间格式 HH:MM。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "classroom_id": {
                        "anyOf": [
                            {"type": "integer"},
                            {"type": "string"},
                        ],
                        "description": "教室编号（来自查询结果）；也可以直接传真实教室名，如 恕园1-101",
                    },
                    "date": {"type": "string", "description": "日期，格式 YYYY-MM-DD"},
                    "start_time": {"type": "string", "description": "开始时间，HH:MM"},
                    "end_time": {"type": "string", "description": "结束时间，HH:MM"},
                    "purpose": {"type": "string", "description": "用途，例如自习、小组讨论、社团活动"},
                },
                "required": ["classroom_id", "date", "start_time", "end_time"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_booking",
            "description": (
                "为一条进行中的预约生成待确认的取消操作。不会立即取消，"
                "用户需在界面确认卡片中确认。booking_id 必须来自 list_bookings 的结果。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "booking_id": {"type": "integer", "description": "预约编号"},
                },
                "required": ["booking_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_bookings",
            "description": (
                "当用户一次明确要求取消多条教室预约时使用（例如“5和6”“#5,#6”“都取消”），"
                "为一个批量确认卡片生成待确认操作。booking_ids 必须来自 list_bookings 的预约编号。"
                "不会立即取消；用户必须在卡片中确认后才真正取消。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "booking_ids": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "要取消的预约编号列表，例如 [5, 6]",
                    },
                },
                "required": ["booking_ids"],
            },
        },
    },
]


def _arg(args: dict[str, Any], *names: str, default: Any = None) -> Any:
    for name in names:
        if name in args and args[name] is not None:
            return args[name]
    return default


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return False


def action_to_card(action: dict[str, Any]) -> dict[str, Any]:
    """Build the card the Android client renders below an assistant message."""
    payload = action.get("payload") or {}
    action_type = action.get("type")
    if action_type == "book":
        day = parse_date(payload.get("date", ""))
        room_name = payload.get("classroom_name", "教室")
        details = {
            "教室": f"{room_name}（{payload.get('building', '')} {payload.get('room_no', '')}）".strip(),
            "日期": format_date_cn(day),
            "时间": f"{payload.get('start_time', '')}–{payload.get('end_time', '')}",
            "用途": payload.get("purpose", "学习自习"),
        }
        summary = (
            f"预定 {room_name}，{format_date_cn(day)} "
            f"{payload.get('start_time', '')}–{payload.get('end_time', '')}，用途：{payload.get('purpose', '学习自习')}。"
        )
        title = "确认教室预定"
        confirm_label = "确认预定"
        cancel_label = "暂不预定"
    elif action_type == "cancel":
        batch = payload.get("bookings") or []
        if len(batch) > 1:
            details = {}
            labels: list[str] = []
            for index, booking in enumerate(batch[:6], start=1):
                day = parse_date(str(booking.get("date", "")))
                room_name = booking.get("classroom_name", "教室")
                booking_id = booking.get("booking_id", "")
                details[f"预约{index}"] = (
                    f"#{booking_id} {room_name}，{format_date_cn(day)} "
                    f"{booking.get('start_time', '')}–{booking.get('end_time', '')}"
                )
                labels.append(f"#{booking_id} {room_name}")
            if len(batch) > 6:
                details["另有"] = f"{len(batch) - 6} 条预约"
            summary = f"取消 {len(batch)} 条预约：" + "；".join(labels[:6])
            if len(batch) > 6:
                summary += f" 等 {len(batch)} 条"
            summary += "。"
            title = f"确认取消 {len(batch)} 条预约"
            confirm_label = "全部取消"
            cancel_label = "暂不取消"
        else:
            day = parse_date(payload.get("date", ""))
            room_name = payload.get("classroom_name", "教室")
            details = {
                "预约编号": f"#{payload.get('booking_id', '')}",
                "教室": room_name,
                "日期": format_date_cn(day),
                "时间": f"{payload.get('start_time', '')}–{payload.get('end_time', '')}",
                "用途": payload.get("purpose", ""),
            }
            summary = (
                f"取消预约 #{payload.get('booking_id', '')}：{room_name}，"
                f"{format_date_cn(day)} {payload.get('start_time', '')}–{payload.get('end_time', '')}。"
            )
            title = "确认取消预约"
            confirm_label = "确认取消"
            cancel_label = "保留预约"
    elif action_type == "repair":
        option_label = payload.get("option_label", "报修")
        location = payload.get("location", "")
        description = payload.get("description", "")
        details = {
            "报修项目": option_label,
            "地点": location,
        }
        if description:
            details["问题描述"] = description
        summary = f"报修「{option_label}」，地点：{location}"
        if description:
            summary += f"，问题：{description}"
        summary += "。"
        title = "确认提交报修"
        confirm_label = "提交报修"
        cancel_label = "暂不提交"
    elif action_type == "library_borrow":
        book_title = payload.get("book_title", "图书")
        author = payload.get("author", "")
        due_date = payload.get("due_date", "")
        try:
            due_label = format_date_cn(parse_date(due_date))
        except ValueError:
            due_label = due_date
        details = {
            "图书": book_title,
            "作者": author,
            "应还日期": due_label,
        }
        summary = f"借阅《{book_title}》（{author}），应还日期：{due_label}。"
        title = "确认借阅图书"
        confirm_label = "确认借阅"
        cancel_label = "暂不借阅"
    elif action_type == "library_return":
        book_title = payload.get("book_title", "图书")
        due_date = payload.get("due_date", "")
        try:
            due_label = format_date_cn(parse_date(due_date))
        except ValueError:
            due_label = due_date
        details = {
            "借阅编号": f"#{payload.get('loan_id', '')}",
            "图书": book_title,
            "应还日期": due_label,
        }
        summary = f"归还《{book_title}》，借阅编号 #{payload.get('loan_id', '')}。"
        title = "确认归还图书"
        confirm_label = "确认归还"
        cancel_label = "暂不归还"
    elif action_type == "library_renew":
        book_title = payload.get("book_title", "图书")
        old_due = payload.get("old_due_date", "")
        new_due = payload.get("new_due_date", "")
        try:
            old_label = format_date_cn(parse_date(old_due))
            new_label = format_date_cn(parse_date(new_due))
        except ValueError:
            old_label = old_due
            new_label = new_due
        details = {
            "图书": book_title,
            "当前应还日期": old_label,
            "续借后应还日期": new_label,
        }
        summary = f"续借《{book_title}》，应还日期延长至 {new_label}。"
        title = "确认续借图书"
        confirm_label = "确认续借"
        cancel_label = "暂不续借"
    else:
        details = {}
        summary = "待确认操作"
        title = "确认操作"
        confirm_label = "确认"
        cancel_label = "取消"

    return {
        "id": action.get("id", ""),
        "type": action_type or "unknown",
        "title": title,
        "summary": summary,
        "details": details,
        "confirmLabel": confirm_label,
        "cancelLabel": cancel_label,
        "expiresAt": "",
    }


class Toolbox:
    def __init__(self, db: DataStore) -> None:
        self.db = db

    # Tool schemas are also consumed by the agent in agent.py.

    def execute(
        self, name: str, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
        if not isinstance(args, dict):
            args = {}
        label = TOOL_LABELS.get(name, name)
        action: dict[str, Any] | None = None
        try:
            if name == "search_classrooms":
                result = self._search_classrooms(args)
            elif name == "list_day_classrooms":
                result = self._list_day_classrooms(args)
            elif name == "get_timetable":
                result = self._get_timetable(args)
            elif name == "get_current_time":
                result = self._get_current_time()
            elif name == "web_search":
                result = self._web_search(args)
            elif name == "list_bookings":
                result = self._list_bookings()
            elif name == "list_repair_options":
                result = self._list_repair_options()
            elif name == "list_repairs":
                result = self._list_repairs()
            elif name == "submit_repair":
                result, action = self._submit_repair(args, session_id)
            elif name == "search_books":
                result = self._search_books(args)
            elif name == "list_library_loans":
                result = self._list_library_loans()
            elif name == "borrow_book":
                result, action = self._borrow_book(args, session_id)
            elif name == "return_book":
                result, action = self._return_book(args, session_id)
            elif name == "renew_loan":
                result, action = self._renew_loan(args, session_id)
            elif name == "book_classroom":
                result, action = self._book_classroom(args, session_id)
            elif name == "cancel_booking":
                result, action = self._cancel_booking(args, session_id)
            elif name == "cancel_bookings":
                result, action = self._cancel_bookings(args, session_id)
            else:
                result = {"error": f"未知工具：{name}"}
            ok = "error" not in result
        except BookingError as exc:
            result = {"error": exc.message}
            ok = False
        except Exception as exc:  # never let a bad tool call crash the chat endpoint
            result = {"error": f"工具执行失败：{exc}"}
            ok = False
        event = {"name": name, "label": label, "ok": ok}
        if name == "search_classrooms" and ok:
            try:
                self.db.save_search_context(
                    session_id,
                    {
                        "date": result.get("date"),
                        "start_time": result.get("start_time"),
                        "end_time": result.get("end_time"),
                        "classrooms": result.get("classrooms", []),
                        "count": result.get("count", 0),
                    },
                )
            except Exception:  # context is a convenience/guard; never fail the tool call
                logger.exception("Could not save search context for session %s", session_id)
        elif name == "list_day_classrooms" and ok:
            # A date-only listing has no agreed time window, so an older time-specific
            # search context must not be reused to create a booking card.
            try:
                self.db.clear_search_context(session_id)
            except Exception:
                logger.exception("Could not clear search context for session %s", session_id)
        elif name in ("book_classroom", "cancel_booking", "cancel_bookings") and ok:
            # A card has been prepared, so the earlier search/selection context is done.
            # Keeping it caused later commands such as "我预约了哪些教室" to be mistaken
            # for a request to book the same room again.
            try:
                self.db.clear_search_context(session_id)
            except Exception:
                logger.exception("Could not clear search context for session %s", session_id)
        return result, event, action

    # ------------------------------------------------------------------ helpers

    def _resolve_room_id(self, value: Any) -> int:
        rooms = self.db.list_classrooms()
        try:
            candidate_id = int(value)
        except (TypeError, ValueError):
            candidate_id = None
        if candidate_id is not None and any(room["id"] == candidate_id for room in rooms):
            return candidate_id

        text = str(value or "").strip()
        if not text:
            raise BookingError("缺少教室编号 classroom_id")
        matches = match_rooms_in_text(rooms, text)
        if len(matches) == 1:
            return int(matches[0]["id"])
        if not matches:
            raise BookingError(f"找不到教室：{text}")
        names = "、".join(room["name"] for room in matches[:4])
        raise BookingError(f"“{text}”匹配到多间教室（{names}），请使用完整的教室编号")

    # -------------------------------------------------------------------- tools

    def _search_classrooms(self, args: dict[str, Any]) -> dict[str, Any]:
        date_arg = _arg(args, "date", "day", "日期")
        start = _arg(args, "start_time", "startTime", "start", "开始时间")
        end = _arg(args, "end_time", "endTime", "end", "结束时间")
        if not date_arg or not start or not end:
            return {"error": "请提供日期（YYYY-MM-DD）、开始时间和结束时间（HH:MM）"}
        try:
            day = parse_date(str(date_arg))
            start_time = parse_hhmm(str(start))
            end_time = parse_hhmm(str(end))
        except ValueError as exc:
            return {"error": str(exc)}
        building = _arg(args, "building", "楼名")
        min_capacity = _arg(args, "min_capacity", "minCapacity", "人数", default=0)
        try:
            min_capacity_int = int(min_capacity or 0)
        except (TypeError, ValueError):
            min_capacity_int = 0

        rooms = self.db.find_available_classrooms(
            day.isoformat(),
            start_time.strftime("%H:%M"),
            end_time.strftime("%H:%M"),
            building=str(building).strip() if building else None,
            min_capacity=min_capacity_int,
        )
        classrooms = [
            {
                "id": room["id"],
                "name": room["name"],
                "building": room["building"],
                "room_no": room["roomNo"],
                "capacity": room["capacity"],
                "floor": room["floor"],
                "equipment": room["equipment"],
            }
            for room in rooms[:8]
        ]
        return {
            "date": day.isoformat(),
            "weekday": WEEKDAY_CN[day.weekday()],
            "start_time": start_time.strftime("%H:%M"),
            "end_time": end_time.strftime("%H:%M"),
            "count": len(rooms),
            "classrooms": classrooms,
            "truncated": len(rooms) > len(classrooms),
        }

    def _list_day_classrooms(self, args: dict[str, Any]) -> dict[str, Any]:
        date_arg = _arg(args, "date", "day", "日期")
        if not date_arg:
            return {"error": "请提供日期（YYYY-MM-DD）"}
        try:
            day = parse_date(str(date_arg))
        except ValueError as exc:
            return {"error": str(exc)}

        availability = self.db.get_availability(day.isoformat())
        rooms = availability["classrooms"]
        building = _arg(args, "building", "楼名")
        if building:
            keyword = str(building).strip()
            direct = [
                room
                for room in rooms
                if keyword in room["building"] or keyword in room["name"]
            ]
            rooms = direct if direct else match_rooms_in_text(rooms, keyword)
        min_capacity = _arg(args, "min_capacity", "minCapacity", "人数", default=0)
        try:
            minimum_capacity = max(0, int(min_capacity or 0))
        except (TypeError, ValueError):
            minimum_capacity = 0
        rooms = [room for room in rooms if room["capacity"] >= minimum_capacity]
        matched_total = len(rooms)

        classrooms: list[dict[str, Any]] = []
        for room in rooms:
            free_slots = [
                {"start": slot["start"], "end": slot["end"]}
                for slot in room.get("slots", [])
                if slot.get("available")
            ]
            if not free_slots:
                continue
            classrooms.append(
                {
                    "id": room["id"],
                    "name": room["name"],
                    "building": room["building"],
                    "room_no": room["roomNo"],
                    "capacity": room["capacity"],
                    "floor": room["floor"],
                    "equipment": room["equipment"],
                    "available_slots": free_slots,
                }
            )
        return {
            "date": availability["date"],
            "weekday": availability["weekday"],
            "time_slots": availability["slots"],
            "matched_total": matched_total,
            "count": len(classrooms),
            "classrooms": classrooms,
        }

    def _get_timetable(self, args: dict[str, Any]) -> dict[str, Any]:
        date_arg = _arg(args, "date", "day", "日期")
        whole_week = _as_bool(_arg(args, "whole_week", "wholeWeek", "week", default=False))
        date_s = str(date_arg).strip() if date_arg else None
        if whole_week:
            week = self.db.get_week_timetable(date_s)
            return {
                "week_start": week["weekStart"],
                "week_end": week["weekEnd"],
                "days": [
                    {
                        "date": day["date"],
                        "weekday": day["weekday"],
                        "courses": [
                            {
                                "name": course["name"],
                                "teacher": course["teacher"],
                                "location": course["location"],
                                "start_time": course["startTime"],
                                "end_time": course["endTime"],
                            }
                            for course in day["courses"]
                        ],
                    }
                    for day in week["days"]
                ],
            }
        day_data = self.db.get_day_timetable(date_s)
        return {
            "date": day_data["date"],
            "weekday": day_data["weekday"],
            "courses": [
                {
                    "name": course["name"],
                    "teacher": course["teacher"],
                    "location": course["location"],
                    "start_time": course["startTime"],
                    "end_time": course["endTime"],
                }
                for course in day_data["courses"]
            ],
        }

    def _search_books(self, args: dict[str, Any]) -> dict[str, Any]:
        query = str(
            _arg(args, "query", "q", "关键词", "keyword", "书名", "title", default="") or ""
        )
        category = str(_arg(args, "category", "分类", default="") or "")
        books = self.db.list_books(query)
        if category:
            needle = normalize_book_text(category)
            books = [
                book
                for book in books
                if needle and needle in normalize_book_text(book["category"])
            ]
        return {
            "count": len(books),
            "books": [
                {
                    "book_id": book["id"],
                    "title": book["title"],
                    "author": book["author"],
                    "category": book["category"],
                    "call_number": book["callNumber"],
                    "total_copies": book["totalCopies"],
                    "available_copies": book["availableCopies"],
                }
                for book in books
            ],
        }

    def _list_library_loans(self) -> dict[str, Any]:
        loans = self.db.list_loans()
        return {
            "count": len(loans),
            "loans": [
                {
                    "loan_id": loan["id"],
                    "book": loan["bookTitle"],
                    "author": loan["author"],
                    "borrowed_at": loan["borrowedAt"],
                    "due_date": loan["dueDate"],
                    "status": loan["statusLabel"],
                    "renew_count": loan["renewCount"],
                    "max_renewals": loan["maxRenewals"],
                    "can_renew": loan["canRenew"],
                    "overdue": loan["overdue"],
                }
                for loan in loans
            ],
        }

    def _resolve_library_book(self, value: Any) -> dict[str, Any]:
        try:
            book_id = int(value)
        except (TypeError, ValueError):
            book_id = None
        if book_id is not None:
            book = self.db.get_book(book_id)
            if book is not None:
                return book
        text = str(value or "").strip()
        if not text:
            raise BookingError("请提供图书编号或书名 book_id")
        books = self.db.list_books(text)
        if len(books) == 1:
            return books[0]
        if len(books) > 1:
            names = "、".join(f"《{book['title']}》" for book in books[:4])
            raise BookingError(f"“{text}”匹配到多本图书（{names}），请提供更完整的书名或编号")
        target = normalize_book_text(text)
        all_books = self.db.list_books()
        matches = [
            book
            for book in all_books
            if normalize_book_text(book["title"]) in target
            or normalize_book_text(book["author"]) in target
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            names = "、".join(f"《{book['title']}》" for book in matches[:4])
            raise BookingError(f"“{text}”匹配到多本图书（{names}），请提供更完整的书名或编号")
        raise BookingError(f"找不到图书：{text}")

    def _resolve_library_loan(self, value: Any) -> dict[str, Any]:
        try:
            loan_id = int(value)
        except (TypeError, ValueError):
            loan_id = None
        if loan_id is not None:
            loan = self.db.get_loan(loan_id)
            if loan is None or loan.get("user") != (current_username() or "me"):
                raise BookingError("借阅记录不存在", 404)
            if loan["status"] != "borrowed":
                raise BookingError("这本书已经归还", 409)
            return loan
        text = str(value or "").strip()
        if not text:
            raise BookingError("请提供借阅编号或书名 loan_id")
        target = normalize_book_text(text)
        loans = self.db.list_loans()
        matches = [
            loan
            for loan in loans
            if normalize_book_text(loan["bookTitle"]) in target
            or target in normalize_book_text(loan["bookTitle"])
        ]
        if not matches:
            matches = [
                loan
                for loan in loans
                if normalize_book_text(loan["author"]) in target
            ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            names = "、".join(f"《{loan['bookTitle']}》" for loan in matches[:4])
            raise BookingError(f"“{text}”匹配到多本借阅（{names}），请提供借阅编号")
        raise BookingError("找不到你当前借阅中的这本书")

    def _borrow_book(
        self, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_book = _arg(args, "book_id", "bookId", "book", "title", "书名", "图书")
        if raw_book is None:
            raise BookingError("请提供图书编号或书名 book_id")
        book = self._resolve_library_book(raw_book)
        if book["availableCopies"] <= 0:
            raise BookingError("这本图书暂时没有可借复本", 409)
        if any(loan["bookId"] == book["id"] for loan in self.db.list_loans()):
            raise BookingError("你已经借了这本书，请先归还或申请续借", 409)
        due = now_sh().date() + timedelta(days=LOAN_DAYS)
        payload = {
            "book_id": book["id"],
            "book_title": book["title"],
            "author": book["author"],
            "due_date": due.isoformat(),
        }
        action = self.db.create_or_reuse_action(session_id, "library_borrow", payload)
        summary = (
            f"借阅《{book['title']}》（{book['author']}），"
            f"应还日期：{format_date_cn(due)}"
        )
        return (
            {
                "status": "awaiting_confirmation",
                "action_id": action["id"],
                "summary": summary,
                "message": "已生成待确认的借阅。用户必须在界面中点击确认后才会真正借出，不要声称已经借阅成功。",
            },
            action,
        )

    def _return_book(
        self, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_loan = _arg(args, "loan_id", "loanId", "loan", "book", "title", "书名", "借阅编号")
        if raw_loan is None:
            raise BookingError("请提供借阅编号或书名 loan_id")
        loan = self._resolve_library_loan(raw_loan)
        payload = {
            "loan_id": loan["id"],
            "book_title": loan["bookTitle"],
            "due_date": loan["dueDate"],
        }
        action = self.db.create_or_reuse_action(session_id, "library_return", payload)
        return (
            {
                "status": "awaiting_confirmation",
                "action_id": action["id"],
                "summary": f"归还《{loan['bookTitle']}》（借阅编号 #{loan['id']}）",
                "message": "已生成待确认的归还。用户必须在界面中点击确认后才会真正归还。",
            },
            action,
        )

    def _renew_loan(
        self, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_loan = _arg(args, "loan_id", "loanId", "loan", "book", "title", "书名", "借阅编号")
        if raw_loan is None:
            raise BookingError("请提供借阅编号或书名 loan_id")
        loan = self._resolve_library_loan(raw_loan)
        if loan["overdue"]:
            raise BookingError("这本书已经逾期，不能续借，请先归还", 409)
        if loan["renewCount"] >= loan["maxRenewals"]:
            raise BookingError("每本图书只能续借一次", 409)
        old_due = parse_date(loan["dueDate"])
        new_due = old_due + timedelta(days=RENEW_DAYS)
        payload = {
            "loan_id": loan["id"],
            "book_title": loan["bookTitle"],
            "old_due_date": old_due.isoformat(),
            "new_due_date": new_due.isoformat(),
        }
        action = self.db.create_or_reuse_action(session_id, "library_renew", payload)
        summary = (
            f"续借《{loan['bookTitle']}》，应还日期由 {format_date_cn(old_due)} "
            f"延长至 {format_date_cn(new_due)}"
        )
        return (
            {
                "status": "awaiting_confirmation",
                "action_id": action["id"],
                "summary": summary,
                "message": "已生成待确认的续借。用户必须在界面中点击确认后才会真正延长应还日期。",
            },
            action,
        )

    def _get_current_time(self) -> dict[str, Any]:
        now = now_sh()
        weekday = WEEKDAY_CN[now.weekday()]
        today = now.date()
        upcoming = [
            {
                "date": (today + timedelta(days=offset)).isoformat(),
                "weekday": WEEKDAY_CN[(today + timedelta(days=offset)).weekday()],
            }
            for offset in range(0, 7)
        ]
        return {
            "iso": now.isoformat(timespec="seconds"),
            "date": today.isoformat(),
            "time": now.strftime("%H:%M"),
            "weekday": weekday,
            "timezone": "Asia/Shanghai",
            "display": f"{today.isoformat()} {now.strftime('%H:%M')} {weekday}（北京时间）",
            "tomorrow": upcoming[1],
            "upcoming": upcoming,
        }

    def _web_search(self, args: dict[str, Any]) -> dict[str, Any]:
        query = _arg(args, "query", "q", "关键词", "搜索词")
        if not query:
            raise BookingError("请提供搜索关键词 query")
        count = _arg(args, "count", "limit", "max_results", default=3)
        logger.info("web_search query=%r limit=%s", query, count)
        return search_web(str(query), count)

    def _list_bookings(self) -> dict[str, Any]:
        bookings = self.db.list_bookings()
        return {
            "count": len(bookings),
            "bookings": [
                {
                    "booking_id": booking["id"],
                    "classroom": booking["classroomName"],
                    "building": booking["building"],
                    "date": booking["date"],
                    "weekday": booking["weekday"],
                    "start_time": booking["startTime"],
                    "end_time": booking["endTime"],
                    "purpose": booking["purpose"],
                }
                for booking in bookings
            ],
        }

    def _list_repair_options(self) -> dict[str, Any]:
        options = public_repair_options()
        return {"count": len(options), "options": options}

    def _list_repairs(self) -> dict[str, Any]:
        repairs = self.db.list_repairs()
        return {
            "count": len(repairs),
            "repairs": [
                {
                    "repair_id": repair["id"],
                    "option": repair["optionLabel"],
                    "location": repair["location"],
                    "description": repair["description"],
                    "status": repair["statusLabel"],
                    "created_at": repair["createdAt"],
                }
                for repair in repairs
            ],
        }

    def _submit_repair(
        self, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_option = _arg(args, "option_id", "optionId", "option", "项目", "报修项目")
        location = _arg(args, "location", "place", "地点")
        description = _arg(args, "description", "detail", "问题描述", "描述", default="")
        if raw_option is None:
            raise BookingError("请提供报修项目 option_id")
        if location is None or not str(location).strip():
            raise BookingError("请提供报修地点 location")
        option, location_text, description_text = validate_repair_request(
            raw_option, location, description
        )
        payload = {
            "option_id": option["id"],
            "option_label": option["label"],
            "location": location_text,
            "description": description_text,
        }
        action = self.db.create_or_reuse_action(session_id, "repair", payload)
        summary = f"报修「{option['label']}」，地点：{location_text}"
        if description_text:
            summary += f"，问题：{description_text}"
        return (
            {
                "status": "awaiting_confirmation",
                "action_id": action["id"],
                "summary": summary,
                "message": "已生成待确认的报修。用户必须在界面中点击确认后才会真正生成报修记录，不要声称已经提交成功。",
            },
            action,
        )

    def _book_classroom(
        self, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_room = _arg(args, "classroom_id", "classroomId", "room_id", "roomId", "教室编号")
        date_arg = _arg(args, "date", "day", "日期")
        start = _arg(args, "start_time", "startTime", "start", "开始时间")
        end = _arg(args, "end_time", "endTime", "end", "结束时间")
        purpose = str(_arg(args, "purpose", "用途", default="学习自习") or "学习自习")
        if raw_room is None or not date_arg or not start or not end:
            raise BookingError("预定教室需要 classroom_id、date、start_time 和 end_time")
        room_id = self._resolve_room_id(raw_room)
        room, day_s, start_s, end_s, purpose_s = self.db.validate_booking(
            room_id, str(date_arg), str(start), str(end), purpose
        )
        payload = {
            "classroom_id": room["id"],
            "classroom_name": room["name"],
            "building": room["building"],
            "room_no": room["roomNo"],
            "date": day_s,
            "start_time": start_s,
            "end_time": end_s,
            "purpose": purpose_s,
        }
        action = self.db.create_or_reuse_action(session_id, "book", payload)
        summary = (
            f"{room['name']}（{room['building']}），{format_date_cn(parse_date(day_s))} "
            f"{start_s}–{end_s}，用途：{purpose_s}"
        )
        return (
            {
                "status": "awaiting_confirmation",
                "action_id": action["id"],
                "summary": summary,
                "message": "已生成待确认的教室预定。用户必须在界面中点击确认后才会真正提交，不要声称已经预定成功。",
            },
            action,
        )

    def _cancel_booking(
        self, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_id = _arg(args, "booking_id", "bookingId", "id", "预约编号")
        if raw_id is None:
            raise BookingError("请提供预约编号 booking_id")
        try:
            booking_id = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise BookingError("预约编号无效") from exc
        booking = self.db.get_booking(booking_id)
        if (
            booking is None
            or booking["status"] != "active"
            or booking.get("requester") != (current_username() or "me")
        ):
            raise BookingError("预约不存在或已取消", 404)
        payload = {
            "booking_id": booking["id"],
            "classroom_name": booking["classroomName"],
            "building": booking["building"],
            "room_no": booking["roomNo"],
            "date": booking["date"],
            "start_time": booking["startTime"],
            "end_time": booking["endTime"],
            "purpose": booking["purpose"],
        }
        action = self.db.create_or_reuse_action(session_id, "cancel", payload)
        summary = (
            f"预约 #{booking['id']}：{booking['classroomName']}，"
            f"{format_date_cn(parse_date(booking['date']))} "
            f"{booking['startTime']}–{booking['endTime']}"
        )
        return (
            {
                "status": "awaiting_confirmation",
                "action_id": action["id"],
                "summary": summary,
                "message": "已生成待确认的取消操作。用户必须在界面中点击确认后才真正取消。",
            },
            action,
        )

    def _cancel_bookings(
        self, args: dict[str, Any], session_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        raw_ids = _arg(args, "booking_ids", "bookingIds", "ids", "预约编号")
        if raw_ids is None:
            raise BookingError("请提供预约编号列表 booking_ids")
        if isinstance(raw_ids, str):
            ids = [int(token) for token in re.findall(r"\d+", raw_ids)]
        elif isinstance(raw_ids, (list, tuple, set)):
            ids = []
            for item in raw_ids:
                try:
                    ids.append(int(item))
                except (TypeError, ValueError) as exc:
                    raise BookingError("预约编号无效") from exc
        else:
            try:
                ids = [int(raw_ids)]
            except (TypeError, ValueError) as exc:
                raise BookingError("预约编号无效") from exc
        ids = list(dict.fromkeys(ids))
        if not ids:
            raise BookingError("请至少选择一个预约编号")
        if len(ids) == 1:
            return self._cancel_booking({"booking_id": ids[0]}, session_id)
        bookings = []
        for booking_id in ids:
            booking = self.db.get_booking(booking_id)
            if (
                booking is None
                or booking["status"] != "active"
                or booking.get("requester") != (current_username() or "me")
            ):
                raise BookingError(f"预约 #{booking_id} 不存在或已取消", 404)
            bookings.append(booking)
        payload = {
            "booking_ids": ids,
            "bookings": [
                {
                    "booking_id": booking["id"],
                    "classroom_name": booking["classroomName"],
                    "building": booking["building"],
                    "room_no": booking["roomNo"],
                    "date": booking["date"],
                    "start_time": booking["startTime"],
                    "end_time": booking["endTime"],
                    "purpose": booking["purpose"],
                }
                for booking in bookings
            ],
        }
        action = self.db.create_or_reuse_action(session_id, "cancel", payload)
        summary = "取消 {count} 条预约：{labels}".format(
            count=len(bookings),
            labels="；".join(
                f"#{booking['id']} {booking['classroomName']}" for booking in bookings[:6]
            ),
        )
        return (
            {
                "status": "awaiting_confirmation",
                "action_id": action["id"],
                "summary": summary,
                "message": "已生成待确认的批量取消操作。用户必须在界面中点击确认后才真正取消。",
            },
            action,
        )
