"""Shared, deterministic matching of room names written in many different ways.

Users and small models write the same room as "恕园1-101", "恕园1号楼101",
"恕园1号楼 101" or just "301教室".  This module keeps that resolution in one
place so the search tool, booking tool and agent fallbacks agree.
"""

from __future__ import annotations

import re
from typing import Any

_ROOM_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])([0-9]{2,4}|[A-Za-z][0-9]{2,4})(?![0-9])")
_COMPACT_RE = re.compile(r"[\s\-_—–·,，。]+")


def _compact(text: str) -> str:
    value = (text or "").lower()
    value = value.replace("号楼", "")
    value = _COMPACT_RE.sub("", value)
    return value


def _room_no(room: dict[str, Any]) -> str:
    return str(room.get("roomNo") or room.get("room_no") or "")


def room_aliases(room: dict[str, Any]) -> list[str]:
    """Return compact aliases for a room, without a bare room number."""
    building = str(room.get("building") or "")
    room_no = _room_no(room)
    name = str(room.get("name") or "")
    candidates = {
        name,
        f"{building}{room_no}",
        f"{building}-{room_no}",
        f"{building} {room_no}",
        f"{building.replace('号楼', '')}{room_no}",
    }
    aliases = [_compact(item) for item in candidates]
    return [alias for alias in aliases if alias]


def match_rooms_in_text(rooms: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    """Return the rooms whose full name is mentioned in ``text``.

    Full-name matching runs first so that "恕园1号楼101" resolves to exactly one
    room, not every room whose number contains "101".  A bare number such as
    "301教室" only falls back to room-number matching when no full name matched;
    that may return several rooms and callers should treat it as ambiguous.
    """
    text = (text or "").strip()
    if not text or not rooms:
        return []

    compact_text = _compact(text)
    matched = [
        room
        for room in rooms
        if any(alias in compact_text for alias in room_aliases(room))
    ]
    if matched:
        return matched

    tokens = {token.upper() for token in _ROOM_NUMBER_RE.findall(text)}
    if tokens:
        matched = [room for room in rooms if _room_no(room).upper() in tokens]
        if matched:
            return matched

    for keyword in ("报告厅", "研讨室", "机房", "图书馆", "行政楼"):
        if keyword in text:
            keyword_matches = [
                room
                for room in rooms
                if keyword in str(room.get("name") or "")
                or keyword in str(room.get("building") or "")
                or any(keyword in str(item) for item in (room.get("equipment") or []))
            ]
            if keyword_matches:
                return keyword_matches
    return []
