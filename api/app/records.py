"""Audit log and outbox writes. Always called inside the same transaction as the change they describe."""

import json

import psycopg
from psycopg.types.json import Jsonb

from .actors import Actor


def audit(
    conn: psycopg.Connection,
    actor: Actor,
    action: str,
    grievance_id: str | None,
    *,
    rule: str | None = None,
    reasoning: str | None = None,
    model: str | None = None,
    confidence: float | None = None,
    trace_id: str | None = None,
    payload: dict | None = None,
) -> None:
    conn.execute(
        """INSERT INTO audit_log (tenant_id, grievance_id, actor, actor_type, action, model, confidence, reasoning,
               rule, trace_id, payload)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (actor.tenant_id, grievance_id, actor.audit_id, actor.audit_type, action, model, confidence, reasoning, rule,
         trace_id, Jsonb(payload or {})),
    )


def enqueue(
    conn: psycopg.Connection,
    tenant_id: str,
    grievance_id: str,
    kind: str,
    target: str,
    payload: dict,
    idempotency_key: str,
) -> None:
    """Add a side effect (webhook, email, WhatsApp) to the outbox. A repeated key is ignored, so retries never
    double-send."""
    conn.execute(
        """INSERT INTO action (tenant_id, grievance_id, type, target, payload, idempotency_key)
           VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (idempotency_key) DO NOTHING""",
        (tenant_id, grievance_id, kind, target, Jsonb(json.loads(json.dumps(payload, default=str))), idempotency_key),
    )
