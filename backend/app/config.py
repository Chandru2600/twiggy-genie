"""Application settings loaded from environment variables."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

# Resolve paths relative to repository root (twiggy-genie/)
APP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = APP_DIR.parent
ROOT_DIR = BACKEND_DIR.parent

load_dotenv(ROOT_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    val = os.getenv(name)
    if val is None or not val.strip():
        return default
    try:
        return int(val.strip())
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    val = os.getenv(name)
    if val is None or not val.strip():
        return default
    try:
        return float(val.strip())
    except ValueError:
        return default


class Settings:
    app_name: str = "Twiggy Genie"
    environment: str = os.getenv("ENVIRONMENT", "development")

    # Database: SQLite for zero-setup local run; Postgres via DATABASE_URL in production.
    database_url: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(ROOT_DIR / 'twiggy_genie.db').as_posix()}",
    )

    # Auth: in production, fail fast with no insecure default if JWT_SECRET is missing.
    # In non-production dev/test, generate a process-local ephemeral random secret if omitted.
    _raw_jwt_secret: str = os.getenv("JWT_SECRET", "").strip()
    if environment.lower() == "production" and not _raw_jwt_secret:
        raise RuntimeError(
            "JWT_SECRET environment variable must be set when ENVIRONMENT=production. "
            "Generate one with: openssl rand -hex 32"
        )
    jwt_secret: str = _raw_jwt_secret or secrets.token_urlsafe(32)
    jwt_secret_ephemeral: bool = not bool(_raw_jwt_secret)
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = _env_int("JWT_EXPIRY_MINUTES", 60 * 24)  # 24 hours default
    eval_token_expiry_minutes: int = _env_int("EVAL_TOKEN_EXPIRY_MINUTES", 120)

    # Dataset location
    data_dir: Path = Path(os.getenv("DATA_DIR", str(ROOT_DIR / "data")))

    # Order guardrails & confirmation rules
    confirmation_ttl_seconds: int = _env_int("CONFIRMATION_TTL_SECONDS", 300)  # 5 minutes
    high_value_threshold_inr: float = _env_float("HIGH_VALUE_THRESHOLD_INR", 2000.0)
    delivery_fee_inr: float = _env_float("DELIVERY_FEE_INR", 35.0)
    tax_rate: float = _env_float("TAX_RATE", 0.05)  # 5% GST on food subtotal

    # Order status simulator stage duration (in seconds per stage for fast demos).
    # PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    order_stage_seconds: int = _env_int("ORDER_STAGE_SECONDS", 60)

    # Opening-hours enforcement: dataset README requires respecting is_open=false.
    # Wall-clock open_hours parsing is opt-in so tests/demos work reliably at any UTC hour.
    enforce_open_hours: bool = _env_bool("ENFORCE_OPEN_HOURS", False)

    # Gemini LLM configuration (optional; falls back cleanly to deterministic parser).
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    gemini_timeout_seconds: float = _env_float("GEMINI_TIMEOUT_SECONDS", 15.0)

    # Server & CORS
    port: int = _env_int("PORT", 8000)
    cors_origins: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
        ).split(",")
        if origin.strip()
    ]

    # Frontend static build served by FastAPI
    frontend_dist_dir: Path = ROOT_DIR / "frontend" / "dist"


settings = Settings()
