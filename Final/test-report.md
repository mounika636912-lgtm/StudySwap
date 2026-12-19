# StudySwap — Day 14 Test Report (v0.3.0)

- **Date:** 2026-12-19
- **Repository:** https://github.com/mounika636912-lgtm/StudySwap
- **Runtime:** Python 3.14.11 on Windows (PowerShell)
- **Dependencies (`requirements.txt`):** `fastapi==0.168.0`, `uvicorn==0.56.0`, `pydantic==2.14.4`
- **Database:** Local SQLite (`Build/studyswap.db`, WAL mode, `busy_timeout=5000ms`), reset via `py Build\reset_db.py` to 5 seeded sessions (IDs 1-5) and 0 bookings.

## 1. Clean-Setup & Automated API Suite (`Test/test_api.py`)

Command executed against a freshly reset database while Uvicorn served `Build/main.py` on `http://127.0.0.1:8000`:

```text
py "C:\Users\ELCOT\OneDrive\Desktop\StudySwap\Build\reset_db.py"
py "C:\Users\ELCOT\OneDrive\Desktop\StudySwap\Test\test_api.py" 2>&1 | Tee-Object "C:\Users\ELCOT\OneDrive\Desktop\StudySwap\Test\day14-api-tests.txt"