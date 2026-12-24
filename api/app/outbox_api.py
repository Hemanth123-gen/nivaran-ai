"""Mock department webhook receiver and the outbox / message log for the console.

`POST /webhooks/{webhook_id}` stands in for a department system (or n8n). It accepts only correctly signed, fresh
requests and records each idempotency key once, which is exactly what a real receiver should do.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from psycopg.types.json import Jsonb

from .actors import Actor, current_actor
from .db import connection
from .dispatch import verify

router = APIRouter(tags=["outbox"])


@router.post("/webhooks/{webhook_id}")
async def receive_webhook(
    webhook_id: str,
    request: Request,
    x_nivaran_timestamp: str = Header(default=""),
    x_nivaran_signature: str = Header(default=""),
    idempotency_key: str = Header(default=""),
) -> dict:
    body = await request.body()
    problem = verify(body, x_nivaran_timestamp, x_nivaran_signature)
    if problem:
        raise HTTPException(401, problem)
    if not idempotency_key:
        raise HTTPException(400, "Idempotency-Key header is required.")
    data = await request.json()
    with connection() as conn:
        row = conn.execute(
            """INSERT INTO webhook_receipt (webhook_id, idempotency_key, event, citizen_ref, payload, signed_at)
               VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (idempotency_key) DO NOTHING RETURNING id""",
            (webhook_id, idempotency_key, data.get("event"), (data.get("data") or {}).get("citizen_ref"), Jsonb(data),
             datetime.fromtimestamp(int(x_nivaran_timestamp), timezone.utc)),
        ).fetchone()
    return {"accepted": True, "duplicate": row is None}


@router.get("/outbox")
def outbox(actor: Actor = Depends(current_actor), status: str | None = None,
           limit: int = Query(default=50, ge=1, le=200)) -> dict:
    """Message log for the console: every notification and webhook, its status and attempts."""
    if actor.role not in ("supervisor", "admin", "reviewer"):
        raise HTTPException(403, "Supervisors and admins only.")
    where, params = ["a.tenant_id = %s"], [actor.tenant_id]
    if actor.role == "supervisor":
        where.append("(g.department_id = %s OR a.target = %s)")
        params += [actor.department_id, f"supervisor:{actor.department_id}"]
    if status:
        where.append("a.status = %s"); params.append(status)
    with connection() as conn:
        rows = conn.execute(
            f"""SELECT a.id, a.type, a.target, a.status, a.attempts, a.last_error, a.created_at, a.sent_at,
                       a.payload->>'event' AS event, a.payload->>'message' AS message, g.citizen_ref
                FROM action a LEFT JOIN grievance g ON g.id = a.grievance_id
                WHERE {' AND '.join(where)} ORDER BY a.created_at DESC LIMIT %s""", (*params, limit)).fetchall()
        counts = conn.execute(
            "SELECT status, count(*) AS n FROM action WHERE tenant_id = %s GROUP BY status", (actor.tenant_id,)).fetchall()
        receipts = conn.execute(
            "SELECT count(*) AS n FROM webhook_receipt").fetchone()["n"]
    for r in rows:
        if r["target"].startswith("citizen:"):
            r["target"] = "citizen (masked)"  # never show the citizen id in the log
    return {"items": rows, "counts": {c["status"]: c["n"] for c in counts}, "webhook_receipts": receipts}
