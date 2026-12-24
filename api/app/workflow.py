"""Grievance lifecycle rules, enforced in code (PRD sections 9 and 13).

Pure functions with no database access, so they are easy to test. The hard rules:
- There is no Rejected status at all: nothing, AI or human, can reject a grievance.
- AI_SYSTEM can never move a sensitive or identity-hiding case to Resolved or Closed (HTTP 403).
- AI_SYSTEM can resolve only when the category allows auto-resolution and the case passed the policy gate.
- Closed happens only by citizen confirmation, or by the system 7 days after resolution with no dispute.
"""

from dataclasses import dataclass

from .actors import Actor

STATUSES = ("Submitted", "Under Review", "Routed", "In Progress", "Resolved", "Closed", "Reopened")

TRANSITIONS: dict[str, set[str]] = {
    "Submitted": {"Under Review", "Routed"},
    "Under Review": {"Routed", "In Progress"},
    "Routed": {"In Progress", "Under Review"},
    "In Progress": {"Resolved", "Under Review"},
    "Resolved": {"Closed", "Reopened"},
    "Reopened": {"In Progress", "Under Review"},
    "Closed": set(),
}

# Which roles may set which target status through PATCH /status. Closed and Reopened have their own citizen
# endpoints (confirm, dispute) and are not settable here.
ROLE_TARGETS: dict[str, set[str]] = {
    "ai_system": {"Under Review", "Routed", "In Progress", "Resolved"},
    "reviewer": {"Under Review", "Routed", "In Progress", "Resolved"},
    "officer": {"In Progress", "Resolved"},
    "supervisor": {"Under Review", "Routed", "In Progress", "Resolved"},
    "admin": {"Under Review", "Routed", "In Progress", "Resolved"},
    "citizen": set(),
}

AUTO_CLOSE_DAYS = 7


@dataclass(frozen=True)
class Decision:
    allowed: bool
    http_status: int = 200
    reason: str = ""
    rule: str = ""


def can_change_status(actor: Actor, case: dict, target: str) -> Decision:
    """Decide whether `actor` may move `case` (a grievance row) to `target`."""
    current = case["status"]

    if target in ("Rejected", "Reject"):
        return Decision(False, 403, "Grievances are never rejected.", "NO_REJECTION")
    if target not in STATUSES:
        return Decision(False, 422, f"Unknown status {target!r}.", "UNKNOWN_STATUS")

    if actor.is_ai and target in ("Resolved", "Closed") and (case["sensitive"] or case["identity_hiding"]):
        return Decision(
            False, 403, "AI_SYSTEM cannot resolve or close a sensitive or identity-hiding case.", "SENSITIVE_NO_AI_CLOSURE"
        )

    if target not in ROLE_TARGETS.get(actor.role, set()):
        return Decision(False, 403, f"Role {actor.role} cannot set status {target}.", "ROLE_NOT_ALLOWED")

    if actor.is_ai and target == "Routed" and case.get("gate_decision") != "ai_path":
        return Decision(False, 403, "AI may route only cases that passed the policy gate.", "GATE_NOT_PASSED")

    if actor.is_ai and target == "Resolved" and not (
        case.get("auto_resolution_allowed") and case.get("gate_decision") == "ai_path"
    ):
        return Decision(False, 403, "AI may resolve only gated, auto-resolvable cases.", "AI_RESOLUTION_NOT_ALLOWED")

    if actor.role in ("officer", "supervisor") and case.get("department_id") != actor.department_id:
        return Decision(False, 403, "This case belongs to another department.", "OTHER_DEPARTMENT")

    if target not in TRANSITIONS[current]:
        return Decision(False, 409, f"Cannot move from {current} to {target}.", "INVALID_TRANSITION")

    return Decision(True)


def can_dispute(actor: Actor, case: dict) -> Decision:
    if actor.role != "citizen":
        return Decision(False, 403, "Only the citizen can dispute a resolution.", "CITIZEN_ONLY")
    if case["status"] != "Resolved":
        return Decision(False, 409, "Only a resolved case can be disputed.", "NOT_RESOLVED")
    return Decision(True)


def can_confirm(actor: Actor, case: dict) -> Decision:
    if actor.role != "citizen":
        return Decision(False, 403, "Only the citizen can confirm a resolution.", "CITIZEN_ONLY")
    if case["status"] != "Resolved":
        return Decision(False, 409, "Only a resolved case can be confirmed.", "NOT_RESOLVED")
    return Decision(True)


def can_assign(actor: Actor, case: dict, category: dict | None) -> Decision:
    """Category / department / priority changes: reviewers, supervisors, admins, and the AI only on the AI path."""
    if actor.role in ("citizen", "officer"):
        return Decision(False, 403, f"Role {actor.role} cannot change the assignment.", "ROLE_NOT_ALLOWED")
    if case["status"] in ("Resolved", "Closed"):
        return Decision(False, 409, "A resolved or closed case cannot be reassigned.", "CASE_FINISHED")
    if actor.is_ai:
        if case.get("gate_decision") != "ai_path":
            return Decision(False, 403, "AI may assign only cases that passed the policy gate.", "GATE_NOT_PASSED")
        sensitive = case["sensitive"] or case["identity_hiding"]
        if category is not None:
            sensitive = sensitive or category["sensitive"] or category["identity_hiding"]
        if sensitive:
            return Decision(False, 403, "AI cannot route a sensitive case; a reviewer must.", "SENSITIVE_HUMAN_ROUTING")
    return Decision(True)
