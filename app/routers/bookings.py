"""
routers/bookings.py - Booking creation and management endpoints.
All endpoints require JWT authentication.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app import models, schemas
from app.auth import get_current_user
from app.services.booking import book_seat, cancel_booking

router = APIRouter(prefix="/api", tags=["Bookings"])


@router.post("/book/{seat_id}", response_model=schemas.BookingResponse, status_code=201)
def create_booking(
    seat_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Book a specific seat. JWT required.

    Uses SELECT FOR UPDATE row locking to prevent double bookings
    under concurrent load. Exactly one booking is created even if
    300 users hit this endpoint simultaneously for the same seat.
    """
    booking = book_seat(seat_id=seat_id, user_id=current_user.id, db=db)
    # Eagerly load relationships for response serialization
    db.refresh(booking)
    booking.seat   # trigger lazy load
    booking.event  # trigger lazy load
    return booking.to_dict()


@router.get("/my-bookings", response_model=list[schemas.BookingResponse])
def my_bookings(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """List all bookings for the authenticated user."""
    bookings = (
        db.query(models.Booking)
        .filter(models.Booking.user_id == current_user.id)
        .order_by(models.Booking.booked_at.desc())
        .all()
    )
    # Force load relationships
    for b in bookings:
        b.seat
        b.event
    return [b.to_dict() for b in bookings]


@router.get("/bookings/{booking_id}", response_model=schemas.BookingResponse)
def get_booking(
    booking_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Get a specific booking by ID (must belong to authenticated user)."""
    booking = (
        db.query(models.Booking)
        .filter(
            models.Booking.id == booking_id,
            models.Booking.user_id == current_user.id
        )
        .first()
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    booking.seat
    booking.event
    return booking.to_dict()


@router.delete("/bookings/{booking_id}", response_model=schemas.BookingCancelResponse)
def cancel_booking_endpoint(
    booking_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Cancel a booking and release the seat back to available.
    Uses row locking to ensure concurrent cancellations are handled safely.
    Redis cache is invalidated so released seat appears available immediately.
    """
    booking = cancel_booking(booking_id=booking_id, user_id=current_user.id, db=db)
    return {
        "message": "Booking cancelled successfully",
        "booking_id": booking.id,
        "seat_released": f"Seat {booking.seat.seat_number} is now available again",
    }
