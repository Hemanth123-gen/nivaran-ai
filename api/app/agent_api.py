"""Endpoints the agents use, plus the citizen's draft step.

- POST /intake/draft: the Intake Agent turns the citizen's words (and follow-up answers) into a structured draft for
  the citizen to confirm (FR-IN-3..5). Nothing is stored except the trace.
- PATCH /grievances/{id}/assessment: the Policy and Triage Agent records what it found (AI_SYSTEM only).
- POST /incidents/link: group a grievance with a duplicate into one incident (FR-DU-1..4). Never merges or deletes.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import refs
from .actors import Actor, current_actor
from .ai.embed import METHOD as EMBED_METHOD
from .ai.embed import embed, to_pg
from .ai.language import detect
from .ai.privacy import mask
from .ai.trace import Trace
from .ai.understand import understand
from .db import connection
from .limits import limit
from .grievances import _load, _refuse, _view
from .records import audit
from .workflow import Decision

router = APIRouter(tags=["agents"])

URGENCY_LABEL = [(0.8, "CRITICAL"), (0.6, "HIGH"), (0.4, "MEDIUM"), (0.0, "LOW")]


class DraftIn(BaseModel):
    text: str = Field(min_length=3, max_length=2000)
    language: Literal["mr", "hi", "en"] | None = None
    answers: list[str] = Field(default_factory=list, max_length=3)  # up to 3 follow-up answers (FR-IN-4)


@router.post("/intake/draft", dependencies=[Depends(limit("draft", 120, 3600))])
def intake_draft(body: DraftIn, actor: Actor = Depends(current_actor)) -> dict:
    full = " ".join([body.text, *body.answers])
    trace = Trace(actor.tenant_id, "intake_draft")
    with connection() as conn:
        with trace.span("privacy_shield") as out:
            masked = mask(full)
            out["masked"] = masked.counts
        with trace.span("language") as out:
            language = body.language or detect(full)
            out["language"] = language
        with trace.span("retrieve_similar_cases") as out:
            near = refs.similar_history(conn, actor.tenant_id, embed(masked.text), k=5)
            out["ids"] = [n["grievance_id"] for n in near]
        with trace.span("understand") as out:
            cats = refs.categories(conn, actor.tenant_id)
            u = understand(masked.text, language=language, categories=cats,
                           localities=refs.localities(conn, actor.tenant_id),
                           neighbours=[(n["category_id"], n["similarity"]) for n in near])
            out.update(category_id=u.category_id, confidence=u.confidence, method=u.method, missing=u.missing)
        trace.save(conn)

    cat = cats.get(u.category_id) if u.category_id else None
    label = next(lbl for limit, lbl in URGENCY_LABEL if u.urgency >= limit)
    return {
        "trace_id": trace.id,
        "language": u.language,
        "category_id": u.category_id,
        "category": cat["category"] if cat else None,
        "subcategory": cat["subcategory"] if cat else None,
        "department_id": cat["responsible_department_id"] if cat else None,
        "department": cat["responsible_department"] if cat else None,
        "sla_days": cat["sla_days"] if cat else None,
        "identity_hiding": bool(cat and cat["identity_hiding"]),
        "confidence": u.confidence,
        "taluka": u.taluka,
        "locality": u.locality,
        "since_days": u.since_days,
        "urgency": label,
        "missing": u.missing,
        "follow_up": u.follow_up if len(body.answers) < 3 else None,  # at most 3 follow-up questions
        "summary": u.summary,
        "english_text": u.english_text,
        "masked_identifiers": masked.counts,
        "similar_cases": [{"id": n["grievance_id"], "similarity": n["similarity"]} for n in near[:3]],
        "label": "AI-generated, unverified",
        "method": u.method,
        "ms": trace.total_ms,
    }


class AssessmentIn(BaseModel):
    language: Literal["mr", "hi", "en"] | None = None
    english_text: str | None = Field(default=None, max_length=4000)
    classification_confidence: float = Field(ge=0, le=1)
    suggested_category_id: str | None = Field(default=None, pattern=r"^C\d{3}$")
    gate_decision: Literal["ai_path", "human_review"]
    gate_reason: str = Field(max_length=500)
    urgency: float = Field(ge=0, le=1)
    affected_estimate: int = Field(ge=1, le=1_000_000)
    priority_score: float = Field(ge=0, le=1)
    priority_label: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    breach_risk: float | None = Field(default=None, ge=0, le=1)
    taluka: str | None = Field(default=None, max_length=80)
    locality: str | None = Field(default=None, max_length=120)
    embedding: list[float] | None = None
    evidence: list[dict] = Field(default_factory=list, max_length=10)
    duplicate_suggestions: list[dict] = Field(default_factory=list, max_length=10)
    safety_flags: list[str] = Field(default_factory=list)
    model: str | None = None
    trace_id: str | None = None


@router.patch("/grievances/{key}/assessment")
def record_assessment(key: str, body: AssessmentIn, actor: Actor = Depends(current_actor)) -> dict:
    with connection() as conn:
        case = _load(conn, actor, key, lock=True)
        if not actor.is_ai:
            _refuse(conn, actor, case, "assessment", Decision(False, 403, "Only AI_SYSTEM records assessments.", "AI_ONLY"))
        if case["status"] not in ("Submitted", "Reopened"):
            raise HTTPException(409, {"rule": "ALREADY_ASSESSED", "message": "This case was already assessed."})
        if body.embedding is not None and len(body.embedding) != 384:
            raise HTTPException(422, "embedding must have 384 numbers")
        draft = dict(case["draft"] or {})
        draft.update(evidence=body.evidence, duplicate_suggestions=body.duplicate_suggestions,
                     suggested_category_id=body.suggested_category_id, safety_flags=body.safety_flags)
        conn.execute(
            """UPDATE grievance SET language = coalesce(%s, language), english_text = coalesce(%s, english_text),
                   classification_confidence = %s, gate_decision = %s, gate_reason = %s, urgency = %s,
                   affected_estimate = %s, priority_score = %s, priority_label = coalesce(priority_label, %s),
                   breach_risk = %s, taluka = coalesce(taluka, %s), locality = coalesce(locality, %s),
                   embedding = coalesce(%s::vector, embedding), embedding_method = %s, draft = %s,
                   version = version + 1, updated_at = now()
               WHERE id = %s""",
            (body.language, body.english_text, body.classification_confidence, body.gate_decision, body.gate_reason,
             body.urgency, body.affected_estimate, body.priority_score, body.priority_label, body.breach_risk,
             body.taluka, body.locality, to_pg(body.embedding) if body.embedding else None,
             EMBED_METHOD if body.embedding else None, Jsonb(draft), case["id"]),
        )
        audit(conn, actor, "ai_assessed", str(case["id"]), model=body.model, confidence=body.classification_confidence,
              reasoning=body.gate_reason, rule=f"gate:{body.gate_decision}", trace_id=body.trace_id,
              payload={"suggested_category_id": body.suggested_category_id, "priority_score": body.priority_score,
                       "evidence_ids": [e.get("id") for e in body.evidence], "safety_flags": body.safety_flags})
        case = _load(conn, actor, str(case["id"]))
    return _view(actor, case)


class SlaIn(BaseModel):
    risk: float = Field(ge=0, le=1)
    drivers: str = Field(max_length=500)
    escalate: bool = False
    trace_id: str | None = None


@router.post("/grievances/{key}/sla")
def record_sla(key: str, body: SlaIn, actor: Actor = Depends(current_actor)) -> dict:
    """SLA monitor result. Escalation flags the case and alerts the department supervisor (FR-PR-3)."""
    with connection() as conn:
        case = _load(conn, actor, key, lock=True)
        if actor.role not in ("ai_system", "supervisor", "admin"):
            _refuse(conn, actor, case, "sla", Decision(False, 403, "Not allowed.", "ROLE_NOT_ALLOWED"))
        if actor.role == "supervisor" and case["department_id"] != actor.department_id:
            _refuse(conn, actor, case, "sla", Decision(False, 403, "This case belongs to another department.", "OTHER_DEPARTMENT"))
        if case["status"] in ("Resolved", "Closed"):
            raise HTTPException(409, {"rule": "CASE_FINISHED", "message": "Finished cases are not scored."})
        conn.execute(
            """UPDATE grievance SET breach_risk = %s, escalated = escalated OR %s,
                   draft = draft || jsonb_build_object('sla_drivers', %s::text) WHERE id = %s""",
            (body.risk, body.escalate, body.drivers, case["id"]))
        if body.escalate and not case["escalated"]:
            audit(conn, actor, "escalated", str(case["id"]), confidence=body.risk, reasoning=body.drivers,
                  rule="SLA_RISK_THRESHOLD", trace_id=body.trace_id, payload={"breach_risk": body.risk})
            from .records import enqueue
            enqueue(conn, case["tenant_id"], str(case["id"]), "email", f"supervisor:{case['department_id']}",
                    {"citizen_ref": case["citizen_ref"], "event": "sla_risk", "breach_risk": body.risk,
                     "drivers": body.drivers, "sla_due_at": case["sla_due_at"]},
                    f"{case['id']}:escalation:{case['version']}")
        case = _load(conn, actor, str(case["id"]))
    return _view(actor, case)


@router.post("/grievances/{key}/auto-close")
def auto_close(key: str, actor: Actor = Depends(current_actor)) -> dict:
    """Close a resolved case after 7 days without a dispute. Never applies to sensitive or identity-hiding cases."""
    with connection() as conn:
        case = _load(conn, actor, key, lock=True)
        ok = (actor.role in ("ai_system", "admin") and case["status"] == "Resolved" and not case["sensitive"]
              and not case["identity_hiding"])
        if ok:
            ok = conn.execute("SELECT %s < now() - interval '7 days' AS due", (case["resolved_at"],)).fetchone()["due"]
        if not ok:
            _refuse(conn, actor, case, "Closed", Decision(False, 403, "Not eligible for auto-close.", "NOT_AUTO_CLOSABLE"))
        conn.execute("UPDATE grievance SET status = 'Closed', closed_at = now(), version = version + 1 WHERE id = %s",
                     (case["id"],))
        audit(conn, actor, "auto_closed", str(case["id"]), rule="AUTO_CLOSE_7_DAYS",
              payload={"from_status": "Resolved", "to_status": "Closed"})
        case = _load(conn, actor, str(case["id"]))
    return _view(actor, case)


class LinkIn(BaseModel):
    grievance_id: str
    duplicate_of: str
    similarity: float = Field(ge=0, le=1)
    trace_id: str | None = None


@router.post("/incidents/link")
def link_incident(body: LinkIn, actor: Actor = Depends(current_actor)) -> dict:
    """Put two grievances in the same incident. Each keeps its own reference, status and messages (FR-DU-3)."""
    if actor.role not in ("ai_system", "reviewer", "supervisor", "admin"):
        raise HTTPException(403, "Not allowed.")
    with connection() as conn:
        new = _load(conn, actor, body.grievance_id, lock=True)
        old = _load(conn, actor, body.duplicate_of, lock=True)
        if new["id"] == old["id"]:
            raise HTTPException(422, "A grievance cannot duplicate itself.")
        incident_id = old["incident_id"]
        if incident_id is None:
            n = conn.execute("SELECT count(*) AS n FROM incident WHERE tenant_id = %s", (actor.tenant_id,)).fetchone()["n"]
            incident_id = conn.execute(
                """INSERT INTO incident (tenant_id, incident_ref, category_id, taluka, locality, first_seen, grievance_count)
                   VALUES (%s, %s, %s, coalesce(%s,'unknown'), coalesce(%s,'unknown'), %s, 1) RETURNING id""",
                (actor.tenant_id, f"INC-{n + 1:04d}", old["category_id"] or new["category_id"]
                 or (old["draft"] or {}).get("suggested_category_id") or (new["draft"] or {}).get("suggested_category_id"),
                 old["taluka"],
                 old["locality"], old["created_at"]),
            ).fetchone()["id"]
            conn.execute("UPDATE grievance SET incident_id = %s WHERE id = %s", (incident_id, old["id"]))
        if new["incident_id"] != incident_id:
            conn.execute("UPDATE grievance SET incident_id = %s, updated_at = now() WHERE id = %s", (incident_id, new["id"]))
            conn.execute(
                """UPDATE incident SET grievance_count = (SELECT count(*) FROM grievance WHERE incident_id = %s),
                       last_seen = now() WHERE id = %s""",
                (incident_id, incident_id),
            )
        conn.execute(
            "UPDATE incident SET affected_estimate = greatest(affected_estimate, grievance_count * 4) WHERE id = %s",
            (incident_id,),
        )
        audit(conn, actor, "incident_linked", str(new["id"]), confidence=body.similarity, trace_id=body.trace_id,
              payload={"duplicate_of": old["citizen_ref"], "incident_id": str(incident_id)})
        inc = conn.execute("SELECT incident_ref, grievance_count, affected_estimate FROM incident WHERE id = %s",
                           (incident_id,)).fetchone()
    return {"incident_id": str(incident_id), **inc}
