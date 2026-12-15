import json
import urllib.error
import urllib.request

BASE_URL = "http://127.0.0.1:8000"


def call_api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def run_tests():
    # 1. Health check
    code, data = call_api("GET", "/health")
    assert code == 200 and data["status"] == "ok", f"Health failed: {code} {data}"
    print("[PASS] 1. GET /health -> 200 OK")

    # 2. Seeded sessions
    code, sessions = call_api("GET", "/sessions")
    assert code == 200 and len(sessions) >= 5, f"Sessions failed: {code} {sessions}"
    print(f"[PASS] 2. GET /sessions -> 200 OK ({len(sessions)} seeded sessions)")

    # 3. Unknown ID check (404)
    code, err = call_api("GET", "/sessions/999")
    assert code == 404, f"Expected 404, got {code}: {err}"
    print(f"[PASS] 3. Unknown ID -> 404 ({err['detail']})")

    # 4. Invalid input check (422)
    code, _ = call_api("POST", "/bookings", {
        "session_id": 1,
        "student_name": "A",
        "student_email": "not-an-email",
    })
    assert code == 422, f"Expected 422, got {code}"
    print("[PASS] 4. Invalid input -> 422 Unprocessable Entity")

    # 5. Valid booking on Session 5 (capacity = 1)
    code, booking = call_api("POST", "/bookings", {
        "session_id": 5,
        "student_name": "Ananya",
        "student_email": "ananya@college.edu",
    })
    assert code == 201, f"Expected 201, got {code}: {booking}"
    booking_id = booking["id"]
    print(f"[PASS] 5. Valid booking -> 201 Created (booking_id={booking_id})")

    # 6. Duplicate booking check (409)
    code, err = call_api("POST", "/bookings", {
        "session_id": 5,
        "student_name": "Ananya",
        "student_email": "ananya@college.edu",
    })
    assert code == 409, f"Expected 409 duplicate, got {code}: {err}"
    print(f"[PASS] 6. Duplicate booking -> 409 ({err['detail']})")

    # 7. Capacity full check (409)
    code, err = call_api("POST", "/bookings", {
        "session_id": 5,
        "student_name": "Rahul",
        "student_email": "rahul@college.edu",
    })
    assert code == 409, f"Expected 409 capacity, got {code}: {err}"
    print(f"[PASS] 7. Capacity full -> 409 ({err['detail']})")

    # 8. Cancel booking cleanup (200)
    code, res = call_api("DELETE", f"/bookings/{booking_id}")
    assert code == 200, f"Expected 200 cancel, got {code}: {res}"
    print(f"[PASS] 8. Cancel booking -> 200 ({res['message']})")

    print("\nALL DAY 2 CHECKS PASSED!")


if __name__ == "__main__":
    run_tests()