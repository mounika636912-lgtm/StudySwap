# StudySwap (v0.3.0 / Day 14 Handover)

StudySwap is a local full-stack peer study-session booking web app built with **FastAPI**, **SQLite (WAL mode)**, and **vanilla HTML/CSS/JavaScript** for the CareerSwami Full Stack Web Development internship.

## Quick Architecture

```text
Browser UI (Build/index.html, app.js, style.css)
  served via http.server on [http://127.0.0.1:5500](http://127.0.0.1:5500)
              |
              | JSON over HTTP (explicit CORS, X-Request-ID)
              v
FastAPI Backend (Build/main.py, v0.3.0)
  served via Uvicorn on [http://127.0.0.1:8000](http://127.0.0.1:8000)
  - Pydantic validation & OpenAPI error docs
  - Request logging middleware (metadata only, no PII)
  - Optional X-Admin-Token + SHA-256-hashed X-Cancel-Token
              |
              v
SQLite Database (Build/studyswap.db via Build/db.py)
  - WAL mode, busy_timeout 5000ms, 503 lock handler
  - Seeded by Build/reset_db.py (5 sessions, IDs 1-5, 0 bookings)