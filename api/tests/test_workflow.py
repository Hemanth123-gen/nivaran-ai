"""Unit tests for the lifecycle rules (no database)."""

from app.actors import Actor
from app.workflow import can_assign, can_change_status, can_dispute

AI = Actor("AI_SYSTEM", "ai_system", None, "nanded")
REVIEWER = Actor("r1", "reviewer", None, "nanded")
OFFICER = Actor("o1", "officer", "D002", "nanded")
CITIZEN = Actor("c1", "citizen", None, "nanded")


def case(**kw):
    base = dict(status="In Progress", sensitive=False, identity_hiding=False, department_id="D002",
                auto_resolution_allowed=True, gate_decision="ai_path")
    base.update(kw)
    return base


def test_nobody_can_reject():
    for actor in (AI, REVIEWER, OFFICER):
        d = can_change_status(actor, case(), "Rejected")
        assert not d.allowed and d.http_status == 403 and d.rule == "NO_REJECTION"


def test_ai_cannot_resolve_sensitive_case():
    d = can_change_status(AI, case(sensitive=True), "Resolved")
    assert d.http_status == 403 and d.rule == "SENSITIVE_NO_AI_CLOSURE"


def test_ai_cannot_resolve_identity_hiding_case():
    d = can_change_status(AI, case(identity_hiding=True), "Resolved")
    assert d.http_status == 403 and d.rule == "SENSITIVE_NO_AI_CLOSURE"


def test_ai_can_resolve_only_gated_auto_resolvable_case():
    assert can_change_status(AI, case(), "Resolved").allowed
    assert can_change_status(AI, case(gate_decision="human_review"), "Resolved").rule == "AI_RESOLUTION_NOT_ALLOWED"
    assert can_change_status(AI, case(auto_resolution_allowed=False), "Resolved").rule == "AI_RESOLUTION_NOT_ALLOWED"


def test_human_reviewer_can_resolve_sensitive_case():
    assert can_change_status(REVIEWER, case(sensitive=True), "Resolved").allowed


def test_nobody_closes_through_status_endpoint():
    for actor in (AI, REVIEWER, OFFICER):
        assert not can_change_status(actor, case(status="Resolved"), "Closed").allowed


def test_officer_limited_to_own_department():
    assert can_change_status(OFFICER, case(), "Resolved").allowed
    assert can_change_status(OFFICER, case(department_id="D001"), "Resolved").rule == "OTHER_DEPARTMENT"


def test_invalid_transition():
    d = can_change_status(REVIEWER, case(status="Submitted"), "Resolved")
    assert d.http_status == 409 and d.rule == "INVALID_TRANSITION"


def test_only_citizen_disputes_resolved_case():
    assert can_dispute(CITIZEN, case(status="Resolved")).allowed
    assert not can_dispute(REVIEWER, case(status="Resolved")).allowed
    assert can_dispute(CITIZEN, case(status="In Progress")).http_status == 409


def test_ai_cannot_route_into_sensitive_category():
    d = can_assign(AI, case(status="Submitted", gate_decision="ai_path"), {"sensitive": True, "identity_hiding": True})
    assert d.http_status == 403 and d.rule == "SENSITIVE_HUMAN_ROUTING"
    assert can_assign(REVIEWER, case(status="Submitted"), {"sensitive": True, "identity_hiding": True}).allowed


def test_ai_needs_the_gate_before_routing_or_assigning():
    assert can_change_status(AI, case(status="Submitted", gate_decision=None), "Routed").rule == "GATE_NOT_PASSED"
    assert can_change_status(AI, case(status="Submitted", gate_decision="ai_path"), "Routed").allowed
    assert can_assign(AI, case(status="Submitted", gate_decision="human_review"), None).rule == "GATE_NOT_PASSED"