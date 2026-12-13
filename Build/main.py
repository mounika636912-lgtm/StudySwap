import uuid
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from db import get_conn, init_db

app = FastAPI(title="StudySwap API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

class BookingCreate(BaseModel):
    sessionId: str
    alias: str

def format_session(conn, row):
    active_count = conn.execute(
        "SELECT COUNT(*) FROM bookings WHERE sessionId = ? AND status = 'active'",
        (row["id"],),
    ).fetchone()[0]
    return {
        "id": row["id"],
        "title": row["title"],
        "start": row["start"],
        "capacity": row["capacity"],
        "booked": active_count,
        "remaining": max(0, row["capacity"] - active_count),
    }

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "StudySwap"}

@app.get("/sessions")
def list_sessions():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM sessions ORDER BY id").fetchall()
        return [format_session(conn, r) for r in rows]

@app.get("/sessions/{session_id}")
def get_session(session_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Session not found")
        bookings = conn.execute(
            "SELECT id, sessionId, alias, status, createdAt FROM bookings WHERE sessionId = ? ORDER BY createdAt DESC",
            (session_id,),
        ).fetchall()
        data = format_session(conn, row)
        data["bookings"] = [dict(b) for b in bookings]
        return data

@app.get("/bookings")
def list_bookings():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM bookings ORDER BY createdAt DESC").fetchall()
        return [dict(r) for r in rows]

@app.post("/bookings", status_code=201)
def create_booking(payload: BookingCreate):
    session_id = payload.sessionId.strip()
    alias = payload.alias.strip()

    if not alias:
        raise HTTPException(status_code=400, detail="Alias cannot be blank")

    with get_conn() as conn:
        session = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Unknown sessionId")

        # Prevent duplicate active booking for same alias + session (case-insensitive)
        dup = conn.execute(
            "SELECT id FROM bookings WHERE sessionId = ? AND LOWER(alias) = LOWER(?) AND status = 'active'",
            (session_id, alias),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="Duplicate active booking for this alias and session")

        # Prevent overbooking
        active_count = conn.execute(
            "SELECT COUNT(*) FROM bookings WHERE sessionId = ? AND status = 'active'",
            (session_id,),
        ).fetchone()[0]
        if active_count >= session["capacity"]:
            raise HTTPException(status_code=409, detail="Session is full")

        booking_id = f"B-{uuid.uuid4().hex[:8].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT INTO bookings (id, sessionId, alias, status, createdAt) VALUES (?, ?, ?, 'active', ?)",
            (booking_id, session_id, alias, created_at),
        )
        return {
            "id": booking_id,
            "sessionId": session_id,
            "alias": alias,
            "status": "active",
            "createdAt": created_at,
        }

@app.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: str):
    with get_conn() as conn:
        booking = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")

        if booking["status"] == "cancelled":
            return {"message": "Already cancelled", "booking": dict(booking)}

        conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        updated = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        return {"message": "Booking cancelled", "booking": dict(updated)}
        