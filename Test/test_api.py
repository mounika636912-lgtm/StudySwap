import json
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "http://127.0.0.1:8000"


def call_api(method: str, path: str, body=None, extra_headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as resp:
            raw = resp.read().decode("utf-8")
            try:
                payload = json.loads(raw) if raw else {}
            except ValueError:
                payload = {"raw": raw}
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, payload
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8")
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"raw": raw}
        return err.code, {k.lower(): v for k, v in err.headers.items()}, payload


def run_tests():
    # 1. Root metadata route
    code, headers, data = call_api("GET", "/")
    assert code == 200 and data.get("service") == "studyswap-api", f"Root failed: {code} {data}"
    assert "x-request-id" in headers, f"Missing X-Request-ID header: {headers}"
    print(f"[PASS] 1. GET / -> 200 OK (version={data.get('version')}, x-request-id={headers.get('x-request-id')})")

    # 2. Health check + untrusted Origin CORS check
    code, headers, data = call_api("GET", "/health", extra_headers={"Origin": "https://evil.example"})
    assert code == 200 and data.get("status") == "ok" and data.get("database") == "ok", f"Health failed: {code} {data}"
    assert "access-control-allow-origin" not in headers, f"Unexpected CORS allow header for evil origin: {headers}"
    print("[PASS] 2. GET /health (Origin: https://evil.example) -> 200 OK, no untrusted CORS header")

    # 3. Seeded sessions (clean seed of 5 sessions, IDs 1-5)
    code, _, sessions = call_api("GET", "/sessions")
    assert code == 200 and len(sessions) == 5, f"Expected 5 seeded sessions, got {code}: {sessions}"
    print(f"[PASS] 3. GET /sessions -> 200 OK ({len(sessions)} seeded sessions)")

    # 4. Unknown session ID (404)
    code, _, err = call_api("GET", "/sessions/999")
    assert code == 404, f"Expected 404, got {code}: {err}"
    print(f"[PASS] 4. GET /sessions/999 -> 404 ({err.get('detail')})")

    # 5. Invalid booking payload (422)
    code, _, _ = call_api("POST", "/bookings", {
        "session_id": 1,
        "student_name": "A",
        "student_email": "not-an-email",
    })
    assert code == 422, f"Expected 422, got {code}"
    print("[PASS] 5. POST /bookings (invalid) -> 422 Unprocessable Entity")

    # 6. Bare GET /bookings without auth or student_email filter (401)
    code, _, err = call_api("GET", "/bookings")
    assert code == 401, f"Expected 401 on bare GET /bookings, got {code}: {err}"
    print("[PASS] 6. GET /bookings (unauthenticated) -> 401 Unauthorized")

    # 7. Valid booking on Session 5 (capacity = 1)
    test_email = "ananya@college.edu"
    code, _, booking = call_api("POST", "/bookings", {
        "session_id": 5,
        "student_name": "Ananya",
        "student_email": test_email,
    })
    assert code == 201, f"Expected 201, got {code}: {booking}"
    booking_id = booking["id"]
    cancel_token = booking.get("cancel_token")
    assert cancel_token, f"Expected cancel_token in POST /bookings response, got keys: {list(booking.keys())}"
    print(f"[PASS] 7. POST /bookings (valid, session 5) -> 201 Created (booking_id={booking_id}, cancel_token issued)")

    # 8. Email-filtered lookup returns booking with masked email
    qs = urllib.parse.urlencode({"student_email": test_email})
    code, _, lookup = call_api("GET", f"/bookings?{qs}")
    assert code == 200, f"Expected 200 on email lookup, got {code}: {lookup}"
    items = lookup if isinstance(lookup, list) else lookup.get("bookings", [])
    assert any(item.get("id") == booking_id for item in items), f"Booking {booking_id} not found in {items}"
    assert test_email not in json.dumps(items), f"Raw email exposed in response: {items}"
    print("[PASS] 8. GET /bookings?student_email=... -> 200 OK (booking found, raw email masked)")

    # 9. Duplicate booking check (409)
    code, _, err = call_api("POST", "/bookings", {
        "session_id": 5,
        "student_name": "Ananya",
        "student_email": test_email,
    })
    assert code == 409, f"Expected 409 duplicate, got {code}: {err}"
    print(f"[PASS] 9. POST /bookings (duplicate) -> 409 ({err.get('detail')})")

    # 10. Capacity full check (409)
    code, _, err = call_api("POST", "/bookings", {
        "session_id": 5,
        "student_name": "Rahul",
        "student_email": "rahul@college.edu",
    })
    assert code == 409, f"Expected 409 capacity, got {code}: {err}"
    print(f"[PASS] 10. POST /bookings (capacity full) -> 409 ({err.get('detail')})")

    # 11. Unauthenticated DELETE rejected (401)
    code, _, err = call_api("DELETE", f"/bookings/{booking_id}")
    assert code == 401, f"Expected 401 without cancel token, got {code}: {err}"
    print("[PASS] 11. DELETE /bookings/{id} (no token) -> 401 Unauthorized")

    # 12. Valid cancel using X-Cancel-Token (200)
    code, _, res = call_api(
        "DELETE",
        f"/bookings/{booking_id}",
        extra_headers={"X-Cancel-Token": cancel_token},
    )
    assert code == 200, f"Expected 200 cancel, got {code}: {res}"
    print(f"[PASS] 12. DELETE /bookings/{booking_id} (with X-Cancel-Token) -> 200 ({res.get('message')})")

    # 13. Repeat cancel rejected (404)
    code, _, err = call_api(
        "DELETE",
        f"/bookings/{booking_id}",
        extra_headers={"X-Cancel-Token": cancel_token},
    )
    assert code == 404, f"Expected 404 repeat cancel, got {code}: {err}"
    print(f"[PASS] 13. DELETE /bookings/{booking_id} (repeat) -> 404 ({err.get('detail')})")

    # 14. Seat count restored on Session 5
    code, _, s5 = call_api("GET", "/sessions/5")
    assert code == 200 and s5.get("seats_left") == 1 and s5.get("booked_count") == 0, f"Seat restore failed: {code} {s5}"
    print("[PASS] 14. GET /sessions/5 -> 200 OK (booked_count=0, seats_left=1)")

    print("\nALL 14 DAY 14 CLEAN-SETUP & API CHECKS PASSED!")


if __name__ == "__main__":
    run_tests()