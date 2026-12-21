from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.timeutil import WEEKDAY_CN, today_sh


@pytest.fixture(scope="module")
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def _future_date(days: int) -> str:
    return (today_sh() + timedelta(days=days)).isoformat()


def test_health_and_services(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["ollama"]["mode"] == "fallback"
    assert payload["ollama"]["model"] == "qwen2.5:3b"

    services = client.get("/api/services")
    assert services.status_code == 200
    ids = {service["id"] for service in services.json()["services"]}
    assert {"classroom_booking", "my_bookings", "timetable"} <= ids


def test_availability_booking_conflict_and_cancel(client: TestClient) -> None:
    date = _future_date(2)
    availability = client.get("/api/classrooms/availability", params={"date": date})
    assert availability.status_code == 200
    data = availability.json()
    assert data["date"] == date
    assert len(data["classrooms"]) == 14
    assert len(data["slots"]) == 5

    room = data["classrooms"][0]
    slot = next(item for item in room["slots"] if item["available"])
    booking_payload = {
        "classroomId": room["id"],
        "date": date,
        "startTime": slot["start"],
        "endTime": slot["end"],
        "purpose": "单元测试",
    }

    created = client.post("/api/bookings", json=booking_payload)
    assert created.status_code == 201, created.text
    booking = created.json()["booking"]
    assert booking["status"] == "active"
    assert booking["classroomId"] == room["id"]

    conflict = client.post("/api/bookings", json=booking_payload)
    assert conflict.status_code == 409
    assert "已被预约" in conflict.json()["detail"]

    refreshed = client.get("/api/classrooms/availability", params={"date": date}).json()
    refreshed_room = next(item for item in refreshed["classrooms"] if item["id"] == room["id"])
    refreshed_slot = next(
        item
        for item in refreshed_room["slots"]
        if item["start"] == slot["start"] and item["end"] == slot["end"]
    )
    assert refreshed_slot["available"] is False

    listed = client.get("/api/bookings").json()["bookings"]
    assert any(item["id"] == booking["id"] for item in listed)

    cancelled = client.delete(f"/api/bookings/{booking['id']}")
    assert cancelled.status_code == 200
    assert cancelled.json()["booking"]["status"] == "cancelled"

    missing = client.delete(f"/api/bookings/{booking['id']}")
    assert missing.status_code == 404


def test_timetable_week(client: TestClient) -> None:
    response = client.get("/api/timetable/week")
    assert response.status_code == 200
    data = response.json()
    assert len(data["days"]) == 7
    assert any(day["courses"] for day in data["days"])
    first_course = next(course for day in data["days"] for course in day["courses"])
    assert {"name", "teacher", "location", "startTime", "endTime"} <= set(first_course)


def test_validation_errors_are_friendly(client: TestClient) -> None:
    date = _future_date(3)
    response = client.post(
        "/api/bookings",
        json={
            "classroomId": 1,
            "date": date,
            "startTime": "10:00",
            "endTime": "09:00",
            "purpose": "测试",
        },
    )
    assert response.status_code == 400
    assert "结束时间" in response.json()["detail"]

    bad_date = client.get("/api/classrooms/availability", params={"date": "not-a-date"})
    assert bad_date.status_code == 400


def test_agent_fallback_timetable_booking_and_cancel(client: TestClient) -> None:
    session_id = "pytest-session-1"

    timetable = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "我下周一有什么课？"},
    )
    assert timetable.status_code == 200, timetable.text
    timetable_data = timetable.json()
    assert timetable_data["mode"] == "fallback"
    assert timetable_data["reply"]
    assert timetable_data["pendingAction"] is None
    assert timetable_data["sessionId"] == session_id
    assert timetable_data["link"]["target"] == "timetable"

    booking_chat = client.post(
        "/api/agent/chat",
        json={
            "sessionId": session_id,
            "message": "帮我预约明天的301教室，下午2点到4点",
        },
    )
    assert booking_chat.status_code == 200, booking_chat.text
    booking_data = booking_chat.json()
    assert booking_data["mode"] == "fallback"
    assert booking_data["pendingAction"] is not None
    action = booking_data["pendingAction"]
    assert action["type"] == "book"
    assert action["confirmLabel"] == "确认预定"
    assert "实验楼-301" in action["summary"]
    assert booking_data["link"] is None

    confirmed = client.post(
        "/api/agent/confirm",
        json={"sessionId": session_id, "actionId": action["id"], "approved": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_data = confirmed.json()
    assert confirmed_data["status"] == "confirmed"
    booking = confirmed_data["booking"]
    assert booking["status"] == "active"
    assert confirmed_data["link"]["target"] == "my_bookings"
    booking_id = booking["id"]

    listed = client.get("/api/bookings").json()["bookings"]
    assert any(item["id"] == booking_id for item in listed)

    view_chat = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "看看我的预约"},
    )
    assert view_chat.status_code == 200
    assert f"#{booking_id}" in view_chat.json()["reply"]
    assert view_chat.json()["link"]["target"] == "my_bookings"

    cancel_chat = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": f"取消预约 #{booking_id}"},
    )
    assert cancel_chat.status_code == 200, cancel_chat.text
    cancel_data = cancel_chat.json()
    assert cancel_data["pendingAction"] is not None
    assert cancel_data["pendingAction"]["type"] == "cancel"
    assert cancel_data["link"] is None

    cancelled = client.post(
        "/api/agent/confirm",
        json={"sessionId": session_id, "actionId": cancel_data["pendingAction"]["id"], "approved": True},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "confirmed"
    assert cancelled.json()["booking"]["status"] == "cancelled"
    assert cancelled.json()["link"]["target"] == "my_bookings"


def test_agent_enforces_explicit_room_from_user_text(client: TestClient) -> None:
    """If the model prepared a different room, the server must correct it deterministically."""
    from app.main import agent
    from app.toolbox import action_to_card

    date = _future_date(4)
    session_id = "pytest-room-guard"
    wrong_result, _, wrong_action = agent.toolbox.execute(
        "book_classroom",
        {
            "classroom_id": 3,  # 恕园1-201
            "date": date,
            "start_time": "14:00",
            "end_time": "16:00",
            "purpose": "测试",
        },
        session_id,
    )
    assert "error" not in wrong_result
    assert wrong_action is not None
    assert wrong_action["payload"]["classroom_name"] == "恕园1-201"

    events: list[dict] = []
    card, reply, warning = agent._enforce_explicit_intent(
        session_id,
        f"帮我预约{date}的301教室",
        action_to_card(wrong_action),
        events,
    )
    assert card is not None
    assert "实验楼-301" in card["summary"]
    assert reply and "实验楼-301" in reply
    assert warning
    assert agent.db.get_action(wrong_action["id"])["status"] == "superseded"
    assert agent.db.get_action(card["id"])["status"] == "pending"


def test_agent_confirm_rejected_and_replayed(client: TestClient) -> None:
    session_id = "pytest-session-2"
    chat = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "帮我预约后天14:00到16:00的图书馆-B201"},
    )
    assert chat.status_code == 200, chat.text
    action = chat.json()["pendingAction"]
    assert action is not None

    rejected = client.post(
        "/api/agent/confirm",
        json={"sessionId": session_id, "actionId": action["id"], "approved": False},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "cancelled"

    replay = client.post(
        "/api/agent/confirm",
        json={"sessionId": session_id, "actionId": action["id"], "approved": True},
    )
    assert replay.status_code == 409


def test_search_filter_and_contextual_card(client: TestClient) -> None:
    from app.main import agent

    date = _future_date(6)
    session_id = "pytest-search-context-card"
    result, event, _ = agent.toolbox.execute(
        "search_classrooms",
        {
            "date": date,
            "start_time": "08:00",
            "end_time": "09:40",
            "building": "恕园1号楼101",
        },
        session_id,
    )
    assert "error" not in result, result
    assert [room["name"] for room in result["classrooms"]] == ["恕园1-101"]
    assert agent.db.get_search_context(session_id)["date"] == date

    events = [event]
    # Merely mentioning a room is not enough to create a booking card.
    no_intent = agent._complete_booking_from_context(
        session_id,
        "恕园1号楼101",
        ["现在有哪些教室是空的"],
        events,
    )
    assert no_intent is None

    outcome = agent._complete_booking_from_context(
        session_id,
        "恕园1号楼101",
        ["帮我预约明天的教室"],
        events,
    )
    assert outcome is not None
    reply, card, warning = outcome
    assert card is not None
    assert "恕园1-101" in card["summary"]
    assert reply and "卡片" in reply
    assert warning
    assert agent.db.get_search_context(session_id) is None


def test_ordinal_follow_up_creates_card_in_fallback_chat(client: TestClient) -> None:
    date = _future_date(7)
    session_id = "pytest-ordinal-context"
    first = client.post(
        "/api/agent/chat",
        json={
            "sessionId": session_id,
            "message": f"查{date} 10:10到11:50的空闲教室",
        },
    )
    assert first.status_code == 200, first.text
    assert first.json()["pendingAction"] is None

    second = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "帮我预约1"},
    )
    assert second.status_code == 200, second.text
    data = second.json()
    assert data["pendingAction"] is not None
    assert data["pendingAction"]["type"] == "book"
    assert data["mode"] == "fallback"


