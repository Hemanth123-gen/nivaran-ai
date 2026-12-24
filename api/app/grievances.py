"""Grievance API (PRD section 13). Agents and both UIs change grievances only through these endpoints."""

import hashlib
import hmac
import re
import secrets
from typing import Literal
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from .actors import Actor, current_actor, hash_token
from .config import settings
from .db import connection
from .events import publish
from .limits import client_ip, hit
from .records import audit, enqueue
from .workflow import Decision, can_assign, can_change_status, can_confirm, can_dispute

router = APIRouter(tags=["grievances"])

REF_RX = re.compile(r"^GRV-\d{4}-\d{5,}$")
CASE_SQL = """
    SELECT g.*, c.auto_resolution_allowed, c.sla_days, c.subcategory, c.category,
           d.department_name, d.mock_webhook_id, i.incident_ref, i.grievance_count AS incident_size
    FROM grievance g
    LEFT JOIN category_master c ON c.tenant_id = g.tenant_id AND c.category_id = g.category_id
    LEFT JOIN department d ON d.tenant_id = g.tenant_id AND d.department_id = g.department_id
    LEFT JOIN incident i ON i.id = g.incident_id
    WHERE g.tenant_id = %s AND {key} = %s
"""


# ---------- request bodies ----------

class GrievanceIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)  # input cap also limits model cost (denial of wallet)
    language: Literal["mr", "hi", "en"] | None = None
    channel: Literal["web", "voice", "whatsapp", "officer", "system"] = "web"
    category_id: str | None = Field(default=None, pattern=r"^C\d{3}$")
    taluka: str | None = Field(default=None, max_length=80)
    locality: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    anonymous: bool = False
    citizen_phone: str | None = None
    draft: dict = Field(default_factory=dict)

    @field_validator("citizen_phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        if v is None:
            return v
        digits = re.sub(r"[\s\-]", "", v)
        if not re.fullmatch(r"\+?\d{10,13}", digits):
            raise ValueError("phone must be 10 to 13 digits")
        return digits[-10:]


class StatusIn(BaseModel):
    status: str
    note: str | None = Field(default=None, max_length=1000)
    version: int | None = None  # send the version you read; a stale version gets HTTP 409
    reasoning: str | None = Field(default=None, max_length=2000)
    confidence: float | None = Field(default=None, ge=0, le=1)
    model: str | None = None
    trace_id: str | None = None


class AssignmentIn(BaseModel):
    category_id: str | None = Field(default=None, pattern=r"^C\d{3}$")
    department_id: str | None = Field(default=None, pattern=r"^D\d{3}$")
    priority_label: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    assignee: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    version: int | None = None
    reasoning: str | None = Field(default=None, max_length=2000)
    confidence: float | None = Field(default=None, ge=0, le=1)
    model: str | None = None
    trace_id: str | None = None


class DisputeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


# ---------- helpers ----------

def _phone_hash(phone: str) -> str:
    return hashlib.sha256((settings.phone_hash_salt + phone).encode()).hexdigest()


def _load(conn: psycopg.Connection, actor: Actor, key: str, lock: bool = False) -> dict:
    if REF_RX.match(key):
        column = "g.citizen_ref"
    else:
        try:
            UUID(key)
        except ValueError:
            raise HTTPException(404, "Grievance not found.")
        column = "g.id"
    sql = CASE_SQL.format(key=column) + (" FOR UPDATE OF g" if lock else "")
    row = conn.execute(sql, (actor.tenant_id, key)).fetchone()
    if not row:
        raise HTTPException(404, "Grievance not found.")
    return row


def _citizen_owns(actor: Actor, case: dict) -> bool:
    """A citizen sees a case only if it is theirs (signed in) or they hold its private tracking token."""
    if actor.via_headers:
        return True  # demo header mode used by the automated tests
    if actor.citizen_id and case["citizen_id"] and str(case["citizen_id"]) == actor.citizen_id:
        return True
    if actor.track_token and case.get("track_token_hash"):
        return hmac.compare_digest(hash_token(actor.track_token), case["track_token_hash"])
    return False


def _can_view(actor: Actor, case: dict) -> bool:
    if actor.role in ("officer", "supervisor"):
        return case["department_id"] == actor.department_id
    if actor.role == "citizen":
        return _citizen_owns(actor, case)
    return True  # reviewers, admins and the AI see all cases of their tenant


def _check_view(actor: Actor, case: dict) -> None:
    if _can_view(actor, case):
        return
    if actor.role == "citizen":
        raise HTTPException(404, "Grievance not found.")  # do not reveal that the reference exists
    raise HTTPException(403, {"rule": "OTHER_DEPARTMENT", "message": "This case belongs to another department."})


def _view(actor: Actor, case: dict) -> dict:
    """What each role may see. Identity is never shown to officers on identity-hiding or anonymous cases."""
    hide_identity = (case["identity_hiding"] or case["anonymous"]) and actor.role not in ("reviewer", "admin")
    out = {
        "id": str(case["id"]),
        "citizen_ref": case["citizen_ref"],
        "status": case["status"],
        "escalated": case["escalated"],
        "channel": case["channel"],
        "language": case["language"],
        "text": case["original_text"],
        "english_text": case["english_text"],
        "category_id": case["category_id"],
        "category": case["category"],
        "subcategory": case["subcategory"],
        "department_id": case["department_id"],
        "department": case["department_name"],
        "taluka": case["taluka"],
        "locality": case["locality"],
        "priority_label": case["priority_label"],
        "sla_due_at": case["sla_due_at"],
        "incident_ref": case["incident_ref"],
        "incident_size": case["incident_size"],
        "sensitive": case["sensitive"],
        "anonymous": case["anonymous"] or case["identity_hiding"],
        "created_at": case["created_at"],
        "resolved_at": case["resolved_at"],
        "version": case["version"],
    }
    if actor.role != "citizen":
        out.update({
            "gate_decision": case["gate_decision"],
            "gate_reason": case["gate_reason"],
            "classification_confidence": case["classification_confidence"],
            "priority_score": case["priority_score"],
            "breach_risk": case["breach_risk"],
            "assignee": case["assignee"],
            "citizen_id": None if hide_identity else (str(case["citizen_id"]) if case["citizen_id"] else None),
            "urgency": case["urgency"],
            "affected_estimate": case["affected_estimate"],
            # AI working notes for the officer console: evidence cases, duplicate suggestions, safety flags, SLA drivers
            "draft": {k: v for k, v in (case["draft"] or {}).items()
                      if k in ("evidence", "duplicate_suggestions", "suggested_category_id", "safety_flags", "sla_drivers",
                               "summary", "recurrence_key")},
        })
    return out


def _refuse(conn: psycopg.Connection, actor: Actor, case: dict, attempted: str, d: Decision) -> None:
    """Record the refused attempt (so the trace shows the AI was stopped), commit it, then answer with the error."""
    audit(conn, actor, "change_refused", str(case["id"]), rule=d.rule, reasoning=d.reason,
          payload={"attempted": attempted, "from_status": case["status"]})
    conn.commit()
    raise HTTPException(d.http_status, {"rule": d.rule, "message": d.reason})


def _check_version(case: dict, version: int | None) -> None:
    if version is not None and version != case["version"]:
        raise HTTPException(409, {"rule": "STALE_VERSION", "message": "The case changed since you read it. Reload it."})


def _notify_citizen(conn: psycopg.Connection, case: dict, event: str, version: int, text: str) -> None:
    if case["citizen_id"]:
        enqueue(conn, case["tenant_id"], str(case["id"]), "whatsapp", f"citizen:{case['citizen_id']}",
                {"citizen_ref": case["citizen_ref"], "event": event, "message": text, "language": case["language"]},
                f"{case['id']}:{event}:{version}:citizen")


def _webhook(conn: psycopg.Connection, case: dict, event: str, version: int, department: dict | None = None) -> None:
    hook = (department or case).get("mock_webhook_id")
    if hook:
        enqueue(conn, case["tenant_id"], str(case["id"]), "webhook", hook,
                {"citizen_ref": case["citizen_ref"], "event": event, "category_id": case["category_id"],
                 "priority": case["priority_label"], "taluka": case["taluka"], "locality": case["locality"]},
                f"{case['id']}:{event}:{version}:webhook")


# ---------- endpoints ----------

@router.post("/grievances", status_code=201)
def create_grievance(body: GrievanceIn, request: Request, actor: Actor = Depends(current_actor)) -> dict:
    """Create a confirmed grievance. Returns the reference and a private tracking token at once; the agents work on
    it afterwards. The token is shown once and only its hash is stored."""
    if actor.role == "citizen":
        hit(f"grievance:ip:{client_ip(request)}", 20, 3600)  # spam / denial-of-wallet guard
        if actor.citizen_id:
            hit(f"grievance:citizen:{actor.citizen_id}", 10, 3600)
    track_token = secrets.token_urlsafe(16)
    with connection() as conn:
        sensitive = identity_hiding = False
        if body.category_id:
            cat = conn.execute(
                "SELECT sensitive, identity_hiding FROM category_master WHERE tenant_id = %s AND category_id = %s",
                (actor.tenant_id, body.category_id),
            ).fetchone()
            if not cat:
                raise HTTPException(422, "Unknown category.")
            sensitive, identity_hiding = cat["sensitive"], cat["identity_hiding"]

        citizen_id = actor.citizen_id  # a signed-in citizen (phone verified by OTP)
        # An unverified phone number is accepted only in demo header mode: otherwise anyone could make the system
        # message a stranger's number.
        if not citizen_id and body.citizen_phone and actor.via_headers:
            citizen_id = conn.execute(
                """INSERT INTO citizen (tenant_id, phone_hash, preferred_language) VALUES (%s,%s,%s)
                   ON CONFLICT (tenant_id, phone_hash) DO UPDATE SET preferred_language = EXCLUDED.preferred_language
                   RETURNING id""",
                (actor.tenant_id, _phone_hash(body.citizen_phone), body.language or "mr"),
            ).fetchone()["id"]

        row = conn.execute(
            """INSERT INTO grievance (tenant_id, citizen_id, channel, original_text, language, draft, category_id,
                   taluka, locality, latitude, longitude, sensitive, identity_hiding, anonymous, track_token_hash)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               RETURNING id, citizen_ref, status, created_at""",
            (actor.tenant_id, citizen_id, body.channel, body.text, body.language, Jsonb(body.draft), body.category_id,
             body.taluka, body.locality, body.latitude, body.longitude, sensitive, identity_hiding,
             body.anonymous or identity_hiding,  # Identity-Hiding categories force anonymity (FR-IN-7)
             hash_token(track_token)),
        ).fetchone()
        audit(conn, actor, "submitted", str(row["id"]),
              payload={"channel": body.channel, "language": body.language, "category_id": body.category_id})
    queued = publish("grievance.created", actor.tenant_id, str(row["id"]), row["citizen_ref"])
    return {"id": str(row["id"]), "citizen_ref": row["citizen_ref"], "status": row["status"],
            "created_at": row["created_at"], "queued_for_agents": queued, "track_token": track_token}


@router.get("/grievances/{key}")
def get_grievance(key: str, actor: Actor = Depends(current_actor)) -> dict:
    """One grievance by id or citizen reference, with its timeline."""
    with connection() as conn:
        case = _load(conn, actor, key)
        _check_view(actor, case)
        events = conn.execute(
            """SELECT action, actor_type, payload, created_at FROM audit_log
               WHERE grievance_id = %s AND action <> 'change_refused' ORDER BY id""",
            (case["id"],),
        ).fetchall()
    view = _view(actor, case)
    view["timeline"] = [
        {"action": e["action"], "by": e["actor_type"], "status": e["payload"].get("to_status"), "at": e["created_at"]}
        for e in events
    ]
    return view


@router.get("/grievances")
def list_grievances(
    actor: Actor = Depends(current_actor),
    status: str | None = None,
    queue: Literal["human_review", "ai_handled", "escalated", "all"] = "all",
    department_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict]:
    """Officer queues. Officers and supervisors only ever see their own department."""
    if actor.role == "citizen":
        raise HTTPException(403, "Citizens look up cases by reference.")
    where, params = ["g.tenant_id = %s"], [actor.tenant_id]
    if actor.role in ("officer", "supervisor"):
        department_id = actor.department_id
    if department_id:
        where.append("g.department_id = %s"); params.append(department_id)
    if status:
        where.append("g.status = %s"); params.append(status)
    if queue == "human_review":
        where.append("g.gate_decision = 'human_review' AND g.status IN ('Submitted','Under Review','Reopened')")
    elif queue == "ai_handled":
        where.append("g.gate_decision = 'ai_path'")
    elif queue == "escalated":
        where.append("g.escalated")
    sql = CASE_SQL.split("WHERE")[0] + " WHERE " + " AND ".join(where) + \
        " ORDER BY g.sla_due_at NULLS LAST, g.created_at LIMIT %s"
    with connection() as conn:
        rows = conn.execute(sql, (*params, limit)).fetchall()
    return [_view(actor, r) for r in rows]


@router.patch("/grievances/{key}/status")
def change_status(key: str, body: StatusIn, actor: Actor = Depends(current_actor)) -> dict:
    with connection() as conn:
        case = _load(conn, actor, key, lock=True)
        if actor.role == "citizen":
            _check_view(actor, case)  # strangers get 404, not a refusal entry in the audit log
        _check_version(case, body.version)
        d = can_change_status(actor, case, body.status)
        if not d.allowed:
            _refuse(conn, actor, case, body.status, d)
        version = case["version"] + 1
        conn.execute(
            """UPDATE grievance SET status = %s, version = %s, updated_at = now(),
                   resolved_at = CASE WHEN %s = 'Resolved' THEN now() ELSE resolved_at END
               WHERE id = %s""",
            (body.status, version, body.status, case["id"]),
        )
        audit(conn, actor, "status_changed", str(case["id"]), reasoning=body.reasoning or body.note,
              model=body.model, confidence=body.confidence, trace_id=body.trace_id,
              payload={"from_status": case["status"], "to_status": body.status, "note": body.note})
        _notify_citizen(conn, case, f"status:{body.status}", version, f"Your complaint {case['citizen_ref']} is now: {body.status}.")
        if body.status == "Routed":
            _webhook(conn, case, "work_order", version)
        case = _load(conn, actor, str(case["id"]))
    return _view(actor, case)


@router.patch("/grievances/{key}/assignment")
def change_assignment(key: str, body: AssignmentIn, actor: Actor = Depends(current_actor)) -> dict:
    with connection() as conn:
        case = _load(conn, actor, key, lock=True)
        if actor.role == "citizen":
            _check_view(actor, case)  # strangers get 404, not a refusal entry in the audit log
        _check_version(case, body.version)
        category = None
        if body.category_id:
            category = conn.execute(
                "SELECT * FROM category_master WHERE tenant_id = %s AND category_id = %s",
                (actor.tenant_id, body.category_id),
            ).fetchone()
            if not category:
                raise HTTPException(422, "Unknown category.")
        d = can_assign(actor, case, category)
        if not d.allowed:
            _refuse(conn, actor, case, "assignment", d)

        new = {
            "category_id": body.category_id or case["category_id"],
            "department_id": body.department_id or (category["responsible_department_id"] if category else case["department_id"]),
            "priority_label": body.priority_label or (category["default_priority"] if category else case["priority_label"]),
            "assignee": body.assignee or (category["default_assignee"] if category else case["assignee"]),
            "sensitive": category["sensitive"] if category else case["sensitive"],
            "identity_hiding": category["identity_hiding"] if category else case["identity_hiding"],
        }
        department = conn.execute(
            "SELECT department_id, mock_webhook_id FROM department WHERE tenant_id = %s AND department_id = %s",
            (actor.tenant_id, new["department_id"]),
        ).fetchone() if new["department_id"] else None
        if new["department_id"] and not department:
            raise HTTPException(422, "Unknown department.")
        version = case["version"] + 1
        conn.execute(
            """UPDATE grievance SET category_id = %s, department_id = %s, priority_label = %s, assignee = %s,
                   sensitive = %s, identity_hiding = %s, anonymous = anonymous OR %s, version = %s, updated_at = now(),
                   sla_due_at = CASE WHEN %s::int IS NULL THEN sla_due_at ELSE created_at + make_interval(days => %s::int) END
               WHERE id = %s""",
            (new["category_id"], new["department_id"], new["priority_label"], new["assignee"], new["sensitive"],
             new["identity_hiding"], new["identity_hiding"], version,
             category["sla_days"] if category else None, category["sla_days"] if category else None, case["id"]),
        )
        before = {k: case[k] for k in ("category_id", "department_id", "priority_label", "assignee")}
        audit(conn, actor, "assignment_changed", str(case["id"]), reasoning=body.reasoning or body.note,
              model=body.model, confidence=body.confidence, trace_id=body.trace_id,
              payload={"before": before, "after": {k: new[k] for k in before}, "override": not actor.is_ai})
        case = _load(conn, actor, str(case["id"]))
    return _view(actor, case)


@router.post("/grievances/{key}/dispute")
def dispute(key: str, body: DisputeIn, actor: Actor = Depends(current_actor)) -> dict:
    """The citizen says the problem is not fixed: the case reopens and goes back to the department."""
    with connection() as conn:
        case = _load(conn, actor, key, lock=True)
        _check_view(actor, case)
        d = can_dispute(actor, case)
        if not d.allowed:
            _refuse(conn, actor, case, "Reopened", d)
        version = case["version"] + 1
        conn.execute(
            "UPDATE grievance SET status = 'Reopened', resolved_at = NULL, version = %s, updated_at = now() WHERE id = %s",
            (version, case["id"]),
        )
        audit(conn, actor, "disputed", str(case["id"]), reasoning=body.reason,
              payload={"from_status": case["status"], "to_status": "Reopened"})
        _webhook(conn, case, "reopened", version)
        case = _load(conn, actor, str(case["id"]))
    return _view(actor, case)


@router.post("/grievances/{key}/confirm")
def confirm(key: str, actor: Actor = Depends(current_actor)) -> dict:
    """The citizen confirms the fix: the case closes."""
    with connection() as conn:
        case = _load(conn, actor, key, lock=True)
        _check_view(actor, case)
        d = can_confirm(actor, case)
        if not d.allowed:
            _refuse(conn, actor, case, "Closed", d)
        version = case["version"] + 1
        conn.execute(
            "UPDATE grievance SET status = 'Closed', closed_at = now(), version = %s, updated_at = now() WHERE id = %s",
            (version, case["id"]),
        )
        audit(conn, actor, "confirmed_fixed", str(case["id"]), payload={"from_status": "Resolved", "to_status": "Closed"})
        case = _load(conn, actor, str(case["id"]))
    return _view(actor, case)


@router.get("/audit")
def audit_trail(grievance_id: str, actor: Actor = Depends(current_actor)) -> list[dict]:
    """Full audit trail of one case for the officer console, including refused AI attempts."""
    if actor.role == "citizen":
        raise HTTPException(403, "Citizens see the timeline on their case instead.")
    with connection() as conn:
        case = _load(conn, actor, grievance_id)
        if not _can_view(actor, case):
            raise HTTPException(403, {"rule": "OTHER_DEPARTMENT", "message": "This case belongs to another department."})
        rows = conn.execute(
            """SELECT id, actor, actor_type, action, model, confidence, reasoning, rule, trace_id, payload, created_at,
                      row_hash FROM audit_log WHERE grievance_id = %s ORDER BY id""",
            (case["id"],),
        ).fetchall()
    return rows
