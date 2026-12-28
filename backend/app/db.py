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
from .identity import (
    actor_or_legacy,
    current_username,
    hash_password,
    verify_password,
)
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

REPAIR_STATUS_LABELS: dict[str, str] = {
    "submitted": "已提交",
    "in_progress": "处理中",
    "completed": "已完成",
    "cancelled": "已取消",
}
REPAIR_STATUSES = frozenset(REPAIR_STATUS_LABELS)

# The fixed slots offered by the traditional booking page.
TIME_SLOTS: list[tuple[str, str]] = [
    ("08:00", "09:40"),
    ("10:10", "11:50"),
    ("13:30", "15:10"),
    ("15:30", "17:10"),
    ("18:30", "20:10"),
]

# Fixed study-slot list for the library seat reservation service.
SEAT_SLOTS: list[tuple[str, str]] = [
    ("09:00", "11:00"),
    ("13:00", "15:00"),
    ("15:00", "17:00"),
    ("18:30", "20:30"),
]
SEAT_RANGE_DAYS = 7
CAMPUS_MAIL_DOMAIN = "campus.local"
CAMPUS_MAIL_BOT = "mailbot"

LOST_FOUND_SEED = [
    {
        "kind": "found",
        "title": "一张校园卡",
        "category": "证件",
        "location": "图书馆一楼大厅",
        "description": "在自助借还机旁捡到一张校园卡，请失主认领。",
        "contact": "工作日到图书馆服务台领取",
        "days_ago": 1,
    },
    {
        "kind": "lost",
        "title": "黑色折叠伞",
        "category": "生活用品",
        "location": "恕园1号楼 101 教室",
        "description": "伞柄有一个白色挂绳，昨天下午下课后可能落在教室后排。",
        "contact": "如有拾到，请通过校园服务站联系失主",
        "days_ago": 2,
    },
    {
        "kind": "found",
        "title": "白色无线耳机充电盒",
        "category": "电子产品",
        "location": "勤园食堂二楼",
        "description": "充电盒上贴着一只蓝色小猫贴纸。",
        "contact": "请到勤园食堂服务台领取",
        "days_ago": 3,
    },
    {
        "kind": "lost",
        "title": "一串钥匙",
        "category": "钥匙",
        "location": "校车站点（仓前校区北门）",
        "description": "有一枚蓝色门禁卡和两把宿舍钥匙。",
        "contact": "拾到请联系校园服务站，谢谢",
        "days_ago": 4,
    },
]

