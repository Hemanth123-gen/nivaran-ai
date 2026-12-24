"""The agent pipeline for one grievance, as a LangGraph graph (PRD section 12).

load → understand (Intake check + RAG) → duplicates → priority → policy gate (code) → act (Action Agent)

- Reads use the database directly (fast); every WRITE goes through the Grievance API as AI_SYSTEM, so the API's
  rules (403 guard, gate check, audit log, outbox) apply to the agents exactly as to people (FR-AC-1).
- Safe to run twice: a case that is no longer Submitted / Reopened is skipped, and outbox keys are idempotent.
- Any failure sends the case to a human with reason "AI unavailable" (NFR-SC-10).
"""

import logging
from typing import Any, TypedDict

import psycopg
from langgraph.graph import END, StateGraph

from .. import refs
from ..ai.embed import THRESHOLDS, METHOD, embed, to_pg
from ..ai.language import detect
from ..ai.privacy import mask
from ..ai.trace import Trace
from ..ai.understand import understand
from ..config import settings
from .policy import gate, priority

log = logging.getLogger("nivaran.agents")
AI_HEADERS = {"Authorization": f"Bearer {settings.agent_service_token}",
              "X-Actor-Role": "ai_system", "X-Actor-Id": "agent-worker"}  # role headers: test mode only


class State(TypedDict, total=False):
    grievance_id: str
    grievance: dict
    skip: bool
    trace: Trace
    vector: list[float]
    understanding: Any
    category: dict | None
    categories: dict
    evidence: list[dict]
    duplicates: list[dict]
    affected: int
    priority: tuple[float, str]
    breach_risk: float
    gate: Any
    result: dict


