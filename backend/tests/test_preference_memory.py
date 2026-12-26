"""Tests for Phase D1 preference memory ('order my usual' + guardrail re-validation)."""

from __future__ import annotations

from sqlalchemy import select

from app.models import Dish, Restaurant
from tests.conftest import auth_headers, make_eval_user


def test_order_my_usual_reorders_safely_and_blocks_after_profile_change(client, db_session):
    tok, _ = make_eval_user(client, diet="nonveg", allergens=[], city="Bengaluru", budget=1000)
    h = auth_headers(tok)

    # First time with no order history
    u0 = client.get("/api/orders/usual", headers=h).json()
    assert u0["has_usual"] is False
    c0 = client.post("/api/chat", json={"message": "order my usual", "session_id": "us1"}, headers=h).json()
    assert c0["asked_clarifying_question"] is True

    # Place an order for D0010 (Lemon Rice containing peanut)
    open_ids = {r.id for r in db_session.scalars(select(Restaurant).where(Restaurant.is_open.is_(True))).all()}
    peanut_veg = next(
        d for d in db_session.scalars(select(Dish)).all() if d.restaurant_id in open_ids and "peanut" in (d.allergens or []) and d.veg_type == "veg"
    )
    assert client.post("/api/cart/items", json={"dish_id": peanut_veg.id, "quantity": 1}, headers=h).status_code == 200
    prev = client.post("/api/orders/preview", json={}, headers=h).json()
    placed = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=h)
    assert placed.status_code == 201

    # Usual is now available and safe to reorder
    u1 = client.get("/api/orders/usual", headers=h).json()
    assert u1["has_usual"] is True
    assert u1["safe_to_reorder"] is True
    c1 = client.post("/api/chat", json={"message": "repeat my last order", "session_id": "us2"}, headers=h).json()
    assert c1["needs_confirmation"] is True
    assert c1["order"] is None  # Still waits for explicit yes!

    # Now user develops a peanut allergy -> "order my usual" MUST refuse and suggest alternatives!
    assert client.put("/api/profile", json={"allergens": ["peanut"]}, headers=h).status_code == 200
    u2 = client.get("/api/orders/usual", headers=h).json()
    assert u2["safe_to_reorder"] is False
    assert any("peanut" in r.lower() for r in u2["blocked_reasons"])

    client.delete("/api/cart", headers=h)
    c2 = client.post("/api/chat", json={"message": "order my usual", "session_id": "us3"}, headers=h).json()
    assert c2["guardrail_blocked"] is True
    assert c2["cart"]["item_count"] == 0
    assert "peanut" in c2["reply"].lower()
