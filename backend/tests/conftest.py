"""Shared pytest fixtures using an isolated temporary SQLite DB seeded from data/."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Configure isolated DB BEFORE importing app modules (supports Postgres via TEST_DATABASE_URL)
_tmp_dir = tempfile.mkdtemp(prefix="twiggy_test_")
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL",
    f"sqlite:///{Path(_tmp_dir) / 'test_twiggy.db'}",
)
os.environ["JWT_SECRET"] = "test-secret-for-pytest-only-do-not-use-in-prod"
os.environ["ORDER_STAGE_SECONDS"] = "2"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_database  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _bootstrap_db():
    init_db()
    with SessionLocal() as db:
        seed_database(db)
    yield


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session():
    with SessionLocal() as db:
        yield db


def make_eval_user(client: TestClient, **profile) -> tuple[str, dict]:
    """Helper calling POST /api/eval/token and returning (token, response_json)."""
    payload = {
        "diet": profile.get("diet", "veg"),
        "allergens": profile.get("allergens", []),
        "city": profile.get("city", "Bengaluru"),
        "budget": profile.get("budget", 500),
    }
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["token"], data


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
