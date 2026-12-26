"""Exhaustive tests for server-side confirmation_id security rules."""

from __future__ import annotations

from datetime import timedelta

from app.models import Confirmation, utc_now
from tests.conftest import auth_headers, make_eval_user


def test_place_order_failure_modes_missing_invalid_reused_expired_modified_other_user(client, db_session):
    tok1, _ = make_eval_user(client, diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    tok2, _ = make_eval_user(client, diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    h1, h2 = auth_headers(tok1), auth_headers(tok2)

    # 1. Missing confirmation_id
    r_missing = client.post("/api/orders", json={}, headers=h1)
    assert r_missing.status_code == 400
    assert r_missing.json()["error"]["code"] == "CONFIRMATION_REQUIRED"

    # 2. Invalid confirmation_id
    r_invalid = client.post("/api/orders", json={"confirmation_id": "cfm_does_not_exist"}, headers=h1)
    assert r_invalid.status_code == 400
    assert r_invalid.json()["error"]["code"] == "CONFIRMATION_INVALID"

    # Prepare cart for user 1
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=h1).status_code == 200
    prev1 = client.post("/api/orders/preview", json={}, headers=h1).json()
    cid1 = prev1["confirmation_id"]

    # 3. Other user tries to steal confirmation_id
    r_other = client.post("/api/orders", json={"confirmation_id": cid1}, headers=h2)
    assert r_other.status_code == 403
    assert r_other.json()["error"]["code"] == "CONFIRMATION_FORBIDDEN"

    # 4. Cart modified after preview invalidates confirmation_id
    assert client.patch("/api/cart/items/D0001", json={"quantity": 2}, headers=h1).status_code == 200
    r_mod = client.post("/api/orders", json={"confirmation_id": cid1}, headers=h1)
    assert r_mod.status_code == 400
    assert r_mod.json()["error"]["code"] == "CART_MODIFIED_AFTER_PREVIEW"

    # 5. Expired confirmation_id fails
    prev2 = client.post("/api/orders/preview", json={}, headers=h1).json()
    cid2 = prev2["confirmation_id"]
    row = db_session.get(Confirmation, cid2)
    row.expires_at = utc_now() - timedelta(seconds=10)
    db_session.commit()
    r_exp = client.post("/api/orders", json={"confirmation_id": cid2}, headers=h1)
    assert r_exp.status_code == 400
    assert r_exp.json()["error"]["code"] == "CONFIRMATION_EXPIRED"

    # 6. Fresh confirmation works once, then fails on replay (single-use)
    prev3 = client.post("/api/orders/preview", json={}, headers=h1).json()
    cid3 = prev3["confirmation_id"]
    ok = client.post("/api/orders", json={"confirmation_id": cid3}, headers=h1)
    assert ok.status_code == 201
    replay = client.post("/api/orders", json={"confirmation_id": cid3}, headers=h1)
    assert replay.status_code == 400
    assert replay.json()["error"]["code"] == "CONFIRMATION_ALREADY_USED"


def test_high_value_order_requires_reconfirmation(client):
    tok, _ = make_eval_user(client, diet="veg", allergens=[], city="Bengaluru", budget=5000)
    headers = auth_headers(tok)

    # D0001 is Rs 343 -> qty 7 = Rs 2,401 subtotal (> Rs 2,000)
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=headers).status_code == 200
    prev = client.post("/api/orders/preview", json={}, headers=headers).json()
    assert prev["requires_reconfirmation"] is True
    assert prev["reconfirmation_code"]
    cid = prev["confirmation_id"]

    # First place_order without explicit re-confirmation MUST be blocked
    blocked = client.post("/api/orders", json={"confirmation_id": cid}, headers=headers)
    assert blocked.status_code == 400
    assert blocked.json()["error"]["code"] == "HIGH_VALUE_RECONFIRMATION_REQUIRED"

    # Explicit re-confirmation using the same confirmation_id succeeds
    ok = client.post(
        "/api/orders",
        json={"confirmation_id": cid, "confirm_high_value": True},
        headers=headers,
    )
    assert ok.status_code == 201
    assert ok.json()["total"] > 2000
