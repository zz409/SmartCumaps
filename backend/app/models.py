"""Request models for the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class BookingCreate(BaseModel):
    classroomId: int
    date: str
    startTime: str
    endTime: str
    purpose: str = Field(default="学习自习", max_length=100)


class BookBorrowRequest(BaseModel):
    bookId: int


class RepairCreate(BaseModel):
    optionId: str = Field(min_length=1, max_length=50)
    location: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)


class ChatRequest(BaseModel):
    sessionId: str | None = None
    message: str = Field(min_length=1, max_length=2000)


class ConfirmRequest(BaseModel):
    sessionId: str
    actionId: str
    approved: bool
