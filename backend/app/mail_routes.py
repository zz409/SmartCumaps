"""In-app campus mailbox endpoints (not connected to external SMTP)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends

from .db import DataStore
from .models import MailSendRequest


def create_mail_router(
    db: DataStore,
    require_user: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api/mail", tags=["campus-mail"])

    @router.get("")
    def mailbox(_user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        return db.get_mailbox()

    @router.get("/unread-count")
    def unread_count(
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {"unread": db.unread_email_count()}

    @router.post("", status_code=201)
    def send_email(
        payload: MailSendRequest,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {
            "email": db.send_email(payload.to, payload.subject, payload.body)
        }

    @router.get("/{email_id}")
    def get_email(
        email_id: int,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {"email": db.get_email(email_id)}

    @router.post("/{email_id}/delete")
    def delete_email(
        email_id: int,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return db.delete_email(email_id)

    return router
