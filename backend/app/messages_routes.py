"""Authenticated one-to-one private messaging endpoints."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .db import DataStore
from .models import MessageSendRequest


def create_messages_router(
    db: DataStore,
    require_user: Callable[..., Any],
) -> APIRouter:
    router = APIRouter(prefix="/api", tags=["messages"])

    @router.get("/messages/conversations")
    def conversations(
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return db.list_conversations()

    @router.get("/messages/unread-count")
    def unread_count(
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {"unread": db.unread_message_count()}

    @router.get("/messages/with/{username}")
    def message_thread(
        username: str,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return db.get_message_thread(username)

    @router.post("/messages/with/{username}", status_code=201)
    def send_message(
        username: str,
        payload: MessageSendRequest,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        content = payload.content.strip()
        if not content:
            raise HTTPException(status_code=400, detail="私信内容不能为空")
        if len(content) > 500:
            raise HTTPException(status_code=400, detail="私信内容最多 500 个字符")
        return {"message": db.send_private_message(username, content)}

    @router.post("/messages/with/{username}/read")
    def mark_read(
        username: str,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        return {"marked": db.mark_messages_read(username)}

    @router.get("/users/search")
    def search_users(
        q: str = "",
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        text = q.strip()
        if not text:
            return {"users": []}
        return {"users": db.search_users(text)}

    return router
