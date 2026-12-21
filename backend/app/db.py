"""SQLite persistence for classrooms, bookings, courses, sessions and actions."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .errors import BookingError
from .library import (
    BOOK_SEED,
    LOAN_DAYS,
    MAX_RENEWALS,
    RENEW_DAYS,
    normalize_book_text,
)
from .repair import validate_repair_request
from .roommatch import match_rooms_in_text
from .timeutil import (
    CLOSE_TIME,
    MAX_BOOKING_MINUTES,
    MIN_BOOKING_MINUTES,
    OPEN_TIME,
    SHANGHAI,
    WEEKDAY_CN,
    ensure_date_in_range,
    minutes_between,
    now_sh,
    parse_date,
    parse_hhmm,
    today_sh,
)

# The fixed slots offered by the traditional booking page.
TIME_SLOTS: list[tuple[str, str]] = [
    ("08:00", "09:40"),
    ("10:10", "11:50"),
    ("13:30", "15:10"),
    ("15:30", "17:10"),
    ("18:30", "20:10"),
]

CLASSROOM_SEED = [
    # (name, building, room_no, capacity, floor, equipment)
    ("恕园1-101", "恕园1号楼", "101", 60, 1, ["多媒体"]),
    ("恕园1-102", "恕园1号楼", "102", 40, 1, ["多媒体"]),
    ("恕园1-201", "恕园1号楼", "201", 80, 2, ["多媒体", "录播"]),
    ("恕园2-101", "恕园2号楼", "101", 120, 1, ["多媒体", "音响"]),
    ("恕园2-202", "恕园2号楼", "202", 60, 2, ["多媒体"]),
    ("慎园1-101", "慎园1号楼", "101", 50, 1, ["多媒体"]),
    ("慎园1-203", "慎园1号楼", "203", 90, 2, ["多媒体", "录播"]),
    ("慎园2-305", "慎园2号楼", "305", 36, 3, ["讨论室", "白板"]),
    ("勤园1-104", "勤园1号楼", "104", 45, 1, ["多媒体"]),
    ("勤园2-201", "勤园2号楼", "201", 70, 2, ["多媒体"]),
    ("实验楼-301", "实验楼", "301", 60, 3, ["机房"]),
    ("实验楼-302", "实验楼", "302", 60, 3, ["机房"]),
    ("报告厅A", "行政楼", "A", 200, 1, ["音响", "投影"]),
    ("图书馆-B201", "图书馆", "B201", 12, 2, ["小组研讨", "白板"]),
]

# 1 = Monday ... 7 = Sunday
COURSE_SEED = [
    (1, "08:00", "09:40", "高等数学A", "王老师", "恕园1-101"),
    (1, "10:10", "11:50", "大学英语", "李老师", "恕园2-101"),
    (1, "13:30", "15:10", "程序设计基础", "陈老师", "实验楼-301"),
    (2, "08:00", "09:40", "数据结构", "陈老师", "恕园1-201"),
    (2, "15:30", "17:10", "体育（羽毛球）", "赵老师", "体育馆"),
    (3, "08:00", "09:40", "线性代数", "张老师", "恕园2-202"),
    (3, "10:10", "11:50", "中国近现代史纲要", "刘老师", "恕园1-102"),
    (3, "13:30", "15:10", "数据结构实验", "陈老师", "实验楼-302"),
    (4, "10:10", "11:50", "大学英语", "李老师", "恕园2-101"),
    (4, "13:30", "15:10", "人工智能导论", "王老师", "恕园2-202"),
    (4, "18:30", "20:10", "摄影基础（通识选修）", "周老师", "恕园1-102"),
    (5, "08:00", "09:40", "程序设计基础", "陈老师", "实验楼-301"),
    (5, "13:30", "15:10", "形势与政策", "刘老师", "恕园1-101"),
]

ACTION_TTL_MINUTES = 20
SEARCH_CONTEXT_TTL_MINUTES = 30


class DataStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed()

    # ------------------------------------------------------------------ setup

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                PRAGMA journal_mode = WAL;
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS classrooms (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    building TEXT NOT NULL,
                    room_no TEXT NOT NULL,
                    capacity INTEGER NOT NULL,
                    floor INTEGER NOT NULL,
                    equipment TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    classroom_id INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    requester TEXT NOT NULL DEFAULT 'me',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (classroom_id) REFERENCES classrooms(id)
                );

                CREATE TABLE IF NOT EXISTS courses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    weekday INTEGER NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    name TEXT NOT NULL,
                    teacher TEXT NOT NULL,
                    location TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    messages TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS search_contexts (
                    session_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS actions (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS repairs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    option_id TEXT NOT NULL,
                    option_label TEXT NOT NULL,
                    location TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    reporter TEXT NOT NULL DEFAULT 'me',
                    status TEXT NOT NULL DEFAULT 'submitted',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS books (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL UNIQUE,
                    author TEXT NOT NULL,
                    category TEXT NOT NULL,
                    call_number TEXT NOT NULL,
                    total_copies INTEGER NOT NULL,
                    description TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS loans (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    book_id INTEGER NOT NULL,
                    user TEXT NOT NULL DEFAULT 'me',
                    borrowed_at TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    returned_at TEXT,
                    status TEXT NOT NULL DEFAULT 'borrowed',
                    renew_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (book_id) REFERENCES books(id)
                );
                """
            )

    def _seed(self) -> None:
        with self._lock, self._conn:
            room_count = self._conn.execute("SELECT COUNT(*) FROM classrooms").fetchone()[0]
            if room_count == 0:
                self._conn.executemany(
                    "INSERT INTO classrooms(name, building, room_no, capacity, floor, equipment) VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (name, building, room_no, capacity, floor, json.dumps(equipment, ensure_ascii=False))
                        for name, building, room_no, capacity, floor, equipment in CLASSROOM_SEED
                    ],
                )
            course_count = self._conn.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
            if course_count == 0:
                self._conn.executemany(
                    "INSERT INTO courses(weekday, start_time, end_time, name, teacher, location) VALUES (?, ?, ?, ?, ?, ?)",
                    COURSE_SEED,
                )
            book_count = self._conn.execute("SELECT COUNT(*) FROM books").fetchone()[0]
            if book_count == 0:
                self._conn.executemany(
                    "INSERT INTO books(title, author, category, call_number, total_copies, description) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    BOOK_SEED,
                )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -------------------------------------------------------------- classrooms

    @staticmethod
    def _room_dict(row: sqlite3.Row) -> dict[str, Any]:
        try:
            equipment = json.loads(row["equipment"])
        except (TypeError, ValueError):
            equipment = []
        return {
            "id": row["id"],
            "name": row["name"],
            "building": row["building"],
            "roomNo": row["room_no"],
            "capacity": row["capacity"],
            "floor": row["floor"],
            "equipment": equipment,
        }

    def _list_classrooms_locked(self) -> list[dict[str, Any]]:
        rows = self._conn.execute("SELECT * FROM classrooms ORDER BY id").fetchall()
        return [self._room_dict(row) for row in rows]

    def list_classrooms(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._list_classrooms_locked()

    def _get_classroom_locked(self, classroom_id: int) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM classrooms WHERE id = ?", (classroom_id,)).fetchone()
        return self._room_dict(row) if row else None

    def get_classroom(self, classroom_id: int) -> dict[str, Any] | None:
        with self._lock:
            return self._get_classroom_locked(classroom_id)

    # --------------------------------------------------------------- validation

    def validate_booking(
        self,
        classroom_id: int,
        date_str: str,
        start_str: str,
        end_str: str,
        purpose: str = "学习自习",
    ) -> tuple[dict[str, Any], str, str, str, str]:
        """Validate a booking request and return normalized values.

        Raises BookingError with a helpful message. Does not write anything.
        """
        with self._lock:
            try:
                room_id = int(classroom_id)
            except (TypeError, ValueError) as exc:
                raise BookingError("教室编号无效") from exc
            room = self._get_classroom_locked(room_id)
            if room is None:
                raise BookingError("教室不存在", 404)

            try:
                day = parse_date(date_str)
                start = parse_hhmm(start_str)
                end = parse_hhmm(end_str)
                ensure_date_in_range(day)
            except ValueError as exc:
                raise BookingError(str(exc)) from exc

            if start >= end:
                raise BookingError("结束时间必须晚于开始时间")
            if start < OPEN_TIME or end > CLOSE_TIME:
                raise BookingError("教室开放时间为 08:00–21:00")
            duration = minutes_between(start, end)
            if duration < MIN_BOOKING_MINUTES:
                raise BookingError(f"预约时长不能少于 {MIN_BOOKING_MINUTES} 分钟")
            if duration > MAX_BOOKING_MINUTES:
                raise BookingError(f"单次预约时长不能超过 {MAX_BOOKING_MINUTES // 60} 小时")

            if day == today_sh() and start <= now_sh().time():
                raise BookingError("这个时段已经开始了，请选择今天更晚的时间或其他日期")

            day_s = day.strftime("%Y-%m-%d")
            start_s = start.strftime("%H:%M")
            end_s = end.strftime("%H:%M")
            conflict = self._find_conflict_locked(room_id, day_s, start_s, end_s)
            if conflict:
                raise BookingError(
                    f"该教室在 {start_s}–{end_s} 已被预约，请换个时段或教室",
                    409,
                )

            clean_purpose = (purpose or "学习自习").strip() or "学习自习"
            if len(clean_purpose) > 100:
                raise BookingError("用途不能超过 100 个字")
            return room, day_s, start_s, end_s, clean_purpose

    def _find_conflict_locked(
        self, classroom_id: int, date_str: str, start_str: str, end_str: str
    ) -> sqlite3.Row | None:
        return self._conn.execute(
            """
            SELECT * FROM bookings
            WHERE classroom_id = ? AND date = ? AND status = 'active'
              AND start_time < ? AND end_time > ?
            ORDER BY start_time LIMIT 1
            """,
            (classroom_id, date_str, end_str, start_str),
        ).fetchone()

    # ----------------------------------------------------------------- bookings

    def _booking_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            weekday = WEEKDAY_CN[parse_date(row["date"]).weekday()]
        except ValueError:
            weekday = ""
        return {
            "id": row["id"],
            "classroomId": row["classroom_id"],
            "classroomName": row["classroom_name"],
            "building": row["building"],
            "roomNo": row["room_no"],
            "date": row["date"],
            "weekday": weekday,
            "startTime": row["start_time"],
            "endTime": row["end_time"],
            "purpose": row["purpose"],
            "status": row["status"],
            "createdAt": row["created_at"],
        }

    _BOOKING_SELECT = """
        SELECT b.*, c.name AS classroom_name, c.building AS building, c.room_no AS room_no
        FROM bookings b
        JOIN classrooms c ON c.id = b.classroom_id
    """

    def _get_booking_locked(self, booking_id: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            self._BOOKING_SELECT + " WHERE b.id = ?", (booking_id,)
        ).fetchone()
        return self._booking_dict(row) if row else None

    def get_booking(self, booking_id: int) -> dict[str, Any] | None:
        with self._lock:
            return self._get_booking_locked(booking_id)

    def create_booking(
        self,
        classroom_id: int,
        date_str: str,
        start_str: str,
        end_str: str,
        purpose: str = "学习自习",
        requester: str = "me",
    ) -> dict[str, Any]:
        with self._lock:
            room, day_s, start_s, end_s, clean_purpose = self.validate_booking(
                classroom_id, date_str, start_str, end_str, purpose
            )
            with self._conn:
                cursor = self._conn.execute(
                    """
                    INSERT INTO bookings(classroom_id, date, start_time, end_time, purpose, requester, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'active', ?)
                    """,
                    (
                        room["id"],
                        day_s,
                        start_s,
                        end_s,
                        clean_purpose,
                        requester,
                        now_sh().isoformat(timespec="seconds"),
                    ),
                )
                booking_id = int(cursor.lastrowid)
            return self._get_booking_locked(booking_id)  # type: ignore[return-value]

    def list_bookings(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                self._BOOKING_SELECT
                + " WHERE b.status = 'active' AND b.date >= ? ORDER BY b.date, b.start_time, b.id",
                (today_sh().strftime("%Y-%m-%d"),),
            ).fetchall()
            return [self._booking_dict(row) for row in rows]

    def cancel_booking(self, booking_id: int) -> dict[str, Any]:
        with self._lock:
            row = self._get_booking_locked(booking_id)
            if row is None or row["status"] != "active":
                raise BookingError("预约不存在或已取消", 404)
            with self._conn:
                self._conn.execute(
                    "UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,)
                )
            result = self._get_booking_locked(booking_id)
            assert result is not None
            return result

    def cancel_bookings(self, booking_ids: list[int]) -> list[dict[str, Any]]:
        """Cancel several active bookings atomically, preserving the requested order."""
        ids = list(dict.fromkeys(int(booking_id) for booking_id in booking_ids))
        if not ids:
            raise BookingError("请至少选择一条预约", 400)
        with self._lock:
            for booking_id in ids:
                row = self._get_booking_locked(booking_id)
                if row is None or row["status"] != "active":
                    raise BookingError(f"预约 #{booking_id} 不存在或已取消", 404)
            with self._conn:
                self._conn.executemany(
                    "UPDATE bookings SET status = 'cancelled' WHERE id = ?",
                    [(booking_id,) for booking_id in ids],
                )
            results = [self._get_booking_locked(booking_id) for booking_id in ids]
            return [result for result in results if result is not None]

    # ------------------------------------------------------------------ repairs

    @staticmethod
    def _repair_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "optionId": row["option_id"],
            "optionLabel": row["option_label"],
            "location": row["location"],
            "description": row["description"],
            "reporter": row["reporter"],
            "status": row["status"],
            "statusLabel": "已提交" if row["status"] == "submitted" else row["status"],
            "createdAt": row["created_at"],
        }

    def _get_repair_locked(self, repair_id: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM repairs WHERE id = ?", (repair_id,)
        ).fetchone()
        return self._repair_dict(row) if row else None

    def get_repair(self, repair_id: int) -> dict[str, Any] | None:
        with self._lock:
            return self._get_repair_locked(repair_id)

    def create_repair(
        self,
        option_identifier: Any,
        location: Any,
        description: Any = "",
        reporter: str = "me",
    ) -> dict[str, Any]:
        option, location_text, description_text = validate_repair_request(
            option_identifier, location, description
        )
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO repairs(
                    option_id, option_label, location, description, reporter, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, 'submitted', ?)
                """,
                (
                    option["id"],
                    option["label"],
                    location_text,
                    description_text,
                    reporter,
                    now_sh().isoformat(timespec="seconds"),
                ),
            )
            repair_id = int(cursor.lastrowid)
        return self._get_repair_locked(repair_id)  # type: ignore[return-value]

    def list_repairs(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM repairs ORDER BY created_at DESC, id DESC"
            ).fetchall()
            return [self._repair_dict(row) for row in rows]

    # ------------------------------------------------------------------ library

    _LOAN_SELECT = """
        SELECT l.*, b.title AS book_title, b.author AS author, b.category AS category
        FROM loans l
        JOIN books b ON b.id = l.book_id
    """

    @staticmethod
    def _book_dict(row: sqlite3.Row, active_loans: int = 0) -> dict[str, Any]:
        total = int(row["total_copies"])
        return {
            "id": row["id"],
            "title": row["title"],
            "author": row["author"],
            "category": row["category"],
            "callNumber": row["call_number"],
            "totalCopies": total,
            "availableCopies": max(0, total - active_loans),
            "description": row["description"],
        }

    def _active_loan_counts_locked(self) -> dict[int, int]:
        rows = self._conn.execute(
            "SELECT book_id, COUNT(*) AS active FROM loans WHERE status = 'borrowed' GROUP BY book_id"
        ).fetchall()
        return {int(row["book_id"]): int(row["active"]) for row in rows}

    def _get_book_locked(self, book_id: int) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        if not row:
            return None
        active = self._conn.execute(
            "SELECT COUNT(*) AS active FROM loans WHERE book_id = ? AND status = 'borrowed'",
            (book_id,),
        ).fetchone()
        return self._book_dict(row, int(active["active"] or 0))

    def get_book(self, book_id: int) -> dict[str, Any] | None:
        with self._lock:
            return self._get_book_locked(book_id)

    def list_books(self, query: str = "") -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM books ORDER BY id").fetchall()
            active_counts = self._active_loan_counts_locked()
            books = [
                self._book_dict(row, active_counts.get(int(row["id"]), 0))
                for row in rows
            ]
        needle = normalize_book_text(query)
        if not needle:
            return books
        matches: list[dict[str, Any]] = []
        for book in books:
            haystack = normalize_book_text(
                " ".join(
                    [
                        book["title"],
                        book["author"],
                        book["category"],
                        book["callNumber"],
                        book["description"],
                    ]
                )
            )
            if needle in haystack:
                matches.append(book)
        return matches

    @staticmethod
    def _loan_dict(row: sqlite3.Row) -> dict[str, Any]:
        today = today_sh()
        due = parse_date(row["due_date"])
        status = row["status"]
        overdue = status == "borrowed" and due < today
        status_label = "已归还" if status == "returned" else ("已逾期" if overdue else "借阅中")
        renew_count = int(row["renew_count"] or 0)
        return {
            "id": row["id"],
            "bookId": row["book_id"],
            "bookTitle": row["book_title"],
            "author": row["author"],
            "category": row["category"],
            "borrowedAt": row["borrowed_at"],
            "dueDate": row["due_date"],
            "returnedAt": row["returned_at"],
            "status": status,
            "statusLabel": status_label,
            "renewCount": renew_count,
            "maxRenewals": MAX_RENEWALS,
            "canRenew": status == "borrowed" and not overdue and renew_count < MAX_RENEWALS,
            "overdue": overdue,
        }

    def _get_loan_locked(self, loan_id: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            self._LOAN_SELECT + " WHERE l.id = ?", (loan_id,)
        ).fetchone()
        return self._loan_dict(row) if row else None

    def get_loan(self, loan_id: int) -> dict[str, Any] | None:
        with self._lock:
            return self._get_loan_locked(loan_id)

    def list_loans(self, include_returned: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            if include_returned:
                rows = self._conn.execute(
                    self._LOAN_SELECT + " ORDER BY l.due_date, l.id"
                ).fetchall()
            else:
                rows = self._conn.execute(
                    self._LOAN_SELECT
                    + " WHERE l.status = 'borrowed' ORDER BY l.due_date, l.id"
                ).fetchall()
            return [self._loan_dict(row) for row in rows]

    def borrow_book(self, book_id: int, user: str = "me") -> dict[str, Any]:
        with self._lock:
            book = self._get_book_locked(book_id)
            if book is None:
                raise BookingError("图书不存在", 404)
            if book["availableCopies"] <= 0:
                raise BookingError("这本图书暂时没有可借复本", 409)
            already = self._conn.execute(
                "SELECT id FROM loans WHERE book_id = ? AND user = ? AND status = 'borrowed'",
                (book_id, user),
            ).fetchone()
            if already:
                raise BookingError("你已经借了这本书，请先归还或申请续借", 409)
            borrowed_at = now_sh().isoformat(timespec="seconds")
            due_date = (today_sh() + timedelta(days=LOAN_DAYS)).isoformat()
            with self._conn:
                cursor = self._conn.execute(
                    """
                    INSERT INTO loans(book_id, user, borrowed_at, due_date, returned_at, status, renew_count)
                    VALUES (?, ?, ?, ?, NULL, 'borrowed', 0)
                    """,
                    (book_id, user, borrowed_at, due_date),
                )
                loan_id = int(cursor.lastrowid)
            return self._get_loan_locked(loan_id)  # type: ignore[return-value]

    def return_loan(self, loan_id: int, user: str = "me") -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                self._LOAN_SELECT + " WHERE l.id = ?", (loan_id,)
            ).fetchone()
            if row is None or row["user"] != user:
                raise BookingError("借阅记录不存在", 404)
            if row["status"] != "borrowed":
                raise BookingError("这本书已经归还", 409)
            with self._conn:
                self._conn.execute(
                    "UPDATE loans SET status = 'returned', returned_at = ? WHERE id = ?",
                    (now_sh().isoformat(timespec="seconds"), loan_id),
                )
            return self._get_loan_locked(loan_id)  # type: ignore[return-value]

    def renew_loan(self, loan_id: int, user: str = "me") -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                self._LOAN_SELECT + " WHERE l.id = ?", (loan_id,)
            ).fetchone()
            if row is None or row["user"] != user:
                raise BookingError("借阅记录不存在", 404)
            if row["status"] != "borrowed":
                raise BookingError("只能续借当前借阅中的图书", 409)
            due = parse_date(row["due_date"])
            if due < today_sh():
                raise BookingError("这本书已经逾期，不能续借，请先归还", 409)
            renew_count = int(row["renew_count"] or 0)
            if renew_count >= MAX_RENEWALS:
                raise BookingError("每本图书只能续借一次", 409)
            new_due = due + timedelta(days=RENEW_DAYS)
            with self._conn:
                self._conn.execute(
                    "UPDATE loans SET due_date = ?, renew_count = renew_count + 1 WHERE id = ?",
                    (new_due.isoformat(), loan_id),
                )
            return self._get_loan_locked(loan_id)  # type: ignore[return-value]

    # ------------------------------------------------------------- availability

    def get_availability(self, date_str: str) -> dict[str, Any]:
        with self._lock:
            try:
                day = parse_date(date_str)
                ensure_date_in_range(day)
                parsed_slots = [
                    (start, end, parse_hhmm(start), parse_hhmm(end))
                    for start, end in TIME_SLOTS
                ]
            except ValueError as exc:
                raise BookingError(str(exc)) from exc

            day_s = day.strftime("%Y-%m-%d")
            rooms = self._list_classrooms_locked()
            bookings = self._conn.execute(
                "SELECT classroom_id, start_time, end_time FROM bookings WHERE date = ? AND status = 'active'",
                (day_s,),
            ).fetchall()
            by_room: dict[int, list[tuple[str, str]]] = {}
            for booking in bookings:
                by_room.setdefault(booking["classroom_id"], []).append(
                    (booking["start_time"], booking["end_time"])
                )

            today = today_sh()
            now_time = now_sh().time()
            slots_out = [{"start": start, "end": end} for start, end, _, _ in parsed_slots]
            rooms_out: list[dict[str, Any]] = []
            buildings: list[str] = []
            for room in rooms:
                if room["building"] not in buildings:
                    buildings.append(room["building"])
                room_slots = []
                for start_s, end_s, start_t, _end_t in parsed_slots:
                    conflict = any(
                        b_start < end_s and b_end > start_s
                        for b_start, b_end in by_room.get(room["id"], [])
                    )
                    passed = day == today and start_t <= now_time
                    room_slots.append(
                        {"start": start_s, "end": end_s, "available": not conflict and not passed}
                    )
                rooms_out.append({**room, "slots": room_slots})

            return {
                "date": day_s,
                "weekday": WEEKDAY_CN[day.weekday()],
                "slots": slots_out,
                "buildings": buildings,
                "classrooms": rooms_out,
            }

    def find_available_classrooms(
        self,
        date_str: str,
        start_str: str,
        end_str: str,
        building: str | None = None,
        min_capacity: int = 0,
    ) -> list[dict[str, Any]]:
        with self._lock:
            try:
                day = parse_date(date_str)
                start = parse_hhmm(start_str)
                end = parse_hhmm(end_str)
                ensure_date_in_range(day)
            except ValueError as exc:
                raise BookingError(str(exc)) from exc
            if start >= end:
                raise BookingError("结束时间必须晚于开始时间")
            if start < OPEN_TIME or end > CLOSE_TIME:
                raise BookingError("教室开放时间为 08:00–21:00")
            if day == today_sh() and start <= now_sh().time():
                raise BookingError("这个时段已经开始了，请选择今天更晚的时间或其他日期")

            day_s = day.strftime("%Y-%m-%d")
            start_s = start.strftime("%H:%M")
            end_s = end.strftime("%H:%M")
            try:
                minimum_capacity = max(0, int(min_capacity or 0))
            except (TypeError, ValueError):
                minimum_capacity = 0

            all_rooms = self._list_classrooms_locked()
            rooms = all_rooms
            keyword = (building or "").strip()
            if keyword:
                direct = [
                    room
                    for room in all_rooms
                    if keyword in room["building"] or keyword in room["name"]
                ]
                # Also accept "恕园1号楼101" style spelling used by people/models.
                rooms = direct if direct else match_rooms_in_text(all_rooms, keyword)
            result: list[dict[str, Any]] = []
            for room in rooms:
                if room["capacity"] < minimum_capacity:
                    continue
                if self._find_conflict_locked(room["id"], day_s, start_s, end_s):
                    continue
                result.append(room)
            return result

    # ---------------------------------------------------------------- timetable

    def _courses_for_weekday_locked(self, weekday: int) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM courses WHERE weekday = ? ORDER BY start_time, id", (weekday,)
        ).fetchall()
        return [
            {
                "id": row["id"],
                "weekday": row["weekday"],
                "startTime": row["start_time"],
                "endTime": row["end_time"],
                "name": row["name"],
                "teacher": row["teacher"],
                "location": row["location"],
            }
            for row in rows
        ]

    def get_day_timetable(self, date_str: str | None = None) -> dict[str, Any]:
        with self._lock:
            try:
                day = parse_date(date_str) if date_str else today_sh()
            except ValueError as exc:
                raise BookingError(str(exc)) from exc
            weekday = day.weekday() + 1
            return {
                "date": day.isoformat(),
                "weekday": WEEKDAY_CN[day.weekday()],
                "label": f"{day.month}月{day.day}日 {WEEKDAY_CN[day.weekday()]}",
                "courses": self._courses_for_weekday_locked(weekday),
            }

    def get_week_timetable(self, date_str: str | None = None) -> dict[str, Any]:
        with self._lock:
            try:
                day = parse_date(date_str) if date_str else today_sh()
            except ValueError as exc:
                raise BookingError(str(exc)) from exc
            monday = day - timedelta(days=day.weekday())
            days = []
            for offset in range(7):
                current = monday + timedelta(days=offset)
                days.append(
                    {
                        "date": current.isoformat(),
                        "weekday": WEEKDAY_CN[current.weekday()],
                        "label": f"{current.month}月{current.day}日",
                        "courses": self._courses_for_weekday_locked(current.weekday() + 1),
                    }
                )
            return {
                "weekStart": monday.isoformat(),
                "weekEnd": (monday + timedelta(days=6)).isoformat(),
                "days": days,
            }

    # ----------------------------------------------------------------- sessions

    def get_session(self, session_id: str) -> list[dict[str, str]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT messages FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        if not row:
            return []
        try:
            messages = json.loads(row["messages"])
        except (TypeError, ValueError):
            return []
        return messages if isinstance(messages, list) else []

    def save_session(self, session_id: str, messages: list[dict[str, Any]]) -> None:
        trimmed = messages[-16:]
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO sessions(session_id, messages, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    messages = excluded.messages,
                    updated_at = excluded.updated_at
                """,
                (
                    session_id,
                    json.dumps(trimmed, ensure_ascii=False),
                    now_sh().isoformat(timespec="seconds"),
                ),
            )

    # ----------------------------------------------------------- search context

    def save_search_context(self, session_id: str, payload: dict[str, Any]) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO search_contexts(session_id, payload, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at
                """,
                (
                    session_id,
                    json.dumps(payload, ensure_ascii=False),
                    now_sh().isoformat(timespec="seconds"),
                ),
            )

    def get_search_context(self, session_id: str) -> dict[str, Any] | None:
        """Return the last successful classroom search for a session, if still fresh."""
        with self._lock:
            row = self._conn.execute(
                "SELECT payload, updated_at FROM search_contexts WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if not row:
            return None
        try:
            updated = datetime.fromisoformat(row["updated_at"])
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=SHANGHAI)
            if now_sh() - updated > timedelta(minutes=SEARCH_CONTEXT_TTL_MINUTES):
                return None
            payload = json.loads(row["payload"])
        except (TypeError, ValueError):
            return None
        return payload if isinstance(payload, dict) else None

    def clear_search_context(self, session_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM search_contexts WHERE session_id = ?", (session_id,)
            )

    # ------------------------------------------------------------------ actions

    @staticmethod
    def _action_row_dict(row: sqlite3.Row) -> dict[str, Any]:
        try:
            payload = json.loads(row["payload"])
        except (TypeError, ValueError):
            payload = {}
        return {
            "id": row["id"],
            "session_id": row["session_id"],
            "type": row["type"],
            "payload": payload,
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _get_action_locked(self, action_id: str) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT * FROM actions WHERE id = ?", (action_id,)).fetchone()
        return self._action_row_dict(row) if row else None

    def get_action(self, action_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._get_action_locked(action_id)

    @staticmethod
    def is_action_expired(row: dict[str, Any]) -> bool:
        try:
            created = datetime.fromisoformat(row["created_at"])
        except (TypeError, ValueError):
            return True
        if created.tzinfo is None:
            created = created.replace(tzinfo=SHANGHAI)
        return now_sh() - created > timedelta(minutes=ACTION_TTL_MINUTES)

    def _update_action_locked(self, action_id: str, status: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE actions SET status = ?, updated_at = ? WHERE id = ?",
                (status, now_sh().isoformat(timespec="seconds"), action_id),
            )

    def update_action(self, action_id: str, status: str) -> None:
        with self._lock:
            self._update_action_locked(action_id, status)

    def create_or_reuse_action(
        self, session_id: str, action_type: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM actions
                WHERE session_id = ? AND type = ? AND status = 'pending' AND payload = ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (session_id, action_type, payload_json),
            ).fetchone()
            if row:
                existing = self._action_row_dict(row)
                if not self.is_action_expired(existing):
                    return existing
                self._update_action_locked(existing["id"], "expired")

            action_id = uuid.uuid4().hex
            timestamp = now_sh().isoformat(timespec="seconds")
            with self._conn:
                self._conn.execute(
                    """
                    UPDATE actions SET status = 'superseded', updated_at = ?
                    WHERE session_id = ? AND type = ? AND status = 'pending'
                    """,
                    (timestamp, session_id, action_type),
                )
                self._conn.execute(
                    """
                    INSERT INTO actions(id, session_id, type, payload, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (action_id, session_id, action_type, payload_json, timestamp, timestamp),
                )
            result = self._get_action_locked(action_id)
            assert result is not None
            return result

    def claim_action(self, action_id: str, session_id: str) -> dict[str, Any]:
        """Atomically move a pending action to processing."""
        with self._lock:
            row = self._get_action_locked(action_id)
            if row is None or row["session_id"] != session_id:
                raise BookingError("待确认操作不存在或已失效", 404)
            if row["status"] != "pending":
                raise BookingError("这个操作已经处理过或已失效，请重新发起", 409)
            if self.is_action_expired(row):
                self._update_action_locked(action_id, "expired")
                raise BookingError("这个操作已经过期，请重新发起", 409)
            with self._conn:
                cursor = self._conn.execute(
                    "UPDATE actions SET status = 'processing', updated_at = ? WHERE id = ? AND status = 'pending'",
                    (now_sh().isoformat(timespec="seconds"), action_id),
                )
            if cursor.rowcount == 0:
                raise BookingError("这个操作已经处理过或已失效，请重新发起", 409)
            result = self._get_action_locked(action_id)
            assert result is not None
            return result
