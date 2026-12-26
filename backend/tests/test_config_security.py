"""Verify production config invariants: JWT_SECRET fail-fast and simulator defaults."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_production_fails_fast_without_jwt_secret():
    env = dict(os.environ)
    env["ENVIRONMENT"] = "production"
    env.pop("JWT_SECRET", None)
    proc = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "JWT_SECRET environment variable must be set when ENVIRONMENT=production" in proc.stderr


def test_default_order_stage_seconds_is_60_and_open_hours_is_false():
    env = dict(os.environ)
    env["ENVIRONMENT"] = "development"
    env.pop("ORDER_STAGE_SECONDS", None)
    env.pop("ENFORCE_OPEN_HOURS", None)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.config import settings; assert settings.order_stage_seconds == 60, settings.order_stage_seconds; assert settings.enforce_open_hours is False; print('OK')",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "OK"
