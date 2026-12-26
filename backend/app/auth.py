"""JWT authentication, bcrypt password hashing, and current-user dependencies."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.database import get_db
from app.guardrails import TwiggyError
from app.models import User


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time bcrypt verification."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: str, email: str, expiry_minutes: int | None = None) -> str:
    """Mint a signed HS256 JWT carrying user_id (sub) and email."""
    ttl = expiry_minutes if expiry_minutes is not None else settings.jwt_expiry_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=ttl),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """Verify signature and expiry on a JWT token."""
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise TwiggyError("TOKEN_EXPIRED", "Authentication token has expired.", status_code=401) from exc
    except jwt.InvalidTokenError as exc:
        raise TwiggyError("INVALID_TOKEN", "Invalid authentication token.", status_code=401) from exc


def extract_bearer_token(authorization: str | None) -> str:
    """Parse 'Bearer <token>' from an Authorization header."""
    if not authorization:
        raise TwiggyError("AUTH_REQUIRED", "Missing Authorization Bearer token.", status_code=401)
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise TwiggyError("AUTH_REQUIRED", "Authorization header must be 'Bearer <token>'.", status_code=401)
    return parts[1].strip()


def resolve_user_from_token(db: Session, token: str) -> User:
    """Decode JWT and load the owning User + Profile from the DB."""
    claims = decode_access_token(token)
    user_id = claims.get("sub")
    if not user_id:
        raise TwiggyError("INVALID_TOKEN", "Token payload is missing user subject.", status_code=401)
    user = db.scalar(select(User).options(selectinload(User.profile)).where(User.id == user_id))
    if not user:
        raise TwiggyError("USER_NOT_FOUND", "Authenticated user does not exist.", status_code=401)
    return user


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency enforcing valid Bearer JWT auth on protected routes."""
    token = extract_bearer_token(authorization)
    return resolve_user_from_token(db, token)
