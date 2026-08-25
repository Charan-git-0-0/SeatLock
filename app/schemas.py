"""
schemas.py - Pydantic models for request validation and response serialization.
Pydantic validates incoming JSON and shapes outgoing JSON automatically.
"""
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, EmailStr, field_validator


# ─── Auth Schemas ──────────────────────────────────────────────────────────────

class UserRegister(BaseModel):
    username: str
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_min_length(cls, v):
        if len(v) < 6:
            raise ValueError("Password must be at least 6 characters")
        return v


class UserLogin(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: int
    username: str
    email: str

    class Config:
        from_attributes = True


# ─── Event Schemas ─────────────────────────────────────────────────────────────

class EventResponse(BaseModel):
    id: int
    name: str
    venue: str
    event_date: datetime
    description: str | None
    total_seats: int

    class Config:
        from_attributes = True


# ─── Seat Schemas ──────────────────────────────────────────────────────────────

class SeatResponse(BaseModel):
    id: int
    seat_number: str
    category: str
    price: Decimal
    is_available: bool

    class Config:
        from_attributes = True


class SeatsListResponse(BaseModel):
    event_id: int
    event_name: str
    total_seats: int
    available_seats: int
    seats: list[SeatResponse]


# ─── Booking Schemas ───────────────────────────────────────────────────────────

class BookingResponse(BaseModel):
    id: int
    user_id: int
    seat_id: int
    event_id: int
    status: str
    booked_at: datetime
    seat_number: str | None = None
    event_name: str | None = None

    class Config:
        from_attributes = True


class BookingCancelResponse(BaseModel):
    message: str
    booking_id: int
    seat_released: str


# ─── Generic ───────────────────────────────────────────────────────────────────

class MessageResponse(BaseModel):
    message: str