def test_context_card_handles_room_name_typo_via_assistant_reply(client: TestClient) -> None:
    from app.main import agent

    date = _future_date(8)
    session_id = "pytest-typo-context"
    result, _, _ = agent.toolbox.execute(
        "search_classrooms",
        {
            "date": date,
            "start_time": "08:00",
            "end_time": "09:40",
            "building": "恕园1号楼101",
        },
        session_id,
    )
    assert "error" not in result
    events: list[dict] = []
    outcome = agent._complete_booking_from_context(
        session_id,
        "恕苑园1号楼101",  # typo, matching the reported conversation
        ["帮我预约明天的教室"],
        events,
        assistant_reply=(
            "以下是恕园1号楼101教室在明天08:00-09:40时间段内的状态：\n\n"
            "1. 空闲\n\n"
            "请在下方卡片中确认你的预约。"
        ),
    )
    assert outcome is not None
    reply, card, warning = outcome
    assert card is not None
    assert "恕园1-101" in card["summary"]
    # The deterministic reply may mention a card now because a card really exists.
    assert warning and "卡片" in reply
    assert agent.db.get_search_context(session_id) is None


def test_day_listing_tool_returns_rooms_without_time(client: TestClient) -> None:
    from app.main import agent

    date = _future_date(9)
    session_id = "pytest-day-listing-tool"
    # Start with an older time-specific context to verify that a day-level listing clears it.
    agent.toolbox.execute(
        "search_classrooms",
        {"date": date, "start_time": "08:00", "end_time": "09:40"},
        session_id,
    )
    assert agent.db.get_search_context(session_id) is not None

    result, event, action = agent.toolbox.execute(
        "list_day_classrooms", {"date": date}, session_id
    )
    assert "error" not in result, result
    assert action is None
    assert event["name"] == "list_day_classrooms"
    assert result["count"] == 14
    assert result["matched_total"] == 14
    first = result["classrooms"][0]
    assert first["available_slots"] and first["name"] == "恕园1-101"
    assert agent.db.get_search_context(session_id) is None

    filtered, _, _ = agent.toolbox.execute(
        "list_day_classrooms", {"date": date, "building": "恕园1号楼"}, session_id
    )
    assert filtered["classrooms"]
    assert all(room["building"] == "恕园1号楼" for room in filtered["classrooms"])


