"""Account registration, login and bearer-token authentication."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request

from .db import DataStore
from .identity import (
    TOKEN_TTL_DAYS,
    hash_password,
    hash_token,
    new_token,
    normalize_username,
    reset_current_username,
    set_current_username,
    validate_password,
    validate_username,
    verify_password,
)
from .models import LoginRequest, RegisterRequest
from .timeutil import now_sh


def _public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "username": user["username"],
        "displayName": user["displayName"],
        "createdAt": user["createdAt"],
    }


def create_auth_router(
    db: DataStore,
) -> tuple[APIRouter, Callable[..., AsyncIterator[dict[str, Any]]]]:
    """Build the auth router and the reusable protected-endpoint dependency."""

    async def require_user(request: Request) -> AsyncIterator[dict[str, Any]]:
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        token = token.strip()
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(
                status_code=401,
                detail="请先登录账号",
                headers={"WWW-Authenticate": "Bearer"},
            )
        user = db.get_user_by_token(hash_token(token))
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="登录已过期，请重新登录",
                headers={"WWW-Authenticate": "Bearer"},
            )
        marker = set_current_username(user["username"])
        request.state.user = user
        request.state.auth_token = token
        try:
            yield user
        finally:
            reset_current_username(marker)

    router = APIRouter(prefix="/api/auth", tags=["auth"])

    def issue_session(user: dict[str, Any]) -> dict[str, Any]:
        raw_token = new_token()
        expires_at = now_sh() + timedelta(days=TOKEN_TTL_DAYS)
        db.create_auth_token(
            hash_token(raw_token),
            int(user["id"]),
            expires_at.isoformat(timespec="seconds"),
        )
        return {
            "token": raw_token,
            "expiresAt": expires_at.isoformat(timespec="seconds"),
            "user": _public_user(user),
        }

    @router.post("/register", status_code=201)
    def register(payload: RegisterRequest) -> dict[str, Any]:
        try:
            username = validate_username(payload.username)
            password = validate_password(payload.password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        display_name = " ".join((payload.displayName or "").split()) or username
        if len(display_name) > 30:
            raise HTTPException(status_code=400, detail="昵称最多 30 个字符")
        if db.get_user_by_username(username) is not None:
            raise HTTPException(status_code=409, detail="该账号已注册，请直接登录")
        user = db.create_user(
            username,
            display_name,
            hash_password(password),
            initial_password=password,
        )
        return issue_session(user)

    @router.post("/login")
    def login(payload: LoginRequest) -> dict[str, Any]:
        username = normalize_username(payload.username)
        record = db.get_user_by_username(username)
        if record is None or not verify_password(payload.password, record["passwordHash"]):
            raise HTTPException(
                status_code=401,
                detail="账号或密码不正确",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return issue_session(record)

    @router.get("/me")
    def me(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        return {"user": _public_user(user)}

    @router.post("/logout")
    def logout(
        request: Request,
        _user: dict[str, Any] = Depends(require_user),
    ) -> dict[str, Any]:
        token = getattr(request.state, "auth_token", "")
        if token:
            db.delete_auth_token(hash_token(token))
        return {"ok": True}

    return router, require_user
