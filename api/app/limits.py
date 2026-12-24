"""Rate limits in Redis (fixed window). Shared by every API replica, so limits hold when scaled out.

If Redis is down the request is allowed (fail open) and a warning is logged: availability matters more for a
complaint portal, and the database caps (input length, unique keys) still apply.
"""

import logging

import redis
from fastapi import HTTPException, Request

from .config import settings

log = logging.getLogger("nivaran.limits")
_r = redis.Redis.from_url(settings.redis_url, socket_timeout=1)


def client_ip(request: Request) -> str:
    # Behind a trusted proxy use the first X-Forwarded-For hop; locally the socket address.
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def hit(bucket: str, limit: int, window_s: int) -> None:
    """Count one request in `bucket`; raise 429 when over `limit` per `window_s`."""
    allowed = max(1, int(limit * settings.rate_limit_scale))
    key = f"rl:{bucket}"
    try:
        n = _r.incr(key)
        if n == 1:
            _r.expire(key, window_s)
    except redis.RedisError as exc:
        log.warning("rate limit check skipped (%s)", exc)
        return
    if n > allowed:
        ttl = _r.ttl(key)
        raise HTTPException(429, {"rule": "RATE_LIMITED", "message": f"Too many requests. Try again in {max(ttl, 1)} s."},
                            headers={"Retry-After": str(max(ttl, 1))})


def limit(name: str, per_ip: int, window_s: int):
    """FastAPI dependency: per-IP limit for one route group."""
    def dep(request: Request) -> None:
        hit(f"{name}:ip:{client_ip(request)}", per_ip, window_s)
    return dep