def test_day_listing_query_does_not_ask_for_time(client: TestClient) -> None:
    session_id = "pytest-day-listing-chat"
    response = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "明天有哪些教室可以预约"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["pendingAction"] is None
    assert data["mode"] == "fallback"
    assert "可以预约的教室" in data["reply"]
    assert "恕园1-101" in data["reply"]
    assert any(event["name"] == "list_day_classrooms" for event in data["events"])
    assert data["link"]["target"] == "classroom_booking"
    assert "请提供具体的预约时间段" not in data["reply"]


def test_day_listing_intent_helpers(client: TestClient) -> None:
    from app.agent import _has_booking_intent, _looks_like_day_listing_query

    for text in ("说明天有哪些教室可以预约", "明天有哪些教室", "明天有空教室吗"):
        assert _looks_like_day_listing_query(text), text
    for text in (
        "明天下午有哪些教室",
        "帮我预约明天14:00到15:00的301教室",
        "明天有哪些课",
    ):
        assert not _looks_like_day_listing_query(text), text
    assert not _has_booking_intent("明天有哪些教室可以预约")
    assert _has_booking_intent("帮我预约明天14:00到15:00的301教室")


def test_day_listing_direct_response(client: TestClient) -> None:
    from app.main import agent

    session_id = "pytest-day-listing-direct"
    response = agent._day_listing_response(session_id, "明天有哪些教室可以预约")
    assert response is not None
    assert response["mode"] == "model"
    assert response["pendingAction"] is None
    assert "可以预约的教室" in response["reply"]
    assert any(event["name"] == "list_day_classrooms" for event in response["events"])


def test_booking_without_time_asks_for_time_instead_of_inventing(client: TestClient) -> None:
    from app.main import agent

    session_id = "pytest-missing-time"
    response = agent._booking_missing_info_response(
        session_id,
        "帮我预约恕园1-101",
        ["明天有哪些教室可以预约"],
    )
    assert response is not None
    assert response["pendingAction"] is None
    assert "恕园1-101" in response["reply"]
    assert "时间段" in response["reply"]
    assert response["events"] == []

    # Complete date/time in the current message is left to the normal booking flow.
    assert (
        agent._booking_missing_info_response(
            session_id,
            "帮我预约明天14:00到15:00的恕园1-101",
            [],
        )
        is None
    )
    # A time explicitly given by the user in the previous turn also counts.
    assert (
        agent._booking_missing_info_response(
            session_id,
            "帮我预约1",
            ["查明天14:00到15:00的空闲教室"],
        )
        is None
    )


