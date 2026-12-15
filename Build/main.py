import re
import sqlite3
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Path, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from db import get_connection, init_db

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="StudySwap API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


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


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "studyswap-api"}


@app.get("/sessions")
def list_sessions(
    subject: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
):
    conn = get_connection()
    try:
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
    finally:
        conn.close()


@app.get("/sessions/{session_id}")
def get_session(session_id: int = Path(..., gt=0)):
    conn = get_connection()
    try:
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
    finally:
        conn.close()


@app.post("/bookings", status_code=status.HTTP_201_CREATED)
def create_booking(payload: BookingCreate):
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")

        # 1. Unknown ID check
        session = conn.execute(
            "SELECT id, title, capacity FROM sessions WHERE id = ?",
            (payload.session_id,),
        ).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")

        # 2. Duplicate booking check
        existing = conn.execute(
            "SELECT id FROM bookings WHERE session_id = ? AND student_email = ?",
            (payload.session_id, payload.student_email),
        ).fetchone()
        if existing:
            raise HTTPException(
                status_code=409,
                detail="Duplicate booking: this email has already booked this session",
            )

        # 3. Capacity check
        booked_count = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE session_id = ?",
            (payload.session_id,),
        ).fetchone()[0]
        if booked_count >= session["capacity"]:
            raise HTTPException(
                status_code=409,
                detail="Session capacity is full",
            )

        cursor = conn.execute(
            """
            INSERT INTO bookings (session_id, student_name, student_email)
            VALUES (?, ?, ?)
            """,
            (payload.session_id, payload.student_name, payload.student_email),
        )
        conn.commit()

        booking = conn.execute(
            "SELECT * FROM bookings WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return dict(booking)
    except HTTPException:
        conn.rollback()
        raise
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="Duplicate booking detected")
    finally:
        conn.close()


@app.get("/bookings")
def list_bookings(
    student_email: Optional[str] = Query(default=None),
    session_id: Optional[int] = Query(default=None, gt=0),
):
    conn = get_connection()
    try:
        query = """
            SELECT
                b.id, b.session_id, s.title AS session_title,
                s.session_time, b.student_name, b.student_email, b.created_at
            FROM bookings b
            JOIN sessions s ON b.session_id = s.id
            WHERE 1=1
        """
        params = []
        if student_email and student_email.strip():
            query += " AND LOWER(b.student_email) = LOWER(?)"
            params.append(student_email.strip())
        if session_id is not None:
            query += " AND b.session_id = ?"
            params.append(session_id)

        query += " ORDER BY b.created_at DESC"
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


@app.delete("/bookings/{booking_id}")
def cancel_booking(booking_id: int = Path(..., gt=0)):
    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM bookings WHERE id = ?", (booking_id,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Booking not found")

        conn.execute("DELETE FROM bookings WHERE id = ?", (booking_id,))
        conn.commit()
        return {"message": "Booking cancelled", "booking_id": booking_id}
    finally:
        conn.close()