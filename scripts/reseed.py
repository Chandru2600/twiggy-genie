#!/usr/bin/env python3
"""Drop-in reseed CLI: reloads restaurants and dishes from DATA_DIR (default: data/).

Usage:
    python scripts/reseed.py
    python scripts/reseed.py --data-dir /path/to/dataset
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.database import SessionLocal, init_db  # noqa: E402
from app.seed import seed_database  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Force reseed Twiggy Genie catalog from JSON/CSV files.")
    parser.add_argument("--data-dir", type=Path, default=None, help="Directory containing restaurants/dishes files.")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        summary = seed_database(db, force_reseed=True, data_dir=args.data_dir)
    print(f"Reseed complete: {summary}")


if __name__ == "__main__":
    main()
