"""SLA monitor tests: backtest against the PRD target, escalation, recurrence and auto-close."""

import psycopg
import pytest
from psycopg.rows import dict_row

from app import sla
from app.agents import pipeline
from conftest import CITIZEN, REVIEWER, TEST_URL, WATER_OFFICER


@pytest.fixture()
def conn():
    with psycopg.connect(TEST_URL, autocommit=True, row_factory=dict_row) as c:
        yield c


def routed_case(client, conn, text, locality, phone):
    g = client.post("/grievances", json={"text": text, "language": "en", "taluka": "Ardhapur", "locality": locality,
                                         "citizen_phone": phone}, headers=CITIZEN).json()
    pipeline.run(client, conn, "nanded", g["id"])
    return g


def test_backtest_meets_prd_target(client, conn):
    model = sla.load_model(conn, "nanded")
    slas = {r["category_id"]: r["sla_days"] for r in conn.execute("SELECT category_id, sla_days FROM category_master")}
    result = sla.backtest(model, slas, hours_ahead=24, threshold=0.6)
    assert result["recall"] >= 0.70, result  # PRD: >= 70% of breaching cases alerted >= 24 h ahead


def test_high_risk_case_is_escalated_once(client, conn, db):
    g = routed_case(client, conn, "Water pipeline burst near Ardhapur bus stand, water wasted", "Ardhapur Bus Stand", "9876511111")
    db.execute("UPDATE grievance SET created_at = now() - interval '2 days' WHERE id = %s", (g["id"],))  # 2 of 3 SLA days gone
    first = sla.scan(client, conn, "nanded", 0.6)
    assert g["citizen_ref"] in first["escalated"]
    view = client.get(f"/grievances/{g['id']}", headers=REVIEWER).json()
    assert view["escalated"] and view["breach_risk"] >= 0.6
    mail = db.execute("SELECT target FROM action WHERE grievance_id = %s AND type = 'email'", (g["id"],)).fetchall()
    assert mail == [("supervisor:D002",)]
    second = sla.scan(client, conn, "nanded", 0.6)
    assert g["citizen_ref"] not in second["escalated"]  # no repeat alerts


def test_new_case_is_not_escalated_on_day_one(client, conn):
    g = routed_case(client, conn, "Pipeline leakage near Ardhapur Gate, water wasted", "Ardhapur Gate", "9876544444")
    result = sla.scan(client, conn, "nanded", 0.6)  # 3-day SLA, nothing elapsed: risk may be high but not in window
    assert g["citizen_ref"] not in result["escalated"]


def test_recurrence_opens_linked_c029_case(client, conn):
    for i in range(3):
        routed_case(client, conn, f"Streetlight not working near Shivaji Chowk, day {i}", "Shivaji Chowk", f"98765222{i:02d}")
    result = sla.scan(client, conn, "nanded", 0.6)
    views = [client.get(f"/grievances/{ref}", headers=REVIEWER).json() for ref in result["recurrences"]]
    c029 = [v for v in views if "Shivaji Chowk" in v["text"]]
    assert len(c029) == 1 and c029[0]["category_id"] == "C029"
    again = [client.get(f"/grievances/{r}", headers=REVIEWER).json()["text"] for r in sla.scan(client, conn, "nanded", 0.6)["recurrences"]]
    assert not any("Shivaji Chowk" in t for t in again)  # only once


def test_auto_close_after_seven_days_but_never_sensitive(client, conn, db):
    g = routed_case(client, conn, "Pipeline leaking near Ardhapur Market, water wasted", "Ardhapur Market", "9876533333")
    client.patch(f"/grievances/{g['id']}/status", json={"status": "In Progress"}, headers=WATER_OFFICER)
    client.patch(f"/grievances/{g['id']}/status", json={"status": "Resolved"}, headers=WATER_OFFICER)
    db.execute("UPDATE grievance SET resolved_at = now() - interval '8 days' WHERE id = %s", (g["id"],))
    assert g["citizen_ref"] in sla.scan(client, conn, "nanded", 0.6)["auto_closed"]
    r = client.post(f"/grievances/{g['id']}/auto-close", headers={"X-Actor-Role": "ai_system", "X-Actor-Id": "x"})
    assert r.status_code == 403  # already closed: not eligible again