def build(api, conn: psycopg.Connection, tenant_id: str):
    """`api` is any client with get/patch/post(path, json=..., headers=...) — httpx.Client or FastAPI TestClient."""
    headers = {**AI_HEADERS, "X-Tenant": tenant_id}

    def call(method: str, path: str, **kw) -> dict:
        r = getattr(api, method)(path, headers=headers, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method.upper()} {path} -> {r.status_code}: {r.text[:300]}")
        return r.json()

    def load(s: State) -> State:
        with s["trace"].span("load") as out:
            g = call("get", f"/grievances/{s['grievance_id']}")
            out.update(status=g["status"], ref=g["citizen_ref"])
        return {"grievance": g, "skip": g["status"] not in ("Submitted", "Reopened") or g.get("gate_decision") is not None}

    def understand_node(s: State) -> State:
        g, t = s["grievance"], s["trace"]
        with t.span("privacy_shield") as out:
            masked = mask(g["text"])
            out["masked"] = masked.counts
        language = g["language"] or detect(g["text"])
        with t.span("retrieve_similar_cases") as out:
            vector = embed(masked.text)
            near = refs.similar_history(conn, tenant_id, vector, k=5)
            out["evidence"] = [{"id": n["grievance_id"], "similarity": n["similarity"]} for n in near]
        cats = refs.categories(conn, tenant_id)
        with t.span("intake_agent") as out:
            u = understand(masked.text, language=language, categories=cats, localities=refs.localities(conn, tenant_id),
                           neighbours=[(n["category_id"], n["similarity"]) for n in near])
            chosen = g["category_id"] or u.category_id
            confidence = u.confidence if chosen == u.category_id else dict(u.alternatives).get(chosen, min(u.confidence, 0.6))
            out.update(category_id=chosen, confidence=confidence, method=u.method, safety=u.safety_flags,
                       citizen_confirmed=bool(g["category_id"]))
        u.category_id, u.confidence = chosen, confidence
        evidence = [{"id": n["grievance_id"], "similarity": n["similarity"], "category_id": n["category_id"],
                     "resolution": n["resolution_text"], "days": n["resolution_days"], "actor": n["resolution_actor"]}
                    for n in near]
        return {"vector": vector, "understanding": u, "categories": cats, "category": cats.get(chosen) if chosen else None,
                "evidence": evidence}

    def duplicates(s: State) -> State:
        g, u = s["grievance"], s["understanding"]
        th = THRESHOLDS[METHOD]
        with s["trace"].span("duplicate_detection") as out:
            rows = []
            if u.category_id:
                rows = conn.execute(
                    """SELECT id, citizen_ref, incident_id, round((1 - (embedding <=> %s::vector))::numeric, 3)::float AS sim
                       FROM grievance
                       WHERE tenant_id = %s AND id <> %s AND coalesce(category_id, draft->>'suggested_category_id') = %s AND embedding IS NOT NULL
                         AND status NOT IN ('Resolved','Closed') AND created_at > now() - interval '72 hours'
                         AND coalesce(locality, '') = coalesce(%s, coalesce(locality, ''))
                         AND coalesce(taluka, '') = coalesce(%s, coalesce(taluka, ''))
                       ORDER BY embedding <=> %s::vector LIMIT 5""",
                    (to_pg(s["vector"]), tenant_id, g["id"], u.category_id, g["locality"] or u.locality,
                     g["taluka"] or u.taluka, to_pg(s["vector"])),
                ).fetchall()
            dups = [{"id": str(r["id"]), "ref": r["citizen_ref"], "similarity": r["sim"],
                     "action": "link" if r["sim"] >= th["auto_link"] else "suggest"}
                    for r in rows if r["sim"] >= th["suggest"]]
            out["found"] = dups
            affected = 1
            link = next((d for d in dups if d["action"] == "link"), None)
            if link:
                inc = conn.execute(
                    """SELECT coalesce(i.affected_estimate, 4) AS a FROM grievance g LEFT JOIN incident i ON i.id = g.incident_id
                       WHERE g.id = %s""", (link["id"],)).fetchone()
                affected = (inc["a"] if inc else 4) + 4  # assumption: one complaint ≈ 4 people affected
            out["affected_estimate"] = affected
        return {"duplicates": dups, "affected": affected}

    def priority_node(s: State) -> State:
        u, cat = s["understanding"], s["category"]
        with s["trace"].span("priority") as out:
            r = refs.breach_rates(conn, tenant_id).get(u.category_id or "", 0.5)
            p = priority(default_priority=cat["default_priority"] if cat else None, urgency=u.urgency,
                         affected=s["affected"], breach_risk=r)
            out.update(score=p[0], label=p[1], breach_risk=r)
        return {"priority": p, "breach_risk": r}

    def gate_node(s: State) -> State:
        u = s["understanding"]
        with s["trace"].span("policy_gate") as out:
            res = gate(category=s["category"], confidence=u.confidence, safety_flags=u.safety_flags,
                       alternatives=u.alternatives, categories=s["categories"],
                       threshold=settings.policy_confidence_min)
            out.update(decision=res.decision, rule=res.rule, reason=res.reason)
        return {"gate": res}

    def act(s: State) -> State:
        g, u, t, res = s["grievance"], s["understanding"], s["trace"], s["gate"]
        with t.span("action_agent") as out:
            call("patch", f"/grievances/{g['id']}/assessment", json={
                "language": u.language, "english_text": u.english_text, "classification_confidence": u.confidence,
                "suggested_category_id": u.category_id, "gate_decision": res.decision, "gate_reason": res.reason,
                "urgency": u.urgency, "affected_estimate": s["affected"], "priority_score": s["priority"][0],
                "priority_label": s["priority"][1], "breach_risk": s["breach_risk"], "taluka": u.taluka,
                "locality": u.locality, "embedding": s["vector"], "evidence": s["evidence"],
                "duplicate_suggestions": [d for d in s["duplicates"] if d["action"] == "suggest"],
                "safety_flags": u.safety_flags, "model": u.model or u.method, "trace_id": t.id})
            link = next((d for d in s["duplicates"] if d["action"] == "link"), None)
            if link:
                inc = call("post", "/incidents/link", json={"grievance_id": g["id"], "duplicate_of": link["id"],
                                                            "similarity": link["similarity"], "trace_id": t.id})
                out["incident"] = inc["incident_ref"]
            meta = {"confidence": u.confidence, "model": u.model or u.method, "trace_id": t.id, "reasoning": res.reason}
            if res.decision == "ai_path":
                call("patch", f"/grievances/{g['id']}/assignment", json={"category_id": u.category_id, **meta})
                final = call("patch", f"/grievances/{g['id']}/status", json={"status": "Routed", **meta})
            else:
                final = call("patch", f"/grievances/{g['id']}/status", json={"status": "Under Review", **meta})
            out.update(status=final["status"], department=final["department_id"])
        return {"result": {"ref": g["citizen_ref"], "status": final["status"], "gate": res.decision,
                           "rule": res.rule, "department_id": final["department_id"], "incident": out.get("incident")}}

    graph = StateGraph(State)
    for name, fn in [("load", load), ("understand", understand_node), ("duplicates", duplicates),
                     ("priority", priority_node), ("policy_gate", gate_node), ("act", act)]:
        graph.add_node(name, fn)
    graph.set_entry_point("load")
    graph.add_conditional_edges("load", lambda s: END if s.get("skip") else "understand")
    graph.add_edge("understand", "duplicates")
    graph.add_edge("duplicates", "priority")
    graph.add_edge("priority", "policy_gate")
    graph.add_edge("policy_gate", "act")
    graph.add_edge("act", END)
    return graph.compile()


def run(api, conn: psycopg.Connection, tenant_id: str, grievance_id: str) -> dict:
    """Run the pipeline for one grievance and save its trace. Never raises: failures go to a human."""
    trace = Trace(tenant_id, "pipeline", grievance_id)
    try:
        state = build(api, conn, tenant_id).invoke({"grievance_id": grievance_id, "trace": trace})
        result = state.get("result") or {"skipped": True}
    except Exception as exc:
        log.exception("pipeline failed for %s", grievance_id)
        trace.status, trace.error = "error", f"{type(exc).__name__}: {exc}"[:500]
        result = {"error": trace.error}
        try:  # NFR-SC-10: hand the case to a human instead of failing silently
            api.patch(f"/grievances/{grievance_id}/status", headers={**AI_HEADERS, "X-Tenant": tenant_id},
                      json={"status": "Under Review", "reasoning": "AI unavailable", "trace_id": trace.id})
        except Exception:
            pass
    result["trace_id"], result["ms"] = trace.id, trace.total_ms
    trace.save(conn)
    conn.commit()
    return result
