from db import reset_db

if __name__ == "__main__":
    reset_db()
    print("Database reset to clean seed: 5 sessions (IDs 1-5), 0 bookings.")