SEAT_AREA_SEED = [
    {
        "name": "二楼静音自习区",
        "floor": 2,
        "description": "安静自习，靠近东侧楼梯",
        "seats": [
            ("A01", ["靠窗", "电源"]),
            ("A02", ["电源"]),
            ("A03", ["电源"]),
            ("A04", ["靠窗"]),
            ("A05", []),
            ("A06", ["电源"]),
            ("A07", ["靠窗"]),
            ("A08", ["电源"]),
        ],
    },
    {
        "name": "三楼研讨区",
        "floor": 3,
        "description": "允许轻声讨论，适合小组学习",
        "seats": [
            ("B01", ["可讨论", "白板"]),
            ("B02", ["可讨论", "白板"]),
            ("B03", ["可讨论"]),
            ("B04", ["可讨论"]),
            ("B05", ["白板"]),
            ("B06", ["可讨论"]),
        ],
    },
    {
        "name": "四楼靠窗区",
        "floor": 4,
        "description": "自然采光好，配独立阅读灯",
        "seats": [
            ("C01", ["靠窗", "电源"]),
            ("C02", ["靠窗", "电源"]),
            ("C03", ["靠窗"]),
            ("C04", ["靠窗"]),
            ("C05", ["电源"]),
            ("C06", ["靠窗", "电源"]),
        ],
    },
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

DEMO_ACCOUNTS: tuple[tuple[str, str, str], ...] = (
    ("student_lin", "林晓", "campus123"),
    ("student_chen", "陈晨", "campus123"),
    ("student_zhao", "赵雨", "campus123"),
    ("teacher_wang", "王老师", "teacher123"),
    ("club_sports", "体育社团", "club12345"),
)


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
                    updated_at TEXT NOT NULL,
                    owner TEXT NOT NULL DEFAULT 'me'
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    initial_password TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS auth_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_auth_tokens_user
                    ON auth_tokens(user_id);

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

                CREATE TABLE IF NOT EXISTS lost_found_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    location TEXT NOT NULL,
                    event_date TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    contact TEXT NOT NULL DEFAULT '',
                    poster TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS campus_cards (
                    user TEXT PRIMARY KEY,
                    card_no TEXT NOT NULL,
                    balance_cents INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS campus_card_transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user TEXT NOT NULL,
                    title TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS seat_areas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    floor INTEGER NOT NULL,
                    description TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS seats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    area_id INTEGER NOT NULL,
                    seat_no TEXT NOT NULL,
                    features TEXT NOT NULL DEFAULT '[]',
                    FOREIGN KEY (area_id) REFERENCES seat_areas(id)
                );

                CREATE TABLE IF NOT EXISTS seat_reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    seat_id INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    user TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (seat_id) REFERENCES seats(id)
                );

                CREATE INDEX IF NOT EXISTS idx_seat_reservations_slot
                    ON seat_reservations(date, seat_id, status);

                CREATE TABLE IF NOT EXISTS private_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    read_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_private_messages_pair
                    ON private_messages(sender, recipient, id);

                CREATE INDEX IF NOT EXISTS idx_private_messages_recipient_read
                    ON private_messages(recipient, read_at);

                CREATE TABLE IF NOT EXISTS campus_emails (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender TEXT NOT NULL,
                    recipient TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    read_at TEXT,
                    sender_deleted INTEGER NOT NULL DEFAULT 0,
                    recipient_deleted INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS idx_campus_emails_recipient
                    ON campus_emails(recipient, recipient_deleted, read_at);

                CREATE INDEX IF NOT EXISTS idx_campus_emails_sender
                    ON campus_emails(sender, sender_deleted);
                """
            )
            session_columns = {
                row["name"] for row in self._conn.execute("PRAGMA table_info(sessions)")
            }
            if "owner" not in session_columns:
                # Existing databases predate accounts: keep legacy rows under "me".
                self._conn.execute(
                    "ALTER TABLE sessions ADD COLUMN owner TEXT NOT NULL DEFAULT 'me'"
                )
            user_columns = {
                row["name"] for row in self._conn.execute("PRAGMA table_info(users)")
            }
            if "initial_password" not in user_columns:
                # Local demo only: let the admin console show recorded initial passwords.
                self._conn.execute("ALTER TABLE users ADD COLUMN initial_password TEXT")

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
            lost_found_count = self._conn.execute(
                "SELECT COUNT(*) FROM lost_found_items"
            ).fetchone()[0]
            if lost_found_count == 0:
                today = today_sh()
                self._conn.executemany(
                    """
                    INSERT INTO lost_found_items(
                        kind, title, category, location, event_date, description,
                        contact, poster, status, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'campus_notice', 'open', ?)
                    """,
                    [
                        (
                            item["kind"],
                            item["title"],
                            item["category"],
                            item["location"],
                            (today - timedelta(days=item["days_ago"])).isoformat(),
                            item["description"],
                            item["contact"],
                            now_sh().isoformat(timespec="seconds"),
                        )
                        for item in LOST_FOUND_SEED
                    ],
                )
            seat_area_count = self._conn.execute(
                "SELECT COUNT(*) FROM seat_areas"
            ).fetchone()[0]
            if seat_area_count == 0:
                for area in SEAT_AREA_SEED:
                    cursor = self._conn.execute(
                        "INSERT INTO seat_areas(name, floor, description) VALUES (?, ?, ?)",
                        (area["name"], area["floor"], area["description"]),
                    )
                    area_id = int(cursor.lastrowid)
                    self._conn.executemany(
                        "INSERT INTO seats(area_id, seat_no, features) VALUES (?, ?, ?)",
                        [
                            (area_id, seat_no, json.dumps(features, ensure_ascii=False))
                            for seat_no, features in area["seats"]
                        ],
                    )
            for username, display_name, password in DEMO_ACCOUNTS:
                existing = self._conn.execute(
                    "SELECT password_hash, initial_password FROM users WHERE username = ? COLLATE NOCASE",
                    (username,),
                ).fetchone()
                if existing is None:
                    self._conn.execute(
                        """
                        INSERT INTO users(
                            username, display_name, password_hash, initial_password, created_at
                        )
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            username,
                            display_name,
                            hash_password(password),
                            password,
                            now_sh().isoformat(timespec="seconds"),
                        ),
                    )
                elif (
                    existing["initial_password"] is None
                    and verify_password(password, existing["password_hash"])
                ):
                    # Existing demo accounts: only backfill when the known demo password matches.
                    self._conn.execute(
                        "UPDATE users SET initial_password = ? WHERE username = ? COLLATE NOCASE",
                        (password, username),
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
            "requester": row["requester"],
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
        requester: str | None = None,
    ) -> dict[str, Any]:
        requester = actor_or_legacy(requester)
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

    def list_bookings(self, username: str | None = None) -> list[dict[str, Any]]:
        owner = actor_or_legacy(username)
        with self._lock:
            rows = self._conn.execute(
                self._BOOKING_SELECT
                + " WHERE b.status = 'active' AND b.date >= ? AND b.requester = ?"
                + " ORDER BY b.date, b.start_time, b.id",
                (today_sh().strftime("%Y-%m-%d"), owner),
            ).fetchall()
            return [self._booking_dict(row) for row in rows]

    def list_all_bookings(self) -> list[dict[str, Any]]:
        """Administrator view: every booking, including cancelled and past ones."""
        with self._lock:
            rows = self._conn.execute(
                self._BOOKING_SELECT
                + " ORDER BY CASE WHEN b.status = 'active' THEN 0 ELSE 1 END, "
                "b.date DESC, b.start_time DESC, b.id DESC"
            ).fetchall()
            return [self._booking_dict(row) for row in rows]

    def cancel_booking(
        self,
        booking_id: int,
        username: str | None = None,
        *,
        enforce_owner: bool = True,
    ) -> dict[str, Any]:
        owner = actor_or_legacy(username)
        with self._lock:
            row = self._get_booking_locked(booking_id)
            if (
                row is None
                or row["status"] != "active"
                or (enforce_owner and row.get("requester") != owner)
            ):
                raise BookingError("预约不存在或已取消", 404)
            with self._conn:
                self._conn.execute(
                    "UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,)
                )
            result = self._get_booking_locked(booking_id)
            assert result is not None
            return result

    def cancel_bookings(
        self,
        booking_ids: list[int],
        username: str | None = None,
        *,
        enforce_owner: bool = True,
    ) -> list[dict[str, Any]]:
        """Cancel several active bookings atomically, preserving the requested order."""
        ids = list(dict.fromkeys(int(booking_id) for booking_id in booking_ids))
        if not ids:
            raise BookingError("请至少选择一条预约", 400)
        owner = actor_or_legacy(username)
        with self._lock:
            for booking_id in ids:
                row = self._get_booking_locked(booking_id)
                if (
                    row is None
                    or row["status"] != "active"
                    or (enforce_owner and row.get("requester") != owner)
                ):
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
            "statusLabel": REPAIR_STATUS_LABELS.get(row["status"], row["status"]),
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
        reporter: str | None = None,
    ) -> dict[str, Any]:
        option, location_text, description_text = validate_repair_request(
            option_identifier, location, description
        )
        reporter = actor_or_legacy(reporter)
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

    def list_repairs(
        self,
        reporter: str | None = None,
        *,
        include_all: bool = False,
    ) -> list[dict[str, Any]]:
        with self._lock:
            if include_all:
                rows = self._conn.execute(
                    "SELECT * FROM repairs ORDER BY created_at DESC, id DESC"
                ).fetchall()
            else:
                owner = actor_or_legacy(reporter)
                rows = self._conn.execute(
                    "SELECT * FROM repairs WHERE reporter = ?"
                    " ORDER BY created_at DESC, id DESC",
                    (owner,),
                ).fetchall()
            return [self._repair_dict(row) for row in rows]

    def update_repair_status(self, repair_id: int, status: str) -> dict[str, Any]:
        """Administrator workflow update for a repair request."""
        if status not in REPAIR_STATUSES:
            raise BookingError("无效的报修状态", 400)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM repairs WHERE id = ?", (repair_id,)
            ).fetchone()
            if row is None:
                raise BookingError("报修记录不存在", 404)
            if row["status"] != status:
                with self._conn:
                    self._conn.execute(
                        "UPDATE repairs SET status = ? WHERE id = ?",
                        (status, repair_id),
                    )
            return self._repair_dict(
                self._conn.execute(
                    "SELECT * FROM repairs WHERE id = ?", (repair_id,)
                ).fetchone()
            )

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
    def _clean_book_fields(
        title: str,
        author: str,
        category: str,
        call_number: str,
        total_copies: int,
        description: str,
        *,
        allow_zero_copies: bool,
    ) -> dict[str, Any]:
        values = {
            "title": (title or "").strip(),
            "author": (author or "").strip(),
            "category": (category or "").strip(),
            "call_number": (call_number or "").strip(),
            "description": (description or "").strip(),
        }
        labels = {
            "title": "书名",
            "author": "作者",
            "category": "分类",
            "call_number": "馆藏号",
        }
        for key, label in labels.items():
            if not values[key]:
                raise BookingError(f"{label}不能为空")
            if len(values[key]) > (120 if key == "title" else 80):
                raise BookingError(f"{label}过长")
        if len(values["description"]) > 500:
            raise BookingError("简介不能超过 500 个字")
        if not isinstance(total_copies, int) or isinstance(total_copies, bool):
            raise BookingError("复本数必须是整数")
        minimum = 0 if allow_zero_copies else 1
        if total_copies < minimum or total_copies > 999:
            raise BookingError(
                f"复本数应在 {minimum}–999 之间"
            )
        values["total_copies"] = total_copies
        return values

    def create_book(
        self,
        title: str,
        author: str,
        category: str,
        call_number: str,
        total_copies: int,
        description: str = "",
    ) -> dict[str, Any]:
        values = self._clean_book_fields(
            title, author, category, call_number, total_copies, description,
            allow_zero_copies=False,
        )
        with self._lock:
            duplicate = self._conn.execute(
                "SELECT id FROM books WHERE title = ? COLLATE NOCASE",
                (values["title"],),
            ).fetchone()
            if duplicate:
                raise BookingError("已有同名图书", 409)
            with self._conn:
                cursor = self._conn.execute(
                    "INSERT INTO books(title, author, category, call_number, total_copies, description) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        values["title"],
                        values["author"],
                        values["category"],
                        values["call_number"],
                        values["total_copies"],
                        values["description"],
                    ),
                )
                book_id = int(cursor.lastrowid)
            return self._get_book_locked(book_id)  # type: ignore[return-value]

    def update_book(
        self,
        book_id: int,
        title: str,
        author: str,
        category: str,
        call_number: str,
        total_copies: int,
        description: str = "",
    ) -> dict[str, Any]:
        values = self._clean_book_fields(
            title, author, category, call_number, total_copies, description,
            allow_zero_copies=True,
        )
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM books WHERE id = ?", (book_id,)
            ).fetchone()
            if existing is None:
                raise BookingError("图书不存在", 404)
            duplicate = self._conn.execute(
                "SELECT id FROM books WHERE title = ? COLLATE NOCASE AND id <> ?",
                (values["title"], book_id),
            ).fetchone()
            if duplicate:
                raise BookingError("已有同名图书", 409)
            active = self._conn.execute(
                "SELECT COUNT(*) AS active FROM loans WHERE book_id = ? AND status = 'borrowed'",
                (book_id,),
            ).fetchone()
            active_count = int(active["active"] or 0)
            if values["total_copies"] < active_count:
                raise BookingError(
                    f"当前仍有 {active_count} 本在借，总复本数不能少于 {active_count}",
                    409,
                )
            with self._conn:
                self._conn.execute(
                    "UPDATE books SET title = ?, author = ?, category = ?, call_number = ?, "
                    "total_copies = ?, description = ? WHERE id = ?",
                    (
                        values["title"],
                        values["author"],
                        values["category"],
                        values["call_number"],
                        values["total_copies"],
                        values["description"],
                        book_id,
                    ),
                )
            return self._get_book_locked(book_id)  # type: ignore[return-value]

    def delete_book(self, book_id: int) -> None:
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM books WHERE id = ?", (book_id,)
            ).fetchone()
            if existing is None:
                raise BookingError("图书不存在", 404)
            loan_count = self._conn.execute(
                "SELECT COUNT(*) AS count FROM loans WHERE book_id = ?", (book_id,)
            ).fetchone()
            if int(loan_count["count"] or 0) > 0:
                raise BookingError(
                    "这本图书已有借阅记录，不能删除；可以把总复本数调整为 0 下架",
                    409,
                )
            with self._conn:
                self._conn.execute("DELETE FROM books WHERE id = ?", (book_id,))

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
            "user": row["user"],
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

    def list_loans(
        self,
        include_returned: bool = False,
        username: str | None = None,
        *,
        include_all: bool = False,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if not include_all:
            clauses.append("l.user = ?")
            params.append(actor_or_legacy(username))
        if not include_returned:
            clauses.append("l.status = 'borrowed'")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                self._LOAN_SELECT + where + " ORDER BY l.due_date, l.id",
                params,
            ).fetchall()
            return [self._loan_dict(row) for row in rows]

    def borrow_book(self, book_id: int, user: str | None = None) -> dict[str, Any]:
        user = actor_or_legacy(user)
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

    def return_loan(
        self,
        loan_id: int,
        user: str | None = None,
        *,
        enforce_owner: bool = True,
    ) -> dict[str, Any]:
        actor = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                self._LOAN_SELECT + " WHERE l.id = ?", (loan_id,)
            ).fetchone()
            if row is None or (enforce_owner and row["user"] != actor):
                raise BookingError("借阅记录不存在", 404)
            if row["status"] != "borrowed":
                raise BookingError("这本书已经归还", 409)
            with self._conn:
                self._conn.execute(
                    "UPDATE loans SET status = 'returned', returned_at = ? WHERE id = ?",
                    (now_sh().isoformat(timespec="seconds"), loan_id),
                )
            return self._get_loan_locked(loan_id)  # type: ignore[return-value]

    def renew_loan(
        self,
        loan_id: int,
        user: str | None = None,
        *,
        enforce_owner: bool = True,
    ) -> dict[str, Any]:
        actor = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                self._LOAN_SELECT + " WHERE l.id = ?", (loan_id,)
            ).fetchone()
            if row is None or (enforce_owner and row["user"] != actor):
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

    # ---------------------------------------------------------------- lost found

    @staticmethod
    def _lost_found_dict(row: sqlite3.Row) -> dict[str, Any]:
        kind = row["kind"]
        closed = row["status"] == "closed"
        return {
            "id": row["id"],
            "kind": kind,
            "kindLabel": "寻物启事" if kind == "lost" else "招领启事",
            "title": row["title"],
            "category": row["category"],
            "location": row["location"],
            "eventDate": row["event_date"],
            "description": row["description"],
            "contact": row["contact"],
            "poster": row["poster"],
            "posterName": "校园服务站"
            if row["poster"] == "campus_notice"
            else f"@{row['poster']}",
            "status": row["status"],
            "statusLabel": "已完结"
            if closed
            else ("寻找中" if kind == "lost" else "待认领"),
            "createdAt": row["created_at"],
        }

    def _get_lost_found_locked(self, item_id: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM lost_found_items WHERE id = ?", (item_id,)
        ).fetchone()
        return self._lost_found_dict(row) if row else None

    def list_lost_found(self) -> list[dict[str, Any]]:
        viewer = current_username() or "me"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM lost_found_items
                ORDER BY CASE WHEN status = 'open' THEN 0 ELSE 1 END,
                         event_date DESC, id DESC
                """
            ).fetchall()
            items = [self._lost_found_dict(row) for row in rows]
        for item in items:
            item["mine"] = item["poster"] == viewer
        return items

    def create_lost_found(
        self,
        kind: str,
        title: str,
        category: str,
        location: str,
        event_date: str,
        description: str = "",
        contact: str = "",
        user: str | None = None,
    ) -> dict[str, Any]:
        if kind not in {"lost", "found"}:
            raise BookingError("信息类型只能是寻物或招领", 400)
        owner = actor_or_legacy(user)
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO lost_found_items(
                    kind, title, category, location, event_date, description,
                    contact, poster, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)
                """,
                (
                    kind,
                    title,
                    category,
                    location,
                    event_date,
                    description,
                    contact,
                    owner,
                    now_sh().isoformat(timespec="seconds"),
                ),
            )
            item_id = int(cursor.lastrowid)
            result = self._get_lost_found_locked(item_id)
            assert result is not None
            result["mine"] = True
            return result

    def close_lost_found(
        self, item_id: int, user: str | None = None
    ) -> dict[str, Any]:
        owner = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM lost_found_items WHERE id = ?", (item_id,)
            ).fetchone()
            if row is None:
                raise BookingError("失物招领信息不存在", 404)
            if row["poster"] != owner:
                raise BookingError("只能关闭自己发布的信息", 403)
            if row["status"] != "closed":
                with self._conn:
                    self._conn.execute(
                        "UPDATE lost_found_items SET status = 'closed' WHERE id = ?",
                        (item_id,),
                    )
            result = self._get_lost_found_locked(item_id)
            assert result is not None
            result["mine"] = True
            return result

    # ------------------------------------------------------------- campus card

    @staticmethod
    def _card_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "cardNo": row["card_no"],
            "balanceCents": int(row["balance_cents"]),
            "balance": round(int(row["balance_cents"]) / 100, 2),
            "status": row["status"],
            "createdAt": row["created_at"],
        }

    @staticmethod
    def _card_transaction_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "title": row["title"],
            "amountCents": int(row["amount_cents"]),
            "amount": round(int(row["amount_cents"]) / 100, 2),
            "createdAt": row["created_at"],
        }

    def _ensure_card_locked(self, owner: str) -> sqlite3.Row:
        row = self._conn.execute(
            "SELECT * FROM campus_cards WHERE user = ?", (owner,)
        ).fetchone()
        if row is not None:
            return row
        user_row = self._conn.execute(
            "SELECT id, display_name FROM users WHERE username = ? COLLATE NOCASE",
            (owner,),
        ).fetchone()
        if user_row is not None:
            card_no = f"SC{int(user_row['id']):08d}"
            holder = str(user_row["display_name"])
        else:
            card_no = "SCLEGACY"
            holder = owner
        created_at = now_sh().isoformat(timespec="seconds")
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO campus_cards(user, card_no, balance_cents, status, created_at)
                VALUES (?, ?, 10000, 'active', ?)
                """,
                (owner, card_no, created_at),
            )
            self._conn.execute(
                """
                INSERT INTO campus_card_transactions(user, title, amount_cents, created_at)
                VALUES (?, '开卡赠送（演示余额）', 10000, ?)
                """,
                (owner, created_at),
            )
        row = self._conn.execute(
            "SELECT * FROM campus_cards WHERE user = ?", (owner,)
        ).fetchone()
        assert row is not None
        return row

    def get_campus_card(self, user: str | None = None) -> dict[str, Any]:
        owner = actor_or_legacy(user)
        with self._lock:
            row = self._ensure_card_locked(owner)
            user_row = self._conn.execute(
                "SELECT display_name FROM users WHERE username = ? COLLATE NOCASE",
                (owner,),
            ).fetchone()
            transactions = self._conn.execute(
                """
                SELECT * FROM campus_card_transactions
                WHERE user = ? ORDER BY created_at DESC, id DESC
                """,
                (owner,),
            ).fetchall()
            card = self._card_dict(row)
            card["holder"] = str(user_row["display_name"]) if user_row else owner
            card["username"] = owner
            return {
                "card": card,
                "transactions": [
                    self._card_transaction_dict(item) for item in transactions
                ],
            }

    def top_up_campus_card(
        self, amount: int, user: str | None = None
    ) -> dict[str, Any]:
        owner = actor_or_legacy(user)
        if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 500:
            raise BookingError("单次充值金额需为 1–500 元", 400)
        with self._lock:
            self._ensure_card_locked(owner)
            paid_at = now_sh().isoformat(timespec="seconds")
            with self._conn:
                self._conn.execute(
                    "UPDATE campus_cards SET balance_cents = balance_cents + ? WHERE user = ?",
                    (amount * 100, owner),
                )
                self._conn.execute(
                    """
                    INSERT INTO campus_card_transactions(user, title, amount_cents, created_at)
                    VALUES (?, '校园卡充值（演示）', ?, ?)
                    """,
                    (owner, amount * 100, paid_at),
                )
            return self.get_campus_card(owner)

    # ----------------------------------------------------------- library seats

    @staticmethod
    def _seat_reservation_select() -> str:
        return """
            SELECT r.*, s.seat_no AS seat_no, a.id AS area_id,
                   a.name AS area_name, a.floor AS floor
            FROM seat_reservations r
            JOIN seats s ON s.id = r.seat_id
            JOIN seat_areas a ON a.id = s.area_id
        """

    @staticmethod
    def _seat_reservation_dict(row: sqlite3.Row) -> dict[str, Any]:
        try:
            weekday = WEEKDAY_CN[parse_date(row["date"]).weekday()]
        except ValueError:
            weekday = ""
        return {
            "id": row["id"],
            "seatId": row["seat_id"],
            "seatNo": row["seat_no"],
            "areaId": row["area_id"],
            "areaName": row["area_name"],
            "floor": row["floor"],
            "date": row["date"],
            "weekday": weekday,
            "startTime": row["start_time"],
            "endTime": row["end_time"],
            "status": row["status"],
            "statusLabel": "已预约" if row["status"] == "active" else "已取消",
            "createdAt": row["created_at"],
        }

    def _get_seat_reservation_locked(
        self, reservation_id: int
    ) -> dict[str, Any] | None:
        row = self._conn.execute(
            self._seat_reservation_select() + " WHERE r.id = ?", (reservation_id,)
        ).fetchone()
        return self._seat_reservation_dict(row) if row else None

    def seat_availability(self, date_str: str) -> dict[str, Any]:
        try:
            day = parse_date(date_str)
        except ValueError as exc:
            raise BookingError(str(exc)) from exc
        today = today_sh()
        if day < today or day > today + timedelta(days=SEAT_RANGE_DAYS - 1):
            raise BookingError("只能预约今天起 7 天内的座位")
        parsed_slots = [
            (start, end, parse_hhmm(start), parse_hhmm(end))
            for start, end in SEAT_SLOTS
        ]
        with self._lock:
            areas = self._conn.execute(
                "SELECT * FROM seat_areas ORDER BY floor, id"
            ).fetchall()
            seats = self._conn.execute(
                "SELECT * FROM seats ORDER BY area_id, seat_no"
            ).fetchall()
            reservations = self._conn.execute(
                """
                SELECT seat_id, start_time, end_time FROM seat_reservations
                WHERE date = ? AND status = 'active'
                """,
                (day.isoformat(),),
            ).fetchall()
        by_seat: dict[int, list[tuple[str, str]]] = {}
        for reservation in reservations:
            by_seat.setdefault(int(reservation["seat_id"]), []).append(
                (reservation["start_time"], reservation["end_time"])
            )
        now_time = now_sh().time()
        seats_by_area: dict[int, list[dict[str, Any]]] = {}
        for seat in seats:
            try:
                features = json.loads(seat["features"])
            except (TypeError, ValueError):
                features = []
            slots = []
            for start_s, end_s, start_t, _end_t in parsed_slots:
                conflict = any(
                    booked_start < end_s and booked_end > start_s
                    for booked_start, booked_end in by_seat.get(int(seat["id"]), [])
                )
                passed = day == today and start_t <= now_time
                slots.append(
                    {
                        "start": start_s,
                        "end": end_s,
                        "available": not conflict and not passed,
                    }
                )
            seats_by_area.setdefault(int(seat["area_id"]), []).append(
                {
                    "id": seat["id"],
                    "seatNo": seat["seat_no"],
                    "features": features if isinstance(features, list) else [],
                    "slots": slots,
                }
            )
        return {
            "date": day.isoformat(),
            "weekday": WEEKDAY_CN[day.weekday()],
            "slots": [{"start": start, "end": end} for start, end in SEAT_SLOTS],
            "areas": [
                {
                    "id": area["id"],
                    "name": area["name"],
                    "floor": area["floor"],
                    "description": area["description"],
                    "seats": seats_by_area.get(int(area["id"]), []),
                }
                for area in areas
            ],
        }

    def list_seat_reservations(self, user: str | None = None) -> list[dict[str, Any]]:
        owner = actor_or_legacy(user)
        with self._lock:
            rows = self._conn.execute(
                self._seat_reservation_select()
                + " WHERE r.user = ? AND r.status = 'active' AND r.date >= ?"
                " ORDER BY r.date, r.start_time, r.id",
                (owner, today_sh().isoformat()),
            ).fetchall()
            return [self._seat_reservation_dict(row) for row in rows]

    def create_seat_reservation(
        self,
        seat_id: int,
        date_str: str,
        start_str: str,
        end_str: str,
        user: str | None = None,
    ) -> dict[str, Any]:
        owner = actor_or_legacy(user)
        try:
            day = parse_date(date_str)
            start = parse_hhmm(start_str)
            end = parse_hhmm(end_str)
        except ValueError as exc:
            raise BookingError(str(exc)) from exc
        start_s = start.strftime("%H:%M")
        end_s = end.strftime("%H:%M")
        if (start_s, end_s) not in SEAT_SLOTS:
            raise BookingError("请选择系统提供的预约时段")
        today = today_sh()
        if day < today or day > today + timedelta(days=SEAT_RANGE_DAYS - 1):
            raise BookingError("只能预约今天起 7 天内的座位")
        if day == today and start <= now_sh().time():
            raise BookingError("这个时段已经开始或结束，请选择其他时段")
        with self._lock:
            seat = self._conn.execute(
                "SELECT * FROM seats WHERE id = ?", (seat_id,)
            ).fetchone()
            if seat is None:
                raise BookingError("座位不存在", 404)
            conflict = self._conn.execute(
                """
                SELECT id FROM seat_reservations
                WHERE seat_id = ? AND date = ? AND status = 'active'
                  AND start_time < ? AND end_time > ?
                """,
                (seat_id, day.isoformat(), end_s, start_s),
            ).fetchone()
            if conflict is not None:
                raise BookingError("这个座位在该时段已被预约", 409)
            own_conflict = self._conn.execute(
                """
                SELECT id FROM seat_reservations
                WHERE user = ? AND date = ? AND status = 'active'
                  AND start_time < ? AND end_time > ?
                """,
                (owner, day.isoformat(), end_s, start_s),
            ).fetchone()
            if own_conflict is not None:
                raise BookingError("同一时段只能预约一个座位", 409)
            with self._conn:
                cursor = self._conn.execute(
                    """
                    INSERT INTO seat_reservations(
                        seat_id, date, start_time, end_time, user, status, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, 'active', ?)
                    """,
                    (
                        seat_id,
                        day.isoformat(),
                        start_s,
                        end_s,
                        owner,
                        now_sh().isoformat(timespec="seconds"),
                    ),
                )
                reservation_id = int(cursor.lastrowid)
            result = self._get_seat_reservation_locked(reservation_id)
            assert result is not None
            return result

    def cancel_seat_reservation(
        self, reservation_id: int, user: str | None = None
    ) -> dict[str, Any]:
        owner = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM seat_reservations WHERE id = ?", (reservation_id,)
            ).fetchone()
            if row is None or row["user"] != owner:
                raise BookingError("座位预约不存在", 404)
            if row["status"] != "active":
                raise BookingError("这个预约已经取消", 409)
            with self._conn:
                self._conn.execute(
                    "UPDATE seat_reservations SET status = 'cancelled' WHERE id = ?",
                    (reservation_id,),
                )
            result = self._get_seat_reservation_locked(reservation_id)
            assert result is not None
            return result

    # --------------------------------------------------------------- messages

    @staticmethod
    def _message_dict(row: sqlite3.Row, viewer: str) -> dict[str, Any]:
        return {
            "id": row["id"],
            "sender": row["sender"],
            "recipient": row["recipient"],
            "content": row["content"],
            "createdAt": row["created_at"],
            "readAt": row["read_at"],
            "mine": row["sender"] == viewer,
        }

    def get_public_user(self, username: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
                (username.strip().lower(),),
            ).fetchone()
        return self._user_dict(row) if row else None

    def search_users(
        self, query: str, exclude: str | None = None
    ) -> list[dict[str, Any]]:
        text = (query or "").strip().lower()
        if not text:
            return []
        viewer = (exclude or current_username() or "me").lower()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM users
                WHERE username <> ?
                  AND (instr(lower(username), ?) > 0 OR instr(lower(display_name), ?) > 0)
                ORDER BY username
                LIMIT 20
                """,
                (viewer, text, text),
            ).fetchall()
        return [self._user_dict(row) for row in rows]

    def list_conversations(self, user: str | None = None) -> dict[str, Any]:
        viewer = actor_or_legacy(user)
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM private_messages
                WHERE sender = ? OR recipient = ?
                ORDER BY id DESC
                """,
                (viewer, viewer),
            ).fetchall()
            unread_rows = self._conn.execute(
                """
                SELECT sender, COUNT(*) AS count FROM private_messages
                WHERE recipient = ? AND read_at IS NULL
                GROUP BY sender
                """,
                (viewer,),
            ).fetchall()
        unread_by_peer = {str(row["sender"]): int(row["count"]) for row in unread_rows}
        seen: set[str] = set()
        conversations: list[dict[str, Any]] = []
        for row in rows:
            peer_username = (
                str(row["recipient"]) if row["sender"] == viewer else str(row["sender"])
            )
            if peer_username in seen:
                continue
            seen.add(peer_username)
            peer = self.get_public_user(peer_username)
            if peer is None:
                continue
            conversations.append(
                {
                    "peer": peer,
                    "lastMessage": self._message_dict(row, viewer),
                    "unreadCount": unread_by_peer.get(peer_username, 0),
                }
            )
        return {
            "conversations": conversations,
            "unreadTotal": sum(unread_by_peer.values()),
        }

    def get_message_thread(
        self, peer_username: str, user: str | None = None
    ) -> dict[str, Any]:
        viewer = actor_or_legacy(user)
        peer = self.get_public_user(peer_username)
        if peer is None:
            raise BookingError("用户不存在", 404)
        if peer["username"] == viewer:
            raise BookingError("不能给自己发私信", 400)
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM private_messages
                WHERE (sender = ? AND recipient = ?)
                   OR (sender = ? AND recipient = ?)
                ORDER BY id ASC
                """,
                (viewer, peer["username"], peer["username"], viewer),
            ).fetchall()
        return {
            "peer": peer,
            "messages": [self._message_dict(row, viewer) for row in rows],
        }

    def send_private_message(
        self, peer_username: str, content: str, user: str | None = None
    ) -> dict[str, Any]:
        sender = actor_or_legacy(user)
        text = (content or "").strip()
        if not text:
            raise BookingError("私信内容不能为空", 400)
        if len(text) > 500:
            raise BookingError("私信内容最多 500 个字符", 400)
        peer = self.get_public_user(peer_username)
        if peer is None:
            raise BookingError("用户不存在", 404)
        if peer["username"] == sender:
            raise BookingError("不能给自己发私信", 400)
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO private_messages(sender, recipient, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    sender,
                    peer["username"],
                    text,
                    now_sh().isoformat(timespec="seconds"),
                ),
            )
            message_id = int(cursor.lastrowid)
            row = self._conn.execute(
                "SELECT * FROM private_messages WHERE id = ?", (message_id,)
            ).fetchone()
        assert row is not None
        return self._message_dict(row, sender)

    def mark_messages_read(
        self, peer_username: str, user: str | None = None
    ) -> int:
        viewer = actor_or_legacy(user)
        peer = self.get_public_user(peer_username)
        if peer is None:
            raise BookingError("用户不存在", 404)
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                UPDATE private_messages
                SET read_at = ?
                WHERE sender = ? AND recipient = ? AND read_at IS NULL
                """,
                (
                    now_sh().isoformat(timespec="seconds"),
                    peer["username"],
                    viewer,
                ),
            )
            return int(cursor.rowcount)

    def unread_message_count(self, user: str | None = None) -> int:
        viewer = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS count FROM private_messages
                WHERE recipient = ? AND read_at IS NULL
                """,
                (viewer,),
            ).fetchone()
        return int(row["count"]) if row else 0

    # --------------------------------------------------------------- campus mail

    def _mail_user(self, username: str) -> dict[str, Any]:
        if username == CAMPUS_MAIL_BOT:
            return {
                "id": 0,
                "username": CAMPUS_MAIL_BOT,
                "displayName": "校园邮箱小助手",
                "createdAt": "",
            }
        user = self.get_public_user(username)
        if user is not None:
            return user
        return {
            "id": 0,
            "username": username,
            "displayName": username,
            "createdAt": "",
        }

    def _email_dict(self, row: sqlite3.Row, viewer: str) -> dict[str, Any]:
        return {
            "id": row["id"],
            "sender": self._mail_user(row["sender"]),
            "recipient": self._mail_user(row["recipient"]),
            "subject": row["subject"],
            "body": row["body"],
            "createdAt": row["created_at"],
            "readAt": row["read_at"],
            "isRead": row["read_at"] is not None,
            "sentByMe": row["sender"] == viewer,
        }

    def _ensure_welcome_email_locked(self, viewer: str) -> None:
        if self.get_public_user(viewer) is None:
            return
        count = self._conn.execute(
            "SELECT COUNT(*) FROM campus_emails WHERE recipient = ?", (viewer,)
        ).fetchone()[0]
        if count:
            return
        body = (
            "你好，这里是校园邮箱小助手。\n\n"
            "这是你的站内校园邮箱：\n"
            "· 收件箱：查看同学发来的邮件\n"
            "· 已发送：保留你发出的邮件\n\n"
            "点击右上角“写邮件”，填写对方账号（或 账号@campus.local）即可发送。\n\n"
            "本邮箱是校园服务演示功能，不会向真实互联网邮箱发送邮件。"
        )
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO campus_emails(sender, recipient, subject, body, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    CAMPUS_MAIL_BOT,
                    viewer,
                    "欢迎使用校园邮箱",
                    body,
                    now_sh().isoformat(timespec="seconds"),
                ),
            )

    def get_mailbox(self, user: str | None = None) -> dict[str, Any]:
        viewer = actor_or_legacy(user)
        with self._lock:
            self._ensure_welcome_email_locked(viewer)
            rows = self._conn.execute(
                "SELECT * FROM campus_emails ORDER BY created_at DESC, id DESC"
            ).fetchall()
        inbox = [
            self._email_dict(row, viewer)
            for row in rows
            if row["recipient"] == viewer and not row["recipient_deleted"]
        ]
        sent = [
            self._email_dict(row, viewer)
            for row in rows
            if row["sender"] == viewer and not row["sender_deleted"]
        ]
        unread = sum(
            1
            for row in rows
            if row["recipient"] == viewer
            and not row["recipient_deleted"]
            and row["read_at"] is None
        )
        return {"inbox": inbox, "sent": sent, "unread": unread}

    def get_email(self, email_id: int, user: str | None = None) -> dict[str, Any]:
        viewer = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM campus_emails WHERE id = ?", (email_id,)
            ).fetchone()
            if row is None:
                raise BookingError("邮件不存在", 404)
            can_read = (
                row["recipient"] == viewer and not row["recipient_deleted"]
            ) or (row["sender"] == viewer and not row["sender_deleted"])
            if not can_read:
                raise BookingError("邮件不存在", 404)
            if row["recipient"] == viewer and row["read_at"] is None:
                with self._conn:
                    self._conn.execute(
                        "UPDATE campus_emails SET read_at = ? WHERE id = ?",
                        (now_sh().isoformat(timespec="seconds"), email_id),
                    )
                row = self._conn.execute(
                    "SELECT * FROM campus_emails WHERE id = ?", (email_id,)
                ).fetchone()
        assert row is not None
        return self._email_dict(row, viewer)

    def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        user: str | None = None,
    ) -> dict[str, Any]:
        viewer = actor_or_legacy(user)
        recipient_input = (to or "").strip().lower()
        cleaned_subject = (subject or "").strip()
        cleaned_body = (body or "").strip()
        if not recipient_input:
            raise BookingError("请填写收件人", 400)
        if not cleaned_subject:
            raise BookingError("请填写邮件主题", 400)
        if len(cleaned_subject) > 120:
            raise BookingError("邮件主题最多 120 个字符", 400)
        if not cleaned_body:
            raise BookingError("请填写邮件正文", 400)
        if len(cleaned_body) > 3000:
            raise BookingError("邮件正文最多 3000 个字符", 400)
        if "@" in recipient_input:
            local, _, domain = recipient_input.partition("@")
            if domain != CAMPUS_MAIL_DOMAIN:
                raise BookingError(
                    f"只支持发送给 @{CAMPUS_MAIL_DOMAIN} 的校园邮箱", 400
                )
            recipient_username = local.strip()
        else:
            recipient_username = recipient_input
        recipient = self.get_public_user(recipient_username)
        if recipient is None:
            raise BookingError("收件人不存在，请检查账号或邮箱地址", 404)
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO campus_emails(sender, recipient, subject, body, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    viewer,
                    recipient["username"],
                    cleaned_subject,
                    cleaned_body,
                    now_sh().isoformat(timespec="seconds"),
                ),
            )
            email_id = int(cursor.lastrowid)
            row = self._conn.execute(
                "SELECT * FROM campus_emails WHERE id = ?", (email_id,)
            ).fetchone()
        assert row is not None
        return self._email_dict(row, viewer)

    def delete_email(self, email_id: int, user: str | None = None) -> dict[str, Any]:
        viewer = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM campus_emails WHERE id = ?", (email_id,)
            ).fetchone()
            if row is None:
                raise BookingError("邮件不存在", 404)
            as_recipient = row["recipient"] == viewer and not row["recipient_deleted"]
            as_sender = row["sender"] == viewer and not row["sender_deleted"]
            if not (as_recipient or as_sender):
                raise BookingError("邮件不存在", 404)
            with self._conn:
                if as_recipient:
                    self._conn.execute(
                        "UPDATE campus_emails SET recipient_deleted = 1 WHERE id = ?",
                        (email_id,),
                    )
                if as_sender:
                    self._conn.execute(
                        "UPDATE campus_emails SET sender_deleted = 1 WHERE id = ?",
                        (email_id,),
                    )
        return {"deleted": True, "id": email_id}

    def unread_email_count(self, user: str | None = None) -> int:
        viewer = actor_or_legacy(user)
        with self._lock:
            row = self._conn.execute(
                """
                SELECT COUNT(*) AS count FROM campus_emails
                WHERE recipient = ? AND recipient_deleted = 0 AND read_at IS NULL
                """,
                (viewer,),
            ).fetchone()
        return int(row["count"]) if row else 0

    def list_accounts(self) -> list[dict[str, Any]]:
        """Administrator view of every registered account and its activity counts."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT
                    u.id,
                    u.username,
                    u.display_name,
                    u.initial_password,
                    u.created_at,
                    (SELECT COUNT(*) FROM bookings b WHERE b.requester = u.username) AS booking_count,
                    (SELECT COUNT(*) FROM repairs r WHERE r.reporter = u.username) AS repair_count,
                    (SELECT COUNT(*) FROM loans l WHERE l.user = u.username) AS loan_count,
                    (SELECT COUNT(*) FROM private_messages m
                        WHERE m.sender = u.username OR m.recipient = u.username) AS message_count,
                    (SELECT COUNT(*) FROM campus_emails e
                        WHERE e.sender = u.username OR e.recipient = u.username) AS email_count
                FROM users u
                ORDER BY u.id DESC
                """
            ).fetchall()
        return [
            {
                "id": int(row["id"]),
                "username": row["username"],
                "displayName": row["display_name"],
                "password": row["initial_password"],
                "emailAddress": f"{row['username']}@campus.local",
                "createdAt": row["created_at"],
                "bookingCount": int(row["booking_count"]),
                "repairCount": int(row["repair_count"]),
                "loanCount": int(row["loan_count"]),
                "messageCount": int(row["message_count"]),
                "emailCount": int(row["email_count"]),
            }
            for row in rows
        ]

    # ----------------------------------------------------------------- accounts

    @staticmethod
    def _user_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "username": row["username"],
            "displayName": row["display_name"],
            "createdAt": row["created_at"],
        }

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE username = ? COLLATE NOCASE",
                (username.strip().lower(),),
            ).fetchone()
        if row is None:
            return None
        result = self._user_dict(row)
        result["passwordHash"] = row["password_hash"]
        return result

    def create_user(
        self,
        username: str,
        display_name: str,
        password_hash: str,
        initial_password: str | None = None,
    ) -> dict[str, Any]:
        normalized = username.strip().lower()
        with self._lock, self._conn:
            try:
                cursor = self._conn.execute(
                    """
                    INSERT INTO users(
                        username, display_name, password_hash, initial_password, created_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        normalized,
                        display_name,
                        password_hash,
                        initial_password,
                        now_sh().isoformat(timespec="seconds"),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise BookingError("该账号已注册，请直接登录", 409) from exc
            user_id = int(cursor.lastrowid)
        row = self._conn.execute(
            "SELECT * FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        return self._user_dict(row)

    def create_auth_token(
        self, token_hash: str, user_id: int, expires_at: str
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM auth_tokens WHERE expires_at <= ?",
                (now_sh().isoformat(timespec="seconds"),),
            )
            self._conn.execute(
                """
                INSERT INTO auth_tokens(token_hash, user_id, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    token_hash,
                    user_id,
                    now_sh().isoformat(timespec="seconds"),
                    expires_at,
                ),
            )

    def get_user_by_token(self, token_hash: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT u.*, t.expires_at AS token_expires_at
                FROM auth_tokens t
                JOIN users u ON u.id = t.user_id
                WHERE t.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            try:
                expires_at = datetime.fromisoformat(row["token_expires_at"])
            except (TypeError, ValueError):
                expires_at = None
            if expires_at is None or expires_at <= now_sh():
                with self._conn:
                    self._conn.execute(
                        "DELETE FROM auth_tokens WHERE token_hash = ?", (token_hash,)
                    )
                return None
            return self._user_dict(row)

    def delete_auth_token(self, token_hash: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM auth_tokens WHERE token_hash = ?", (token_hash,)
            )

    # ----------------------------------------------------------------- sessions

    def get_session_owner(self, session_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT owner FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        return str(row["owner"]) if row else None

    def get_session(self, session_id: str) -> list[dict[str, str]]:
        viewer = current_username()
        with self._lock:
            row = self._conn.execute(
                "SELECT messages, owner FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        if not row:
            return []
        if viewer is not None and row["owner"] != viewer:
            return []
        try:
            messages = json.loads(row["messages"])
        except (TypeError, ValueError):
            return []
        return messages if isinstance(messages, list) else []

    def save_session(self, session_id: str, messages: list[dict[str, Any]]) -> None:
        trimmed = messages[-16:]
        owner = current_username() or "me"
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO sessions(session_id, messages, updated_at, owner)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    messages = excluded.messages,
                    updated_at = excluded.updated_at
                WHERE sessions.owner = excluded.owner
                """,
                (
                    session_id,
                    json.dumps(trimmed, ensure_ascii=False),
                    now_sh().isoformat(timespec="seconds"),
                    owner,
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
            viewer = current_username()
            if viewer is not None:
                session = self._conn.execute(
                    "SELECT owner FROM sessions WHERE session_id = ?", (session_id,)
                ).fetchone()
                if session is None or session["owner"] != viewer:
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
