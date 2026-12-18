import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "studyswap.db"

SEED_SESSIONS = [
    ("FastAPI & SQLite Basics", "Backend", "Arjun K", "2026-12-18 16:00", "Lab 204", 4),
    ("SQL Joins & Indexing Clinic", "Database", "Divya R", "2026-12-19 11:00", "Library Room B", 3),
    ("Git & GitHub Workflow", "Tools", "Karthik S", "2026-12-19 15:30", "Seminar Hall 1", 5),
    ("JavaScript Fetch & DOM", "Frontend", "Priya M", "2026-12-20 10:00", "Lab 102", 2),
    ("1-on-1 Debugging Sprint", "Python", "Vikram N", "2026-12-20 14:00", "Study Pod 3", 1),
]


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                subject TEXT NOT NULL,
                mentor_name TEXT NOT NULL,
                session_time TEXT NOT NULL,
                location TEXT NOT NULL,
                capacity INTEGER NOT NULL CHECK (capacity > 0),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                student_name TEXT NOT NULL,
                student_email TEXT NOT NULL,
                cancel_token_hash TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE,
                UNIQUE (session_id, student_email)
            );
            """
        )

        # Safe migration for existing databases created before Day 11
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(bookings)").fetchall()
        }
        if "cancel_token_hash" not in cols:
            conn.execute("ALTER TABLE bookings ADD COLUMN cancel_token_hash TEXT")

        count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        if count == 0:
            conn.executemany(
                """
                INSERT INTO sessions (title, subject, mentor_name, session_time, location, capacity)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                SEED_SESSIONS,
            )
        conn.commit()
    finally:
        conn.close()


def reset_db() -> None:
    init_db()
    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("DELETE FROM bookings")
        conn.execute("DELETE FROM sessions")
        try:
            conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('sessions', 'bookings')"
            )
        except sqlite3.OperationalError:
            pass
        conn.executemany(
            """
            INSERT INTO sessions (title, subject, mentor_name, session_time, location, capacity)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            SEED_SESSIONS,
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()