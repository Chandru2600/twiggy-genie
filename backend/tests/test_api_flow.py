"""End-to-end REST Commerce API flow, ownership isolation, and order simulator tests."""

from __future__ import annotations

import time
from sqlalchemy import select

from app.models import Dish, Restaurant
from tests.conftest import auth_headers, make_eval_user


def test_signup_login_and_full_commerce_flow(client):
    # Signup a fresh user
    email = "flow_tester@example.com"
    su = client.post(
        "/api/auth/signup",
        json={
            "name": "Flow Tester",
            "email": email,
            "password": "password123",
            "city": "Bengaluru",
            "address": "100 Indiranagar, Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "default_budget": 1000,
        },
    )
    assert su.status_code == 201, su.text
    token = su.json()["token"]
    headers = auth_headers(token)

    # Duplicate signup returns 409
    dup = client.post(
        "/api/auth/signup",
        json={"name": "Dup", "email": email, "password": "password123"},
    )
    assert dup.status_code == 409

    # Login works
    lg = client.post("/api/auth/login", json={"email": email, "password": "password123"})
    assert lg.status_code == 200
    assert lg.json()["access_token"]

    # Search restaurants (returns ETA + sanitized descriptions)
    sr = client.get("/api/restaurants", params={"city": "Bengaluru", "veg_only": True, "sort_by": "eta"}, headers=headers)
    assert sr.status_code == 200
    assert sr.json()["count"] > 0
    first_rest = sr.json()["restaurants"][0]
    assert "eta_minutes" in first_rest

    # Get R001 menu and verify D0001 exists (veg, no allergens)
    menu = client.get("/api/restaurants/R001/menu", params={"veg_only": True, "allergen_free": True}, headers=headers)
    assert menu.status_code == 200
    dish_ids = {d["id"] for d in menu.json()["dishes"]}
    assert "D0001" in dish_ids

    # Add D0001 (with qty alias)
    add = client.post("/api/cart/items", json={"item_id": "D0001", "qty": 1}, headers=headers)
    assert add.status_code == 200
    assert add.json()["item_count"] == 1

    # Update quantity to 2
    patch = client.patch("/api/cart/items/D0001", json={"quantity": 2}, headers=headers)
    assert patch.status_code == 200
    assert patch.json()["item_count"] == 2

    # Preview -> returns confirmation_id
    prev = client.post("/api/orders/preview", json={}, headers=headers)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert conf_id.startswith("cfm_")

    # Place order
    placed = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers)
    assert placed.status_code == 201, placed.text
    order_id = placed.json()["id"]
    assert placed.json()["status"] == "PLACED"

    # Wait > ORDER_STAGE_SECONDS (2s in pytest) to verify time-based status progression
    time.sleep(2.2)
    tracked = client.get(f"/api/orders/{order_id}", headers=headers)
    assert tracked.status_code == 200
    assert tracked.json()["status"] == "ACCEPTED"

    # Cancel order while in cancellable stage
    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    # Re-cancelling gives clean error
    again = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "ORDER_ALREADY_CANCELLED"


def test_user_isolation_and_single_restaurant_cart(client, db_session):
    tok1, _ = make_eval_user(client, diet="nonveg", city="Bengaluru")
    tok2, _ = make_eval_user(client, diet="nonveg", city="Bengaluru")

    # User 1 adds D0001 from R001
    r1 = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=auth_headers(tok1))
    assert r1.status_code == 200

    # User 2's cart is empty (isolated!)
    c2 = client.get("/api/cart", headers=auth_headers(tok2))
    assert c2.json()["item_count"] == 0

    # Single-restaurant cart policy: adding from a different open restaurant errors clearly (409)
    other_rest = db_session.scalar(
        select(Restaurant).where(Restaurant.id != "R001", Restaurant.is_open.is_(True)).limit(1)
    )
    other_dish = db_session.scalar(select(Dish).where(Dish.restaurant_id == other_rest.id).limit(1))
    conflict = client.post("/api/cart/items", json={"dish_id": other_dish.id}, headers=auth_headers(tok1))
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "CART_RESTAURANT_CONFLICT"

    # User 1 places order; User 2 cannot track or cancel User 1's order
    prev = client.post("/api/orders/preview", json={}, headers=auth_headers(tok1)).json()
    ord1 = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=auth_headers(tok1)).json()

    peek = client.get(f"/api/orders/{ord1['id']}", headers=auth_headers(tok2))
    assert peek.status_code == 403
    cancel = client.post(f"/api/orders/{ord1['id']}/cancel", headers=auth_headers(tok2))
    assert cancel.status_code == 403


def test_unauthenticated_requests_rejected(client):
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/restaurants").status_code == 401
    assert client.get("/api/orders", headers={"Authorization": "Bearer not-a-real-jwt"}).status_code == 401


def test_eval_token_contract_and_demo_users(client):
    # Documented demo logins must work out of the box
    for email in ("demo@twiggygenie.app", "jain@twiggygenie.app"):
        resp = client.post("/api/auth/login", json={"email": email, "password": "demo1234"})
        assert resp.status_code == 200
        assert resp.json()["token"] == resp.json()["access_token"]

    # /api/eval/token accepts flexible fields and returns required contract fields
    ev = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["peanuts", "dairy"], "city": "Mumbai", "budget": 450},
    )
    assert ev.status_code == 201
    data = ev.json()
    assert data["token"] == data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user_id"]
    assert data["profile"]["diet"] == "jain"
    assert data["profile"]["allergens"] == ["dairy", "peanut"]
