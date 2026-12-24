"""Apply numbered SQL migrations from api/db/migrations in order, once each.

Run by hand with `python -m app.migrate`; the API also runs it at start-up. A Postgres advisory lock makes it safe
when several API replicas start at the same time.
"""

from pathlib import Path

import psycopg

from .config import settings

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "db" / "migrations"
LOCK_KEY = 72_4201  # any constant; shared by every replica


def migrate(database_url: str | None = None) -> list[str]:
    applied: list[str] = []
    with psycopg.connect(database_url or settings.database_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
            )
            done = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}
            for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                if path.name in done:
                    continue
                with conn.transaction():
                    conn.execute(path.read_text(encoding="utf-8-sig"))  # tolerate a byte-order mark
                    conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))
                applied.append(path.name)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
    return applied


if __name__ == "__main__":
    names = migrate()
    print("applied:", ", ".join(names) if names else "nothing (already up to date)")
