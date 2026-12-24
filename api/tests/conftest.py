"""Tests run against a separate database, `nivaran_test`, created on demand, so they never touch demo data.

Run inside the api container:  docker compose exec api pytest -q
"""

import os

import psycopg
import pytest

ADMIN_URL = os.environ.get("DATABASE_URL", "postgresql://nivaran:nivaran_dev_only@db:5432/nivaran")
TEST_DB = "nivaran_test"
TEST_URL = ADMIN_URL.rsplit("/", 1)[0] + "/" + TEST_DB

# Recreate the test database from scratch for every test run.
with psycopg.connect(ADMIN_URL, autocommit=True) as _conn:
    _conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
    _conn.execute(f"CREATE DATABASE {TEST_DB}")
with psycopg.connect(TEST_URL, autocommit=True) as _conn:
    _conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    _conn.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

os.environ["DATABASE_URL"] = TEST_URL
os.environ["EVENTS_STREAM"] = "nivaran:test.events"
os.environ["AUTH_MODE"] = "demo"  # tests identify callers with X-Actor-* headers; test_auth.py covers tokens
os.environ["RATE_LIMIT_SCALE"] = "1000"

from fastapi.testclient import TestClient  # noqa: E402  (imports after the environment is set)

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # runs start-up: migrations + seed into nivaran_test
        yield c


@pytest.fixture()
def db():
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        yield conn


def headers(role: str, actor_id: str = "tester", department: str | None = None) -> dict:
    h = {"X-Actor-Role": role, "X-Actor-Id": actor_id}
    if department:
        h["X-Actor-Department"] = department
    return h


AI = headers("ai_system", "agent-worker")
CITIZEN = headers("citizen", "citizen-1")
REVIEWER = headers("reviewer", "reviewer-1", "D020")
WATER_OFFICER = headers("officer", "officer-water", "D002")
PWD_OFFICER = headers("officer", "officer-pwd", "D001")
