"""Sign-in: citizens with a phone one-time code; staff with password + one-time code (MFA).

One-time codes live in Redis for 5 minutes, only as hashes, with at most 5 tries. With OTP_DELIVERY=screen (local
demo) the code is returned in the response so the demo works without an SMS provider; with OTP_DELIVERY=sms it goes
out through the outbox and is never returned.
"""

import hashlib
import hmac
import json
import re
import secrets
import uuid

import redis
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from .actors import Actor, current_actor, issue_token
from .config import settings
from .db import connection
from .limits import client_ip, hit
from .records import enqueue

router = APIRouter(prefix="/auth", tags=["auth"])
_r = redis.Redis.from_url(settings.redis_url, socket_timeout=2, decode_responses=True)
OTP_TTL_S = 300
OTP_TRIES = 5
TENANT = "nanded"


# ---------- password hashing (scrypt, standard library) ----------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
    except ValueError:
        return False
    test = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(test.hex(), h)


_DUMMY = hash_password("timing-equaliser")  # compare against this for unknown users so timing does not leak names


# ---------- one-time codes ----------

def _new_challenge(kind: str, subject: dict) -> tuple[dict, str]:
    code = f"{secrets.randbelow(10**6):06d}"
    cid = uuid.uuid4().hex
    _r.setex(f"otp:{cid}", OTP_TTL_S, json.dumps({"kind": kind, "subject": subject, "tries": 0,
                                                    "code": hashlib.sha256(code.encode()).hexdigest()}))
    out = {"challenge_id": cid, "expires_in": OTP_TTL_S, "delivery": settings.otp_delivery}
    if settings.otp_delivery == "screen":
        out["demo_code"] = code  # local demo only; never in production (OTP_DELIVERY=sms)
    return out, code


def _check_challenge(cid: str, code: str, kind: str) -> dict:
    key = f"otp:{cid}"
    raw = _r.get(key)
    if not raw:
        raise HTTPException(401, {"rule": "OTP_EXPIRED", "message": "The code has expired. Request a new one."})
    data = json.loads(raw)
    if data["kind"] != kind:
        raise HTTPException(401, {"rule": "OTP_INVALID", "message": "Wrong code."})
    if not hmac.compare_digest(hashlib.sha256(code.encode()).hexdigest(), data["code"]):
        data["tries"] += 1
        if data["tries"] >= OTP_TRIES:
            _r.delete(key)
            raise HTTPException(401, {"rule": "OTP_LOCKED", "message": "Too many wrong codes. Request a new one."})
        _r.setex(key, max(_r.ttl(key), 1), json.dumps(data))
        raise HTTPException(401, {"rule": "OTP_INVALID", "message": f"Wrong code. {OTP_TRIES - data['tries']} tries left."})
    _r.delete(key)  # single use
    return data["subject"]


def _phone_hash(phone: str) -> str:
    return hashlib.sha256((settings.phone_hash_salt + phone).encode()).hexdigest()


# ---------- citizens ----------

class PhoneIn(BaseModel):
    phone: str

    @field_validator("phone")
    @classmethod
    def _p(cls, v: str) -> str:
        digits = re.sub(r"[\s\-]", "", v)
        if not re.fullmatch(r"\+?\d{10,13}", digits):
            raise ValueError("phone must be 10 to 13 digits")
        return digits[-10:]


class VerifyIn(BaseModel):
    challenge_id: str = Field(min_length=8, max_length=64)
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/citizen/otp")
def citizen_otp(body: PhoneIn, request: Request) -> dict:
    ph = _phone_hash(body.phone)
    hit(f"otp:phone:{ph}", 5, 900)  # 5 codes per number per 15 min (stops SMS bombing)
    hit(f"otp:ip:{client_ip(request)}", 20, 3600)
    out, code = _new_challenge("citizen", {"phone_hash": ph})
    if settings.otp_delivery == "sms":
        with connection() as conn:
            enqueue(conn, TENANT, None, "sms", f"phone:{ph}", {"event": "otp", "message": f"Nivaran code: {code}"},
                    f"otp:{out['challenge_id']}")
    return out


