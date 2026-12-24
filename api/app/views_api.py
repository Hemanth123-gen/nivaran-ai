"""Read models for the web app: supervisor dashboard, pipeline trace of a case, and a live event stream."""

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from .actors import Actor, current_actor
from .db import connection
from .grievances import _check_view, _load

router = APIRouter(tags=["views"])

OPEN = "('Submitted','Under Review','Routed','In Progress','Reopened')"


@router.get("/stats/dashboard")
def dashboard(actor: Actor = Depends(current_actor)) -> dict:
    if actor.role == "citizen":
        raise HTTPException(403, "Staff only.")
    dept_filter, params = "", [actor.tenant_id]
    if actor.role in ("officer", "supervisor"):
        dept_filter, params = " AND g.department_id = %s", [actor.tenant_id, actor.department_id]
    with connection() as conn:
        k = conn.execute(f"""
            SELECT count(*) FILTER (WHERE status IN {OPEN}) AS open,
                   count(*) FILTER (WHERE status IN {OPEN} AND breach_risk >= 0.6) AS at_risk,
                   count(*) FILTER (WHERE status IN {OPEN} AND escalated) AS escalated,
                   count(*) FILTER (WHERE status IN {OPEN} AND sla_due_at < now()) AS overdue,
                   count(*) FILTER (WHERE gate_decision = 'human_review' AND status IN ('Submitted','Under Review','Reopened')) AS human_review,
                   count(*) FILTER (WHERE gate_decision = 'ai_path') AS ai_handled,
                   count(*) FILTER (WHERE status IN ('Resolved','Closed') AND coalesce(resolved_at, closed_at) > now() - interval '7 days') AS resolved_7d,
                   count(*) FILTER (WHERE sensitive AND status IN {OPEN}) AS sensitive_open
            FROM grievance g WHERE tenant_id = %s{dept_filter}""", params).fetchone()
        at_risk = conn.execute(f"""
            SELECT g.id, g.citizen_ref, coalesce(g.english_text, g.original_text) AS text, g.department_id,
                   d.department_name, g.sla_due_at, g.breach_risk, g.escalated, g.draft->>'sla_drivers' AS drivers,
                   g.taluka, g.locality, g.status
            FROM grievance g LEFT JOIN department d ON d.tenant_id = g.tenant_id AND d.department_id = g.department_id
            WHERE g.tenant_id = %s{dept_filter} AND g.status IN {OPEN} AND g.breach_risk IS NOT NULL
            ORDER BY g.breach_risk DESC, g.sla_due_at LIMIT 8""", params).fetchall()
        by_dept = conn.execute(f"""
            SELECT d.department_name AS name, g.department_id, count(*) AS open,
                   count(*) FILTER (WHERE g.breach_risk >= 0.6) AS at_risk
            FROM grievance g JOIN department d ON d.tenant_id = g.tenant_id AND d.department_id = g.department_id
            WHERE g.tenant_id = %s{dept_filter} AND g.status IN {OPEN}
            GROUP BY 1, 2 ORDER BY at_risk DESC, open DESC LIMIT 8""", params).fetchall()
        by_taluka = conn.execute(f"""
            SELECT coalesce(g.taluka, 'Unknown') AS name, count(*) AS open, count(*) FILTER (WHERE g.breach_risk >= 0.6) AS at_risk
            FROM grievance g WHERE g.tenant_id = %s{dept_filter} AND g.status IN {OPEN}
            GROUP BY 1 ORDER BY at_risk DESC, open DESC LIMIT 6""", params).fetchall()
        history = conn.execute("""
            SELECT count(*) FILTER (WHERE resolution_date IS NOT NULL) AS resolved,
                   count(*) FILTER (WHERE sla_breached) AS breached FROM grievance_history WHERE tenant_id = %s""",
                               (actor.tenant_id,)).fetchone()
    for r in at_risk:
        r["text"] = (r["text"] or "")[:110]
    return {"kpis": k, "at_risk": at_risk, "by_department": by_dept, "by_taluka": by_taluka, "history": history}


@router.get("/grievances/{key}/trace")
def case_trace(key: str, actor: Actor = Depends(current_actor)) -> dict:
    """The agent steps for one case. Citizens see step names and timings only ("Behind your words")."""
    with connection() as conn:
        case = _load(conn, actor, key)
        _check_view(actor, case)
        runs = conn.execute(
            "SELECT trace_id, kind, status, spans, total_ms, started_at FROM agent_run WHERE grievance_id = %s"
            " ORDER BY started_at", (case["id"],)).fetchall()
    pipeline_runs = [r for r in runs if r["kind"] == "pipeline"]
    latest = pipeline_runs[-1] if pipeline_runs else None
    if actor.role == "citizen":
        steps = [{"name": s["name"], "ms": s["ms"]} for s in (latest["spans"] if latest else [])]
        return {"status": case["status"], "steps": steps, "total_ms": latest["total_ms"] if latest else None}
    return {"status": case["status"], "runs": runs}


@router.get("/events")
async def events(request: Request, since: int = 0, actor: Actor = Depends(current_actor)):
    """Server-sent events: one line per audit event (no complaint text), for the live ticker on every screen."""

    def fetch(after: int) -> list[dict]:
        with connection() as conn:
            if after == 0:
                after = conn.execute("SELECT coalesce(max(id), 0) - 15 AS m FROM audit_log").fetchone()["m"]
            return conn.execute(
                """SELECT a.id, a.action, a.actor_type, a.created_at, a.payload->>'to_status' AS status,
                          g.citizen_ref, g.department_id, g.sensitive
                   FROM audit_log a LEFT JOIN grievance g ON g.id = a.grievance_id
                   WHERE a.id > %s AND a.tenant_id = %s ORDER BY a.id LIMIT 50""", (after, actor.tenant_id)).fetchall()

    # The browser reconnects by itself and sends Last-Event-ID, so each connection can be short-lived. That keeps
    # restarts and rolling deploys from waiting on open streams.
    header_id = request.headers.get("last-event-id", "")
    start = int(header_id) if header_id.isdigit() else since

    async def stream():
        last = start
        yield "retry: 2000\n\n"
        for _ in range(300):  # about 5 minutes, then the client reconnects
            if await request.is_disconnected():
                break
            rows = await run_in_threadpool(fetch, last)
            for r in rows:
                last = r["id"]
                yield f"id: {r['id']}\ndata: {json.dumps(r, default=str)}\n\n"
            yield ": keep-alive\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
