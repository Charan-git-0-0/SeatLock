"""
tests/test_concurrency.py - Concurrent booking stress test.

Simulates 300 users simultaneously trying to book the same seat.
Expected result: exactly 1 success, 299 "already booked" rejections.
This proves the SELECT FOR UPDATE row locking works correctly.

Run with:
  python tests/test_concurrency.py
  (while docker-compose is running)
"""
import asyncio
import time
import httpx

BASE_URL = "http://localhost:8000"

# ─── Helper functions ─────────────────────────────────────────────────────────

async def register_and_login(client: httpx.AsyncClient, index: int) -> str | None:
    """Register a test user and return their JWT access token."""
    username = f"testuser_{index}"
    password = "testpass123"
    email    = f"user{index}@test.com"

    # Register (ignore if already exists)
    await client.post(f"{BASE_URL}/api/auth/register", json={
        "username": username,
        "email": email,
        "password": password,
    })

    # Login
    resp = await client.post(f"{BASE_URL}/api/auth/login", json={
        "username": username,
        "password": password,
    })
    if resp.status_code == 200:
        return resp.json()["access_token"]
    return None


async def book_seat(client: httpx.AsyncClient, seat_id: int, token: str) -> dict:
    """Attempt to book a seat and return the result."""
    start = time.perf_counter()
    resp = await client.post(
        f"{BASE_URL}/api/book/{seat_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0,
    )
    duration_ms = (time.perf_counter() - start) * 1000
    return {
        "status_code": resp.status_code,
        "duration_ms": round(duration_ms, 2),
        "body": resp.json(),
    }


# ─── Test: 300 concurrent users, 1 seat ──────────────────────────────────────

async def test_concurrent_booking(seat_id: int = 1, num_users: int = 300):
    print(f"\n{'='*60}")
    print(f"CONCURRENCY TEST: {num_users} users → seat #{seat_id}")
    print(f"{'='*60}\n")

    limits = httpx.Limits(max_connections=500, max_keepalive_connections=500)
    async with httpx.AsyncClient(limits=limits, timeout=60.0) as client:
        # Step 1: Register all users and get tokens
        print(f"📋 Registering {num_users} test users (concurrency limit = 10)...")
        sem = asyncio.Semaphore(10)
        async def register_with_sem(i):
            async with sem:
                return await register_and_login(client, i)
        token_tasks = [register_with_sem(i) for i in range(num_users)]
        tokens = await asyncio.gather(*token_tasks)
        valid_tokens = [t for t in tokens if t is not None]
        print(f"✅ Got {len(valid_tokens)} valid tokens\n")

        # Step 2: ALL users attempt to book the SAME seat simultaneously
        print(f"🚀 Firing {len(valid_tokens)} concurrent booking requests...")
        overall_start = time.perf_counter()

        booking_tasks = [book_seat(client, seat_id, token) for token in valid_tokens]
        results = await asyncio.gather(*booking_tasks)

        total_time = (time.perf_counter() - overall_start) * 1000

    # Step 3: Analyse results
    successes = [r for r in results if r["status_code"] == 201]
    conflicts = [r for r in results if r["status_code"] == 409]
    errors    = [r for r in results if r["status_code"] not in (201, 409)]

    durations = [r["duration_ms"] for r in results]
    avg_ms  = sum(durations) / len(durations)
    min_ms  = min(durations)
    max_ms  = max(durations)

    print(f"\n{'─'*60}")
    print(f"RESULTS")
    print(f"{'─'*60}")
    print(f"  ✅ Successful bookings : {len(successes)}")
    print(f"  🚫 Conflicts (409)     : {len(conflicts)}")
    print(f"  ❌ Errors              : {len(errors)}")
    print(f"\nPERFORMANCE")
    print(f"{'─'*60}")
    print(f"  Total time             : {total_time:.0f}ms")
    print(f"  Avg request latency    : {avg_ms:.1f}ms")
    print(f"  Min latency            : {min_ms:.1f}ms")
    print(f"  Max latency            : {max_ms:.1f}ms")
    print(f"  Throughput             : {len(results) / (total_time/1000):.0f} req/sec")
    print(f"{'─'*60}")

    # Assertions
    assert len(successes) == 1, (
        f"FAIL: Expected 1 success, got {len(successes)} — DOUBLE BOOKING DETECTED!"
    )
    assert len(errors) == 0, f"FAIL: Unexpected errors: {errors}"

    print(f"\n🎉 PASS: Exactly 1 booking confirmed, 0 double bookings.")
    print(f"   Row locking (SELECT FOR UPDATE) working correctly.\n")

    if successes:
        print(f"Winner: {successes[0]['body']}")


# ─── Test: Cache latency comparison ──────────────────────────────────────────

async def test_cache_latency(event_id: int = 1, iterations: int = 20):
    print(f"\n{'='*60}")
    print(f"CACHE LATENCY TEST: {iterations} requests to event #{event_id}/seats")
    print(f"{'='*60}\n")

    async with httpx.AsyncClient() as client:
        latencies = []
        for i in range(iterations):
            start = time.perf_counter()
            resp = await client.get(f"{BASE_URL}/api/events/{event_id}/seats")
            ms = (time.perf_counter() - start) * 1000
            latencies.append(ms)
            label = "COLD" if i == 0 else "WARM"
            print(f"  Request {i+1:2d} [{label:4s}]: {ms:.1f}ms — status {resp.status_code}")

        cold  = latencies[0]
        warm  = sum(latencies[1:]) / len(latencies[1:])
        speedup = cold / warm if warm > 0 else 0

        print(f"\n  Cold (DB):   {cold:.1f}ms")
        print(f"  Warm (Redis): {warm:.1f}ms")
        print(f"  Speedup:      {speedup:.1f}×\n")


# ─── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "="*60)
    print("  TICKET BOOKING API — CONCURRENCY + CACHE TESTS")
    print("="*60)
    print("\nMake sure docker-compose is running: docker-compose up")
    print("And the DB is seeded:  docker exec -it ticket_api python scripts/seed.py\n")

    asyncio.run(test_cache_latency(event_id=1))
    asyncio.run(test_concurrent_booking(seat_id=1, num_users=300))
