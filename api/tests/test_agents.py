"""Agent pipeline tests: the three PRD demo scenarios plus the safety net, run end to end on nivaran_test."""

import psycopg
import pytest
from psycopg.rows import dict_row

from app.agents import pipeline
from app.agents.policy import gate, priority
from conftest import CITIZEN, REVIEWER, TEST_URL


@pytest.fixture()
def conn():
    with psycopg.connect(TEST_URL, autocommit=True, row_factory=dict_row) as c:
        yield c


def submit(client, text, **kw):
    r = client.post("/grievances", json={"text": text, **kw}, headers=CITIZEN)
    assert r.status_code == 201, r.text
    return r.json()


def run(client, conn, g):
    result = pipeline.run(client, conn, "nanded", g["id"])
    assert "error" not in result, result
    view = client.get(f"/grievances/{g['id']}", headers=REVIEWER).json()
    return result, view


def test_draft_asks_follow_up_and_returns_structured_fields(client):
    r = client.post("/intake/draft", json={"text": "पाण्याची पाइपलाइन फुटली आहे"}, headers=CITIZEN).json()
    assert r["language"] == "mr" and r["category_id"] == "C003" and r["department_id"] == "D002"
    assert "taluka" in r["missing"] and r["follow_up"] and r["label"] == "AI-generated, unverified"
    r2 = client.post("/intake/draft", json={"text": "पाण्याची पाइपलाइन फुटली आहे",
                                            "answers": ["अर्धापूर, बस स्थानकाजवळ, तीन दिवसांपासून"]}, headers=CITIZEN).json()
    assert r2["taluka"] == "Ardhapur" and r2["since_days"] == 3 and r2["missing"] == []


def test_scenario_1_routine_marathi_case_is_routed_by_ai(client, conn, db):
    g = submit(client, "अर्धापूर मुख्य रस्त्यावर पाण्याची पाइपलाइन फुटली आहे. तीन दिवसांपासून पाणी वाया जात आहे.",
               language="mr", taluka="Ardhapur", locality="Ardhapur Town", citizen_phone="9876500001")
    result, view = run(client, conn, g)
    assert result["gate"] == "ai_path" and view["status"] == "Routed" and view["department_id"] == "D002"
    assert view["classification_confidence"] >= 0.85 and view["priority_label"] in ("HIGH", "CRITICAL")
    hooks = db.execute("SELECT target FROM action WHERE grievance_id = %s AND type = 'webhook'", (g["id"],)).fetchall()
    assert hooks == [("MOCK-WEBHOOK-D002",)]
    spans = db.execute("SELECT spans FROM agent_run WHERE trace_id = %s", (result["trace_id"],)).fetchone()[0]
    assert [s["name"] for s in spans][-2:] == ["policy_gate", "action_agent"]
    assert result["ms"] < 8000  # PRD: text to routed ticket p95 < 8 s


def test_scenario_2_sensitive_hindi_case_stays_with_humans(client, conn):
    g = submit(client, "बस स्टॉप के पास रोज़ शाम को कुछ लोग महिलाओं को परेशान करते हैं।", language="hi",
               category_id="C017", taluka="Nanded", locality="Itwara")
    result, view = run(client, conn, g)
    assert result["gate"] == "human_review" and view["status"] == "Under Review"
    assert "sensitive" in view["gate_reason"] and view["anonymous"] is True
    assert view["department_id"] is None  # the AI did not route it; a reviewer will


def test_scenario_3_duplicates_form_one_incident(client, conn):
    refs = []
    for i, text in enumerate(["The drain near Itwara market is blocked and dirty water is overflowing onto the road",
                              "Drain near Itwara market blocked, dirty water overflowing on the road",
                              "The drain at Itwara market is blocked and the dirty water is overflowing onto the road"]):
        g = submit(client, text, language="en", taluka="Nanded", locality="Itwara", citizen_phone=f"98765100{i:02d}")
        result, view = run(client, conn, g)
        refs.append(view)
    assert len({v["citizen_ref"] for v in refs}) == 3  # every citizen keeps their own reference
    last = client.get(f"/grievances/{refs[-1]['id']}", headers=REVIEWER).json()
    assert last["incident_ref"] and last["incident_size"] >= 2


def test_safety_net_overrides_a_routine_category(client, conn):
    g = submit(client, "Pothole on the road near the school, a child fell and was hurt, the contractor threatened us",
               language="en", taluka="Loha", locality="Loha Town")
    result, view = run(client, conn, g)
    assert result["gate"] == "human_review" and "Safety net" in view["gate_reason"]


def test_pipeline_is_idempotent(client, conn):
    g = submit(client, "Streetlight not working near Vazirabad road for a week", language="en", taluka="Nanded")
    run(client, conn, g)
    again = pipeline.run(client, conn, "nanded", g["id"])
    assert again.get("skipped") is True


def test_vague_complaint_goes_to_a_human(client, conn):
    g = submit(client, "Please help, nobody is listening to us", language="en")
    result, view = run(client, conn, g)
    assert result["gate"] == "human_review"


def test_gate_rules_order():
    cat = {"category_id": "C003", "sensitive": False, "identity_hiding": False, "auto_resolution_allowed": True}
    assert gate(category=cat, confidence=0.9, safety_flags=[], alternatives=[], categories={}, threshold=0.85).decision == "ai_path"
    assert gate(category=cat, confidence=0.9, safety_flags=[], alternatives=[], categories={}, threshold=0.85,
                ai_available=False).rule == "AI_UNAVAILABLE"
    assert gate(category=cat, confidence=0.8, safety_flags=[], alternatives=[], categories={}, threshold=0.85).rule == "LOW_CONFIDENCE"


def test_priority_counts_people_not_submissions():
    critical_single, _ = priority(default_priority="CRITICAL", urgency=0.8, affected=1, breach_risk=0.5)
    flood_of_dups, _ = priority(default_priority="LOW", urgency=0.3, affected=50, breach_risk=0.5)
    assert critical_single > flood_of_dups
