"""Load the three HackFusion datasets into the reference tables.

Run with `python -m app.seed` (add `--force` to reload). Loading is idempotent: rows are upserted by their ids, so
running it twice changes nothing. The API runs it at start-up when the tables are empty.
"""

import csv
import sys
from pathlib import Path

import psycopg

from .config import settings

TENANT_ID = "nanded"
TENANT_NAME = "Nanded district (HackFusion demo)"


def _rows(name: str) -> list[dict]:
    path = Path(settings.data_dir) / name
    with path.open(encoding="utf-8-sig", newline="") as f:  # the CSVs start with a byte-order mark
        return list(csv.DictReader(f))


def _bool(value: str) -> bool:
    if value not in ("True", "False"):
        raise ValueError(f"expected True/False, got {value!r}")
    return value == "True"


def _int(value: str) -> int:
    return int(value)


def _date(value: str) -> str | None:
    return value or None


def seed(force: bool = False) -> dict:
    with psycopg.connect(settings.database_url) as conn:
        if not force and conn.execute("SELECT count(*) FROM grievance_history").fetchone()[0] > 0:
            return {"skipped": "already seeded"}

        conn.execute(
            "INSERT INTO tenant (tenant_id, name) VALUES (%s, %s) ON CONFLICT (tenant_id) DO UPDATE SET name = EXCLUDED.name",
            (TENANT_ID, TENANT_NAME),
        )

        departments = _rows("department_directory.csv")
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO department (tenant_id, department_id, department_name, service_scope, jurisdiction_type,
                       jurisdiction_mapping, contact_email_demo, contact_channel, mock_webhook_id, is_real_contact, notes)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (tenant_id, department_id) DO UPDATE SET
                       department_name = EXCLUDED.department_name, service_scope = EXCLUDED.service_scope,
                       jurisdiction_type = EXCLUDED.jurisdiction_type, jurisdiction_mapping = EXCLUDED.jurisdiction_mapping,
                       contact_email_demo = EXCLUDED.contact_email_demo, contact_channel = EXCLUDED.contact_channel,
                       mock_webhook_id = EXCLUDED.mock_webhook_id, is_real_contact = EXCLUDED.is_real_contact,
                       notes = EXCLUDED.notes""",
                [
                    (TENANT_ID, r["department_id"], r["department_name"], r["service_scope"], r["jurisdiction_type"],
                     r["jurisdiction_mapping"], r["contact_email_demo"], r["contact_channel"], r["mock_webhook_id"],
                     _bool(r["is_real_contact"]), r["notes"])
                    for r in departments
                ],
            )

        categories = _rows("grievance_category_master.csv")
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO category_master (tenant_id, category_id, category, subcategory, responsible_department_id,
                       responsible_department, default_assignee, sla_days, sensitive, identity_hiding, default_priority,
                       auto_resolution_allowed, policy_note)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (tenant_id, category_id) DO UPDATE SET
                       category = EXCLUDED.category, subcategory = EXCLUDED.subcategory,
                       responsible_department_id = EXCLUDED.responsible_department_id,
                       responsible_department = EXCLUDED.responsible_department, default_assignee = EXCLUDED.default_assignee,
                       sla_days = EXCLUDED.sla_days, sensitive = EXCLUDED.sensitive, identity_hiding = EXCLUDED.identity_hiding,
                       default_priority = EXCLUDED.default_priority,
                       auto_resolution_allowed = EXCLUDED.auto_resolution_allowed, policy_note = EXCLUDED.policy_note""",
                [
                    (TENANT_ID, r["category_id"], r["category"], r["subcategory"], r["responsible_department_id"],
                     r["responsible_department"], r["default_assignee"], _int(r["sla_days"]), _bool(r["sensitive"]),
                     _bool(r["identity_hiding"]), r["default_priority"], _bool(r["auto_resolution_allowed"]),
                     r["policy_note"])
                    for r in categories
                ],
            )

        history = _rows("mock_grievance_history.csv")
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO grievance_history (tenant_id, grievance_id, complaint_text, category_id, category, subcategory,
                       department_id, taluka, locality, submission_date, resolution_date, status, resolution_text,
                       citizen_feedback, priority, sla_days, sensitive, identity_hiding, resolution_actor, ai_auto_closed,
                       data_origin)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (tenant_id, grievance_id) DO UPDATE SET
                       complaint_text = EXCLUDED.complaint_text, status = EXCLUDED.status,
                       resolution_date = EXCLUDED.resolution_date, resolution_text = EXCLUDED.resolution_text,
                       citizen_feedback = EXCLUDED.citizen_feedback""",
                [
                    (TENANT_ID, r["grievance_id"], r["complaint_text"], r["category_id"], r["category"], r["subcategory"],
                     r["department_id"], r["broad_location_taluka"], r["broad_location_locality"], r["submission_date"],
                     _date(r["resolution_date"]), r["status"], r["resolution_text"] or None, r["citizen_feedback"],
                     r["priority"], _int(r["sla_days"]), _bool(r["sensitive"]), _bool(r["identity_hiding"]),
                     r["resolution_actor"], _bool(r["ai_auto_closed"]), r["data_origin"])
                    for r in history
                ],
            )

        conn.commit()
        return {"departments": len(departments), "categories": len(categories), "history": len(history)}


def backfill_embeddings() -> int:
    """Embed history cases that have no vector yet, or one made by a different embedding method."""
    from .ai.embed import METHOD, embed, to_pg

    with psycopg.connect(settings.database_url) as conn:
        rows = conn.execute(
            "SELECT tenant_id, grievance_id, complaint_text FROM grievance_history"
            " WHERE embedding IS NULL OR embedding_method IS DISTINCT FROM %s",
            (METHOD,),
        ).fetchall()
        with conn.cursor() as cur:
            cur.executemany(
                "UPDATE grievance_history SET embedding = %s::vector, embedding_method = %s"
                " WHERE tenant_id = %s AND grievance_id = %s",
                [(to_pg(embed(text)), METHOD, tenant, gid) for tenant, gid, text in rows],
            )
        conn.commit()
    return len(rows)


if __name__ == "__main__":
    print(seed(force="--force" in sys.argv))
    print("embedded:", backfill_embeddings())
