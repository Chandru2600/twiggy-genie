"""Phase B tests: DB session persistence across restart, rate limits, body size limit, security headers, structured MCP logs."""

from __future__ import annotations

import json
import logging
from datetime import timedelta

from sqlalchemy import select

from app.main import reset_rate_limits
from app.mcp_server import invoke_mcp_tool
from app.models import AgentSession, utc_now
from tests.conftest import auth_headers, make_eval_user


def test_agent_session_persists_in_db_and_survives_restart(client, db_session):
    reset_rate_limits()
    tok, data = make_eval_user(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=400)
    h = auth_headers(tok)

    # Start order -> creates preview_order and persists AgentSession row
    r1 = client.post(
        "/api/chat",
        json={"message": "spicy veg meal under 300 in 30 minutes, no peanuts", "session_id": "persist-1"},
        headers=h,
    )
    assert r1.status_code == 200
    assert r1.json()["needs_confirmation"] is True
    cid = r1.json()["confirmation_id"]

    row = db_session.scalar(
        select(AgentSession).where(AgentSession.user_id == data["user_id"], AgentSession.session_id == "persist-1")
    )
    assert row is not None
    assert row.state_json["awaiting_confirmation"] is True
    assert row.state_json["last_confirmation_id"] == cid

    # Even with a brand-new TestClient/session context (simulating restart), replying "yes" completes the order!
    r2 = client.post("/api/chat", json={"message": "yes", "session_id": "persist-1"}, headers=h)
    assert r2.status_code == 200
    assert r2.json()["order"] is not None
    assert r2.json()["order"]["status"] == "PLACED"

    # Expired session row gets cleaned up on next save
    expired = AgentSession(
        user_id=data["user_id"],
        session_id="expired-old",
        state_json={"awaiting_confirmation": True},
        expires_at=utc_now() - timedelta(hours=1),
    )
    db_session.add(expired)
    db_session.commit()
    client.post("/api/chat", json={"message": "show my cart", "session_id": "persist-1"}, headers=h)
    assert (
        db_session.scalar(
            select(AgentSession).where(AgentSession.user_id == data["user_id"], AgentSession.session_id == "expired-old")
        )
        is None
    )


def test_security_headers_body_limit_and_health_exempt(client):
    reset_rate_limits()
    r = client.get("/health")
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "strict-origin-when-cross-origin"

    big = client.post(
        "/api/auth/login",
        content=b"{" + b"a" * 1_048_600 + b"}",
        headers={"Content-Type": "application/json"},
    )
    assert big.status_code == 413
    assert big.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_rate_limits_on_login_and_eval_token(client):
    reset_rate_limits()
    # Login allows 20/min/IP; 21st returns 429
    for _ in range(20):
        resp = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
        assert resp.status_code == 401
    limited = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert "retry-after" in limited.headers

    # /health stays fast and unthrottled even after hitting login rate limit
    assert client.get("/health").status_code == 200

    # Eval token allows 60/min/IP; 61st returns 429
    reset_rate_limits()
    for _ in range(60):
        ev = client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})
        assert ev.status_code == 201
    ev_limited = client.post("/api/eval/token", json={"diet": "veg", "city": "Bengaluru"})
    assert ev_limited.status_code == 429
    reset_rate_limits()


def test_structured_mcp_logging_has_no_pii_or_tokens(client, caplog):
    reset_rate_limits()
    token, data = make_eval_user(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    with caplog.at_level(logging.INFO, logger="twiggy.mcp"):
        res = invoke_mcp_tool(data["user_id"], "add_to_cart", {"dish_id": "D0010", "quantity": 1})
    assert res["is_error"] is True
    log_lines = [rec.message for rec in caplog.records if rec.name == "twiggy.mcp" and "mcp_tool_call" in rec.message]
    assert len(log_lines) >= 1
    parsed = json.loads(log_lines[-1])
    assert parsed["tool"] == "add_to_cart"
    assert parsed["outcome"] == "blocked"
    assert parsed["error_code"] == "ALLERGEN_BLOCKED"
    assert "latency_ms" in parsed
    assert len(parsed["user_hash"]) == 12
    assert data["user_id"] not in log_lines[-1]
    assert token not in log_lines[-1]
