# SeatLock — High-Concurrency Ticket Booking API

A high-concurrency ticket reservation and booking engine built with **FastAPI**, **PostgreSQL**, **Redis 7**, and **Docker**.  
Designed to eliminate race conditions and double bookings under extreme concurrent traffic using row-level database locking and a resilient cache-aside layer.

---

## 🚀 Key Highlights

- **Zero Race Conditions**: Strict SELECT ... FOR UPDATE row-level locking inside ACID transactions prevents double bookings.
- **Fail-Open Redis Cache**: Caches seat availability lookups with 60s TTL, delivering a **6.3x latency speedup** (~1.9ms vs ~12ms) while gracefully falling back to PostgreSQL if Redis is unavailable.
- **JWT Authentication**: Secure user registration and token-based session management.
- **Stress-Tested Concurrency**: Automated concurrency test suite simulating 300 simultaneous booking requests on the same seat.

---

## 🛠️ Architecture

`	ext
Client (Web / Mobile / Postman)
        |
        | HTTP + JWT Bearer Token
        |
   FastAPI App (port 8000)
   ├── /api/auth/*       → Register, Login (JWT)
   ├── /api/events/*     → List events, seat availability (Redis cached)
   ├── /api/book/*       → Book seat (SELECT FOR UPDATE + ACID)
   └── /api/bookings/*   → View / cancel bookings
        |
        ├── PostgreSQL (port 5432) — persistent source of truth
        └── Redis (port 6379)      — seat availability cache
`

---

## 📦 Tech Stack

| Layer | Technology |
|---|---|
| Framework | FastAPI 0.111 |
| Database | PostgreSQL 15 |
| Cache | Redis 7 |
| Auth | JWT (python-jose + bcrypt) |
| ORM | SQLAlchemy 2.0 |
| Containerization | Docker + Docker Compose |

---

## ⚡ Quick Start

### Prerequisites
- Docker Desktop installed and running

### 1. Clone and Run Containers
`ash
git clone https://github.com/Charan-git-0-0/SeatLock.git
cd SeatLock
docker-compose up --build
`

### 2. Seed Initial Event Data
`ash
docker exec -it ticket_api python scripts/seed.py
`

### 3. Interactive API Documentation
Visit [http://localhost:8000/docs](http://localhost:8000/docs) for the interactive Swagger UI.

---

## 📖 API Reference

### Auth
`ash
# Register
curl -X POST http://localhost:8000/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","email":"alice@test.com","password":"pass123"}'

# Login -> copy the access_token
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"pass123"}'
`

### Events
`ash
# List all events
curl http://localhost:8000/api/events/

# Get seat availability (Redis cached — ~1.9ms on warm requests)
curl http://localhost:8000/api/events/1/seats
`

### Bookings (JWT required)
`ash
export TOKEN="your_access_token_here"

# Book a seat
curl -X POST http://localhost:8000/api/book/1 \
  -H "Authorization: Bearer "

# View your bookings
curl http://localhost:8000/api/my-bookings \
  -H "Authorization: Bearer "

# Cancel a booking
curl -X DELETE http://localhost:8000/api/bookings/1 \
  -H "Authorization: Bearer "
`

---

## 🧠 Core Engineering Principles

### 1. Redis Cache-Aside with Fail-Open Fallback
Seat availability is cached in Redis with a 60-second TTL:
`	ext
GET /api/events/1/seats
  └─ Check Redis "event:1:seats"
       ├─ HIT  → return cached data (~1.9ms)
       └─ MISS → query PostgreSQL (~12ms) → store in Redis → return
`
**Fail-Open Resilience**: If Redis goes down, the application silently routes reads to PostgreSQL without throwing 500 errors.

### 2. SELECT FOR UPDATE Row Locking
Prevents double-booking when concurrent requests compete for the last available seat:
`sql
-- Generated via SQLAlchemy with_for_update()
SELECT * FROM seats WHERE id = 1 FOR UPDATE;
`
- Request 1 acquires the row lock.
- Concurrent requests 2–300 block at the SELECT until Transaction 1 commits.
- Request 1 marks seat reserved, creates booking, commits, and releases lock.
- Requests 2–300 read is_available = False and receive a clean 409 Conflict.

### 3. ACID Guarantees
`python
seat.is_available = False    # Op 1: mutate seat state
db.add(booking)              # Op 2: create booking record
db.commit()                  # Both ops succeed atomically or both roll back
`

---

## 📊 Benchmark & Concurrency Testing

`ash
# Execute concurrency stress test
python tests/test_concurrency.py
`

`	ext
RESULTS
──────────────────────────────────────────────
  ✅ Successful bookings : 1
  🚫 Conflicts (409)     : 299
  ❌ Errors              : 0

🎉 PASS: Exactly 1 booking confirmed, 0 double bookings.
   Row locking (SELECT FOR UPDATE) working correctly.
`

---

## 📂 Project Structure

`	ext
SeatLock/
├── app/
│   ├── main.py              # FastAPI entry point
│   ├── database.py          # PostgreSQL + SQLAlchemy setup
│   ├── redis_client.py      # Redis client with fail-open logic
│   ├── models.py            # ORM models (User, Event, Seat, Booking)
│   ├── schemas.py           # Pydantic request/response validation
│   ├── auth.py              # JWT creation + verification
│   ├── routers/
│   │   ├── auth.py          # /api/auth/*
│   │   ├── events.py        # /api/events/*
│   │   └── bookings.py      # /api/book/*, /api/bookings/*
│   └── services/
│       ├── booking.py       # SELECT FOR UPDATE booking logic
│       └── cache.py         # Cache-aside pattern
├── scripts/
│   └── seed.py              # Seed events + seats
├── tests/
│   └── test_concurrency.py  # 300-user stress test
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
`

---

## 📄 License
MIT © Charan-git-0-0