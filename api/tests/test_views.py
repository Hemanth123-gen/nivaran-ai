"""Read models for the web app: dashboard scoping, trace visibility, and the staff-only AI notes on a case."""

import psycopg
import pytest
from psycopg.rows import dict_row

from app.agents import pipeline
from conftest import CITIZEN, PWD_OFFICER, REVIEWER, TEST_URL, WATER_OFFICER, headers

WATER_SUPERVISOR = headers("supervisor", "supervisor-water", "D002")
PWD_SUPERVISOR = headers("supervisor", "supervisor-pwd", "D001")


@pytest.fixture()
def conn():
    with psycopg.connect(TEST_URL, autocommit=True, row_factory=dict_row) as c:
        yield c


@pytest.fixture()
def routed(client, conn):
    g = client.post("/grievances", json={"text": "Water pipeline burst near Mudkhed market, water wasted",
                                         "language": "en", "taluka": "Mudkhed", "locality": "Mudkhed Market"},
                    headers=CITIZEN).json()
    pipeline.run(client, conn, "nanded", g["id"])
    return g


def test_dashboard_is_staff_only_and_scoped(client, routed):
    assert client.get("/stats/dashboard", headers=CITIZEN).status_code == 403
    water = client.get("/stats/dashboard", headers=WATER_OFFICER).json()
    pwd = client.get("/stats/dashboard", headers=PWD_OFFICER).json()
    assert water["kpis"]["open"] >= 1
    assert all(r["department_id"] == "D002" for r in water["at_risk"])
    assert all(r["department_id"] == "D001" for r in pwd["at_risk"])
    assert client.get("/stats/dashboard", headers=REVIEWER).json()["history"]["resolved"] == 496


def test_citizen_trace_has_timings_but_no_outputs(client, routed):
    t = client.get(f"/grievances/{routed['citizen_ref']}/trace", headers=CITIZEN).json()
    names = [s["name"] for s in t["steps"]]
    assert "policy_gate" in names and "action_agent" in names
    assert all(set(s) == {"name", "ms"} for s in t["steps"])
    staff = client.get(f"/grievances/{routed['id']}/trace", headers=REVIEWER).json()
    assert staff["runs"][-1]["spans"][0]["output"] is not None


def test_ai_notes_only_for_staff(client, routed):
    staff = client.get(f"/grievances/{routed['id']}", headers=REVIEWER).json()
    assert "evidence" in staff["draft"] and len(staff["draft"]["evidence"]) > 0
    citizen = client.get(f"/grievances/{routed['citizen_ref']}", headers=CITIZEN).json()
    assert "draft" not in citizen and "gate_reason" not in citizen


def test_supervisor_escalates_only_own_department(client, routed):
    case = client.get(f"/grievances/{routed['id']}", headers=REVIEWER).json()
    assert case["department_id"] == "D002"
    body = {"risk": 0.7, "drivers": "manual", "escalate": True}
    r = client.post(f"/grievances/{routed['id']}/sla", json=body, headers=PWD_SUPERVISOR)
    assert r.status_code == 403 and r.json()["detail"]["rule"] == "OTHER_DEPARTMENT"
    assert client.post(f"/grievances/{routed['id']}/sla", json=body, headers=WATER_SUPERVISOR).json()["escalated"]
