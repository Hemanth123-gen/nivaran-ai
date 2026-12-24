"""Outbox dispatcher: delivers the side effects that API transactions wrote to the `action` table.

Why an outbox: the grievance change and "send the webhook" are saved in one database transaction, so a crash can
never lose a notification or send one for a change that was rolled back. This job then delivers at least once;
receivers use the idempotency key to ignore repeats.

- webhook: POST to the department, signed with HMAC-SHA256 over "<timestamp>.<body>" (headers X-Nivaran-Timestamp,
  X-Nivaran-Signature, Idempotency-Key).
- whatsapp / sms / email: simulated in this MVP (no provider keys): the message is marked sent and shows in the
  console's message log. A real provider plugs in at `_send_message`.
- Failures retry with backoff (30 s, 60 s, ...) and become `dead` after `outbox_max_attempts`; dead rows show in the
  console for a person to look at.
Several workers can run this at once: rows are claimed with FOR UPDATE SKIP LOCKED.
"""

import hashlib
import hmac
import json
import time

import psycopg

from .config import settings


def sign(body: bytes, timestamp: int, secret: str | None = None) -> str:
    key = (secret or settings.webhook_secret).encode()
    return "sha256=" + hmac.new(key, f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()


def verify(body: bytes, timestamp: str, signature: str, now: float | None = None) -> str | None:
    """None when valid, else the reason. Constant-time compare; rejects stale timestamps (replays)."""
    if not timestamp.isdigit():
        return "bad timestamp"
    if abs((now or time.time()) - int(timestamp)) > settings.webhook_tolerance_s:
        return "timestamp outside the allowed window"
    if not hmac.compare_digest(sign(body, int(timestamp)), signature or ""):
        return "bad signature"
    return None


def _send_webhook(http, row: dict) -> None:
    body = json.dumps({"event": row["payload"].get("event"), "data": row["payload"], "action_id": str(row["id"])},
                      separators=(",", ":"), default=str).encode()
    ts = int(time.time())
    headers = {"Content-Type": "application/json", "X-Nivaran-Timestamp": str(ts),
               "X-Nivaran-Signature": sign(body, ts), "Idempotency-Key": row["idempotency_key"]}
    url = (f"{settings.webhook_base_url.rstrip('/')}/{row['target']}" if settings.webhook_base_url
           else f"/webhooks/{row['target']}")
    r = http.post(url, content=body, headers=headers)
    if r.status_code >= 300:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")


def _send_message(http, row: dict) -> None:
    # Simulated channel. With a WhatsApp/SMS/email provider key this would call the provider here.
    if not row["target"]:
        raise RuntimeError("no recipient")


def dispatch(conn: psycopg.Connection, http, limit: int = 50) -> dict:
    """Deliver due actions. `conn` must be autocommit; each batch is claimed inside its own transaction."""
    sent = failed = dead = 0
    with conn.transaction():
        rows = conn.execute(
            """SELECT * FROM action WHERE status IN ('pending','failed') AND next_attempt_at <= now()
               ORDER BY next_attempt_at LIMIT %s FOR UPDATE SKIP LOCKED""", (limit,)).fetchall()
        for row in rows:
            try:
                (_send_webhook if row["type"] == "webhook" else _send_message)(http, row)
                conn.execute("UPDATE action SET status = 'sent', attempts = attempts + 1, sent_at = now(),"
                             " last_error = NULL WHERE id = %s", (row["id"],))
                sent += 1
            except Exception as exc:  # any failure: retry later, then give up
                attempts = row["attempts"] + 1
                final = attempts >= settings.outbox_max_attempts
                conn.execute(
                    """UPDATE action SET status = %s, attempts = %s, last_error = %s,
                           next_attempt_at = now() + make_interval(secs => %s) WHERE id = %s""",
                    ("dead" if final else "failed", attempts, f"{type(exc).__name__}: {exc}"[:500],
                     30 * 2 ** (attempts - 1), row["id"]))
                dead += final
                failed += not final
    return {"sent": sent, "failed": failed, "dead": dead}
