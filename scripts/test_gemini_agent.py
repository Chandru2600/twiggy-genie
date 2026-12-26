#!/usr/bin/env python3
"""Optional live Gemini vs deterministic fallback benchmark harness (Phase C3).

Requires GEMINI_API_KEY in environment (never hardcoded). Compares success rate,
constraint violations, latency, and estimated token cost on evals/unseen_intents.json.

Usage:
    GEMINI_API_KEY=... backend/.venv/bin/python scripts/test_gemini_agent.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))
sys.path.insert(0, str(ROOT_DIR / "scripts"))


def main() -> None:
    if not os.getenv("GEMINI_API_KEY", "").strip():
        print("GEMINI_API_KEY is not set; skipping live Gemini benchmark (no fake results emitted).")
        print("Re-run with: GEMINI_API_KEY=<your-key> backend/.venv/bin/python scripts/test_gemini_agent.py")
        raise SystemExit(0)

    from app.config import settings
    from app.database import SessionLocal, init_db
    import run_evals

    settings.gemini_api_key = os.environ["GEMINI_API_KEY"].strip()
    init_db()
    with SessionLocal() as db:
        summary = run_evals.run_one_suite(
            db,
            "unseen-30-gemini",
            ROOT_DIR / "evals" / "unseen_intents.json",
            ROOT_DIR / "evals" / "unseen_gemini_results.json",
            ROOT_DIR / "evals" / "UNSEEN_GEMINI_RESULTS.md",
        )
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))


if __name__ == "__main__":
    main()
