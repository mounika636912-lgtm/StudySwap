import urllib.request
import urllib.error
import json
import subprocess
import sys
from pathlib import Path

BASE = "http://127.0.0.1:8000"
RESET_SCRIPT = Path(__file__).parent.parent / "Build" / "reset_db.py"

def req(method, path, body=None):
    url = f"{BASE}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def run_tests():
    # Reset DB before testing
    subprocess.run([sys.executable, str(RESET_SCRIPT)], check=True)
    results = []

    def check(test_id, name, condition, detail=""):
        status = "PASS" if condition else "FAIL"
        results.append((test_id, name, status, detail))
        print(f"[{status}] {test_id}: {name} {f'({detail})' if detail else ''}")

    # T01: Health check
    code, data = req("GET", "/health")
    check("T01", "Health endpoint returns 200 ok", code == 200 and data.get("status") == "ok")

    # T02: List seeded sessions
    code, sessions = req("GET", "/sessions")
    check("T02", "GET /sessions returns 3 seeded sessions", code == 200 and len(sessions) == 3)

    # T03: Get single session details
    code, s2 = req("GET", "/sessions/S2")
    check("T03", "GET /sessions/S2 returns capacity 2", code == 200 and s2.get("capacity") == 2)

    # T04: Unknown session ID
    code, _ = req("GET", "/sessions/S99")
    check("T04", "Unknown sessionId returns 404", code == 404)

    # T05: Blank alias rejected
    code, _ = req("POST", "/bookings", {"sessionId": "S2", "alias": "   "})
    check("T05", "Blank alias rejected with 400", code == 400)

    # T06: Valid booking reduces remaining seats
    code, b1 = req("POST", "/bookings", {"sessionId": "S2", "alias": "Alex"})
    _, s2_after = req("GET", "/sessions/S2")
    check("T06", "Valid booking reduces S2 remaining from 2 to 1", code == 201 and s2_after["remaining"] == 1)

    # T07: Duplicate active alias rejected
    code, _ = req("POST", "/bookings", {"sessionId": "S2", "alias": "alex"})
    check("T07", "Duplicate active alias rejected with 409", code == 409)

    # T08: Fill last seat & reject overbooking (zero capacity)
    code2, b2 = req("POST", "/bookings", {"sessionId": "S2", "alias": "Priya"})
    code3, _ = req("POST", "/bookings", {"sessionId": "S2", "alias": "Karthik"})
    check("T08", "Zero-capacity overbooking rejected with 409", code2 == 201 and code3 == 409)

    # T09: Cancel releases seat exactly once (idempotent)
    c1, _ = req("POST", f"/bookings/{b1['id']}/cancel")
    c2, _ = req("POST", f"/bookings/{b1['id']}/cancel")
    _, s2_cancel = req("GET", "/sessions/S2")
    check("T09", "Idempotent cancel releases 1 seat only once", c1 == 200 and c2 == 200 and s2_cancel["remaining"] == 1)

    # T10: Unknown booking ID cancel returns 404
    code, _ = req("POST", "/bookings/B-INVALID/cancel")
    check("T10", "Unknown booking ID cancel returns 404", code == 404)

    passed = sum(1 for r in results if r[2] == "PASS")
    print(f"\nSummary: {passed}/{len(results)} tests passed.")

if __name__ == "__main__":
    run_tests()