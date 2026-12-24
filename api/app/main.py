import logging
import time
from contextlib import asynccontextmanager

import redis
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import connection, pool
from .agent_api import router as agent_router
from .grievances import router as grievance_router
from .views_api import router as views_router
from .outbox_api import router as outbox_router
from .auth_api import router as auth_router, seed_demo_staff
from .migrate import migrate
from .seed import TENANT_ID, backfill_embeddings, seed

log = logging.getLogger("nivaran")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.auto_migrate:
        applied = migrate()
        if applied:
            log.warning("migrations applied: %s", ", ".join(applied))
        log.warning("seed: %s", seed())
        log.warning("history embeddings added: %s", backfill_embeddings())
    pool.open(wait=True, timeout=30)
    if settings.auto_migrate:
        with connection() as conn:
            log.warning("demo staff accounts added: %s", seed_demo_staff(conn))
    if settings.auth_mode != "jwt":
        log.warning("AUTH_MODE=%s: X-Actor-* headers are trusted. Use only for automated tests.", settings.auth_mode)
    yield
    pool.close()


app = FastAPI(title="Nivaran AI API", version="0.4.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Track-Token", "Idempotency-Key"],
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-site",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",  # case data must not sit in shared caches
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    return response

app.include_router(grievance_router)
app.include_router(agent_router)
app.include_router(views_router)
app.include_router(outbox_router)
app.include_router(auth_router)


@app.get("/health")
def health() -> dict:
    """Liveness and dependency check: database (with pgvector) and Redis."""
    started = time.perf_counter()
    result: dict = {"service": "nivaran-api", "version": app.version}

    try:
        with connection() as conn:
            row = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
        result["database"] = "ok"
        result["pgvector"] = row["extversion"] if row else "missing"
    except Exception as exc:  # report, never crash the health check
        result["database"] = f"error: {type(exc).__name__}"

    try:
        redis.Redis.from_url(settings.redis_url, socket_timeout=3).ping()
        result["redis"] = "ok"
    except Exception as exc:
        result["redis"] = f"error: {type(exc).__name__}"

    result["status"] = "ok" if result.get("database") == "ok" and result.get("redis") == "ok" else "degraded"
    result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
    return result


@app.get("/categories")
def categories() -> list[dict]:
    """Category Master: the source of truth for routing, SLA and the policy gate (FR-PO-1)."""
    with connection() as conn:
        return conn.execute(
            "SELECT category_id, category, subcategory, responsible_department_id, responsible_department, sla_days,"
            " sensitive, identity_hiding, default_priority, auto_resolution_allowed"
            " FROM category_master WHERE tenant_id = %s ORDER BY category_id",
            (TENANT_ID,),
        ).fetchall()


@app.get("/departments")
def departments() -> list[dict]:
    """Department directory. Contacts and webhooks are demo values; none are real."""
    with connection() as conn:
        return conn.execute(
            "SELECT department_id, department_name, service_scope, contact_channel, mock_webhook_id"
            " FROM department WHERE tenant_id = %s ORDER BY department_id",
            (TENANT_ID,),
        ).fetchall()
