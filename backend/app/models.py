"""Request models for the HTTP API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    displayName: str | None = Field(default=None, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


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


class LostFoundCreate(BaseModel):
    kind: Literal["lost", "found"]
    title: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=20)
    location: str = Field(min_length=1, max_length=60)
    eventDate: str = Field(min_length=10, max_length=10)
    description: str = Field(default="", max_length=300)
    contact: str = Field(default="", max_length=60)


class CampusCardTopUp(BaseModel):
    amount: int = Field(ge=1, le=500)


class SeatReservationCreate(BaseModel):
    seatId: int
    date: str
    startTime: str
    endTime: str


class MessageSendRequest(BaseModel):
    content: str = Field(min_length=1, max_length=500)


class MailSendRequest(BaseModel):
    to: str = Field(min_length=1, max_length=120)
    subject: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=3000)


class AdminRepairUpdate(BaseModel):
    status: Literal["submitted", "in_progress", "completed", "cancelled"]


class AdminBookCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    author: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=40)
    callNumber: str = Field(min_length=1, max_length=60)
    totalCopies: int = Field(ge=1, le=999)
    description: str = Field(default="", max_length=500)


class AdminBookUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    author: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=40)
    callNumber: str = Field(min_length=1, max_length=60)
    totalCopies: int = Field(ge=0, le=999)
    description: str = Field(default="", max_length=500)
