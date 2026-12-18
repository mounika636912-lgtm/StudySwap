# StudySwap — Release Notes (v0.3.0 / Day 11)

**Date:** 2026-12-18  
**Milestone:** Day 11 — Improve Robustness (Checkpoint 5)

## What Was Fixed
- **BUG-01 (Unauthenticated bookings / PII exposure):** `GET /bookings` now returns HTTP `401` unless `X-Admin-Token` or a valid `student_email` filter is provided (invalid admin token returns HTTP `403`). Returned emails are masked (e.g., `t***@example.com`). `POST /bookings` issues a random `cancel_token` stored only as a SHA-256 hash; `DELETE /bookings/{id}` requires a matching `X-Cancel-Token` or `X-Admin-Token`. Frontend saves cancel keys locally in `localStorage` and never displays raw tokens in the UI.
- **BUG-02 (Wildcard CORS):** Replaced `allow_origins=["*"]` with explicit local development origins (`127.0.0.1` and `localhost` on ports `5500` and `8000`), overridable via the `STUDYSWAP_ALLOWED_ORIGINS` environment variable. Credentials stay disabled and headers/methods are explicitly listed.
- **BUG-03 (Undocumented OpenAPI error codes):** Added `responses={...}` metadata for `401`, `403`, `404`, `409`, `422`, and `503` across FastAPI endpoints so Swagger UI (`/docs`) matches live API behavior.
- **BUG-04 (Missing root route):** Added `GET /` returning API service metadata (`studyswap-api`, version `0.3.0`, status, and links to `/docs` and `/health`).
- **BUG-05 (Schema mismatch with starter brief):** Standardized `Build/db.py` (`SEED_SESSIONS`) and `Build/reset_db.py` output to 5 sessions (IDs `1–5`) and documented the difference between the supplied `starter-brief.txt` mock (`S1–S3`, alias field) and the live API schema (`student_name`, `student_email`).
- **BUG-06 (Duplicate root-level CSVs):** Documented cleanup of stray root-level `worksheet-*.csv` copies so `Brief/` remains the single source of truth.
- **BUG-07 (Stale booking #6 / broken reset script):** Added the missing `reset_db()` function in `Build/db.py` (with `sqlite_sequence` reset) and fixed `Build/reset_db.py` so the database resets cleanly to 5 sessions and 0 bookings.

## Added: Safe Logs, Error Handling, Keyboard & Phone UX
- **Privacy-safe logging:** Added Python `logging` middleware in `Build/main.py` emitting `request_id`, `method`, `path`, `status`, and `duration_ms`, plus non-PII booking lifecycle events (`booking_created`, `booking_cancelled`, `booking_conflict`, `auth_denied`). Query strings, student names, emails, and tokens are never logged.
- **No dead-end errors:** Added a global HTTP `500` exception handler (returning a generic message without stack traces), SQLite `OperationalError` handling (HTTP `503` with retry message), frontend `8s` request timeouts, inline validation errors, retry buttons, and double-submit button disabling.
- **CSS & Mobile fixes:** Fixed the `*` universal reset typo (`- {` -> `*, *::before, *::after {`) in `Build/style.css`, added `44px` minimum tap targets, `16px` input text (prevents iOS Safari auto-zoom), and a `640px` responsive stack layout with no horizontal overflow.
- **Keyboard accessibility:** Added a skip link, visible `:focus-visible` outlines, `aria-live` status regions, `Escape` key closing for the booking form and inline cancel-token box, and focus restoration back to the trigger button.

## Concurrency & Scaling Limits
- **How SQLite is hardened here:** Enabled WAL mode (`PRAGMA journal_mode = WAL;`), `timeout=5.0` with `PRAGMA busy_timeout = 5000;`, `BEGIN IMMEDIATE` write transactions for booking creation, and a `UNIQUE (session_id, student_email)` constraint. Lock contention returns HTTP `503` and duplicate/capacity conflicts return HTTP `409`.
- **Known limits:** SQLite uses a file-level write lock (generally one writer at a time), which suits a single-process local demo or small study group. It is not meant for high-concurrency multi-worker production traffic. Scaling further would require PostgreSQL (with row-level locking such as `SELECT ... FOR UPDATE`), connection pooling, and proper server-side sessions.

## Security, PII & Simulated Elements
- Email-filter lookup on `GET /bookings` and browser `localStorage` cancel tokens are prototype-level protections, **not** full password/OAuth authentication. Cross-device cancellation requires copying the saved cancel key.
- Optional admin access reads `STUDYSWAP_ADMIN_TOKEN` from the environment (no hardcoded secret is committed).
- Study sessions are seeded locally in SQLite (`studyswap.db`), and there is no live email sending or real payment/identity verification.
- Any Day 8/Day 11 baseline screenshots containing personal emails must be redacted/blurred before public submission.