"""Sign-in and access control with real tokens (AUTH_MODE=jwt), rate limits and security headers (step 10)."""

import time

import jwt
import pytest

from app import actors
from app.config import settings

PASSWORD = settings.demo_staff_password


@pytest.fixture()
def jwt_mode(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "jwt")
    monkeypatch.setattr(settings, "otp_delivery", "screen")
    yield


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def staff_token(client, username: str) -> str:
    ch = client.post("/auth/staff/login", json={"username": username, "password": PASSWORD}).json()
    assert ch["mfa_required"] and len(ch["demo_code"]) == 6
    return client.post("/auth/staff/verify", json={"challenge_id": ch["challenge_id"], "code": ch["demo_code"]}).json()["token"]


def citizen_token(client, phone: str) -> str:
    ch = client.post("/auth/citizen/otp", json={"phone": phone}).json()
    return client.post("/auth/citizen/verify", json={"challenge_id": ch["challenge_id"], "code": ch["demo_code"]}).json()["token"]


def test_headers_are_ignored_in_jwt_mode(client, jwt_mode):
    r = client.get("/grievances", headers={"X-Actor-Role": "admin", "X-Actor-Id": "mallory"})
    assert r.status_code == 403  # treated as an anonymous citizen, not as admin


def test_staff_needs_password_and_code(client, jwt_mode):
    assert client.post("/auth/staff/login", json={"username": "officer.water", "password": "wrong"}).status_code == 401
    assert client.post("/auth/staff/login", json={"username": "nobody", "password": "x"}).status_code == 401
    ch = client.post("/auth/staff/login", json={"username": "officer.water", "password": PASSWORD}).json()
    wrong = "000000" if ch["demo_code"] != "000000" else "111111"
    assert client.post("/auth/staff/verify", json={"challenge_id": ch["challenge_id"], "code": wrong}).status_code == 401
    ok = client.post("/auth/staff/verify", json={"challenge_id": ch["challenge_id"], "code": ch["demo_code"]})
    assert ok.status_code == 200
    again = client.post("/auth/staff/verify", json={"challenge_id": ch["challenge_id"], "code": ch["demo_code"]})
    assert again.status_code == 401  # codes are single use
    me = client.get("/auth/me", headers=bearer(ok.json()["token"])).json()
    assert me == {"id": "officer.water", "role": "officer", "department": "D002", "tenant": "nanded", "signed_in": True}


def test_lockout_after_repeated_failures(client, jwt_mode, db):
    for _ in range(settings.login_max_failures):
        client.post("/auth/staff/login", json={"username": "officer.pwd", "password": "wrong"})
    r = client.post("/auth/staff/login", json={"username": "officer.pwd", "password": PASSWORD})
    assert r.status_code == 423 and r.json()["detail"]["rule"] == "ACCOUNT_LOCKED"
    db.execute("UPDATE staff_user SET failed_attempts = 0, locked_until = NULL WHERE username = 'officer.pwd'")


def test_forged_expired_and_ai_role_tokens_are_rejected(client, jwt_mode):
    now = int(time.time())
    base = {"iss": "nivaran", "sub": "x", "tenant": "nanded", "iat": now}
    forged = jwt.encode({**base, "role": "admin", "exp": now + 600}, "not-the-secret", algorithm="HS256")
    expired = jwt.encode({**base, "role": "admin", "exp": now - 10}, settings.jwt_secret, algorithm="HS256")
    as_ai = jwt.encode({**base, "role": "ai_system", "exp": now + 600}, settings.jwt_secret, algorithm="HS256")
    none_alg = jwt.encode({**base, "role": "admin", "exp": now + 600}, "", algorithm="none") if hasattr(jwt, "encode") else ""
    for t in (forged, expired, as_ai, none_alg, "garbage"):
        assert client.get("/stats/dashboard", headers=bearer(t)).status_code == 401


def test_service_token_is_only_ai(client, jwt_mode):
    r = client.get("/auth/me", headers=bearer(settings.agent_service_token)).json()
    assert r["role"] == "ai_system"


def test_citizen_sees_only_own_case_or_with_tracking_token(client, jwt_mode):
    asha = citizen_token(client, "9811100001")
    ravi = citizen_token(client, "9811100002")
    g = client.post("/grievances", json={"text": "Garbage not collected near Loha bus stand", "language": "en"},
                    headers=bearer(asha)).json()
    assert client.get(f"/grievances/{g['citizen_ref']}", headers=bearer(asha)).status_code == 200
    assert client.get(f"/grievances/{g['citizen_ref']}", headers=bearer(ravi)).status_code == 404
    assert client.get(f"/grievances/{g['citizen_ref']}").status_code == 404  # anonymous, no token
    assert client.get(f"/grievances/{g['citizen_ref']}", headers={"X-Track-Token": "guess"}).status_code == 404
    ok = client.get(f"/grievances/{g['citizen_ref']}", headers={"X-Track-Token": g["track_token"]})
    assert ok.status_code == 200 and "citizen_id" not in ok.json()
    assert client.get(f"/grievances/{g['citizen_ref']}/trace", headers=bearer(ravi)).status_code == 404
    assert client.post(f"/grievances/{g['citizen_ref']}/dispute", json={"reason": "not fixed"},
                       headers=bearer(ravi)).status_code == 404


def test_anonymous_phone_is_not_trusted(client, jwt_mode, db):
    g = client.post("/grievances", json={"text": "Streetlight broken near Kinwat market", "language": "en",
                                         "citizen_phone": "9000000001"}).json()
    row = db.execute("SELECT citizen_id FROM grievance WHERE id = %s", (g["id"],)).fetchone()
    assert row[0] is None  # no WhatsApp to an unverified number


def test_officer_token_scoped_to_department(client, jwt_mode):
    pwd = staff_token(client, "officer.pwd")
    reviewer = staff_token(client, "reviewer.patil")
    g = client.post("/grievances", json={"text": "No water supply in Ardhapur since 3 days", "language": "en"}).json()
    client.patch(f"/grievances/{g['id']}/assignment", json={"category_id": "C004"}, headers=bearer(reviewer))
    assert client.get(f"/grievances/{g['id']}", headers=bearer(pwd)).status_code == 403
    assert all(x["department_id"] == "D001" for x in client.get("/grievances?queue=all", headers=bearer(pwd)).json())


def test_rate_limit_on_otp(client, jwt_mode, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_scale", 1.0)
    codes = [client.post("/auth/citizen/otp", json={"phone": "9822200003"}).status_code for _ in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429


def test_security_headers(client):
    h = client.get("/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert "default-src 'none'" in h["content-security-policy"] and h["cache-control"] == "no-store"


def test_passwords_are_hashed(db):
    row = db.execute("SELECT password_hash FROM staff_user WHERE username = 'admin'").fetchone()
    assert row[0].startswith("scrypt$") and PASSWORD not in row[0]
    assert actors.hash_token("abc") != "abc"
