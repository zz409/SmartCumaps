"""REST endpoints for the previously-placeholder campus life services."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .db import DataStore
from .models import CampusCardTopUp, LostFoundCreate, SeatReservationCreate
from .shuttle import shuttle_overview
from .timeutil import parse_date, today_sh


def create_services_router(
    db: DataStore,
    require_user: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["campus-services"])

    # ------------------------------------------------------------- lost & found

    @router.get("/lost-found")
    def lost_found(_user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        return {"items": db.list_lost_found()}

    @router.post("/lost-found", status_code=201)
    def create_lost_found(
        payload: LostFoundCreate,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        title = payload.title.strip()
        category = payload.category.strip()
        location = payload.location.strip()
        description = payload.description.strip()
        contact = payload.contact.strip()
        if not title:
            raise HTTPException(status_code=400, detail="请填写物品名称")
        if not category:
            raise HTTPException(status_code=400, detail="请选择物品分类")
        if not location:
            raise HTTPException(status_code=400, detail="请填写丢失或拾取地点")
        try:
            event_date = parse_date(payload.eventDate)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if event_date > today_sh():
            raise HTTPException(status_code=400, detail="事发日期不能晚于今天")
        item = db.create_lost_found(
            payload.kind,
            title,
            category,
            location,
            event_date.isoformat(),
            description,
            contact,
        )
        return {"item": item}

    @router.post("/lost-found/{item_id}/close")
    def close_lost_found(
        item_id: int,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {"item": db.close_lost_found(item_id)}

    # ------------------------------------------------------------- campus card

    @router.get("/campus-card")
    def campus_card(_user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        return db.get_campus_card()

    @router.post("/campus-card/topup")
    def top_up_campus_card(
        payload: CampusCardTopUp,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return db.top_up_campus_card(payload.amount)

    # ----------------------------------------------------------------- shuttle

    @router.get("/shuttle/routes")
    def shuttle_routes(
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return shuttle_overview()

    # ---------------------------------------------------------- library seats

    @router.get("/library/seats/availability")
    def library_seat_availability(
        date: str | None = None,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return db.seat_availability(date or today_sh().isoformat())

    @router.get("/library/seats/reservations")
    def library_seat_reservations(
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {"reservations": db.list_seat_reservations()}

    @router.post("/library/seats/reservations", status_code=201)
    def reserve_library_seat(
        payload: SeatReservationCreate,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        reservation = db.create_seat_reservation(
            payload.seatId,
            payload.date,
            payload.startTime,
            payload.endTime,
        )
        return {"reservation": reservation}

    @router.delete("/library/seats/reservations/{reservation_id}")
    def cancel_library_seat_reservation(
        reservation_id: int,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {"reservation": db.cancel_seat_reservation(reservation_id)}

    return router
