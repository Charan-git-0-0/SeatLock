"""
main.py - FastAPI application entry point.
Registers all routers, sets up startup events, and configures middleware.
"""
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import create_tables
from app.routers import auth, events, bookings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Ticket Booking API",
    description=(
        "High-concurrency ticket booking backend using FastAPI + PostgreSQL + Redis. "
        "Features: JWT auth, Redis cache-aside with fail-open, "
        "SELECT FOR UPDATE row locking for race-condition-free bookings, "
        "and full ACID transaction guarantees."
    ),
    version="1.0.0",
    docs_url="/docs",       # Swagger UI at http://localhost:8000/docs
    redoc_url="/redoc",     # ReDoc at http://localhost:8000/redoc
)

# Allow all origins for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    """
    Called when the FastAPI application starts.
    Creates all database tables if they don't exist.
    """
    logger.info("Starting Ticket Booking API...")
    create_tables()
    logger.info("Database tables ready")


# ─── Register routers ──────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(events.router)
app.include_router(bookings.router)


@app.get("/", tags=["Health"])
def root():
    return {
        "service": "Ticket Booking API",
        "status": "running",
        "docs": "/docs",
    }


@app.get("/health", tags=["Health"])
def health():
    """Health check endpoint for Docker/load-balancer probes."""
    return {"status": "healthy"}
