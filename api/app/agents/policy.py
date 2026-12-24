"""The policy gate (PRD 8.2): pure code that decides whether the AI may act or a human must.

Rules run in this order and the first one that fires is the recorded reason, so every decision is explainable.
"""

import math
from dataclasses import dataclass

SEVERITY = {"LOW": 0.25, "MEDIUM": 0.5, "HIGH": 0.75, "CRITICAL": 1.0}


@dataclass(frozen=True)
class GateResult:
    decision: str  # ai_path | human_review
    reason: str
    rule: str


def gate(*, category: dict | None, confidence: float, safety_flags: list[str], alternatives: list[tuple[str, float]],
         categories: dict[str, dict], threshold: float, ai_available: bool = True) -> GateResult:
    if not ai_available:
        return GateResult("human_review", "AI unavailable", "AI_UNAVAILABLE")
    if safety_flags:
        return GateResult("human_review", f"Safety net: complaint mentions {', '.join(safety_flags)}", "SAFETY_NET")
    if category is None:
        return GateResult("human_review", "Category could not be determined", "NO_CATEGORY")
    if category["sensitive"]:
        return GateResult("human_review", f"Category {category['category_id']} is sensitive (sensitive = true)", "SENSITIVE")
    if category["identity_hiding"]:
        return GateResult("human_review", f"Category {category['category_id']} hides identity (identity_hiding = true)",
                          "IDENTITY_HIDING")
    if not category["auto_resolution_allowed"]:
        return GateResult("human_review", f"Category {category['category_id']} does not allow AI handling",
                          "NO_AUTO_RESOLUTION")
    if confidence < threshold:
        return GateResult("human_review", f"Confidence {confidence:.2f} is below {threshold:.2f}", "LOW_CONFIDENCE")
    risky = [cid for cid, conf in alternatives
             if conf >= 0.15 and cid in categories and (categories[cid]["sensitive"] or categories[cid]["identity_hiding"])]
    if risky:
        return GateResult("human_review", f"Could also be sensitive category {risky[0]}", "POSSIBLY_SENSITIVE")
    return GateResult("ai_path", f"Category {category['category_id']} allows AI routing; confidence {confidence:.2f}",
                      "ALL_CHECKS_PASSED")


def priority(*, default_priority: str | None, urgency: float, affected: int, breach_risk: float) -> tuple[float, str]:
    """P = 0.40·S + 0.25·U + 0.20·min(1, log10(1+A)/3) + 0.15·R  (PRD section 9). Counts people affected, not
    submissions, so a flood of duplicates cannot outrank one critical case."""
    s = SEVERITY.get(default_priority or "MEDIUM", 0.5)
    a = min(1.0, math.log10(1 + max(1, affected)) / 3)
    p = round(0.40 * s + 0.25 * urgency + 0.20 * a + 0.15 * breach_risk, 3)
    label = "CRITICAL" if p >= 0.75 else "HIGH" if p >= 0.55 else "MEDIUM" if p >= 0.35 else "LOW"
    return p, label