@router.post("/citizen/verify")
def citizen_verify(body: VerifyIn, request: Request) -> dict:
    hit(f"verify:ip:{client_ip(request)}", 30, 900)
    subject = _check_challenge(body.challenge_id, body.code, "citizen")
    with connection() as conn:
        cid = str(conn.execute(
            """INSERT INTO citizen (tenant_id, phone_hash) VALUES (%s,%s)
               ON CONFLICT (tenant_id, phone_hash) DO UPDATE SET phone_hash = EXCLUDED.phone_hash RETURNING id""",
            (TENANT, subject["phone_hash"])).fetchone()["id"])
    token, exp = issue_token(sub=f"citizen:{cid}", role="citizen", tenant=TENANT, name="Citizen", citizen_id=cid)
    return {"token": token, "expires_at": exp, "role": "citizen", "name": "Citizen"}


# ---------- staff ----------

class LoginIn(BaseModel):
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=1, max_length=200)


@router.post("/staff/login")
def staff_login(body: LoginIn, request: Request) -> dict:
    user_key = body.username.lower()
    hit(f"login:user:{user_key}", 10, 900)
    hit(f"login:ip:{client_ip(request)}", 30, 900)
    with connection() as conn:
        u = conn.execute("SELECT * FROM staff_user WHERE lower(username) = %s AND active", (user_key,)).fetchone()
        if u and u["locked_until"] and conn.execute("SELECT %s > now() AS l", (u["locked_until"],)).fetchone()["l"]:
            raise HTTPException(423, {"rule": "ACCOUNT_LOCKED", "message": f"Too many failed sign-ins. Try again in {settings.lockout_minutes} minutes."})
        ok = check_password(body.password, u["password_hash"] if u else _DUMMY)
        if not u or not ok:
            if u:
                conn.execute(
                    """UPDATE staff_user SET failed_attempts = failed_attempts + 1,
                           locked_until = CASE WHEN failed_attempts + 1 >= %s THEN now() + make_interval(mins => %s) END
                       WHERE id = %s""", (settings.login_max_failures, settings.lockout_minutes, u["id"]))
                conn.commit()  # keep the failure count: the error below would otherwise roll it back
            raise HTTPException(401, {"rule": "BAD_CREDENTIALS", "message": "Wrong username or password."})
        conn.execute("UPDATE staff_user SET failed_attempts = 0, locked_until = NULL WHERE id = %s", (u["id"],))
    out, code = _new_challenge("staff", {"user_id": str(u["id"])})
    if settings.otp_delivery == "sms" and u["mfa_phone_hash"]:
        with connection() as conn:
            enqueue(conn, u["tenant_id"], None, "sms", f"phone:{u['mfa_phone_hash']}",
                    {"event": "otp", "message": f"Nivaran sign-in code: {code}"}, f"otp:{out['challenge_id']}")
    return {**out, "mfa_required": True}


@router.post("/staff/verify")
def staff_verify(body: VerifyIn, request: Request) -> dict:
    hit(f"verify:ip:{client_ip(request)}", 30, 900)
    subject = _check_challenge(body.challenge_id, body.code, "staff")
    with connection() as conn:
        u = conn.execute("SELECT * FROM staff_user WHERE id = %s AND active", (subject["user_id"],)).fetchone()
    if not u:
        raise HTTPException(401, "Account not active.")
    token, exp = issue_token(sub=u["username"], role=u["role"], tenant=u["tenant_id"], name=u["display_name"],
                             department=u["department_id"])
    return {"token": token, "expires_at": exp, "role": u["role"], "name": u["display_name"],
            "department": u["department_id"], "username": u["username"]}


@router.get("/me")
def me(actor: Actor = Depends(current_actor)) -> dict:
    return {"id": actor.id, "role": actor.role, "department": actor.department_id, "tenant": actor.tenant_id,
            "signed_in": actor.id != "anonymous"}


# ---------- demo staff (seeded only when DEMO_STAFF_PASSWORD is set) ----------

DEMO_STAFF = [
    ("reviewer.patil", "S. Patil", "reviewer", None),
    ("officer.water", "R. Deshmukh", "officer", "D002"),
    ("officer.pwd", "M. Shaikh", "officer", "D001"),
    ("supervisor.water", "A. Kulkarni", "supervisor", "D002"),
    ("admin", "District admin", "admin", None),
]


def seed_demo_staff(conn) -> int:
    if not settings.demo_staff_password:
        return 0
    n = 0
    for username, name, role, dept in DEMO_STAFF:
        n += conn.execute(
            """INSERT INTO staff_user (tenant_id, username, display_name, role, department_id, password_hash)
               VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (username) DO NOTHING""",
            (TENANT, username, name, role, dept, hash_password(settings.demo_staff_password))).rowcount
    return n
