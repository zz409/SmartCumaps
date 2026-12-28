from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.timeutil import WEEKDAY_CN, today_sh


@pytest.fixture(scope="module")
def client():
    from app.main import app

    with TestClient(app) as test_client:
        registered = test_client.post(
            "/api/auth/register",
            json={
                "username": "pytest_student",
                "displayName": "测试同学",
                "password": "pytest-pass-123",
            },
        )
        assert registered.status_code == 201, registered.text
        test_client.headers["Authorization"] = (
            f"Bearer {registered.json()['token']}"
        )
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


def test_user_web_portal_is_served(client: TestClient) -> None:
    page = client.get("/web/")
    assert page.status_code == 200, page.text
    assert "师大智服" in page.text
    assert "/web/app.js" in page.text
    script = client.get("/web/app.js")
    assert script.status_code == 200
    assert "renderHomeView" in script.text
    assert "messages-layout" in script.text
    assert "renderAgentView" in script.text
    assert "agent-pending-actions" in script.text
    assert "/api/agent/chat" in script.text
    styles = client.get("/web/styles.css")
    assert styles.status_code == 200
    assert ".auth-screen" in styles.text
    assert client.get("/").json()["web"] == "/web/"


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
    from app.identity import reset_current_username, set_current_username

    session_id = "pytest-repair-text-confirm"
    marker = set_current_username("pytest_student")
    try:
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
    finally:
        reset_current_username(marker)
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


