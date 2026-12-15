# StudySwap API Request & Response Examples (Checkpoint 2)

## 1. GET /sessions — List Seeded Sessions
**Request:** `GET http://127.0.0.1:8000/sessions`
**Response (`200 OK`):**
json
[
  {
    "id": 1,
    "title": "FastAPI & SQLite Basics",
    "subject": "Backend",
    "mentor_name": "Arjun K",
    "session_time": "2026-12-18 16:00",
    "location": "Lab 204",
    "capacity": 4,
    "booked_count": 0,
    "seats_left": 4
  }
]
```

## 2. POST /bookings — Valid Booking
**Request:** `POST http://127.0.0.1:8000/bookings`
```json
{
  "session_id": 5,
  "student_name": "Ananya",
  "student_email": "ananya@college.edu"
}
```
**Response (`201 Created`):**
```json
{
  "id": 1,
  "session_id": 5,
  "student_name": "Ananya",
  "student_email": "ananya@college.edu",
  "created_at": "2026-12-15 09:16:00"
}
```

## 3. Quality Check — Duplicate Booking
**Request:** Same `POST /bookings` payload repeated.
**Response (`409 Conflict`):**
```json
{
  "detail": "Duplicate booking: this email has already booked this session"
}
```

## 4. Quality Check — Capacity Full
**Request:** `POST /bookings` for Session 5 (capacity 1) with another email (`rahul@college.edu`).
**Response (`409 Conflict`):**
```json
{
  "detail": "Session capacity is full"
}
```

## 5. Quality Check — Unknown ID
**Request:** `GET http://127.0.0.1:8000/sessions/999`
**Response (`404 Not Found`):**
```json
{
  "detail": "Session not found"
}
```

## 6. Quality Check — Invalid Input
**Request:** `POST /bookings` with `{"session_id": 1, "student_name": "A", "student_email": "not-an-email"}`
**Response (`422 Unprocessable Entity`):** Validation error returned for `student_name` and `student_email`.

## 7. DELETE /bookings/1 — Cancel Booking
**Request:** `DELETE http://127.0.0.1:8000/bookings/1`
**Response (`200 OK`):**
```json
{
  "message": "Booking cancelled",
  "booking_id": 1
}
