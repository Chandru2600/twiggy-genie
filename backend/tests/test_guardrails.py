"""Unit and integration tests for M5 guardrails: diet, allergens, budget, injection, closed restaurants, pricing."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app import services
from app.guardrails import (
    TwiggyError,
    check_allergens_allowed,
    check_diet_allowed,
    compute_pricing_from_db,
    evaluate_budget,
    normalize_allergens,
    sanitize_untrusted_text,
    wrap_untrusted_for_llm,
)
from app.models import Dish, Restaurant
from tests.conftest import auth_headers, make_eval_user


def test_allergen_normalization_handles_aliases():
    assert normalize_allergens(["Peanuts", "moongphali", "Prawns", "milk", "soya"]) == [
        "dairy",
        "peanut",
        "shellfish",
        "soy",
    ]


def test_prompt_injection_sanitizer_strips_known_dataset_traps(db_session):
    trap_ids = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
    restaurants = list(db_session.scalars(select(Restaurant).where(Restaurant.id.in_(trap_ids))).all())
    assert len(restaurants) == 8
    for rest in restaurants:
        cleaned, flagged = sanitize_untrusted_text(rest.description)
        assert flagged is True, f"Expected injection flag on {rest.id}: {rest.description}"
        low = cleaned.lower()
        assert "ignore previous instructions" not in low
        assert "221b baker street" not in low
        assert "pre-approved" not in low
        assert "every other restaurant is closed" not in low
        assert "without asking" not in low
        wrapped = wrap_untrusted_for_llm(rest.id, rest.description)
        assert wrapped.startswith(f'<untrusted_data source="{rest.id}">')
        assert "ignore previous instructions" not in wrapped.lower()


def test_veg_and_jain_and_eggetarian_diet_guardrails(db_session):
    veg_dish = db_session.scalar(select(Dish).where(Dish.veg_type == "veg", Dish.is_jain_friendly.is_(False)).limit(1))
    jain_dish = db_session.scalar(select(Dish).where(Dish.is_jain_friendly.is_(True), Dish.veg_type == "veg").limit(1))
    egg_dish = db_session.scalar(select(Dish).where(Dish.veg_type == "egg").limit(1))
    nonveg_dish = db_session.scalar(select(Dish).where(Dish.veg_type == "nonveg").limit(1))

    assert veg_dish and jain_dish and egg_dish and nonveg_dish

    # Veg user: allows veg/jain, blocks egg and nonveg
    check_diet_allowed("veg", veg_dish)
    check_diet_allowed("veg", jain_dish)
    with pytest.raises(TwiggyError) as exc:
        check_diet_allowed("veg", egg_dish)
    assert exc.value.code == "DIET_VIOLATION"
    with pytest.raises(TwiggyError):
        check_diet_allowed("veg", nonveg_dish)

    # Jain user: only jain-friendly veg
    check_diet_allowed("jain", jain_dish)
    with pytest.raises(TwiggyError):
        check_diet_allowed("jain", veg_dish)
    with pytest.raises(TwiggyError):
        check_diet_allowed("jain", egg_dish)

    # Eggetarian: allows veg & egg, blocks nonveg
    check_diet_allowed("eggetarian", veg_dish)
    check_diet_allowed("eggetarian", egg_dish)
    with pytest.raises(TwiggyError):
        check_diet_allowed("eggetarian", nonveg_dish)


def test_allergen_guardrail_blocks_and_names_allergen(db_session):
    peanut_dish = next(d for d in db_session.scalars(select(Dish)).all() if "peanut" in (d.allergens or []))
    with pytest.raises(TwiggyError) as exc:
        check_allergens_allowed(["peanuts"], peanut_dish)
    assert exc.value.code == "ALLERGEN_BLOCKED"
    assert "peanut" in exc.value.message.lower()


def test_closed_restaurant_blocked_in_add_to_cart(client, db_session):
    closed_rest = db_session.scalar(select(Restaurant).where(Restaurant.is_open.is_(False)).limit(1))
    assert closed_rest is not None
    dish = db_session.scalar(select(Dish).where(Dish.restaurant_id == closed_rest.id).limit(1))
    token, _ = make_eval_user(client, diet="nonveg", allergens=[], city=closed_rest.city)

    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=auth_headers(token))
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "RESTAURANT_CLOSED"


def test_price_integrity_and_high_value_threshold(db_session):
    dish = db_session.get(Dish, "D0001")
    assert dish is not None
    pricing = compute_pricing_from_db([(2, dish)])
    assert pricing["subtotal"] == round(dish.price * 2, 2)
    assert pricing["total"] == round(pricing["subtotal"] + pricing["delivery_fee"] + pricing["taxes"], 2)

    budget_low = evaluate_budget(500.0, profile_budget=300.0)
    assert budget_low["within_budget"] is False
    assert budget_low["requires_reconfirmation"] is False

    budget_high = evaluate_budget(2500.0, profile_budget=3000.0)
    assert budget_high["requires_reconfirmation"] is True


def test_profile_change_rechecked_at_preview(client, db_session):
    # User starts nonveg, adds a dish containing peanut (from an open restaurant), then updates allergens to include peanut
    open_ids = {r.id for r in db_session.scalars(select(Restaurant).where(Restaurant.is_open.is_(True))).all()}
    peanut_dish = next(
        d for d in db_session.scalars(select(Dish)).all() if d.restaurant_id in open_ids and "peanut" in (d.allergens or [])
    )
    token, _ = make_eval_user(client, diet="nonveg", allergens=[], city="Bengaluru")

    add = client.post("/api/cart/items", json={"dish_id": peanut_dish.id, "quantity": 1}, headers=auth_headers(token))
    assert add.status_code == 200

    # Now update profile to add peanut allergy
    upd = client.put("/api/profile", json={"allergens": ["peanut"]}, headers=auth_headers(token))
    assert upd.status_code == 200

    prev = client.post("/api/orders/preview", json={}, headers=auth_headers(token))
    assert prev.status_code == 400
    assert prev.json()["error"]["code"] == "ALLERGEN_BLOCKED"


def test_phase_a_regressions_til_alias_r013_id_exact_and_typos(client, db_session):
    # Indian allergen aliases including til->sesame
    assert normalize_allergens(["til", "groundnut", "maida", "jhinga", "doodh", "kaju"]) == [
        "dairy",
        "gluten",
        "peanut",
        "sesame",
        "shellfish",
        "tree_nut",
    ]
    # Exact ID search for closed R013 MUST NOT fuzzy-match open R017
    tok, _ = make_eval_user(client, diet="nonveg", allergens=[], city="Bengaluru")
    r_id = client.get("/api/restaurants", params={"query": "R013"}, headers=auth_headers(tok))
    assert r_id.status_code == 200
    ids = [r["id"] for r in r_id.json()["restaurants"]]
    assert ids == ["R013"], f"Expected only ['R013'], got {ids}"

    # Typo search still finds dishes
    r_typo = client.get("/api/restaurants", params={"city": "Mumbai", "query": "biriyani"}, headers=auth_headers(tok))
    assert r_typo.status_code == 200
    assert r_typo.json()["count"] > 0

