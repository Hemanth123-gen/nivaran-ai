"""Who is calling the API.

Every request is identified by `Authorization: Bearer <token>`:
- staff and citizens: a signed JWT (HS256) from `/auth/...` (password + one-time code for staff; phone OTP for
  citizens). Role, department and tenant come only from the token, never from the request.
- the AI worker: the scoped service token `AGENT_SERVICE_TOKEN`, which maps to role `ai_system` and nothing else.
- no token: an anonymous citizen, who may file a complaint and track it with the private tracking token
  (`X-Track-Token`) returned at submission.

`AUTH_MODE=demo` additionally trusts the old X-Actor-* headers. It exists only for the automated tests; the stack in
docker-compose runs with `jwt`.
"""

import hashlib
import hmac
import time
from dataclasses import dataclass
from typing import Literal

import jwt
from fastapi import Header, HTTPException

from .config import settings

Role = Literal["citizen", "officer", "reviewer", "supervisor", "admin", "ai_system"]
ROLES = ("citizen", "officer", "reviewer", "supervisor", "admin", "ai_system")
AI_ACTOR = "AI_SYSTEM"
ISSUER = "nivaran"


@dataclass(frozen=True)
class Actor:
    id: str
    role: Role
    department_id: str | None
    tenant_id: str
    citizen_id: str | None = None  # set for a signed-in citizen
    track_token: str | None = None  # the private token of one grievance (anonymous tracking)
    via_headers: bool = False  # demo header mode (tests only)

    @property
    def is_ai(self) -> bool:
        return self.role == "ai_system"

    @property
    def audit_type(self) -> str:
        if self.is_ai:
            return "AI_SYSTEM"
        return "CITIZEN" if self.role == "citizen" else "HUMAN"

    @property
    def audit_id(self) -> str:
        return AI_ACTOR if self.is_ai else self.id


def issue_token(*, sub: str, role: str, tenant: str, name: str, department: str | None = None,
                citizen_id: str | None = None) -> tuple[str, int]:
    minutes = settings.jwt_citizen_minutes if role == "citizen" else settings.jwt_staff_minutes
    now = int(time.time())
    exp = now + minutes * 60
    claims = {"iss": ISSUER, "sub": sub, "role": role, "tenant": tenant, "name": name, "iat": now, "exp": exp}
    if department:
        claims["dept"] = department
    if citizen_id:
        claims["cid"] = citizen_id
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256"), exp


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_actor(
    authorization: str | None = Header(default=None),
    x_track_token: str | None = Header(default=None),
    x_actor_id: str | None = Header(default=None),
    x_actor_role: str | None = Header(default=None),
    x_actor_department: str | None = Header(default=None),
    x_tenant: str = Header(default="nanded"),
) -> Actor:
    track = x_track_token[:100] if x_track_token else None
    if authorization:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(401, "Use Authorization: Bearer <token>.")
        if settings.agent_service_token and hmac.compare_digest(token.encode(), settings.agent_service_token.encode()):
            return Actor(id="agent-worker", role="ai_system", department_id=None, tenant_id=x_tenant)
        try:
            c = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], issuer=ISSUER,
                           options={"require": ["exp", "sub", "role", "tenant"]})
        except jwt.ExpiredSignatureError:
            raise HTTPException(401, "Your sign-in has expired. Please sign in again.")
        except jwt.PyJWTError:
            raise HTTPException(401, "Invalid sign-in token.")
        if c["role"] not in ROLES or c["role"] == "ai_system":
            raise HTTPException(401, "Invalid sign-in token.")
        return Actor(id=c["sub"], role=c["role"], department_id=c.get("dept"), tenant_id=c["tenant"],
                     citizen_id=c.get("cid"), track_token=track)

    if settings.auth_mode == "demo" and x_actor_role:
        if x_actor_role not in ROLES:
            raise HTTPException(status_code=400, detail=f"unknown role {x_actor_role!r}")
        if x_actor_role in ("officer", "supervisor") and not x_actor_department:
            raise HTTPException(status_code=400, detail="officers and supervisors need X-Actor-Department")
        return Actor(id=x_actor_id or "tester", role=x_actor_role, department_id=x_actor_department,  # type: ignore[arg-type]
                     tenant_id=x_tenant, track_token=track, via_headers=True)

    return Actor(id="anonymous", role="citizen", department_id=None, tenant_id="nanded", track_token=track)


def require_staff(actor: Actor) -> None:
    if actor.role in ("citizen",):
        raise HTTPException(401 if actor.id == "anonymous" else 403, "Staff sign-in required.")
