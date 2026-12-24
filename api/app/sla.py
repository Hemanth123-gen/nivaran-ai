"""SLA monitor: predict breaches and escalate before the deadline (PRD 8.5, FR-PR-1..5).

Breach risk for an open case that is `e` days old, in category c:
    P(resolution_days > SLA | resolution_days > e)   learned from the resolved history of category c,
shrunk toward the district-wide rate when a category has few cases (m = 5 pseudo-cases), then adjusted for the
department's current open load (odds × load factor, 0.8–1.5). It is a plain conditional frequency, so every number
can be explained to an officer. Escalate at risk >= SLA_ALERT_RISK (0.6) once at most half the SLA (or 48 h) is
left, so departments get a fair start and supervisors are not flooded.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timezone

import psycopg

from .config import settings

PRIOR_WEIGHT = 5


@dataclass
class Model:
    durations: dict[str, list[int]]          # category -> resolution days of resolved history cases
    all_durations: list[int]

    def p80(self, category_id: str) -> float:
        d = sorted(self.durations.get(category_id) or self.all_durations)
        return float(d[min(len(d) - 1, int(0.8 * len(d)))])

    def base_risk(self, category_id: str, sla_days: float, elapsed_days: float, exclude_one: int | None = None) -> float:
        def conditional(ds: list[int]) -> tuple[int, int]:
            alive = [d for d in ds if d > elapsed_days]
            return sum(1 for d in alive if d > sla_days), len(alive)

        ds = list(self.durations.get(category_id, []))
        if exclude_one is not None and exclude_one in ds:
            ds.remove(exclude_one)  # leave-one-out for the backtest
        k, n = conditional(ds)
        gk, gn = conditional(self.all_durations)
        global_rate = gk / gn if gn else 0.65
        return (k + PRIOR_WEIGHT * global_rate) / (n + PRIOR_WEIGHT)


def load_model(conn: psycopg.Connection, tenant_id: str) -> Model:
    rows = conn.execute(
        "SELECT category_id, resolution_days FROM grievance_history WHERE tenant_id = %s AND resolution_date IS NOT NULL",
        (tenant_id,),
    ).fetchall()
    durations: dict[str, list[int]] = {}
    for r in rows:
        durations.setdefault(r["category_id"], []).append(r["resolution_days"])
    return Model(durations, [r["resolution_days"] for r in rows])


def load_factor(open_in_department: int, median_open: float) -> float:
    if median_open <= 0:
        return 1.0
    return max(0.8, min(1.5, 1 + 0.1 * (open_in_department / median_open - 1)))


def adjusted(risk: float, factor: float) -> float:
    risk = min(max(risk, 1e-4), 1 - 1e-4)
    odds = risk / (1 - risk) * factor
    return round(odds / (1 + odds), 3)


def score_case(model: Model, case: dict, now: datetime, open_by_dept: dict[str, int], median_open: float) -> dict:
    created = case["created_at"]
    elapsed = max(0.0, (now - created).total_seconds() / 86400)
    sla_days = float(case["sla_days"])
    if elapsed >= sla_days:
        risk = 1.0
    else:
        risk = adjusted(model.base_risk(case["category_id"], sla_days, elapsed),
                        load_factor(open_by_dept.get(case["department_id"], 0), median_open))
        if case["status"] in ("Routed", "Under Review") and elapsed > 0.5 * sla_days:
            risk = min(1.0, round(risk + 0.1, 3))  # work has not started at half time
    dept_open = open_by_dept.get(case["department_id"], 0)
    drivers = (f"{case['department_name']} has {dept_open} open cases; p80 for {case['subcategory']} is "
               f"{model.p80(case['category_id']):.0f} days against a {case['sla_days']}-day SLA; "
               f"{elapsed:.1f} days elapsed.")
    left = sla_days - elapsed
    # Give the department a fair start: alert only when at most half the SLA or 48 h is left (still >= 24 h warning
    # for every SLA of 1 day or more; 1-day critical cases alert at once).
    in_window = left <= max(sla_days / 2, 0) or left <= 2
    return {"risk": risk, "elapsed_days": round(elapsed, 2), "drivers": drivers, "in_window": in_window}


def backtest(model: Model, sla_by_category: dict[str, int], hours_ahead: float = 24, threshold: float = 0.6) -> dict:
    """For every resolved history case, score it `hours_ahead` before its deadline (if still open then) with a model
    that leaves that case out. PRD target: alert on >= 70% of breaching cases at least 24 h ahead."""
    caught = breaches = alerts = false_alerts = 0
    for cid, ds in model.durations.items():
        sla = sla_by_category[cid]
        e = max(0.0, sla - hours_ahead / 24)
        for d in ds:
            if d <= e:
                continue  # resolved before the check time: nothing to predict
            risk = model.base_risk(cid, sla, e, exclude_one=d)
            breached = d > sla
            breaches += breached
            if risk >= threshold:
                alerts += 1
                caught += breached
                false_alerts += not breached
    return {"breaching_cases": breaches, "alerted_in_time": caught,
            "recall": round(caught / breaches, 3) if breaches else None,
            "precision": round(caught / alerts, 3) if alerts else None, "false_alerts": false_alerts}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _median(xs: list[int]) -> float:
    xs = sorted(xs)
    return float(xs[len(xs) // 2]) if xs else 0.0


def scan(api, conn: psycopg.Connection, tenant_id: str = "nanded", threshold: float = 0.6) -> dict:
    """One monitor pass: score every open case, escalate new high-risk ones, flag recurrences, auto-close."""
    from .ai.trace import Trace

    headers = {"Authorization": f"Bearer {settings.agent_service_token}", "X-Actor-Role": "ai_system",
               "X-Actor-Id": "sla-monitor", "X-Tenant": tenant_id}
    trace = Trace(tenant_id, "sla_scan")
    model = load_model(conn, tenant_id)
    now = now_utc()
    summary = {"scored": 0, "escalated": [], "recurrences": [], "auto_closed": []}

    with trace.span("score_open_cases") as out:
        cases = conn.execute(
            """SELECT g.id, g.citizen_ref, g.status, g.created_at, g.category_id, g.department_id, g.escalated,
                      g.breach_risk, c.sla_days, c.subcategory, d.department_name
               FROM grievance g JOIN category_master c USING (tenant_id, category_id)
               JOIN department d ON d.tenant_id = g.tenant_id AND d.department_id = g.department_id
               WHERE g.tenant_id = %s AND g.status IN ('Routed','Under Review','In Progress','Reopened')""",
            (tenant_id,),
        ).fetchall()
        open_by_dept: dict[str, int] = {}
        for c in cases:
            open_by_dept[c["department_id"]] = open_by_dept.get(c["department_id"], 0) + 1
        median_open = _median(list(open_by_dept.values()))
        for c in cases:
            s = score_case(model, c, now, open_by_dept, median_open)
            escalate = s["risk"] >= threshold and s["in_window"] and not c["escalated"]
            if escalate or abs((c["breach_risk"] or 0) - s["risk"]) >= 0.05:
                r = api.post(f"/grievances/{c['id']}/sla", headers=headers,
                             json={"risk": s["risk"], "drivers": s["drivers"], "escalate": escalate, "trace_id": trace.id})
                if r.status_code < 400 and escalate:
                    summary["escalated"].append(c["citizen_ref"])
            summary["scored"] += 1
        out.update(scored=summary["scored"], escalated=summary["escalated"])

    with trace.span("recurrence") as out:  # FR-PR-4: >= 3 cases, same subcategory + locality, 90 days
        groups = conn.execute(
            """SELECT g.category_id, g.taluka, g.locality, array_agg(g.citizen_ref ORDER BY g.created_at) AS refs
               FROM grievance g
               WHERE g.tenant_id = %s AND g.category_id IS NOT NULL AND g.category_id <> 'C029' AND g.locality IS NOT NULL
                 AND g.created_at > now() - interval '90 days'
               GROUP BY 1, 2, 3 HAVING count(*) >= 3""",
            (tenant_id,),
        ).fetchall()
        for grp in groups:
            exists = conn.execute(
                """SELECT 1 FROM grievance WHERE tenant_id = %s AND category_id = 'C029' AND draft->>'recurrence_key' = %s
                   AND status NOT IN ('Closed')""",
                (tenant_id, f"{grp['category_id']}|{grp['locality']}"),
            ).fetchone()
            if exists:
                continue
            r = api.post("/grievances", headers={**headers, "X-Actor-Role": "ai_system"}, json={
                "text": f"Repeated unresolved civic issue: {len(grp['refs'])} complaints in 90 days in {grp['locality']} "
                        f"({grp['category_id']}): {', '.join(grp['refs'][:10])}.",
                "language": "en", "channel": "system", "category_id": "C029", "taluka": grp["taluka"],
                "locality": grp["locality"],
                "draft": {"recurrence_key": f"{grp['category_id']}|{grp['locality']}", "recurrence_of": grp["refs"]}})
            if r.status_code < 400:
                summary["recurrences"].append(r.json()["citizen_ref"])
        out["opened"] = summary["recurrences"]

    with trace.span("auto_close") as out:  # 7 days after resolution without a dispute; never sensitive cases
        due = conn.execute(
            """SELECT id, citizen_ref FROM grievance WHERE tenant_id = %s AND status = 'Resolved'
               AND resolved_at < now() - interval '7 days' AND NOT sensitive AND NOT identity_hiding""",
            (tenant_id,),
        ).fetchall()
        for d in due:
            if api.post(f"/grievances/{d['id']}/auto-close", headers=headers).status_code < 400:
                summary["auto_closed"].append(d["citizen_ref"])
        out["closed"] = summary["auto_closed"]

    trace.save(conn)
    return summary
