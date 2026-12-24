"""Agent worker: consumes grievance events and runs the agent pipeline; also runs the periodic jobs.

Run: `python -m app.worker` (the `worker` service in docker-compose). Run more copies to scale out: Redis consumer
groups give each event to exactly one worker, and events a crashed worker never acknowledged are reclaimed by another
after 60 s (XAUTOCLAIM). A sweep also picks up any `Submitted` grievance whose event was lost, so nothing is dropped.
"""

import logging
import os
import signal
import socket
import time

import httpx
import psycopg
import redis
from psycopg.rows import dict_row

from .agents import pipeline
from .config import settings
from .jobs import Jobs

log = logging.getLogger("nivaran.worker")
GROUP = "agents"
CONSUMER = f"{socket.gethostname()}-{os.getpid()}"
RECLAIM_IDLE_MS = 60_000
SWEEP_EVERY_S = 30
_running = True


def _stop(*_):
    global _running
    _running = False


def process(api: httpx.Client, conn: psycopg.Connection, fields: dict) -> None:
    result = pipeline.run(api, conn, fields.get("tenant_id", "nanded"), fields["grievance_id"])
    log.warning("pipeline %s: %s", fields.get("citizen_ref"), result)


def sweep(api: httpx.Client, conn: psycopg.Connection) -> None:
    rows = conn.execute(
        """SELECT g.tenant_id, g.id::text AS grievance_id, g.citizen_ref FROM grievance g
           WHERE g.status = 'Submitted' AND g.gate_decision IS NULL AND g.created_at < now() - interval '20 seconds'
             AND NOT EXISTS (SELECT 1 FROM agent_run r WHERE r.grievance_id = g.id AND r.started_at > now() - interval '2 minutes')
           ORDER BY g.created_at LIMIT 20"""
    ).fetchall()
    for row in rows:
        log.warning("sweep picked up %s", row["citizen_ref"])
        process(api, conn, row)


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    r = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        r.xgroup_create(settings.events_stream, GROUP, id="0", mkstream=True)
    except redis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise
    api = httpx.Client(base_url=settings.api_url, timeout=15)
    conn = psycopg.connect(settings.database_url, autocommit=True, row_factory=dict_row)
    last_sweep = 0.0
    log.warning("worker %s started", CONSUMER)
    while _running:
        try:
            # 1) events a crashed worker left unacknowledged
            _, claimed, _ = r.xautoclaim(settings.events_stream, GROUP, CONSUMER, RECLAIM_IDLE_MS, count=10)
            # 2) new events
            batch = r.xreadgroup(GROUP, CONSUMER, {settings.events_stream: ">"}, count=10, block=2000) or []
            messages = list(claimed) + [m for _, msgs in batch for m in msgs]
            for msg_id, fields in messages:
                if fields and fields.get("event") == "grievance.created":
                    process(api, conn, fields)
                r.xack(settings.events_stream, GROUP, msg_id)
            if time.monotonic() - last_sweep > SWEEP_EVERY_S:
                last_sweep = time.monotonic()
                sweep(api, conn)
            Jobs.run_due({"api": api, "conn": conn})
        except (redis.ConnectionError, psycopg.OperationalError, httpx.TransportError) as exc:
            log.warning("dependency unavailable (%s); retrying in 3 s", type(exc).__name__)
            time.sleep(3)
            if conn.closed:
                conn = psycopg.connect(settings.database_url, autocommit=True, row_factory=dict_row)
    log.warning("worker %s stopped", CONSUMER)


if __name__ == "__main__":
    main()
