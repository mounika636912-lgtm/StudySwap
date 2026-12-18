import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Header, HTTPException, Path, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from db import get_connection, init_db

APP_VERSION = "0.3.0"
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SAFE_REQUEST_ID_REGEX = re.compile(r"^[A-Za-z0-9_-]{1,32}$")

DEFAULT_ALLOWED_ORIGINS = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("studyswap")


def get_allowed_origins() -> list[str]:
    raw = os.getenv("STUDYSWAP_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return DEFAULT_ALLOWED_ORIGINS
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return [origin for origin in origins if origin != "*"] or DEFAULT_ALLOWED_ORIGINS


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def mask_email(email: str) -> str:
    if "@" not in email:
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[0] if local else "*"
    return f"{prefix}***@{domain}"


def verify_admin_token(provided_token: Optional[str]) -> bool:
    expected = os.getenv("STUDYSWAP_ADMIN_TOKEN", "")
    if not expected or not provided_token:
        return False
    return hmac.compare_digest(provided_token, expected)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("startup_complete version=%s origins=%d", APP_VERSION, len(ALLOWED_ORIGINS))
    yield


ALLOWED_ORIGINS = get_allowed_origins()

app = FastAPI(title="StudySwap API", version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Cancel-Token", "X-Admin-Token", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    incoming_id = request.headers.get("X-Request-ID", "")
    request_id = (
        incoming_id
        if SAFE_REQUEST_ID_REGEX.match(incoming_id)
        else uuid.uuid4().hex[:8]
    )
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.error(
            "request_id=%s method=%s path=%s status=500 duration_ms=%s error_type=%s",
            request_id,
            request.method,
            request.url.path,
            duration_ms,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Unexpected server error. Please try again."},
            headers={"X-Request-ID": request_id},
        )

    duration_ms = round((time.perf_counter() - start) * 1000, 1)
    # Operational metadata only (no query strings, emails, names, or tokens)
    logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    response.headers["X-Request-ID"] = request_id
    return response


class BookingCreate(BaseModel):
    session_id: int = Field(..., gt=0)
    student_name: str = Field(..., min_length=2, max_length=100)
    student_email: str = Field(..., min_length=5, max_length=150)

    @field_validator("student_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("student_name must have at least 2 non-space characters")
        return cleaned

    @field_validator("student_email")
    @classmethod
    def clean_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("student_email must be a valid email address")
        return cleaned


@app.get("/", tags=["System"])
def root():
    return {
        "service": "studyswap-api",
        "version": APP_VERSION,
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
    }


@app.get(
    "/health",
    tags=["System"],
    responses={503: {"description": "Database unavailable or busy"}},
)
def health_check():
    conn = None
    try:
        conn = get_connection()
        conn.execute("SELECT 1").fetchone()
        return {
            "status": "ok",
            "service": "studyswap-api",
            "version": APP_VERSION,
            "database": "ok",
        }
    except sqlite3.Error as exc:
        logger.warning("health_check_failed error_type=%s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is temporarily unavailable. Please try again.",
        )
    finally:
        if conn is not None:
            conn.close()


@app.get(
    "/sessions",
    tags=["Sessions"],
    responses={503: {"description": "Database busy; please retry"}},
)
def list_sessions(
    subject: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
):
    conn = None
    try:
        conn = get_connection()
        query = """
            SELECT
                s.id, s.title, s.subject, s.mentor_name, s.session_time,
                s.location, s.capacity,
                COUNT(b.id) AS booked_count,
                (s.capacity - COUNT(b.id)) AS seats_left
            FROM sessions s
            LEFT JOIN bookings b ON s.id = b.session_id
            WHERE 1=1
        """
        params = []
        if subject and subject.strip():
            query += " AND LOWER(s.subject) = LOWER(?)"
            params.append(subject.strip())
        if q and q.strip():
            query += " AND (LOWER(s.title) LIKE LOWER(?) OR LOWER(s.mentor_name) LIKE LOWER(?))"
            like_term = f"%{q.strip()}%"
            params.extend([like_term, like_term])

        query += " GROUP BY s.id ORDER BY s.session_time ASC"
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.OperationalError:
        logger.warning("db_busy endpoint=list_sessions")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is temporarily busy. Please try again.",
        )
    finally:
        if conn is not None:
            conn.close()


@app.get(
    "/sessions/{session_id}",
    tags=["Sessions"],
    responses={
        404: {"description": "Session not found"},
        503: {"description": "Database busy; please retry"},
    },
)
def get_session(session_id: int = Path(..., gt=0)):
    conn = None
    try:
        conn = get_connection()
        row = conn.execute(
            """
            SELECT
                s.id, s.title, s.subject, s.mentor_name, s.session_time,
                s.location, s.capacity,
                COUNT(b.id) AS booked_count,
                (s.capacity - COUNT(b.id)) AS seats_left
            FROM sessions s
            LEFT JOIN bookings b ON s.id = b.session_id
            WHERE s.id = ?
            GROUP BY s.id
            """,
            (session_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Session not found")
        return dict(row)
    except sqlite3.OperationalError:
        logger.warning("db_busy endpoint=get_session session_id=%s", session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is temporarily busy. Please try again.",
        )
    finally:
        if conn is not None:
            conn.close()


@app.post(
    "/bookings",
    status_code=status.HTTP_201_CREATED,
    tags=["Bookings"],
    responses={
        404: {"description": "Session not found"},
        409: {"description": "Duplicate booking or session capacity is full"},
        422: {"description": "Validation error"},
        503: {"description": "Database busy; please retry"},
    },
)
def create_booking(payload: BookingCreate):
    conn = None
    try:
        conn = get_connection()
        conn.execute("BEGIN IMMEDIATE")

        session = conn.execute(
            "SELECT id, title, capacity FROM sessions WHERE id = ?",
            (payload.session_id,),
        ).fetchone()
        if not session:
            logger.warning("booking_rejected reason=session_not_found session_id=%s", payload.session_id)
            raise HTTPException(status_code=404, detail="Session not found")

        existing = conn.execute(
            "SELECT id FROM bookings WHERE session_id = ? AND student_email = ?",
            (payload.session_id, payload.student_email),
        ).fetchone()
        if existing:
            logger.warning("booking_conflict reason=duplicate session_id=%s", payload.session_id)
            raise HTTPException(
                status_code=409,
                detail="Duplicate booking: this email has already booked this session",
            )

        booked_count = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE session_id = ?",
            (payload.session_id,),
        ).fetchone()[0]
        if booked_count >= session["capacity"]:
            logger.warning("booking_conflict reason=capacity_full session_id=%s", payload.session_id)
            raise HTTPException(
                status_code=409,
                detail="Session capacity is full",
            )

        cancel_token = secrets.token_urlsafe(16)
        cursor = conn.execute(
            """
            INSERT INTO bookings (session_id, student_name, student_email, cancel_token_hash)
            VALUES (?, ?, ?, ?)
            """,
            (
                payload.session_id,
                payload.student_name,
                payload.student_email,
                hash_token(cancel_token),
            ),
        )
        conn.commit()

        booking = conn.execute(
            """
            SELECT id, session_id, student_name, student_email, created_at
            FROM bookings
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        logger.info("booking_created booking_id=%s session_id=%s", booking["id"], booking["session_id"])

        return {
            "id": booking["id"],
            "session_id": booking["session_id"],
            "student_name": booking["student_name"],
            "student_email": mask_email(booking["student_email"]),
            "created_at": booking["created_at"],
            "cancel_token": cancel_token,
        }
    except HTTPException:
        if conn is not None:
            conn.rollback()
        raise
    except sqlite3.IntegrityError:
        if conn is not None:
            conn.rollback()
        logger.warning("booking_conflict reason=integrity_error session_id=%s", payload.session_id)
        raise HTTPException(status_code=409, detail="Duplicate booking detected")
    except sqlite3.OperationalError:
        if conn is not None:
            conn.rollback()
        logger.warning("db_busy endpoint=create_booking session_id=%s", payload.session_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is temporarily busy. Please try again.",
        )
    finally:
        if conn is not None:
            conn.close()


@app.get(
    "/bookings",
    tags=["Bookings"],
    responses={
        401: {"description": "Missing X-Admin-Token header or student_email filter"},
        403: {"description": "Invalid X-Admin-Token header"},
        422: {"description": "Invalid student_email filter"},
        503: {"description": "Database busy; please retry"},
    },
)
def list_bookings(
    student_email: Optional[str] = Query(default=None),
    session_id: Optional[int] = Query(default=None, gt=0),
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
):
    is_admin = False
    if x_admin_token is not None:
        if not verify_admin_token(x_admin_token):
            logger.warning("auth_denied endpoint=list_bookings reason=invalid_admin_token")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid admin token",
            )
        is_admin = True

    cleaned_email = student_email.strip().lower() if student_email and student_email.strip() else None
    if not is_admin and not cleaned_email:
        logger.warning("auth_denied endpoint=list_bookings reason=missing_credentials")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required: provide X-Admin-Token header or filter by your student_email.",
        )

    if cleaned_email and not EMAIL_REGEX.match(cleaned_email):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="student_email must be a valid email address",
        )

    conn = None
    try:
        conn = get_connection()
        query = """
            SELECT
                b.id, b.session_id, s.title AS session_title,
                s.session_time, b.student_name, b.student_email, b.created_at
            FROM bookings b
            JOIN sessions s ON b.session_id = s.id
            WHERE 1=1
        """
        params = []
        if cleaned_email:
            query += " AND LOWER(b.student_email) = LOWER(?)"
            params.append(cleaned_email)
        if session_id is not None:
            query += " AND b.session_id = ?"
            params.append(session_id)

        query += " ORDER BY b.created_at DESC"
        rows = conn.execute(query, params).fetchall()
        results = []
        for row in rows:
            item = dict(row)
            item["student_email"] = mask_email(item["student_email"])
            results.append(item)
        return results
    except sqlite3.OperationalError:
        logger.warning("db_busy endpoint=list_bookings")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is temporarily busy. Please try again.",
        )
    finally:
        if conn is not None:
            conn.close()


@app.delete(
    "/bookings/{booking_id}",
    tags=["Bookings"],
    responses={
        401: {"description": "Missing X-Cancel-Token or X-Admin-Token header"},
        403: {"description": "Invalid cancel or admin token"},
        404: {"description": "Booking not found"},
        503: {"description": "Database busy; please retry"},
    },
)
def cancel_booking(
    booking_id: int = Path(..., gt=0),
    x_cancel_token: Optional[str] = Header(default=None, alias="X-Cancel-Token"),
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
):
    if not x_cancel_token and not x_admin_token:
        logger.warning("auth_denied endpoint=cancel_booking booking_id=%s reason=missing_token", booking_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required: provide X-Cancel-Token or X-Admin-Token header.",
        )

    is_admin = verify_admin_token(x_admin_token) if x_admin_token else False
    if x_admin_token and not is_admin and not x_cancel_token:
        logger.warning("auth_denied endpoint=cancel_booking booking_id=%s reason=invalid_admin_token", booking_id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid admin token",
        )

    conn = None
    try:
        conn = get_connection()
        existing = conn.execute(
            "SELECT id, session_id, cancel_token_hash FROM bookings WHERE id = ?",
            (booking_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Booking not found")

        if not is_admin:
            stored_hash = existing["cancel_token_hash"]
            if not stored_hash or not x_cancel_token or not hmac.compare_digest(
                hash_token(x_cancel_token), stored_hash
            ):
                logger.warning(
                    "auth_denied endpoint=cancel_booking booking_id=%s reason=invalid_cancel_token",
                    booking_id,
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Invalid cancel token for this booking",
                )

        conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
        conn.commit()
        actor = "admin" if is_admin else "owner"
        logger.info(
            "booking_cancelled booking_id=%s session_id=%s actor=%s",
            booking_id,
            existing["session_id"],
            actor,
        )
        return {"message": "Booking cancelled", "booking_id": booking_id}
    except HTTPException:
        if conn is not None:
            conn.rollback()
        raise
    except sqlite3.OperationalError:
        if conn is not None:
            conn.rollback()
        logger.warning("db_busy endpoint=cancel_booking booking_id=%s", booking_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is temporarily busy. Please try again.",
        )
    finally:
        if conn is not None:
            conn.close()