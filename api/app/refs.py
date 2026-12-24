"""Reference data cached in memory (Category Master, departments, known localities). Reloaded every 5 minutes, so an
admin change to the master reaches the agents without a restart (FR-PO-1, NFR-SC-11)."""

import time

import psycopg

from .ai.embed import to_pg

_cache: dict[str, tuple[float, object]] = {}
TTL_S = 300


def _cached(key: str, loader):
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < TTL_S:
        return hit[1]
    value = loader()
    _cache[key] = (time.monotonic(), value)
    return value


def categories(conn: psycopg.Connection, tenant_id: str) -> dict[str, dict]:
    return _cached(f"cat:{tenant_id}", lambda: {
        r["category_id"]: r for r in conn.execute(
            "SELECT * FROM category_master WHERE tenant_id = %s", (tenant_id,)).fetchall()
    })


def localities(conn: psycopg.Connection, tenant_id: str) -> list[str]:
    return _cached(f"loc:{tenant_id}", lambda: [
        r["locality"] for r in conn.execute(
            "SELECT DISTINCT locality FROM grievance_history WHERE tenant_id = %s", (tenant_id,)).fetchall()
    ])


def breach_rates(conn: psycopg.Connection, tenant_id: str) -> dict[str, float]:
    """Share of resolved history cases per category that missed their SLA: the starting breach risk R."""
    return _cached(f"breach:{tenant_id}", lambda: {
        r["category_id"]: float(r["rate"]) for r in conn.execute(
            """SELECT category_id, avg(sla_breached::int) AS rate FROM grievance_history
               WHERE tenant_id = %s AND resolution_date IS NOT NULL GROUP BY category_id""", (tenant_id,)).fetchall()
    })


def similar_history(conn: psycopg.Connection, tenant_id: str, vector: list[float], k: int = 5,
                    exclude: list[str] | None = None) -> list[dict]:
    """Top-k similar past cases (FR-RG-2) with their outcome, for evidence and classification."""
    return conn.execute(
        """SELECT grievance_id, category_id, subcategory, taluka, locality, status, resolution_text, resolution_days,
                  resolution_actor, round((1 - (embedding <=> %s::vector))::numeric, 3)::float AS similarity
           FROM grievance_history
           WHERE tenant_id = %s AND embedding IS NOT NULL AND NOT (grievance_id = ANY(%s))
           ORDER BY embedding <=> %s::vector LIMIT %s""",
        (to_pg(vector), tenant_id, exclude or [], to_pg(vector), k),
    ).fetchall()


def clear() -> None:
    _cache.clear()
