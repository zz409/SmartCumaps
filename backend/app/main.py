"""FastAPI entrypoint for the Smart Cumaps backend."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .admin_routes import create_admin_router
from .agent import AgentService
from .auth_routes import create_auth_router
from .catalog import SERVICES
from .config import Settings
from .db import DataStore
from .errors import BookingError
from .identity import current_username
from .mail_routes import create_mail_router
from .messages_routes import create_messages_router
from .models import (
    BookBorrowRequest,
    BookingCreate,
    ChatRequest,
    ConfirmRequest,
    RepairCreate,
)
from .repair import public_repair_options
from .services_routes import create_services_router
from .timeutil import today_sh
from .toolbox import Toolbox

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = Settings.from_env()
db = DataStore(settings.database_path)
toolbox = Toolbox(db)
agent = AgentService(db, settings, toolbox)
ADMIN_DIR = Path(__file__).resolve().parent.parent / "admin"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    db.close()


app = FastAPI(
    title="Smart Cumaps Campus Agent API",
    description=(
        "Campus services backend for the Smart Cumaps Android app. "
        "Account login, classroom booking, repairs, library and an Ollama-powered agent."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(create_admin_router(db))
auth_router, require_user = create_auth_router(db)
app.include_router(auth_router)
app.include_router(create_services_router(db, require_user))
app.include_router(create_messages_router(db, require_user))
app.include_router(create_mail_router(db, require_user))


@app.exception_handler(BookingError)
async def booking_error_handler(_request: Request, exc: BookingError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/")
def root() -> dict[str, Any]:
    return {
        "name": "Smart Cumaps Campus Agent API",
        "docs": "/docs",
        "health": "/api/health",
        "admin": "/admin/",
        "web": "/web/",
        "auth": "/api/auth/login",
    }


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return await agent.health()


@app.get("/api/services")
def services() -> dict[str, Any]:
    return {"services": SERVICES}


@app.get("/api/classrooms")
def classrooms() -> dict[str, Any]:
    return {"classrooms": db.list_classrooms()}


@app.get("/api/classrooms/availability")
def classroom_availability(date: str | None = None) -> dict[str, Any]:
    day = date or today_sh().isoformat()
    return db.get_availability(day)


@app.get("/api/bookings", dependencies=[Depends(require_user)])
def bookings() -> dict[str, Any]:
    return {"bookings": db.list_bookings()}


@app.post("/api/bookings", status_code=201, dependencies=[Depends(require_user)])
def create_booking(payload: BookingCreate) -> dict[str, Any]:
    booking = db.create_booking(
        payload.classroomId,
        payload.date,
        payload.startTime,
        payload.endTime,
        payload.purpose,
    )
    return {"booking": booking}


@app.delete("/api/bookings/{booking_id}", dependencies=[Depends(require_user)])
def delete_booking(booking_id: int) -> dict[str, Any]:
    return {"booking": db.cancel_booking(booking_id)}


@app.get("/api/library/books")
def library_books(q: str | None = None) -> dict[str, Any]:
    return {"books": db.list_books(q or "")}


@app.get("/api/library/loans", dependencies=[Depends(require_user)])
def library_loans() -> dict[str, Any]:
    return {"loans": db.list_loans()}


@app.post("/api/library/loans", status_code=201, dependencies=[Depends(require_user)])
def library_borrow(payload: BookBorrowRequest) -> dict[str, Any]:
    return {"loan": db.borrow_book(payload.bookId)}


@app.post("/api/library/loans/{loan_id}/return", dependencies=[Depends(require_user)])
def library_return(loan_id: int) -> dict[str, Any]:
    return {"loan": db.return_loan(loan_id)}


@app.post("/api/library/loans/{loan_id}/renew", dependencies=[Depends(require_user)])
def library_renew(loan_id: int) -> dict[str, Any]:
    return {"loan": db.renew_loan(loan_id)}


@app.get("/api/repair-options")
def repair_options() -> dict[str, Any]:
    return {"options": public_repair_options()}


@app.get("/api/repairs", dependencies=[Depends(require_user)])
def repairs() -> dict[str, Any]:
    return {"repairs": db.list_repairs()}


@app.post("/api/repairs", status_code=201, dependencies=[Depends(require_user)])
def create_repair(payload: RepairCreate) -> dict[str, Any]:
    repair = db.create_repair(payload.optionId, payload.location, payload.description)
    return {"repair": repair}


@app.get("/api/timetable/week")
def timetable_week(date: str | None = None) -> dict[str, Any]:
    return db.get_week_timetable(date)


@app.get("/api/timetable")
def timetable_day(date: str | None = None) -> dict[str, Any]:
    return db.get_day_timetable(date)


_SERVICE_LINKS = {
    "my_bookings": "前往我的预约",
    "classroom_booking": "打开教室预定",
    "timetable": "查看我的课表",
    "repair": "打开后勤报修",
    "repair_records": "查看报修记录",
    "library": "打开图书借阅",
    "library_loans": "查看我的借阅",
}


def _chat_link(response: dict[str, Any]) -> dict[str, str] | None:
    """Optional link shown after an agent message to the matching service page."""
    if response.get("pendingAction") is not None:
        # A pending confirmation card is the next action; don't navigate away first.
        return None
    names = {
        event.get("name")
        for event in (response.get("events") or [])
        if isinstance(event, dict) and event.get("name")
    }
    target: str | None = None
    if "get_timetable" in names:
        target = "timetable"
    elif "list_bookings" in names or "cancel_booking" in names:
        target = "my_bookings"
    elif "list_repairs" in names:
        target = "repair_records"
    elif "list_repair_options" in names:
        target = "repair"
    elif "submit_repair" in names:
        target = "repair"
    elif "search_books" in names:
        target = "library"
    elif names & {"list_library_loans", "return_book", "renew_loan"}:
        target = "library_loans"
    elif "borrow_book" in names:
        target = "library"
    elif names & {"search_classrooms", "list_day_classrooms", "book_classroom"}:
        target = "classroom_booking"
    if target is None:
        return None
    return {"label": _SERVICE_LINKS[target], "target": target}


def _confirm_link(response: dict[str, Any]) -> dict[str, str] | None:
    if response.get("status") != "confirmed":
        return None
    if response.get("actionType") == "repair" or response.get("repair") is not None:
        return {"label": _SERVICE_LINKS["repair_records"], "target": "repair_records"}
    if response.get("loan") is not None or str(response.get("actionType", "")).startswith("library_"):
        return {"label": _SERVICE_LINKS["library_loans"], "target": "library_loans"}
    if response.get("booking") is not None or response.get("actionType") in {"book", "cancel"}:
        return {"label": _SERVICE_LINKS["my_bookings"], "target": "my_bookings"}
    return None


def _assert_session_access(session_id: str | None) -> None:
    """Reject attempts to reuse another account's conversation by session id."""
    sid = (session_id or "").strip()
    if not sid:
        return
    owner = db.get_session_owner(sid)
    if owner is not None and owner != current_username():
        raise HTTPException(status_code=404, detail="会话不存在或已失效")


@app.post("/api/agent/chat", dependencies=[Depends(require_user)])
async def agent_chat(payload: ChatRequest) -> dict[str, Any]:
    _assert_session_access(payload.sessionId)
    try:
        response = await agent.chat(payload.sessionId, payload.message)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    response["link"] = _chat_link(response)
    return response


@app.post("/api/agent/confirm", dependencies=[Depends(require_user)])
async def agent_confirm(payload: ConfirmRequest) -> dict[str, Any]:
    _assert_session_access(payload.sessionId)
    response = await agent.confirm_action(payload.sessionId, payload.actionId, payload.approved)
    response["link"] = _confirm_link(response)
    return response


app.mount("/admin", StaticFiles(directory=str(ADMIN_DIR), html=True), name="admin")
app.mount("/web", StaticFiles(directory=str(WEB_DIR), html=True), name="user-web")