def test_booking_followup_with_only_the_time_creates_card(client: TestClient) -> None:
    from app.main import agent
    from app.agent import _has_booking_intent

    date = _future_date(10)
    session_id = "pytest-booking-followup"
    response = agent._booking_followup_response(
        session_id,
        "14:00到15:00",
        [f"帮我预约{date}的教室", "恕园1-101"],
    )
    assert response is not None, response
    action = response["pendingAction"]
    assert action is not None
    assert action["type"] == "book"
    assert "恕园1-101" in action["summary"]
    stored = agent.db.get_action(action["id"])
    assert stored is not None
    assert stored["payload"]["date"] == date
    assert stored["payload"]["start_time"] == "14:00"
    assert stored["payload"]["end_time"] == "15:00"

    # An actual availability query must not be intercepted as a booking follow-up.
    assert not _has_booking_intent("明天14:00到15:00有哪些空闲教室")
    assert (
        agent._booking_followup_response(
            "pytest-booking-followup-query",
            "明天14:00到15:00有哪些空闲教室",
            ["帮我预约明天的教室"],
        )
        is None
    )


def test_booking_view_queries_do_not_trigger_a_new_booking(client: TestClient) -> None:
    from app.agent import (
        _has_booking_intent,
        _looks_like_cancel_booking_command,
        _looks_like_day_listing_query,
        _looks_like_view_bookings_query,
    )

    for text in (
        "我预约了哪些教室",
        "算我预约了哪些教室",
        "看看我的预约",
        "预约记录",
        "我预约的教室有哪些",
    ):
        assert _looks_like_view_bookings_query(text), text
        assert not _has_booking_intent(text), text
        assert not _looks_like_day_listing_query(text), text

    assert _looks_like_cancel_booking_command("取消预约 #2")
    assert _looks_like_cancel_booking_command("删除预约 #2")
    assert _looks_like_cancel_booking_command("删除我的预约")
    assert not _looks_like_cancel_booking_command("怎么取消预约")
    assert not _looks_like_cancel_booking_command("可以取消预约吗")
    assert not _looks_like_view_bookings_query("取消我的预约")

    assert _looks_like_day_listing_query("明天有哪些教室可以预约")
    assert _looks_like_day_listing_query("明天有哪些教室")


def test_booking_management_view_does_not_book_again(client: TestClient) -> None:
    """Regression: a stale search context plus '我预约了哪些教室' must not retry booking."""
    from app.main import agent

    date = _future_date(12)
    booking = agent.db.create_booking(11, date, "08:00", "09:40", "pytest-view")
    session_id = "pytest-view-fast"
    try:
        agent.toolbox.execute(
            "search_classrooms",
            {"date": date, "start_time": "08:00", "end_time": "09:40"},
            session_id,
        )
        assert agent.db.get_search_context(session_id) is not None

        response = agent._booking_management_response(session_id, "我预约了哪些教室")
        assert response is not None
        assert response["pendingAction"] is None
        assert "实验楼-301" in response["reply"]
        assert all(event["name"] != "book_classroom" for event in response["events"])
        assert any(event["name"] == "list_bookings" for event in response["events"])
        assert "没能生成确认卡片" not in response["reply"]
    finally:
        agent.db.cancel_booking(booking["id"])


def test_agent_add_view_delete_booking_flow(client: TestClient) -> None:
    date = _future_date(13)
    session_id = "pytest-crud-flow"

    add = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": f"帮我预约{date} 09:00到10:00的实验楼-302"},
    )
    assert add.status_code == 200, add.text
    data = add.json()
    assert data["pendingAction"] is not None
    assert data["pendingAction"]["type"] == "book"
    booking_id = client.post(
        "/api/agent/confirm",
        json={
            "sessionId": session_id,
            "actionId": data["pendingAction"]["id"],
            "approved": True,
        },
    ).json()["booking"]["id"]

    view = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "我预约了哪些教室"},
    )
    assert view.status_code == 200, view.text
    view_data = view.json()
    assert view_data["pendingAction"] is None
    assert "实验楼-302" in view_data["reply"]
    assert f"#{booking_id}" in view_data["reply"]
    assert any(event["name"] == "list_bookings" for event in view_data["events"])

    delete = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": f"删除预约 #{booking_id}"},
    )
    assert delete.status_code == 200, delete.text
    delete_data = delete.json()
    assert delete_data["pendingAction"] is not None
    assert delete_data["pendingAction"]["type"] == "cancel"
    cancelled = client.post(
        "/api/agent/confirm",
        json={
            "sessionId": session_id,
            "actionId": delete_data["pendingAction"]["id"],
            "approved": True,
        },
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["booking"]["status"] == "cancelled"

    after = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "我预约了哪些教室"},
    )
    assert after.status_code == 200, after.text
    assert "实验楼-302" not in after.json()["reply"]


