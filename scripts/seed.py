"""
scripts/seed.py - Populate the database with sample events and seats.

Run this after docker-compose up:
  docker exec -it ticket_api python scripts/seed.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta
from app.database import SessionLocal, create_tables
from app.models import Event, Seat, Booking

# Seat layout per event
SEAT_LAYOUT = [
    # (category, prefix, count, price)
    ("VIP",     "VIP",  10, 5000.00),
    ("PREMIUM", "P",    20, 2500.00),
    ("GENERAL", "G",    30,  800.00),
]

EVENTS = [
    {
        "name": "IPL Final 2025 — CSK vs MI",
        "venue": "MA Chidambaram Stadium, Chennai",
        "event_date": datetime.utcnow() + timedelta(days=10),
        "description": "The biggest cricket match of the year!",
        "total_seats": 60,
    },
    {
        "name": "Coldplay World Tour — Mumbai Night 1",
        "venue": "DY Patil Stadium, Navi Mumbai",
        "event_date": datetime.utcnow() + timedelta(days=30),
        "description": "Coldplay live in India — Music of the Spheres tour",
        "total_seats": 60,
    },
    {
        "name": "TechSummit India 2025",
        "venue": "Bangalore International Exhibition Centre",
        "event_date": datetime.utcnow() + timedelta(days=5),
        "description": "Annual tech conference with 50+ speakers",
        "total_seats": 60,
    },
]


def seed():
    create_tables()
    db = SessionLocal()

    try:
        # Clear existing data and reset identity sequences (Postgres)
        from sqlalchemy import text
        db.execute(text("TRUNCATE TABLE bookings, seats, events RESTART IDENTITY CASCADE;"))
        db.commit()

        for event_data in EVENTS:
            # Create event
            event = Event(**event_data)
            db.add(event)
            db.flush()  # Get event.id without committing

            # Create seats for this event
            seat_num = 1
            for category, prefix, count, price in SEAT_LAYOUT:
                for i in range(1, count + 1):
                    seat = Seat(
                        event_id=event.id,
                        seat_number=f"{prefix}-{i:02d}",
                        category=category,
                        price=price,
                        is_available=True,
                    )
                    db.add(seat)
                    seat_num += 1

            print(f"✅ Created event: {event.name} ({seat_num - 1} seats)")

        db.commit()
        print("\n🎉 Database seeded successfully!")
        print("   3 events × 60 seats each = 180 total seats")

    except Exception as e:
        db.rollback()
        print(f"❌ Seeding failed: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
