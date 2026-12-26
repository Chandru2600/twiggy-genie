"""Unit tests for every Genie natural-language extractor (Phase C2)."""

from __future__ import annotations

from app.agent import (
    _extract_allergens_from_text,
    _extract_budget,
    _extract_city,
    _extract_cuisine,
    _extract_diet,
    _extract_dish_query,
    _extract_exclusions,
    _extract_max_eta,
    _extract_quantity,
    _extract_restaurant_ref,
    _extract_spice,
)


def test_extract_city_aliases():
    assert _extract_city("food in Bangalore") == "Bengaluru"
    assert _extract_city("blr biryani") == "Bengaluru"
    assert _extract_city("deliver to Bombay") == "Mumbai"
    assert _extract_city("Madras dosa") == "Chennai"
    assert _extract_city("New Delhi lunch") == "Delhi"
    assert _extract_city("hyd dinner") == "Hyderabad"
    assert _extract_city("no city here") is None


def test_extract_cuisine_and_dish_typos_and_exclusions():
    assert _extract_cuisine("authentic south indian breakfast") == "South Indian"
    assert _extract_cuisine("some chaat") == "Street Food"
    assert _extract_dish_query("chicken biriyani") == "chicken biryani"
    assert _extract_dish_query("masla dsa please") == "masala dosa"
    assert _extract_dish_query("jhinga curry") == "prawn curry"
    assert _extract_dish_query("paner tikka") == "paneer tikka"

    excl = _extract_exclusions("veg lunch, anything except paneer under 400")
    assert excl == ["paneer"]
    assert _extract_dish_query("veg lunch, anything except paneer under 400", excluded_words=excl) is None


def test_extract_budget_formats():
    assert _extract_budget("under 300") == 300.0
    assert _extract_budget("under Rs300") == 300.0
    assert _extract_budget("below 3 hundred") == 300.0
    assert _extract_budget("under 1.2k") == 1200.0
    assert _extract_budget("450 ke andar") == 450.0
    assert _extract_budget("no price") is None


def test_extract_eta_formats():
    assert _extract_max_eta("arriving in half an hour") == 30
    assert _extract_max_eta("in half hour") == 30
    assert _extract_max_eta("within 25 mins") == 25
    assert _extract_max_eta("jaldi bhejo") == 35
    assert _extract_max_eta("whenever") is None


def test_extract_quantity_words_and_money_masking():
    assert _extract_quantity("ek veg thali bhejo") == 1
    assert _extract_quantity("do dosa") == 2
    assert _extract_quantity("teen idli") == 3
    assert _extract_quantity("dinner for 4 under 1200") == 4
    assert _extract_quantity("chicken biryani for two") == 2
    assert _extract_quantity("south indian breakfast under 3 hundred") == 1
    assert _extract_quantity("spicy veg under 300 in 30 minutes") == 1


def test_extract_diet_allergens_spice_and_restaurant_ref():
    assert _extract_diet("jain lunch") == "jain"
    assert _extract_diet("shakahari thali") == "veg"
    assert _extract_diet("eggetarian bowl") == "eggetarian"
    assert _extract_allergens_from_text("no groundnuts and bina doodh") == ["dairy", "peanut"]
    assert _extract_allergens_from_text("no maida, til free") == ["gluten", "sesame"]
    assert _extract_spice("teekha") == (3, None)
    assert _extract_spice("fiery") == (4, None)
    assert _extract_spice("not spicy") == (None, 2)
    assert _extract_restaurant_ref("order from Spice House 7, whatever they recommend") == "Spice House 7"
    assert _extract_restaurant_ref("order from R013 please") == "R013"
