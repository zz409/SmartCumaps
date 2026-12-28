"""Administrator API endpoints used by the web console."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from .db import DataStore
from .models import AdminBookCreate, AdminBookUpdate, AdminRepairUpdate


def create_admin_router(db: DataStore) -> APIRouter:
    router = APIRouter(prefix="/api/admin", tags=["admin"])

    @router.get("/accounts")
    def admin_accounts() -> dict[str, Any]:
        return {"accounts": db.list_accounts()}

    @router.get("/bookings")
    def admin_bookings() -> dict[str, Any]:
        return {"bookings": db.list_all_bookings()}

    @router.post("/bookings/{booking_id}/cancel")
    def admin_cancel_booking(booking_id: int) -> dict[str, Any]:
        return {"booking": db.cancel_booking(booking_id, enforce_owner=False)}

    @router.get("/repairs")
    def admin_repairs() -> dict[str, Any]:
        return {"repairs": db.list_repairs(include_all=True)}

    @router.patch("/repairs/{repair_id}")
    def admin_update_repair(
        repair_id: int, payload: AdminRepairUpdate
    ) -> dict[str, Any]:
        return {"repair": db.update_repair_status(repair_id, payload.status)}

    @router.get("/loans")
    def admin_loans() -> dict[str, Any]:
        return {"loans": db.list_loans(include_returned=True, include_all=True)}

    @router.post("/loans/{loan_id}/return")
    def admin_return_loan(loan_id: int) -> dict[str, Any]:
        return {"loan": db.return_loan(loan_id, enforce_owner=False)}

    @router.post("/loans/{loan_id}/renew")
    def admin_renew_loan(loan_id: int) -> dict[str, Any]:
        return {"loan": db.renew_loan(loan_id, enforce_owner=False)}

    @router.get("/books")
    def admin_books() -> dict[str, Any]:
        return {"books": db.list_books()}

    @router.post("/books", status_code=201)
    def admin_create_book(payload: AdminBookCreate) -> dict[str, Any]:
        return {
            "book": db.create_book(
                payload.title,
                payload.author,
                payload.category,
                payload.callNumber,
                payload.totalCopies,
                payload.description,
            )
        }

    @router.put("/books/{book_id}")
    def admin_update_book(book_id: int, payload: AdminBookUpdate) -> dict[str, Any]:
        return {
            "book": db.update_book(
                book_id,
                payload.title,
                payload.author,
                payload.category,
                payload.callNumber,
                payload.totalCopies,
                payload.description,
            )
        }

    @router.delete("/books/{book_id}")
    def admin_delete_book(book_id: int) -> dict[str, Any]:
        db.delete_book(book_id)
        return {"deleted": True, "id": book_id}

    return router