def test_repair_options_service_and_api_create(client: TestClient) -> None:
    services = client.get("/api/services").json()["services"]
    repair_service = next(service for service in services if service["id"] == "repair")
    assert repair_service["enabled"] is True

    options = client.get("/api/repair-options").json()["options"]
    ids = {option["id"] for option in options}
    assert {
        "plumbing",
        "electrical",
        "air_conditioning",
        "doors_windows",
        "furniture",
        "restroom",
        "walls",
        "other",
    } <= ids
    other = next(option for option in options if option["id"] == "other")
    assert other["label"] == "其他"
    assert other["requiresDescription"] is True

    created = client.post(
        "/api/repairs",
        json={
            "optionId": "plumbing",
            "location": "恕园2号楼202",
            "description": "水龙头一直滴水",
        },
    )
    assert created.status_code == 201, created.text
    repair = created.json()["repair"]
    assert repair["optionLabel"] == "水龙头/水管漏水"
    assert repair["status"] == "submitted"
    assert repair["statusLabel"] == "已提交"

    missing_description = client.post(
        "/api/repairs",
        json={"optionId": "other", "location": "图书馆B201", "description": ""},
    )
    assert missing_description.status_code == 400
    assert "其他" in missing_description.json()["detail"]

    unknown = client.post(
        "/api/repairs",
        json={"optionId": "not-a-repair", "location": "图书馆B201"},
    )
    assert unknown.status_code == 400

    listed = client.get("/api/repairs").json()["repairs"]
    assert any(item["id"] == repair["id"] for item in listed)


def test_agent_repair_options_submit_records_and_links(client: TestClient) -> None:
    session_id = "pytest-repair-agent"

    options = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "报修有哪些项目"},
    )
    assert options.status_code == 200, options.text
    option_data = options.json()
    assert option_data["pendingAction"] is None
    assert "水龙头/水管漏水" in option_data["reply"]
    assert "其他" in option_data["reply"]
    assert any(event["name"] == "list_repair_options" for event in option_data["events"])
    assert option_data["link"]["target"] == "repair"

    submit = client.post(
        "/api/agent/chat",
        json={
            "sessionId": session_id,
            "message": "帮我报修水龙头漏水，地点：恕园1号楼101",
        },
    )
    assert submit.status_code == 200, submit.text
    submit_data = submit.json()
    action = submit_data["pendingAction"]
    assert action is not None
    assert action["type"] == "repair"
    assert "水龙头/水管漏水" in action["summary"]
    assert "恕园1号楼101" in action["summary"]
    assert submit_data["link"] is None

    confirmed = client.post(
        "/api/agent/confirm",
        json={"sessionId": session_id, "actionId": action["id"], "approved": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_data = confirmed.json()
    assert confirmed_data["status"] == "confirmed"
    assert confirmed_data["actionType"] == "repair"
    assert confirmed_data["booking"] is None
    assert confirmed_data["repair"]["optionLabel"] == "水龙头/水管漏水"
    assert confirmed_data["link"]["target"] == "repair_records"
    repair_id = confirmed_data["repair"]["id"]

    records = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "我的报修记录"},
    )
    assert records.status_code == 200, records.text
    records_data = records.json()
    assert records_data["pendingAction"] is None
    assert f"#{repair_id}" in records_data["reply"]
    assert "恕园1号楼101" in records_data["reply"]
    assert any(event["name"] == "list_repairs" for event in records_data["events"])
    assert records_data["link"]["target"] == "repair_records"


def test_agent_repair_other_requires_description(client: TestClient) -> None:
    session_id = "pytest-repair-other"
    missing = client.post(
        "/api/agent/chat",
        json={
            "sessionId": session_id,
            "message": "我要报修其他问题，地点：图书馆B201",
        },
    )
    assert missing.status_code == 200, missing.text
    missing_data = missing.json()
    assert missing_data["pendingAction"] is None
    assert "问题描述" in missing_data["reply"]

    provided = client.post(
        "/api/agent/chat",
        json={
            "sessionId": session_id,
            "message": "我要报修其他问题：门禁失灵，地点：图书馆B201",
        },
    )
    assert provided.status_code == 200, provided.text
    provided_data = provided.json()
    action = provided_data["pendingAction"]
    assert action is not None
    assert action["type"] == "repair"
    assert "其他" in action["summary"]
    assert "门禁失灵" in action["summary"]


