from __future__ import annotations

from app.roommatch import match_rooms_in_text

ROOMS = [
    {"id": 1, "name": "恕园1-101", "building": "恕园1号楼", "roomNo": "101", "equipment": ["多媒体"]},
    {"id": 2, "name": "恕园1-102", "building": "恕园1号楼", "roomNo": "102", "equipment": ["多媒体"]},
    {"id": 3, "name": "恕园2-101", "building": "恕园2号楼", "roomNo": "101", "equipment": ["多媒体"]},
    {"id": 11, "name": "实验楼-301", "building": "实验楼", "roomNo": "301", "equipment": ["机房"]},
    {"id": 13, "name": "报告厅A", "building": "行政楼", "roomNo": "A", "equipment": ["音响"]},
    {"id": 14, "name": "图书馆-B201", "building": "图书馆", "roomNo": "B201", "equipment": ["小组研讨"]},
]


def _ids(text: str) -> set[int]:
    return {int(room["id"]) for room in match_rooms_in_text(ROOMS, text)}


def test_full_name_variants_resolve_to_one_room() -> None:
    for text in ("恕园1-101", "恕园1号楼101", "恕园1号楼 101", "恕园1101", "预约恕园1号楼101教室"):
        assert _ids(text) == {1}, text
    assert _ids("实验楼301教室") == {11}
    assert _ids("图书馆B201") == {14}
    assert _ids("行政楼A") == {13}
    assert _ids("报告厅A") == {13}


def test_bare_room_number_falls_back_and_can_be_ambiguous() -> None:
    assert _ids("301教室") == {11}
    assert _ids("101教室") == {1, 3}


def test_unrelated_text_matches_nothing() -> None:
    assert _ids("帮我预约明天14:00到15:00的教室") == set()
    assert _ids("现在有哪些教室是空的") == set()