def test_admin_page_and_booking_management(client: TestClient) -> None:
    page = client.get("/admin/")
    assert page.status_code == 200, page.text
    assert "师大智服" in page.text
    assert "管理端" in page.text

    date = _future_date(9)
    availability = client.get(
        "/api/classrooms/availability", params={"date": date}
    ).json()
    choice = None
    for room in availability["classrooms"]:
        for slot in room["slots"]:
            if slot["available"]:
                choice = (room, slot)
                break
        if choice:
            break
    assert choice is not None
    room, slot = choice
    created = client.post(
        "/api/bookings",
        json={
            "classroomId": room["id"],
            "date": date,
            "startTime": slot["start"],
            "endTime": slot["end"],
            "purpose": "管理端测试",
        },
    )
    assert created.status_code == 201, created.text
    booking_id = created.json()["booking"]["id"]

    listed = client.get("/api/admin/bookings")
    assert listed.status_code == 200, listed.text
    assert any(
        item["id"] == booking_id and item["status"] == "active"
        for item in listed.json()["bookings"]
    )

    cancelled = client.post(f"/api/admin/bookings/{booking_id}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["booking"]["status"] == "cancelled"
    assert any(
        item["id"] == booking_id and item["status"] == "cancelled"
        for item in client.get("/api/admin/bookings").json()["bookings"]
    )
    assert client.post(f"/api/admin/bookings/{booking_id}/cancel").status_code == 404


def test_admin_accounts_lists_seeded_and_registered_accounts(client: TestClient) -> None:
    from app.db import DEMO_ACCOUNTS
    from app.main import app

    response = client.get("/api/admin/accounts")
    assert response.status_code == 200, response.text
    accounts = response.json()["accounts"]
    by_username = {account["username"]: account for account in accounts}
    assert len(by_username) == len(accounts)
    assert [account["id"] for account in accounts] == sorted(
        (account["id"] for account in accounts), reverse=True
    )

    for username, display_name, password in DEMO_ACCOUNTS:
        account = by_username[username]
        assert account["displayName"] == display_name
        assert account["password"] == password
        assert account["emailAddress"] == f"{username}@campus.local"
        assert account["createdAt"]
        for key in (
            "bookingCount",
            "repairCount",
            "loanCount",
            "messageCount",
            "emailCount",
        ):
            assert isinstance(account[key], int) and account[key] >= 0
        assert "passwordHash" not in account
        assert "initial_password" not in account

    assert "pytest_student" in by_username
    assert by_username["pytest_student"]["displayName"] == "测试同学"
    assert by_username["pytest_student"]["password"] == "pytest-pass-123"

    anon = TestClient(app)
    try:
        login = anon.post(
            "/api/auth/login",
            json={"username": "student_lin", "password": "campus123"},
        )
        assert login.status_code == 200, login.text
        assert login.json()["user"]["displayName"] == "林晓"
        assert "password" not in login.json()["user"]
        assert "passwordHash" not in login.json()["user"]
    finally:
        anon.close()


def test_admin_repair_status_workflow(client: TestClient) -> None:
    created = client.post(
        "/api/repairs",
        json={
            "optionId": "plumbing",
            "location": "实验楼A201",
            "description": "管理端状态流转测试",
        },
    )
    assert created.status_code == 201, created.text
    repair = created.json()["repair"]
    assert repair["statusLabel"] == "已提交"
    repair_id = repair["id"]

    started = client.patch(
        f"/api/admin/repairs/{repair_id}", json={"status": "in_progress"}
    )
    assert started.status_code == 200, started.text
    assert started.json()["repair"]["status"] == "in_progress"
    assert started.json()["repair"]["statusLabel"] == "处理中"

    completed = client.patch(
        f"/api/admin/repairs/{repair_id}", json={"status": "completed"}
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["repair"]["statusLabel"] == "已完成"
    listed = client.get("/api/admin/repairs").json()["repairs"]
    assert any(item["id"] == repair_id and item["status"] == "completed" for item in listed)

    invalid = client.patch(
        f"/api/admin/repairs/{repair_id}", json={"status": "not-a-status"}
    )
    assert invalid.status_code == 422
    assert client.patch("/api/admin/repairs/999999", json={"status": "completed"}).status_code == 404


def test_admin_library_and_book_management(client: TestClient) -> None:
    payload = {
        "title": "管理端测试图书",
        "author": "测试作者",
        "category": "计算机",
        "callNumber": "TP000.Test",
        "totalCopies": 2,
        "description": "仅用于管理端接口测试",
    }
    created = client.post("/api/admin/books", json=payload)
    assert created.status_code == 201, created.text
    book = created.json()["book"]
    book_id = book["id"]
    assert book["availableCopies"] == 2
    assert client.post("/api/admin/books", json=payload).status_code == 409

    borrowed = client.post("/api/library/loans", json={"bookId": book_id})
    assert borrowed.status_code == 201, borrowed.text
    loan_id = borrowed.json()["loan"]["id"]
    loans = client.get("/api/admin/loans").json()["loans"]
    assert any(item["id"] == loan_id and item["bookId"] == book_id for item in loans)

    too_few = client.put(
        f"/api/admin/books/{book_id}", json={**payload, "totalCopies": 0}
    )
    assert too_few.status_code == 409
    assert "在借" in too_few.json()["detail"]

    renewed = client.post(f"/api/admin/loans/{loan_id}/renew")
    assert renewed.status_code == 200, renewed.text
    assert renewed.json()["loan"]["renewCount"] == 1
    returned = client.post(f"/api/admin/loans/{loan_id}/return")
    assert returned.status_code == 200, returned.text
    assert returned.json()["loan"]["status"] == "returned"
    assert any(
        item["id"] == loan_id and item["status"] == "returned"
        for item in client.get("/api/admin/loans").json()["loans"]
    )

    updated = client.put(
        f"/api/admin/books/{book_id}",
        json={**payload, "title": "管理端测试图书（改）", "totalCopies": 1},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["book"]["title"] == "管理端测试图书（改）"
    assert updated.json()["book"]["availableCopies"] == 1
    assert client.delete(f"/api/admin/books/{book_id}").status_code == 409

    off_shelf = client.put(
        f"/api/admin/books/{book_id}", json={**payload, "totalCopies": 0}
    )
    assert off_shelf.status_code == 200, off_shelf.text
    assert off_shelf.json()["book"]["availableCopies"] == 0

    disposable = client.post(
        "/api/admin/books",
        json={**payload, "title": "临时可删除图书", "totalCopies": 1},
    )
    assert disposable.status_code == 201, disposable.text
    disposable_id = disposable.json()["book"]["id"]
    deleted = client.delete(f"/api/admin/books/{disposable_id}")
    assert deleted.status_code == 200, deleted.text
    assert all(
        item["id"] != disposable_id
        for item in client.get("/api/admin/books").json()["books"]
    )


def test_account_registration_login_me_and_logout() -> None:
    from app.main import app

    anon = TestClient(app)
    try:
        unauthenticated = anon.get("/api/bookings")
        assert unauthenticated.status_code == 401
        assert unauthenticated.json()["detail"] == "请先登录账号"

        registered = anon.post(
            "/api/auth/register",
            json={
                "username": "Alice_01",
                "displayName": " 爱丽丝 ",
                "password": "alice-secret-123",
            },
        )
        assert registered.status_code == 201, registered.text
        data = registered.json()
        assert data["user"]["username"] == "alice_01"
        assert data["user"]["displayName"] == "爱丽丝"
        assert data["token"]
        assert data["expiresAt"]
        assert "password" not in data["user"]
        assert "passwordHash" not in data["user"]
        token = data["token"]
        auth_headers = {"Authorization": f"Bearer {token}"}

        me = anon.get("/api/auth/me", headers=auth_headers)
        assert me.status_code == 200, me.text
        assert me.json()["user"]["username"] == "alice_01"
        assert anon.get("/api/bookings").status_code == 401

        duplicate = anon.post(
            "/api/auth/register",
            json={
                "username": "alice_01",
                "displayName": "重复账号",
                "password": "another-secret",
            },
        )
        assert duplicate.status_code == 409

        wrong = anon.post(
            "/api/auth/login",
            json={"username": "alice_01", "password": "wrong-password"},
        )
        assert wrong.status_code == 401
        assert wrong.json()["detail"] == "账号或密码不正确"

        logged_in = anon.post(
            "/api/auth/login",
            json={"username": "ALICE_01", "password": "alice-secret-123"},
        )
        assert logged_in.status_code == 200, logged_in.text
        second_token = logged_in.json()["token"]
        assert second_token != token
        assert anon.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {second_token}"}
        ).status_code == 200

        logged_out = anon.post("/api/auth/logout", headers=auth_headers)
        assert logged_out.status_code == 200, logged_out.text
        assert anon.get("/api/auth/me", headers=auth_headers).status_code == 401
        assert anon.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {second_token}"}
        ).status_code == 200
        assert anon.get(
            "/api/auth/me", headers={"Authorization": "Bearer not-a-real-token"}
        ).status_code == 401

        short_username = anon.post(
            "/api/auth/register",
            json={"username": "ab", "displayName": "短账号", "password": "123456"},
        )
        assert short_username.status_code == 400
        assert "账号需为" in short_username.json()["detail"]
        short_password = anon.post(
            "/api/auth/register",
            json={"username": "carol_01", "displayName": "短密码", "password": "123"},
        )
        assert short_password.status_code == 400
        assert "密码长度" in short_password.json()["detail"]
        reserved = anon.post(
            "/api/auth/register",
            json={"username": "mailbot", "displayName": "系统账号", "password": "123456"},
        )
        assert reserved.status_code == 400
        assert "系统保留" in reserved.json()["detail"]
    finally:
        anon.close()


def test_accounts_isolate_data_and_agent_sessions(client: TestClient) -> None:
    from app.main import app

    anon = TestClient(app)
    try:
        def register(username: str, display_name: str) -> dict[str, str]:
            response = anon.post(
                "/api/auth/register",
                json={
                    "username": username,
                    "displayName": display_name,
                    "password": f"{username}-secret",
                },
            )
            assert response.status_code == 201, response.text
            return {"Authorization": f"Bearer {response.json()['token']}"}

        alpha = register("isolate_alpha", "甲同学")
        beta = register("isolate_beta", "乙同学")

        # Bookings belong to the account that created them.
        date = _future_date(12)
        availability = anon.get(
            "/api/classrooms/availability", params={"date": date}
        ).json()
        choice = None
        for room in availability["classrooms"]:
            for slot in room["slots"]:
                if slot["available"]:
                    choice = (room, slot)
                    break
            if choice:
                break
        assert choice is not None
        room, slot = choice
        created = anon.post(
            "/api/bookings",
            headers=alpha,
            json={
                "classroomId": room["id"],
                "date": date,
                "startTime": slot["start"],
                "endTime": slot["end"],
                "purpose": "账号隔离测试",
            },
        )
        assert created.status_code == 201, created.text
        booking_id = created.json()["booking"]["id"]
        assert created.json()["booking"]["requester"] == "isolate_alpha"
        assert any(
            item["id"] == booking_id
            for item in anon.get("/api/bookings", headers=alpha).json()["bookings"]
        )
        assert all(
            item["id"] != booking_id
            for item in anon.get("/api/bookings", headers=beta).json()["bookings"]
        )
        assert anon.delete(f"/api/bookings/{booking_id}", headers=beta).status_code == 404
        assert anon.delete(f"/api/bookings/{booking_id}", headers=alpha).status_code == 200

        # Repair records belong to the reporter.
        repair = anon.post(
            "/api/repairs",
            headers=alpha,
            json={
                "optionId": "air_conditioning",
                "location": "实验楼A201",
                "description": "账号隔离测试报修",
            },
        )
        assert repair.status_code == 201, repair.text
        repair_id = repair.json()["repair"]["id"]
        assert repair.json()["repair"]["reporter"] == "isolate_alpha"
        assert any(
            item["id"] == repair_id
            for item in anon.get("/api/repairs", headers=alpha).json()["repairs"]
        )
        assert all(
            item["id"] != repair_id
            for item in anon.get("/api/repairs", headers=beta).json()["repairs"]
        )

        # Borrowed books and their return/renew operations belong to the borrower.
        books = anon.get("/api/library/books").json()["books"]
        book = next(item for item in books if item["availableCopies"] > 0)
        borrowed = anon.post(
            "/api/library/loans", headers=alpha, json={"bookId": book["id"]}
        )
        assert borrowed.status_code == 201, borrowed.text
        loan = borrowed.json()["loan"]
        assert loan["user"] == "isolate_alpha"
        assert any(
            item["id"] == loan["id"]
            for item in anon.get("/api/library/loans", headers=alpha).json()["loans"]
        )
        assert all(
            item["id"] != loan["id"]
            for item in anon.get("/api/library/loans", headers=beta).json()["loans"]
        )
        assert anon.post(f"/api/library/loans/{loan['id']}/return", headers=beta).status_code == 404
        assert anon.post(f"/api/library/loans/{loan['id']}/renew", headers=beta).status_code == 404
        assert anon.post(f"/api/library/loans/{loan['id']}/return", headers=alpha).status_code == 200

        # A conversation UUID from one account cannot be read or continued by another.
        session_id = "isolated-agent-session"
        message = anon.post(
            "/api/agent/chat",
            headers=alpha,
            json={"sessionId": session_id, "message": "现在几点？"},
        )
        assert message.status_code == 200, message.text
        assert message.json()["sessionId"] == session_id
        hijack = anon.post(
            "/api/agent/chat",
            headers=beta,
            json={"sessionId": session_id, "message": "继续"},
        )
        assert hijack.status_code == 404
        still_ok = anon.post(
            "/api/agent/chat",
            headers=alpha,
            json={"sessionId": session_id, "message": "谢谢"},
        )
        assert still_ok.status_code == 200, still_ok.text
    finally:
        anon.close()


def test_new_workbench_services_are_enabled_and_guarded(client: TestClient) -> None:
    from app.main import app

    services = {
        item["id"]: item for item in client.get("/api/services").json()["services"]
    }
    for service_id in [
        "lost_found",
        "campus_card",
        "shuttle",
        "library_seat",
        "network_repair",
        "messages",
        "campus_mail",
    ]:
        assert services[service_id]["enabled"] is True, service_id

    options = client.get("/api/repair-options").json()["options"]
    assert any(item["id"] == "network" for item in options)

    anon = TestClient(app)
    try:
        for path in [
            "/api/lost-found",
            "/api/campus-card",
            "/api/shuttle/routes",
            "/api/library/seats/availability",
            "/api/library/seats/reservations",
            "/api/messages/conversations",
            "/api/messages/unread-count",
            "/api/users/search?q=test",
            "/api/mail",
            "/api/mail/unread-count",
        ]:
            assert anon.get(path).status_code == 401, path
    finally:
        anon.close()


def test_lost_found_publish_close_and_validation(client: TestClient) -> None:
    initial = client.get("/api/lost-found").json()["items"]
    assert len(initial) >= 4
    assert {item["kind"] for item in initial} >= {"lost", "found"}
    seed = next(item for item in initial if item["poster"] == "campus_notice")
    assert seed["posterName"] == "校园服务站"
    assert seed["mine"] is False

    forbidden = client.post(f"/api/lost-found/{seed['id']}/close")
    assert forbidden.status_code == 403

    created = client.post(
        "/api/lost-found",
        json={
            "kind": "lost",
            "title": "测试用蓝色水杯",
            "category": "生活用品",
            "location": "恕园2号楼 202",
            "eventDate": today_sh().isoformat(),
            "description": "杯底贴有姓名贴",
            "contact": "请放在恕园2号楼值班室",
        },
    )
    assert created.status_code == 201, created.text
    item = created.json()["item"]
    assert item["kind"] == "lost"
    assert item["kindLabel"] == "寻物启事"
    assert item["title"] == "测试用蓝色水杯"
    assert item["poster"] == "pytest_student"
    assert item["mine"] is True
    assert item["status"] == "open"
    assert any(
        other["id"] == item["id"]
        for other in client.get("/api/lost-found").json()["items"]
    )

    closed = client.post(f"/api/lost-found/{item['id']}/close")
    assert closed.status_code == 200, closed.text
    assert closed.json()["item"]["status"] == "closed"
    assert closed.json()["item"]["statusLabel"] == "已完结"
    again = client.post(f"/api/lost-found/{item['id']}/close")
    assert again.status_code == 200
    assert again.json()["item"]["status"] == "closed"

    future = client.post(
        "/api/lost-found",
        json={
            "kind": "found",
            "title": "未来物品",
            "category": "其他",
            "location": "图书馆",
            "eventDate": _future_date(1),
            "description": "",
            "contact": "",
        },
    )
    assert future.status_code == 400
    assert "不能晚于今天" in future.json()["detail"]
    blank = client.post(
        "/api/lost-found",
        json={
            "kind": "found",
            "title": "   ",
            "category": "其他",
            "location": "图书馆",
            "eventDate": today_sh().isoformat(),
            "description": "",
            "contact": "",
        },
    )
    assert blank.status_code == 400


def test_campus_card_topup_flow(client: TestClient) -> None:
    first = client.get("/api/campus-card")
    assert first.status_code == 200, first.text
    overview = first.json()
    assert overview["card"]["holder"] == "测试同学"
    assert overview["card"]["username"] == "pytest_student"
    assert overview["card"]["balance"] == 100.0
    assert overview["card"]["cardNo"].startswith("SC")
    assert overview["transactions"][0]["amountCents"] == 10000

    topped_up = client.post("/api/campus-card/topup", json={"amount": 50})
    assert topped_up.status_code == 200, topped_up.text
    after = topped_up.json()
    assert after["card"]["balance"] == 150.0
    assert after["card"]["balanceCents"] == 15000
    assert after["transactions"][0]["title"] == "校园卡充值（演示）"
    assert after["transactions"][0]["amountCents"] == 5000
    assert len(after["transactions"]) == len(overview["transactions"]) + 1

    assert client.post("/api/campus-card/topup", json={"amount": 0}).status_code == 422
    assert client.post("/api/campus-card/topup", json={"amount": 501}).status_code == 422


def test_shuttle_routes_service(client: TestClient) -> None:
    response = client.get("/api/shuttle/routes")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["date"] == today_sh().isoformat()
    assert data["isWeekend"] == (today_sh().weekday() >= 5)
    assert len(data["routes"]) >= 2
    for route in data["routes"]:
        assert route["name"]
        assert route["stops"]
        assert route["outboundTimes"]
        assert route["inboundTimes"]
        assert route["scheduleLabel"] == ("周末时刻" if data["isWeekend"] else "工作日时刻")


def test_library_seat_reservation_flow(client: TestClient) -> None:
    day = _future_date(2)
    availability = client.get(
        "/api/library/seats/availability", params={"date": day}
    ).json()
    assert len(availability["slots"]) == 4
    assert len(availability["areas"]) == 3
    all_seats = [seat for area in availability["areas"] for seat in area["seats"]]
    assert len(all_seats) == 20

    chosen_seat = None
    chosen_slot = None
    for area in availability["areas"]:
        for seat in area["seats"]:
            for slot in seat["slots"]:
                if slot["available"]:
                    chosen_seat = seat
                    chosen_slot = slot
                    break
            if chosen_seat:
                break
        if chosen_seat:
            break
    assert chosen_seat is not None and chosen_slot is not None
    payload = {
        "seatId": chosen_seat["id"],
        "date": day,
        "startTime": chosen_slot["start"],
        "endTime": chosen_slot["end"],
    }
    booked = client.post("/api/library/seats/reservations", json=payload)
    assert booked.status_code == 201, booked.text
    reservation = booked.json()["reservation"]
    assert reservation["status"] == "active"
    assert reservation["seatId"] == chosen_seat["id"]
    assert reservation["seatNo"] == chosen_seat["seatNo"]
    assert reservation["date"] == day
    assert reservation["startTime"] == chosen_slot["start"]
    assert reservation["endTime"] == chosen_slot["end"]

    refreshed = client.get(
        "/api/library/seats/availability", params={"date": day}
    ).json()
    refreshed_seat = next(
        seat
        for area in refreshed["areas"]
        for seat in area["seats"]
        if seat["id"] == chosen_seat["id"]
    )
    refreshed_slot = next(
        slot
        for slot in refreshed_seat["slots"]
        if slot["start"] == chosen_slot["start"]
    )
    assert refreshed_slot["available"] is False

    duplicate = client.post("/api/library/seats/reservations", json=payload)
    assert duplicate.status_code == 409
    assert "已被预约" in duplicate.json()["detail"]

    second_seat = next(
        seat
        for area in refreshed["areas"]
        for seat in area["seats"]
        if seat["id"] != chosen_seat["id"]
        and next(
            slot for slot in seat["slots"] if slot["start"] == chosen_slot["start"]
        )["available"]
    )
    own_conflict = client.post(
        "/api/library/seats/reservations",
        json={
            "seatId": second_seat["id"],
            "date": day,
            "startTime": chosen_slot["start"],
            "endTime": chosen_slot["end"],
        },
    )
    assert own_conflict.status_code == 409
    assert "同一时段只能预约一个座位" in own_conflict.json()["detail"]

    mine = client.get("/api/library/seats/reservations").json()["reservations"]
    assert any(item["id"] == reservation["id"] for item in mine)
    cancelled = client.delete(
        f"/api/library/seats/reservations/{reservation['id']}"
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["reservation"]["status"] == "cancelled"
    after_cancel = client.get(
        "/api/library/seats/availability", params={"date": day}
    ).json()
    seat_after = next(
        seat
        for area in after_cancel["areas"]
        for seat in area["seats"]
        if seat["id"] == chosen_seat["id"]
    )
    assert next(
        slot for slot in seat_after["slots"] if slot["start"] == chosen_slot["start"]
    )["available"] is True


def test_network_repair_uses_existing_repair_flow(client: TestClient) -> None:
    created = client.post(
        "/api/repairs",
        json={
            "optionId": "network",
            "location": "勤园1号楼 204 宿舍",
            "description": "宿舍 Wi-Fi 无法连接，有线网络也频繁掉线",
        },
    )
    assert created.status_code == 201, created.text
    repair = created.json()["repair"]
    assert repair["optionId"] == "network"
    assert repair["optionLabel"] == "校园网/网络故障"
    assert repair["reporter"] == "pytest_student"


def test_private_messages_flow_search_unread_and_validation(client: TestClient) -> None:
    from app.main import app

    anon = TestClient(app)
    try:
        peer = anon.post(
            "/api/auth/register",
            json={
                "username": "message_peer",
                "displayName": "小王",
                "password": "peer-pass-123",
            },
        )
        assert peer.status_code == 201, peer.text
        peer_token = peer.json()["token"]
        peer_headers = {"Authorization": f"Bearer {peer_token}"}

        assert anon.get("/api/messages/conversations").status_code == 401
        found_by_username = client.get(
            "/api/users/search", params={"q": "message_peer"}
        ).json()["users"]
        assert any(
            user["username"] == "message_peer" and user["displayName"] == "小王"
            for user in found_by_username
        )
        found_by_display_name = client.get(
            "/api/users/search", params={"q": "小王"}
        ).json()["users"]
        assert any(user["username"] == "message_peer" for user in found_by_display_name)
        self_search = client.get(
            "/api/users/search", params={"q": "pytest_student"}
        ).json()["users"]
        assert all(user["username"] != "pytest_student" for user in self_search)
        assert client.get("/api/users/search", params={"q": "   "}).json()["users"] == []

        sent = anon.post(
            "/api/messages/with/pytest_student",
            headers=peer_headers,
            json={"content": "你好，测试同学！"},
        )
        assert sent.status_code == 201, sent.text
        out_message = sent.json()["message"]
        assert out_message["sender"] == "message_peer"
        assert out_message["recipient"] == "pytest_student"
        assert out_message["content"] == "你好，测试同学！"
        assert out_message["mine"] is True
        assert out_message["readAt"] is None

        assert client.get("/api/messages/unread-count").json()["unread"] == 1
        conversations = client.get("/api/messages/conversations").json()
        assert conversations["unreadTotal"] == 1
        item = next(
            conversation
            for conversation in conversations["conversations"]
            if conversation["peer"]["username"] == "message_peer"
        )
        assert item["peer"]["displayName"] == "小王"
        assert item["unreadCount"] == 1
        assert item["lastMessage"]["content"] == "你好，测试同学！"
        assert item["lastMessage"]["mine"] is False

        thread = client.get("/api/messages/with/message_peer").json()
        assert thread["peer"]["username"] == "message_peer"
        assert len(thread["messages"]) == 1
        assert thread["messages"][0]["content"] == "你好，测试同学！"
        assert thread["messages"][0]["mine"] is False
        assert thread["messages"][0]["readAt"] is None

        marked = client.post("/api/messages/with/message_peer/read")
        assert marked.status_code == 200, marked.text
        assert marked.json()["marked"] == 1
        assert client.post("/api/messages/with/message_peer/read").json()["marked"] == 0
        assert client.get("/api/messages/unread-count").json()["unread"] == 0
        after_read = client.get("/api/messages/conversations").json()["conversations"]
        assert next(
            conversation
            for conversation in after_read
            if conversation["peer"]["username"] == "message_peer"
        )["unreadCount"] == 0

        reply = client.post(
            "/api/messages/with/message_peer", json={"content": "你好小王"}
        )
        assert reply.status_code == 201, reply.text
        assert reply.json()["message"]["sender"] == "pytest_student"
        assert reply.json()["message"]["mine"] is True

        peer_conversations = anon.get(
            "/api/messages/conversations", headers=peer_headers
        ).json()
        assert peer_conversations["unreadTotal"] == 1
        peer_item = next(
            conversation
            for conversation in peer_conversations["conversations"]
            if conversation["peer"]["username"] == "pytest_student"
        )
        assert peer_item["lastMessage"]["content"] == "你好小王"
        assert peer_item["lastMessage"]["mine"] is False
        assert peer_item["unreadCount"] == 1

        peer_thread = anon.get(
            "/api/messages/with/pytest_student", headers=peer_headers
        ).json()
        assert [message["content"] for message in peer_thread["messages"]] == [
            "你好，测试同学！",
            "你好小王",
        ]
        assert [message["mine"] for message in peer_thread["messages"]] == [True, False]

        assert client.post(
            "/api/messages/with/message_peer", json={"content": "   "}
        ).status_code == 400
        assert client.post(
            "/api/messages/with/message_peer", json={"content": "a" * 501}
        ).status_code == 422
        assert client.post(
            "/api/messages/with/pytest_student", json={"content": "hi"}
        ).status_code == 400
        assert client.post(
            "/api/messages/with/no_such_user_xyz", json={"content": "hi"}
        ).status_code == 404
    finally:
        anon.close()


def test_campus_mail_inbox_sent_read_delete_and_privacy(client: TestClient) -> None:
    from app.main import app

    anon = TestClient(app)
    try:
        mailbox = client.get("/api/mail")
        assert mailbox.status_code == 200, mailbox.text
        data = mailbox.json()
        assert data["unread"] == 1
        assert data["sent"] == []
        welcome = next(
            email for email in data["inbox"] if email["sender"]["username"] == "mailbot"
        )
        assert welcome["sender"]["displayName"] == "校园邮箱小助手"
        assert welcome["subject"] == "欢迎使用校园邮箱"
        assert welcome["isRead"] is False
        assert welcome["readAt"] is None
        assert "站内校园邮箱" in welcome["body"]
        assert client.get("/api/mail/unread-count").json()["unread"] == 1

        opened_welcome = client.get(f"/api/mail/{welcome['id']}")
        assert opened_welcome.status_code == 200, opened_welcome.text
        assert opened_welcome.json()["email"]["isRead"] is True
        assert opened_welcome.json()["email"]["readAt"] is not None
        assert client.get("/api/mail/unread-count").json()["unread"] == 0

        assert client.post(f"/api/mail/{welcome['id']}/delete").status_code == 200
        after_delete = client.get("/api/mail").json()
        assert all(email["id"] != welcome["id"] for email in after_delete["inbox"])
        assert client.get(f"/api/mail/{welcome['id']}").status_code == 404
        assert all(
            email["id"] != welcome["id"] for email in client.get("/api/mail").json()["inbox"]
        )

        peer = anon.post(
            "/api/auth/register",
            json={
                "username": "mail_peer",
                "displayName": "邮件同学",
                "password": "mail-pass-123",
            },
        )
        assert peer.status_code == 201, peer.text
        peer_headers = {"Authorization": f"Bearer {peer.json()['token']}"}

        sent = client.post(
            "/api/mail",
            json={
                "to": "mail_peer@campus.local",
                "subject": "校园邮箱测试主题",
                "body": "你好，这是第一封邮件。\n第二行。",
            },
        )
        assert sent.status_code == 201, sent.text
        email = sent.json()["email"]
        assert email["sender"]["username"] == "pytest_student"
        assert email["recipient"]["username"] == "mail_peer"
        assert email["subject"] == "校园邮箱测试主题"
        assert email["body"] == "你好，这是第一封邮件。\n第二行。"
        assert email["sentByMe"] is True
        assert email["isRead"] is False
        assert any(
            item["id"] == email["id"] for item in client.get("/api/mail").json()["sent"]
        )

        peer_mailbox = anon.get("/api/mail", headers=peer_headers).json()
        peer_inbox = peer_mailbox["inbox"]
        assert len(peer_inbox) == 1
        assert peer_inbox[0]["id"] == email["id"]
        assert peer_inbox[0]["sender"]["username"] == "pytest_student"
        assert peer_inbox[0]["isRead"] is False
        assert peer_mailbox["unread"] == 1

        opened = anon.get(f"/api/mail/{email['id']}", headers=peer_headers)
        assert opened.status_code == 200, opened.text
        assert opened.json()["email"]["isRead"] is True
        assert opened.json()["email"]["readAt"] is not None
        assert anon.get("/api/mail/unread-count", headers=peer_headers).json()["unread"] == 0
        assert next(
            item for item in client.get("/api/mail").json()["sent"]
            if item["id"] == email["id"]
        )["isRead"] is True

        reply = anon.post(
            "/api/mail",
            headers=peer_headers,
            json={
                "to": "pytest_student",
                "subject": "Re: 校园邮箱测试主题",
                "body": "已经收到，谢谢！",
            },
        )
        assert reply.status_code == 201, reply.text
        reply_email = reply.json()["email"]
        assert reply_email["recipient"]["username"] == "pytest_student"
        client_mailbox = client.get("/api/mail").json()
        assert client_mailbox["unread"] == 1
        assert any(
            item["id"] == reply_email["id"] and item["subject"].startswith("Re:")
            for item in client_mailbox["inbox"]
        )

        observer = anon.post(
            "/api/auth/register",
            json={
                "username": "mail_observer",
                "displayName": "旁观同学",
                "password": "observer-pass-123",
            },
        )
        assert observer.status_code == 201, observer.text
        observer_headers = {"Authorization": f"Bearer {observer.json()['token']}"}
        assert anon.get(
            f"/api/mail/{reply_email['id']}", headers=observer_headers
        ).status_code == 404
        assert anon.post(
            f"/api/mail/{reply_email['id']}/delete", headers=observer_headers
        ).status_code == 404
        assert all(
            item["id"] != reply_email["id"]
            for item in anon.get("/api/mail", headers=observer_headers).json()["inbox"]
        )

        invalid_domain = client.post(
            "/api/mail",
            json={"to": "someone@example.com", "subject": "主题", "body": "正文"},
        )
        assert invalid_domain.status_code == 400
        assert "@campus.local" in invalid_domain.json()["detail"]
        assert client.post(
            "/api/mail",
            json={"to": "no_such_mail_user", "subject": "主题", "body": "正文"},
        ).status_code == 404
        assert client.post(
            "/api/mail",
            json={"to": "mail_peer", "subject": "   ", "body": "正文"},
        ).status_code == 400
        assert client.post(
            "/api/mail",
            json={"to": "mail_peer", "subject": "主题", "body": "   "},
        ).status_code == 400
        assert client.post(
            "/api/mail",
            json={"to": "mail_peer", "subject": "a" * 121, "body": "正文"},
        ).status_code == 422
        assert client.post(
            "/api/mail",
            json={"to": "mail_peer", "subject": "主题", "body": "a" * 3001},
        ).status_code == 422

        read_reply = client.get(f"/api/mail/{reply_email['id']}")
        assert read_reply.status_code == 200
        assert read_reply.json()["email"]["isRead"] is True
        assert client.get("/api/mail/unread-count").json()["unread"] == 0
    finally:
        anon.close()