def test_agent_repair_followup_location_creates_card(client: TestClient) -> None:
    session_id = "pytest-repair-followup"
    first = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "我要报修水龙头漏水"},
    )
    assert first.status_code == 200, first.text
    assert first.json()["pendingAction"] is None
    assert "报修地点" in first.json()["reply"]

    second = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "地点是恕园2号楼202"},
    )
    assert second.status_code == 200, second.text
    action = second.json()["pendingAction"]
    assert action is not None
    assert action["type"] == "repair"
    assert "水龙头/水管漏水" in action["summary"]
    assert "恕园2号楼202" in action["summary"]


def test_agent_current_time_query(client: TestClient) -> None:
    response = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-time-query", "message": "现在几点了"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["pendingAction"] is None
    assert "北京时间" in data["reply"]
    assert any(event["name"] == "get_current_time" for event in data["events"])
    assert data["link"] is None

    result, event, action = __import__("app.main", fromlist=["agent"]).agent.toolbox.execute(
        "get_current_time", {}, "pytest-time-tool"
    )
    assert "error" not in result
    assert result["timezone"] == "Asia/Shanghai"
    assert result["weekday"]
    tomorrow = date.fromisoformat(_future_date(1))
    assert result["tomorrow"]["date"] == tomorrow.isoformat()
    assert result["tomorrow"]["weekday"] == WEEKDAY_CN[tomorrow.weekday()]
    assert len(result["upcoming"]) == 7
    assert event["name"] == "get_current_time"
    assert action is None


def test_relative_date_question_and_timetable_precheck(client: TestClient) -> None:
    from app.main import agent

    tomorrow = date.fromisoformat(_future_date(1))
    weekday = WEEKDAY_CN[tomorrow.weekday()]

    date_response = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-relative-date", "message": "明天星期几"},
    )
    assert date_response.status_code == 200, date_response.text
    data = date_response.json()
    assert tomorrow.isoformat() in data["reply"]
    assert weekday in data["reply"]
    assert any(event["name"] == "get_current_time" for event in data["events"])
    assert data["link"] is None

    timetable = agent._timetable_response(
        "pytest-timetable-precheck", "我明天有什么课"
    )
    assert timetable is not None
    assert "请提供具体的时间段" not in timetable["reply"]
    assert timetable["reply"].startswith(
        f"{tomorrow.month}月{tomorrow.day}日 {weekday}"
    )
    assert any(event["name"] == "get_timetable" for event in timetable["events"])
    assert timetable["pendingAction"] is None


def test_web_search_tool_routes_provider_results(client: TestClient, monkeypatch) -> None:
    import app.toolbox as toolbox_module
    from app.main import agent

    def fake_search(query: str, limit: int = 3) -> dict:
        return {
            "query": query,
            "provider": "test",
            "count": 1,
            "results": [
                {
                    "title": "测试结果",
                    "url": "https://example.com/result",
                    "snippet": "测试摘要",
                    "publishedAt": "",
                }
            ],
        }

    monkeypatch.setattr(toolbox_module, "search_web", fake_search)
    result, event, action = agent.toolbox.execute(
        "web_search", {"query": "杭州新闻", "count": 2}, "pytest-web-search"
    )
    assert "error" not in result
    assert result["results"][0]["url"] == "https://example.com/result"
    assert event["name"] == "web_search"
    assert event["ok"] is True
    assert action is None


