# StudySwap — Entity Relationship Diagram

```mermaid
erDiagram
    SESSIONS ||--o{ BOOKINGS : "has"

    SESSIONS {
        string id PK "e.g., S1, S2, S3"
        string title "e.g., Algebra, Resume review, Python"
        string start "e.g., Day 8 16:00 (local timezone)"
        int capacity "Total seats available (e.g., 3, 2, 4)"
    }

    BOOKINGS {
        string id PK "Unique booking ID (e.g., B-001)"
        string sessionId FK "References SESSIONS.id"
        string alias "Student fictional alias (non-blank)"
        string status "active | cancelled"
        string createdAt "ISO timestamp"
    }