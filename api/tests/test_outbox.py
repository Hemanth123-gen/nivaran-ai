"""Outbox dispatcher and signed department webhooks (step 9)."""

import json
import time

import psycopg
import pytest
from psycopg.rows import dict_row

from app import dispatch as d
from app.agents import pipeline
from conftest import CITIZEN, REVIEWER, TEST_URL, headers

ADMIN = headers("admin", "admin-1")


@pytest.fixture()
def conn():
    with psycopg.connect(TEST_URL, autocommit=True, row_factory=dict_row) as c:
        yield c


def test_signature_round_trip_and_rejections():
    body = b'{"x":1}'
    ts = int(time.time())
    good = d.sign(body, ts)
    assert d.verify(body, str(ts), good) is None
    assert d.verify(b'{"x":2}', str(ts), good) == "bad signature"
    assert d.verify(body, str(ts - 3600), d.sign(body, ts - 3600)) == "timestamp outside the allowed window"
    assert d.verify(body, "abc", good) == "bad timestamp"


def test_receiver_rejects_unsigned_and_accepts_signed_once(client):
    body = json.dumps({"event": "work_order", "data": {"citizen_ref": "GRV-TEST"}}).encode()
    assert client.post("/webhooks/MOCK-WEBHOOK-D002", content=body).status_code == 401
    ts = int(time.time())
    h = {"X-Nivaran-Timestamp": str(ts), "X-Nivaran-Signature": d.sign(body, ts), "Idempotency-Key": "test-key-1",
         "Content-Type": "application/json"}
    first = client.post("/webhooks/MOCK-WEBHOOK-D002", content=body, headers=h).json()
    again = client.post("/webhooks/MOCK-WEBHOOK-D002", content=body, headers=h).json()
    assert first == {"accepted": True, "duplicate": False}
    assert again == {"accepted": True, "duplicate": True}  # retries and replays are not processed twice


def test_routed_case_delivers_work_order_and_citizen_message(client, conn):
    g = client.post("/grievances", json={"text": "Water pipeline burst near Loha market, water wasted", "language": "en",
                                         "taluka": "Loha", "locality": "Loha Market", "citizen_phone": "9876522222"},
                    headers=CITIZEN).json()
    pipeline.run(client, conn, "nanded", g["id"])
    result = d.dispatch(conn, client)
    assert result["sent"] >= 2 and result["dead"] == 0
    rows = conn.execute("SELECT type, status FROM action WHERE grievance_id = %s", (g["id"],)).fetchall()
    assert {"type": "webhook", "status": "sent"} in rows and {"type": "whatsapp", "status": "sent"} in rows
    receipt = conn.execute("SELECT event, citizen_ref FROM webhook_receipt WHERE citizen_ref = %s", (g["citizen_ref"],)).fetchone()
    assert receipt == {"event": "work_order", "citizen_ref": g["citizen_ref"]}


class DownDepartment:
    """A department system that is down: every webhook gets HTTP 503."""

    class R:
        status_code, text = 503, "unavailable"

    def post(self, *_, **__):
        return self.R()


def test_failures_retry_with_backoff_then_go_dead(client, conn):
    conn.execute("UPDATE action SET status = 'sent' WHERE status IN ('pending','failed')")  # isolate this test
    g = client.post("/grievances", json={"text": "Streetlight not working near Umri school", "language": "en"},
                    headers=CITIZEN).json()
    conn.execute("""INSERT INTO action (tenant_id, grievance_id, type, target, payload, idempotency_key)
                    VALUES ('nanded', %s, 'webhook', 'MOCK-WEBHOOK-D009', '{"event":"x"}', 'fail-test')""", (g["id"],))
    first = d.dispatch(conn, DownDepartment())
    row = conn.execute("SELECT status, next_attempt_at > now() + interval '20 seconds' AS later FROM action"
                       " WHERE idempotency_key = 'fail-test'").fetchone()
    assert first["failed"] == 1 and row == {"status": "failed", "later": True}  # waits before retrying
    for _ in range(2):
        conn.execute("UPDATE action SET next_attempt_at = now() WHERE idempotency_key = 'fail-test'")
        d.dispatch(conn, DownDepartment())
    row = conn.execute("SELECT status, attempts, last_error FROM action WHERE idempotency_key = 'fail-test'").fetchone()
    assert row["status"] == "dead" and row["attempts"] == 3 and "503" in row["last_error"]


def test_outbox_log_hides_citizen_ids(client):
    log = client.get("/outbox", headers=ADMIN).json()
    assert log["items"] and all(not i["target"].startswith("citizen:") for i in log["items"])
    assert client.get("/outbox", headers=CITIZEN).status_code == 403
    assert client.get("/outbox", headers=REVIEWER).status_code == 200