def test_agent_repair_accepts_warranty_synonym_and_shorthand_location(
    client: TestClient,
) -> None:
    session_id = "pytest-repair-synonym"
    response = client.post(
        "/api/agent/chat",
        json={
            "sessionId": session_id,
            "message": "帮我保修一下，我宿舍空调坏了,勤13-204",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    action = data["pendingAction"]
    assert action is not None
    assert action["type"] == "repair"
    assert "空调故障" in action["summary"]
    assert "勤13-204" in action["summary"]


def test_agent_repair_text_confirmation_creates_card(client: TestClient) -> None:
    from app.main import agent

    session_id = "pytest-repair-text-confirm"
    agent._append_user_assistant(
        session_id,
        "帮我保修一下，我宿舍空调坏了,勤13-204",
        (
            "确认报修信息：\n"
            "- 报修项目：空调故障\n"
            "- 报修地点：勤13-204\n\n"
            "这次还没有生成确认卡片，操作尚未提交。请按提示补充完整信息后再试。"
        ),
    )
    response = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "没问题"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    action = data["pendingAction"]
    assert action is not None
    assert action["type"] == "repair"
    assert "空调故障" in action["summary"]
    assert "勤13-204" in action["summary"]


def test_unbacked_card_claim_is_removed() -> None:
    from app.agent import _claims_confirmation_card, _strip_unbacked_card_claims

    reply = (
        "以下是恕园1号楼101教室在明天14:00-15:00时间段内的状态：\n\n"
        "1. 空闲\n\n"
        "请在下方卡片中确认你的预约。\n\n"
        "或者，如果你需要查看其他教室的空闲情况，请告诉我。"
    )
    assert _claims_confirmation_card(reply)
    cleaned, removed = _strip_unbacked_card_claims(reply)
    assert removed
    assert not _claims_confirmation_card(cleaned)
    assert "1. 空闲" in cleaned
    assert "其他教室" in cleaned
    # A plain capability description is not a claim that a card is currently shown.
    assert not _claims_confirmation_card("预约和取消需要通过确认卡片完成")


def test_library_catalog_borrow_renew_return_flow(client: TestClient) -> None:
    books = client.get("/api/library/books").json()["books"]
    assert len(books) == 10
    matches = client.get("/api/library/books", params={"q": "三体"}).json()["books"]
    assert len(matches) == 1
    book = matches[0]
    assert book["title"] == "三体"
    assert book["availableCopies"] == book["totalCopies"]

    created = client.post("/api/library/loans", json={"bookId": book["id"]})
    assert created.status_code == 201, created.text
    loan = created.json()["loan"]
    assert loan["bookTitle"] == "三体"
    assert loan["dueDate"] == _future_date(14)
    assert loan["status"] == "borrowed"
    assert loan["canRenew"] is True
    loan_id = loan["id"]

    double_borrow = client.post("/api/library/loans", json={"bookId": book["id"]})
    assert double_borrow.status_code == 409
    assert "已经借了这本书" in double_borrow.json()["detail"]

    after_borrow = client.get("/api/library/books", params={"q": "三体"}).json()["books"][0]
    assert after_borrow["availableCopies"] == book["availableCopies"] - 1

    loans = client.get("/api/library/loans").json()["loans"]
    assert any(item["id"] == loan_id and item["bookTitle"] == "三体" for item in loans)

    renewed = client.post(f"/api/library/loans/{loan_id}/renew")
    assert renewed.status_code == 200, renewed.text
    renewed_loan = renewed.json()["loan"]
    assert renewed_loan["dueDate"] == _future_date(21)
    assert renewed_loan["renewCount"] == 1
    assert renewed_loan["canRenew"] is False

    second_renew = client.post(f"/api/library/loans/{loan_id}/renew")
    assert second_renew.status_code == 409
    assert "只能续借一次" in second_renew.json()["detail"]

    returned = client.post(f"/api/library/loans/{loan_id}/return")
    assert returned.status_code == 200, returned.text
    assert returned.json()["loan"]["status"] == "returned"
    assert returned.json()["loan"]["statusLabel"] == "已归还"

    remaining = client.get("/api/library/loans").json()["loans"]
    assert all(item["id"] != loan_id for item in remaining)
    restored = client.get("/api/library/books", params={"q": "三体"}).json()["books"][0]
    assert restored["availableCopies"] == book["totalCopies"]


def test_agent_library_chat_and_confirmations(client: TestClient) -> None:
    catalog = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-library-catalog", "message": "图书馆有哪些书"},
    )
    assert catalog.status_code == 200, catalog.text
    catalog_data = catalog.json()
    assert "活着" in catalog_data["reply"]
    assert "三体" in catalog_data["reply"]
    assert any(event["name"] == "search_books" for event in catalog_data["events"])
    assert catalog_data["link"]["target"] == "library"

    search = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-library-catalog", "message": "有没有三体"},
    )
    assert search.status_code == 200, search.text
    assert "《三体》" in search.json()["reply"]
    assert any(event["name"] == "search_books" for event in search.json()["events"])

    borrow = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-library-chat", "message": "我想借《活着》"},
    )
    assert borrow.status_code == 200, borrow.text
    borrow_data = borrow.json()
    action = borrow_data["pendingAction"]
    assert action is not None
    assert action["type"] == "library_borrow"
    assert "活着" in action["summary"]
    assert borrow_data["link"] is None

    confirmed = client.post(
        "/api/agent/confirm",
        json={
            "sessionId": "pytest-library-chat",
            "actionId": action["id"],
            "approved": True,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_data = confirmed.json()
    assert confirmed_data["status"] == "confirmed"
    assert confirmed_data["actionType"] == "library_borrow"
    assert confirmed_data["loan"]["bookTitle"] == "活着"
    assert confirmed_data["link"]["target"] == "library_loans"
    loan_id = confirmed_data["loan"]["id"]

    listed = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-library-chat", "message": "我借了哪些书"},
    )
    assert listed.status_code == 200, listed.text
    listed_data = listed.json()
    assert "活着" in listed_data["reply"]
    assert "借阅编号 #" in listed_data["reply"]
    assert any(event["name"] == "list_library_loans" for event in listed_data["events"])
    assert listed_data["link"]["target"] == "library_loans"

    renew = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-library-chat", "message": "申请延长还书时间"},
    )
    assert renew.status_code == 200, renew.text
    renew_data = renew.json()
    renew_action = renew_data["pendingAction"]
    assert renew_action is not None
    assert renew_action["type"] == "library_renew"
    assert "延长" in renew_action["summary"]

    renewed = client.post(
        "/api/agent/confirm",
        json={
            "sessionId": "pytest-library-chat",
            "actionId": renew_action["id"],
            "approved": True,
        },
    )
    assert renewed.status_code == 200, renewed.text
    renewed_data = renewed.json()
    assert renewed_data["status"] == "confirmed"
    assert renewed_data["loan"]["renewCount"] == 1
    assert renewed_data["link"]["target"] == "library_loans"

    renew_again = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-library-chat", "message": "续借《活着》"},
    )
    assert renew_again.status_code == 200
    assert renew_again.json()["pendingAction"] is None
    assert "只能续借一次" in renew_again.json()["reply"]

    returned = client.post(
        "/api/agent/chat",
        json={"sessionId": "pytest-library-chat", "message": "归还《活着》"},
    )
    assert returned.status_code == 200, returned.text
    return_data = returned.json()
    return_action = return_data["pendingAction"]
    assert return_action is not None
    assert return_action["type"] == "library_return"
    assert "活着" in return_action["summary"]

    returned = client.post(
        "/api/agent/confirm",
        json={
            "sessionId": "pytest-library-chat",
            "actionId": return_action["id"],
            "approved": True,
        },
    )
    assert returned.status_code == 200, returned.text
    returned_data = returned.json()
    assert returned_data["status"] == "confirmed"
    assert returned_data["loan"]["status"] == "returned"
    assert returned_data["loan"]["id"] == loan_id
    assert returned_data["actionType"] == "library_return"


