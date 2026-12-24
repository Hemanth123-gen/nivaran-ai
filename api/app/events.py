"""Grievance events on a Redis Stream; the agent workers (step 5) consume them.

Publishing is best effort after the database commit: if Redis is down the request still succeeds, and the workers
also sweep the database for `Submitted` grievances that were never picked up, so nothing is lost.
"""

import logging

import redis

from .config import settings

log = logging.getLogger("nivaran.events")
_client = redis.Redis.from_url(settings.redis_url, socket_timeout=2)


def publish(event: str, tenant_id: str, grievance_id: str, citizen_ref: str) -> bool:
    try:
        _client.xadd(
            settings.events_stream,
            {"event": event, "tenant_id": tenant_id, "grievance_id": grievance_id, "citizen_ref": citizen_ref},
            maxlen=100_000,
            approximate=True,
        )
        return True
    except redis.RedisError as exc:
        log.warning("event %s for %s not published: %s", event, citizen_ref, exc)
        return False
