"""
services/booking.py - Core booking logic with row-level locking and ACID transactions.

The critical problem: Two users book the LAST seat simultaneously.
Without locking:
  - Both users read seat → is_available = True
  - Both write → is_available = False
  - Both get a booking confirmation → DOUBLE BOOKING

The solution: SELECT ... FOR UPDATE
  - Row is locked the moment it is read inside a transaction
  - Second user WAITS at the SELECT until the first transaction commits
  - First user books → commits → lock released
  - Second user reads → is_available = False → gets 409 Conflict
  - Result: exactly 1 booking, zero overselling

ACID guarantees:
  - Atomic:      seat update + booking insert succeed or fail together
  - Consistent:  DB never left with a booking pointing to an available seat
  - Isolated:    SELECT FOR UPDATE prevents dirty reads between transactions
  - Durable:     PostgreSQL WAL ensures committed data survives crashes
"""
import logging
from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from app import models
from app.services.cache import invalidate_seat_cache

logger = logging.getLogger(__name__)


def book_seat(seat_id: int, user_id: int, db: Session) -> models.Booking:
    """
    Book a seat with ACID transaction + SELECT FOR UPDATE row locking.

    Steps:
      1. Begin transaction (implicit with SQLAlchemy)
      2. Lock the seat row with FOR UPDATE — no other transaction can modify it
      3. Check availability — raise 409 if already booked
      4. Check user hasn't already booked this seat
      5. Mark seat as unavailable
      6. Create booking record
      7. Commit — atomic: both changes persist or neither does
      8. Invalidate Redis cache — stale availability data cleared
    """
    try:
        # ── Step 1+2: Lock the seat row ──────────────────────────────────────
        # with_for_update() translates to: SELECT ... FOR UPDATE in SQL
        # Any concurrent transaction trying to read/lock this row WAITS here
        seat = (
            db.query(models.Seat)
            .filter(models.Seat.id == seat_id)
            .with_for_update()          # ← THE KEY: acquires row-level lock
            .first()
        )

        if not seat:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Seat {seat_id} not found"
            )

        # ── Step 3: Check availability ───────────────────────────────────────
        if not seat.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Seat {seat.seat_number} is already booked"
            )

        # ── Step 4: Prevent duplicate bookings by the same user ──────────────
        existing = (
            db.query(models.Booking)
            .filter(
                models.Booking.user_id == user_id,
                models.Booking.event_id == seat.event_id,
                models.Booking.status == "CONFIRMED"
            )
            .first()
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already have a booking for this event"
            )

        # ── Step 5: Mark seat as unavailable ────────────────────────────────
        seat.is_available = False

        # ── Step 6: Create booking record ────────────────────────────────────
        booking = models.Booking(
            user_id=user_id,
            seat_id=seat_id,
            event_id=seat.event_id,
            status="CONFIRMED",
        )
        db.add(booking)

        # ── Step 7: Commit — atomic, both changes or neither ─────────────────
        db.commit()
        db.refresh(booking)

        logger.info(f"Booking confirmed: user={user_id} seat={seat.seat_number} event={seat.event_id}")

        # ── Step 8: Invalidate Redis cache ───────────────────────────────────
        # Next GET /events/{id}/seats will reflect the updated availability
        invalidate_seat_cache(seat.event_id)

        return booking

    except HTTPException:
        db.rollback()
        raise  # Re-raise HTTP exceptions as-is

    except Exception as e:
        # Unexpected error — rollback ensures DB is in consistent state
        db.rollback()
        logger.error(f"Unexpected error during booking: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Booking failed due to an internal error"
        )


def cancel_booking(booking_id: int, user_id: int, db: Session) -> models.Booking:
    """
    Cancel a booking and release the seat back to available.
    Uses row locking on both the booking and seat rows.
    """
    try:
        # Lock the booking row
        booking = (
            db.query(models.Booking)
            .filter(
                models.Booking.id == booking_id,
                models.Booking.user_id == user_id
            )
            .with_for_update()
            .first()
        )

        if not booking:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Booking not found or does not belong to you"
            )

        if booking.status == "CANCELLED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Booking is already cancelled"
            )

        event_id = booking.event_id

        # Mark booking as cancelled
        booking.status = "CANCELLED"

        # Release the seat back to available
        seat = db.query(models.Seat).filter(models.Seat.id == booking.seat_id).with_for_update().first()
        if seat:
            seat.is_available = True

        db.commit()
        db.refresh(booking)

        logger.info(f"Booking {booking_id} cancelled by user {user_id}")

        # Invalidate cache so released seat appears as available
        invalidate_seat_cache(event_id)

        return booking

    except HTTPException:
        db.rollback()
        raise

    except Exception as e:
        db.rollback()
        logger.error(f"Unexpected error during cancellation: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Cancellation failed due to an internal error"
        )
