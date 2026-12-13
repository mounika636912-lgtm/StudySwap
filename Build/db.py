import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "studyswap.db"

SEED_SESSIONS = [
    ("S1", "Algebra", "Day 8 16:00 IST", 3),
    ("S2", "Resume review", "Day 9 17:00 IST", 2),
    ("S3", "Python", "Day 10 16:00 IST", 4),
]

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                start TEXT NOT NULL,
                capacity INTEGER NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
                id TEXT PRIMARY KEY,
                sessionId TEXT NOT NULL,
                alias TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                createdAt TEXT NOT NULL,
                FOREIGN KEY (sessionId) REFERENCES sessions(id)
            )
        """)
        # Seed sessions if empty
        count = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO sessions (id, title, start, capacity) VALUES (?, ?, ?, ?)",
                SEED_SESSIONS,
            )

def reset_db():
    with get_conn() as conn:
        conn.execute("DELETE FROM bookings")
        conn.execute("DELETE FROM sessions")
        conn.executemany(
            "INSERT INTO sessions (id, title, start, capacity) VALUES (?, ?, ?, ?)",
            SEED_SESSIONS,
        )