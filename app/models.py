"""
models.py - SQLAlchemy ORM models (maps Python classes to DB tables).
"""
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Boolean, Numeric,
    DateTime, ForeignKey, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id         = Column(Integer, primary_key=True, index=True)
    username   = Column(String(50), unique=True, nullable=False, index=True)
    email      = Column(String(100), unique=True, nullable=False)
    password   = Column(String(255), nullable=False)  # bcrypt hashed
    created_at = Column(DateTime, default=datetime.utcnow)

    bookings = relationship("Booking", back_populates="user")

    def to_dict(self):
        return {"id": self.id, "username": self.username, "email": self.email}


class Event(Base):
    __tablename__ = "events"

    id          = Column(Integer, primary_key=True, index=True)
    name        = Column(String(200), nullable=False)      # "IPL Final - CSK vs MI"
    venue       = Column(String(200), nullable=False)      # "Chepauk Stadium, Chennai"
    event_date  = Column(DateTime, nullable=False)
    description = Column(String(500), nullable=True)
    total_seats = Column(Integer, nullable=False)
    created_at  = Column(DateTime, default=datetime.utcnow)

    seats    = relationship("Seat", back_populates="event")
    bookings = relationship("Booking", back_populates="event")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "venue": self.venue,
            "event_date": self.event_date.isoformat(),
            "description": self.description,
            "total_seats": self.total_seats,
        }


class Seat(Base):
    __tablename__ = "seats"

    id           = Column(Integer, primary_key=True, index=True)
    event_id     = Column(Integer, ForeignKey("events.id"), nullable=False)
    seat_number  = Column(String(10), nullable=False)   # "A1", "VIP-5", "G-42"
    category     = Column(String(20), nullable=False)   # "GENERAL", "VIP", "PREMIUM"
    price        = Column(Numeric(10, 2), nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)

    event   = relationship("Event", back_populates="seats")
    booking = relationship("Booking", back_populates="seat", uselist=False)

    # Each seat number must be unique within an event
    __table_args__ = (
        UniqueConstraint("event_id", "seat_number", name="uq_event_seat"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "seat_number": self.seat_number,
            "category": self.category,
            "price": float(self.price),
            "is_available": self.is_available,
        }


class Booking(Base):
    __tablename__ = "bookings"

    id        = Column(Integer, primary_key=True, index=True)
    user_id   = Column(Integer, ForeignKey("users.id"), nullable=False)
    seat_id   = Column(Integer, ForeignKey("seats.id"), unique=True, nullable=False)
    event_id  = Column(Integer, ForeignKey("events.id"), nullable=False)
    status    = Column(String(20), default="CONFIRMED", nullable=False)
    booked_at = Column(DateTime, default=datetime.utcnow)

    user  = relationship("User", back_populates="bookings")
    seat  = relationship("Seat", back_populates="booking")
    event = relationship("Event", back_populates="bookings")

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "seat_id": self.seat_id,
            "event_id": self.event_id,
            "status": self.status,
            "booked_at": self.booked_at.isoformat(),
            "seat_number": self.seat.seat_number if self.seat else None,
            "event_name": self.event.name if self.event else None,
        }
