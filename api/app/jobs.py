"""Periodic jobs run by the worker loop (`Jobs.run_due`). Each job gets the API client and a database connection."""

import logging
import time

from .config import settings

log = logging.getLogger("nivaran.jobs")


class Jobs:
    items: list[tuple[str, float, object]] = []
    last: dict[str, float] = {}

    @classmethod
    def add(cls, name: str, every_s: float, fn) -> None:
        cls.items.append((name, every_s, fn))

    @classmethod
    def run_due(cls, ctx: dict) -> None:
        now = time.monotonic()
        for name, every, fn in cls.items:
            if now - cls.last.get(name, 0) >= every:
                cls.last[name] = now
                try:
                    fn(**ctx)
                except Exception:
                    log.exception("job %s failed", name)


def _sla(api, conn):
    from .sla import scan
    result = scan(api, conn, "nanded", settings.sla_alert_risk)
    if result["escalated"] or result["recurrences"] or result["auto_closed"]:
        log.warning("sla scan: %s", result)


def _outbox(api, conn):
    from .dispatch import dispatch
    result = dispatch(conn, api)
    if result["failed"] or result["dead"]:
        log.warning("outbox: %s", result)


Jobs.add("sla_monitor", settings.sla_scan_seconds, _sla)
Jobs.add("outbox", settings.outbox_every_s, _outbox)