def test_agent_batch_cancel_from_contextual_number_reply(client: TestClient) -> None:
    from app.agent import _extract_booking_ids

    assert _extract_booking_ids("5和6") == [5, 6]
    assert _extract_booking_ids("#5,#6") == [5, 6]
    assert _extract_booking_ids("取消5和6") == [5, 6]

    date = _future_date(6)
    availability = client.get(
        "/api/classrooms/availability", params={"date": date}
    ).json()
    choices = []
    for room in availability["classrooms"]:
        for slot in room["slots"]:
            if slot["available"]:
                choices.append((room, slot))
                break
        if len(choices) == 2:
            break
    assert len(choices) == 2

    created_ids = []
    for room, slot in choices:
        created = client.post(
            "/api/bookings",
            json={
                "classroomId": room["id"],
                "date": date,
                "startTime": slot["start"],
                "endTime": slot["end"],
                "purpose": "批量取消测试",
            },
        )
        assert created.status_code == 201, created.text
        created_ids.append(created.json()["booking"]["id"])
    first_id, second_id = created_ids

    session_id = "pytest-batch-cancel-context"
    prompt = client.post(
        "/api/agent/chat",
        json={"sessionId": session_id, "message": "帮我取消我预约的教室"},
    )
    assert prompt.status_code == 200, prompt.text
    prompt_data = prompt.json()
    assert prompt_data["pendingAction"] is None
    assert f"#{first_id}" in prompt_data["reply"]
    assert f"#{second_id}" in prompt_data["reply"]

    selection = client.post(
        "/api/agent/chat",
        json={
            "sessionId": session_id,
            "message": f"{first_id}和{second_id}",
        },
    )
    assert selection.status_code == 200, selection.text
    selection_data = selection.json()
    action = selection_data["pendingAction"]
    assert action is not None
    assert action["type"] == "cancel"
    assert f"确认取消 2 条预约" in action["title"]
    assert f"#{first_id}" in action["summary"]
    assert f"#{second_id}" in action["summary"]

    confirmed = client.post(
        "/api/agent/confirm",
        json={
            "sessionId": session_id,
            "actionId": action["id"],
            "approved": True,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_data = confirmed.json()
    assert confirmed_data["status"] == "confirmed"
    assert confirmed_data["actionType"] == "cancel"
    assert len(confirmed_data["bookings"]) == 2
    active_ids = {
        item["id"] for item in client.get("/api/bookings").json()["bookings"]
    }
    assert first_id not in active_ids
    assert second_id not in active_ids
