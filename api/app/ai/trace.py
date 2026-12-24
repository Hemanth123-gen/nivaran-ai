"""Traces of every agent run: one trace per grievance, one span per step (PRD section 11).

Stored in the `agent_run` table so the officer console can show each step, its timing and its output even without
Langfuse. When Langfuse keys are set, step 4b will also send the same trace there (public share link).
"""

import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

import psycopg
from psycopg.types.json import Jsonb


class Trace:
    def __init__(self, tenant_id: str, kind: str, grievance_id: str | None = None):
        self.id = uuid.uuid4().hex
        self.tenant_id = tenant_id
        self.kind = kind
        self.grievance_id = grievance_id
        self.spans: list[dict] = []
        self.started = time.perf_counter()
        self.started_at = datetime.now(timezone.utc)
        self.status = "ok"
        self.error: str | None = None

    @contextmanager
    def span(self, name: str, **inputs):
        record = {"name": name, "input": inputs, "output": {}, "ms": 0.0}
        t0 = time.perf_counter()
        try:
            yield record["output"]
        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            record["ms"] = round((time.perf_counter() - t0) * 1000, 1)
            self.spans.append(record)

    @property
    def total_ms(self) -> float:
        return round((time.perf_counter() - self.started) * 1000, 1)

    def save(self, conn: psycopg.Connection) -> None:
        conn.execute(
            """INSERT INTO agent_run (trace_id, tenant_id, grievance_id, kind, status, error, spans, total_ms, started_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (self.id, self.tenant_id, self.grievance_id, self.kind, self.status, self.error, Jsonb(self.spans),
             self.total_ms, self.started_at),
        )
