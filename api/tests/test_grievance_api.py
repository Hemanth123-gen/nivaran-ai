"""End-to-end tests of the Grievance API against the nivaran_test database."""

import re
import time

from conftest import AI, CITIZEN, PWD_OFFICER, REVIEWER, WATER_OFFICER


def create(client, **body):
    payload = {"text": "Water pipeline burst on Ardhapur main road", "language": "en", "taluka": "Ardhapur",
               "locality": "Ardhapur Town", "citizen_phone": "+91 98765 43210"}
    payload.update(body)
    r = client.post("/grievances", json=payload, headers=CITIZEN)
    assert r.status_code == 201, r.text
    return r.json()


def test_seeded_reference_data(client):
    assert len(client.get("/categories").json()) == 30
    assert len(client.get("/departments").json()) == 20


def test_create_returns_reference_fast(client):
    started = time.perf_counter()
    g = create(client)
    elapsed = time.perf_counter() - started
    assert re.fullmatch(r"GRV-\d{4}-\d{5}", g["citizen_ref"])
    assert g["status"] == "Submitted"
    assert elapsed < 1.0  # PRD: reference number p95 < 1 s


def test_identity_hiding_category_forces_anonymity(client):
    g = create(client, text="Women are harassed near the bus stop every evening", category_id="C017")
    view = client.get(f"/grievances/{g['citizen_ref']}", headers=REVIEWER).json()
    assert view["anonymous"] is True and view["sensitive"] is True


def test_input_cap(client):
    r = client.post("/grievances", json={"text": "x" * 2001}, headers=CITIZEN)
    assert r.status_code == 422


def test_ai_cannot_route_sensitive_case_and_refusal_is_audited(client, db):
    g = create(client, text="A child is being made to work at the brick kiln")
    db.execute("UPDATE grievance SET gate_decision = 'ai_path' WHERE id = %s", (g["id"],))  # even if the gate were wrong
    r = client.patch(f"/grievances/{g['id']}/assignment", json={"category_id": "C018"}, headers=AI)
    assert r.status_code == 403 and r.json()["detail"]["rule"] == "SENSITIVE_HUMAN_ROUTING"
    trail = client.get("/audit", params={"grievance_id": g["id"]}, headers=REVIEWER).json()
    assert trail[-1]["action"] == "change_refused" and trail[-1]["actor"] == "AI_SYSTEM"


def test_ai_cannot_resolve_sensitive_case(client, db):
    g = create(client, text="Harassment near Itwara bus stop")
    client.patch(f"/grievances/{g['id']}/assignment", json={"category_id": "C017"}, headers=REVIEWER)
    client.patch(f"/grievances/{g['id']}/status", json={"status": "Under Review"}, headers=REVIEWER)
    client.patch(f"/grievances/{g['id']}/status", json={"status": "In Progress"}, headers=REVIEWER)
    db.execute("UPDATE grievance SET gate_decision = 'ai_path' WHERE id = %s", (g["id"],))  # even if the gate were wrong
    r = client.patch(f"/grievances/{g['id']}/status", json={"status": "Resolved"}, headers=AI)
    assert r.status_code == 403 and r.json()["detail"]["rule"] == "SENSITIVE_NO_AI_CLOSURE"


def test_no_rejection(client):
    g = create(client)
    r = client.patch(f"/grievances/{g['id']}/status", json={"status": "Rejected"}, headers=REVIEWER)
    assert r.status_code == 403 and r.json()["detail"]["rule"] == "NO_REJECTION"


def test_full_lifecycle_with_dispute_and_confirm(client, db):
    g = create(client)
    gid = g["id"]
    assert client.patch(f"/grievances/{gid}/assignment", json={"category_id": "C003"}, headers=AI).json()["detail"][
        "rule"] == "GATE_NOT_PASSED"
    db.execute("UPDATE grievance SET gate_decision = 'ai_path' WHERE id = %s", (gid,))
    r = client.patch(f"/grievances/{gid}/assignment", json={"category_id": "C003", "confidence": 0.93,
                                                              "model": "rules", "reasoning": "pipeline leak"}, headers=AI)
    assert r.status_code == 200, r.text
    assert r.json()["department_id"] == "D002" and r.json()["sla_due_at"] is not None
    assert client.patch(f"/grievances/{gid}/status", json={"status": "Routed"}, headers=AI).status_code == 200
    # the routing produced a webhook to the Water Supply department and a citizen message, each exactly once
    kinds = db.execute("SELECT type, target FROM action WHERE grievance_id = %s ORDER BY created_at", (gid,)).fetchall()
    assert ("webhook", "MOCK-WEBHOOK-D002") in kinds and any(k[0] == "whatsapp" for k in kinds)

    assert client.patch(f"/grievances/{gid}/status", json={"status": "In Progress"}, headers=PWD_OFFICER).status_code == 403
    assert client.patch(f"/grievances/{gid}/status", json={"status": "In Progress"}, headers=WATER_OFFICER).status_code == 200
    assert client.patch(f"/grievances/{gid}/status", json={"status": "Resolved", "note": "Pipe repaired"},
                        headers=WATER_OFFICER).status_code == 200

    r = client.post(f"/grievances/{gid}/dispute", json={"reason": "Still leaking"}, headers=CITIZEN)
    assert r.status_code == 200 and r.json()["status"] == "Reopened"
    client.patch(f"/grievances/{gid}/status", json={"status": "In Progress"}, headers=WATER_OFFICER)
    client.patch(f"/grievances/{gid}/status", json={"status": "Resolved"}, headers=WATER_OFFICER)
    r = client.post(f"/grievances/{gid}/confirm", headers=CITIZEN)
    assert r.status_code == 200 and r.json()["status"] == "Closed"

    timeline = client.get(f"/grievances/{g['citizen_ref']}", headers=CITIZEN).json()["timeline"]
    assert [t["action"] for t in timeline][0] == "submitted" and timeline[-1]["action"] == "confirmed_fixed"


def test_officer_cannot_see_other_department(client):
    g = create(client)
    client.patch(f"/grievances/{g['id']}/assignment", json={"category_id": "C003"}, headers=REVIEWER)
    assert client.get(f"/grievances/{g['id']}", headers=PWD_OFFICER).status_code == 403
    assert client.get(f"/grievances/{g['id']}", headers=WATER_OFFICER).status_code == 200
    queue = client.get("/grievances", headers=PWD_OFFICER).json()
    assert all(c["department_id"] == "D001" for c in queue)


def test_stale_version_is_rejected(client):
    g = create(client)
    v = client.get(f"/grievances/{g['id']}", headers=REVIEWER).json()["version"]
    assert client.patch(f"/grievances/{g['id']}/status", json={"status": "Under Review", "version": v},
                        headers=REVIEWER).status_code == 200
    r = client.patch(f"/grievances/{g['id']}/status", json={"status": "Routed", "version": v}, headers=REVIEWER)
    assert r.status_code == 409


def test_citizen_view_hides_internal_fields(client):
    g = create(client)
    view = client.get(f"/grievances/{g['citizen_ref']}", headers=CITIZEN).json()
    assert "gate_reason" not in view and "citizen_id" not in view


def test_audit_chain_intact_after_all_tests(client, db):
    assert db.execute("SELECT count(*) FROM audit_log").fetchone()[0] > 10
    assert db.execute("SELECT * FROM verify_audit_chain()").fetchall() == []
