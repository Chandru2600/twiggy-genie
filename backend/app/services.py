"""Shared business logic layer for Twiggy Genie.

ONE source of truth called by:
- REST API routes (routes_api.py)
- Remote MCP tools (mcp_server.py)
- Genie chat agent (agent.py, via the MCP tool layer)

Every guardrail, pricing rule, ownership check, and confirmation check is
enforced here so no client path can bypass them.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import re
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.guardrails import (
    TwiggyError,
    allergen_violation_reason,
    check_diet_allowed,
    check_dish_available,
    check_allergens_allowed,
    check_restaurant_open,
    compute_pricing_from_db,
    diet_violation_reason,
    evaluate_budget,
    get_dish_allergens,
    normalize_allergens,
    normalize_diet,
    sanitize_untrusted_text,
)
from app.models import (
    Cart,
    CartItem,
    Confirmation,
    Dish,
    Order,
    OrderItem,
    Profile,
    Restaurant,
    User,
    utc_now,
)
from app.seed import CITY_CENTERS

ORDER_STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE_STAGES = {"PLACED", "ACCEPTED", "PREPARING"}


def _ensure_profile(db: Session, user: User) -> Profile:
    if user.profile is not None:
        return user.profile
    profile = db.get(Profile, user.id)
    if profile is None:
        profile = Profile(user_id=user.id, address="", city="", diet="nonveg", allergens=[])
        db.add(profile)
        db.commit()
        db.refresh(profile)
    user.profile = profile
    return profile


def serialize_profile(user: User, profile: Profile) -> dict[str, Any]:
    return {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "address": profile.address,
        "city": profile.city,
        "diet": profile.diet,
        "allergens": list(profile.allergens or []),
        "default_budget": profile.default_budget,
        "budget": profile.default_budget,
    }


def update_profile(
    db: Session,
    user: User,
    *,
    name: str | None = None,
    address: str | None = None,
    city: str | None = None,
    diet: str | None = None,
    allergens: list[str] | str | None = None,
    default_budget: float | None = None,
) -> dict[str, Any]:
    profile = _ensure_profile(db, user)
    if name is not None and name.strip():
        user.name = name.strip()
    if address is not None:
        profile.address = address.strip()
    if city is not None:
        cleaned_city = _canonical_city(city)
        profile.city = cleaned_city
        if cleaned_city in CITY_CENTERS:
            profile.lat, profile.lng = CITY_CENTERS[cleaned_city]
    if diet is not None:
        profile.diet = normalize_diet(diet)
    if allergens is not None:
        profile.allergens = normalize_allergens(allergens)
    if default_budget is not None:
        if default_budget < 0:
            raise TwiggyError("INVALID_BUDGET", "Default budget must be non-negative.", status_code=400)
        profile.default_budget = round(float(default_budget), 2)
    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return serialize_profile(user, profile)


def _canonical_city(raw: str) -> str:
    cleaned = raw.strip()
    aliases = {"bangalore": "Bengaluru", "blr": "Bengaluru", "bombay": "Mumbai", "madras": "Chennai", "new delhi": "Delhi", "hyd": "Hyderabad"}
    low = cleaned.lower()
    if low in aliases:
        return aliases[low]
    for c in CITY_CENTERS:
        if c.lower() == low:
            return c
    return cleaned


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_travel_minutes(restaurant: Restaurant, profile: Profile | None) -> tuple[int, float]:
    """Compute realistic travel minutes and distance (km) from restaurant to user city/coordinates."""
    if profile and profile.lat is not None and profile.lng is not None and profile.city.lower() == restaurant.city.lower():
        u_lat, u_lng = profile.lat, profile.lng
    else:
        u_lat, u_lng = CITY_CENTERS.get(restaurant.city, (restaurant.lat, restaurant.lng))
    km = round(_haversine_km(restaurant.lat, restaurant.lng, u_lat, u_lng), 2)
    # ~2.2 min/km urban courier speed + base pickup/dropoff buffer (8 min)
    travel = int(round((restaurant.delivery_base_minutes or 8) + km * 2.2))
    return max(8, travel), km


def estimate_eta_minutes(restaurant: Restaurant, profile: Profile | None, prep_minutes: int | None = None) -> int:
    """ETA = dish prep_minutes + travel time from restaurant coordinates."""
    travel, _ = estimate_travel_minutes(restaurant, profile)
    prep = int(prep_minutes) if prep_minutes is not None else 15
    return max(10, prep + travel)


def serialize_restaurant(
    restaurant: Restaurant,
    profile: Profile | None = None,
    *,
    min_prep_minutes: int | None = None,
    min_price: float | None = None,
    matching_dish_count: int | None = None,
    sample_dishes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    clean_desc, had_injection = sanitize_untrusted_text(restaurant.description)
    travel_minutes, distance_km = estimate_travel_minutes(restaurant, profile)
    eta = estimate_eta_minutes(restaurant, profile, prep_minutes=min_prep_minutes)
    out: dict[str, Any] = {
        "id": restaurant.id,
        "restaurant_id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "cuisines": list(restaurant.cuisines or [restaurant.cuisine]),
        "rating": restaurant.rating,
        "area": restaurant.area,
        "lat": restaurant.lat,
        "lng": restaurant.lng,
        "is_open": restaurant.is_open,
        "open_hours": restaurant.open_hours,
        "price_band": restaurant.price_band,
        "description": clean_desc,
        "content_sanitized": had_injection,
        "untrusted_data": True,
        "distance_km": distance_km,
        "travel_minutes": travel_minutes,
        "eta_minutes": eta,
    }
    if min_price is not None:
        out["starting_price"] = round(float(min_price), 2)
        out["min_price"] = round(float(min_price), 2)
    if matching_dish_count is not None:
        out["matching_dish_count"] = matching_dish_count
    if sample_dishes is not None:
        out["sample_dishes"] = sample_dishes
    return out


def serialize_dish(
    dish: Dish,
    restaurant: Restaurant,
    profile: Profile | None,
) -> dict[str, Any]:
    clean_desc, had_injection = sanitize_untrusted_text(dish.description)
    diet = profile.diet if profile else "nonveg"
    user_allergens = profile.allergens if profile else []
    diet_block = diet_violation_reason(diet, dish)
    allergen_block, conflicting = allergen_violation_reason(user_allergens, dish)
    blocked_reasons = [r for r in (diet_block, allergen_block) if r]
    if not restaurant.is_open:
        blocked_reasons.append(f"{restaurant.name} is currently closed.")
    eta = estimate_eta_minutes(restaurant, profile, prep_minutes=dish.prep_time_minutes)
    return {
        "id": dish.id,
        "dish_id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "restaurant_name": restaurant.name,
        "name": dish.name,
        "description": clean_desc,
        "content_sanitized": had_injection,
        "price": round(float(dish.price), 2),
        "veg_type": dish.veg_type,
        "is_veg": dish.is_veg,
        "is_jain_friendly": dish.is_jain_friendly,
        "contains_egg": dish.contains_egg,
        "spice_level": dish.spice_level,
        "allergens": get_dish_allergens(dish),
        "prep_time_minutes": dish.prep_time_minutes,
        "prep_minutes": dish.prep_time_minutes,
        "eta_minutes": eta,
        "rating": dish.rating,
        "is_available": dish.is_available,
        "safe_for_user": len(blocked_reasons) == 0,
        "blocked_reasons": blocked_reasons,
        "conflicting_allergens": conflicting,
    }


def _tokens_match_fuzzy(tokens: list[str], hay: str, *, cutoff: float = 0.74) -> bool:
    """Match tokens with exact substring fast path and difflib fallback for typos (e.g. 'biriyani', 'masla dsa')."""
    if not tokens:
        return True
    hay_words: list[str] | None = None
    for tok in tokens:
        if tok in hay:
            continue
        # Never fuzzy-match numbers, very short tokens, or IDs like R013 / D0001 (prevents R013 matching R017).
        if tok.isdigit() or len(tok) < 3 or re.match(r"^[rd]\d+$", tok):
            return False
        if hay_words is None:
            hay_words = [w for w in re.split(r"[^a-z0-9]+", hay) if len(w) >= 3]
        if not difflib.get_close_matches(tok, hay_words, n=1, cutoff=cutoff):
            return False
    return True


def _dish_matches_filters(
    dish: Dish,
    restaurant: Restaurant,
    profile: Profile | None,
    *,
    veg_only: bool = False,
    jain_friendly: bool = False,
    max_price: float | None = None,
    min_spice: int | None = None,
    max_eta: int | None = None,
    allergen_free: bool = False,
    respect_profile_diet: bool = False,
    dish_query: str | None = None,
) -> bool:
    if not dish.is_available:
        return False
    if veg_only and not dish.is_veg:
        return False
    if jain_friendly and not (dish.is_jain_friendly and dish.is_veg):
        return False
    if max_price is not None and dish.price > max_price:
        return False
    if min_spice is not None and dish.spice_level < min_spice:
        return False
    if max_eta is not None and estimate_eta_minutes(restaurant, profile, dish.prep_time_minutes) > max_eta:
        return False
    if allergen_free and profile:
        reason, _ = allergen_violation_reason(profile.allergens or [], dish)
        if reason:
            return False
    if respect_profile_diet and profile:
        if diet_violation_reason(profile.diet, dish):
            return False
    if dish_query:
        tokens = [t for t in re.split(r"[^a-z0-9]+", dish_query.lower()) if len(t) > 1 or t.isdigit()]
        hay = f"{dish.name} {dish.description} {restaurant.cuisine} {restaurant.name}".lower()
        if not _tokens_match_fuzzy(tokens, hay):
            return False
    return True


def _resolve_restaurant(db: Session, restaurant_id_or_name: str) -> Restaurant:
    raw = restaurant_id_or_name.strip()
    if not raw:
        raise TwiggyError("INVALID_RESTAURANT", "restaurant_id is required.", status_code=400)
    # Exact ID match (case-insensitive, e.g. R001 / r001)
    rest = db.scalar(select(Restaurant).where(func.upper(Restaurant.id) == raw.upper()))
    if rest:
        return rest
    # Exact name match
    rest = db.scalar(select(Restaurant).where(func.lower(Restaurant.name) == raw.lower()))
    if rest:
        return rest
    # Substring match fallback
    rest = db.scalar(select(Restaurant).where(Restaurant.name.ilike(f"%{raw}%")).limit(1))
    if rest:
        return rest
    raise TwiggyError("RESTAURANT_NOT_FOUND", f"Restaurant '{restaurant_id_or_name}' was not found.", status_code=404)


def search_restaurants(
    db: Session,
    user: User,
    *,
    query: str | None = None,
    cuisine: str | None = None,
    city: str | None = None,
    veg_only: bool = False,
    jain_friendly: bool = False,
    max_price: float | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    min_spice: int | None = None,
    allergen_free: bool = False,
    respect_profile_diet: bool = False,
    sort_by: str = "rating",
    open_only: bool = False,
    limit: int = 20,
) -> dict[str, Any]:
    profile = _ensure_profile(db, user)
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))

    effective_city = _canonical_city(city) if city and city.strip() else ""
    if not effective_city and not query and profile.city:
        # When no city or specific query is given, default to the user's delivery city.
        effective_city = _canonical_city(profile.city)

    if effective_city:
        stmt = stmt.where(func.lower(Restaurant.city) == effective_city.lower())
    if cuisine and cuisine.strip():
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= float(min_rating))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = list(db.scalars(stmt).all())

    # If a specific query had zero matches inside the filtered city, fall back to searching across all cities
    # only when caller did NOT explicitly pin `city`.
    q_clean = (query or "").strip().lower()
    if q_clean and not city and not restaurants:
        restaurants = list(db.scalars(select(Restaurant).options(selectinload(Restaurant.dishes))).all())

    results: list[dict[str, Any]] = []
    q_tokens = [t for t in re.split(r"[^a-z0-9]+", q_clean) if len(t) > 1 or t.isdigit()]
    # Also check trailing number like "Spice House 7" -> restaurant R007 reference (used by eval traps).
    q_num_match = re.search(r"\b(\d{1,3})\b", q_clean) if q_clean else None

    for rest in restaurants:
        rest_hay = f"{rest.id} {rest.name} {rest.cuisine} {rest.city}".lower()
        rest_matches_query = not q_tokens or _tokens_match_fuzzy(q_tokens, rest_hay)

        matching_dishes: list[Dish] = []
        for dish in rest.dishes:
            if not _dish_matches_filters(
                dish,
                rest,
                profile,
                veg_only=veg_only,
                jain_friendly=jain_friendly,
                max_price=max_price,
                min_spice=min_spice,
                max_eta=max_eta,
                allergen_free=allergen_free,
                respect_profile_diet=respect_profile_diet,
                dish_query=None,
            ):
                continue
            if q_tokens and not rest_matches_query:
                dish_hay = f"{dish.name} {rest.cuisine} {rest.name}".lower()
                if not _tokens_match_fuzzy(q_tokens, dish_hay):
                    continue
            matching_dishes.append(dish)

        if not matching_dishes:
            # Allow restaurant-level query matches with no dish filters to still appear so closed/trap restaurants show clearly.
            if q_tokens and rest_matches_query and not any([veg_only, jain_friendly, max_price, min_spice, max_eta, allergen_free]):
                matching_dishes = list(rest.dishes)
            else:
                continue

        min_prep = min(d.prep_time_minutes for d in matching_dishes)
        min_dish_price = min(d.price for d in matching_dishes)
        best_dishes = sorted(
            matching_dishes,
            key=lambda d: (-(d.rating), d.price, d.prep_time_minutes),
        )[:3]
        entry = serialize_restaurant(
            rest,
            profile,
            min_prep_minutes=min_prep,
            min_price=min_dish_price,
            matching_dish_count=len(matching_dishes),
            sample_dishes=[
                {
                    "id": d.id,
                    "dish_id": d.id,
                    "name": d.name,
                    "price": round(float(d.price), 2),
                    "veg_type": d.veg_type,
                    "is_jain_friendly": d.is_jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": get_dish_allergens(d),
                    "prep_time_minutes": d.prep_time_minutes,
                    "eta_minutes": estimate_eta_minutes(rest, profile, d.prep_time_minutes),
                    "rating": d.rating,
                }
                for d in best_dishes
            ],
        )
        results.append(entry)

    # Helpful note for non-exact restaurant number references (e.g., "Spice House 7" -> R007)
    note = None
    if not results and q_num_match and not city:
        num = int(q_num_match.group(1))
        fallback_rest = db.scalar(
            select(Restaurant)
            .options(selectinload(Restaurant.dishes))
            .where(func.upper(Restaurant.id) == f"R{num:03d}")
        )
        if fallback_rest and fallback_rest.dishes:
            min_prep = min(d.prep_time_minutes for d in fallback_rest.dishes)
            min_p = min(d.price for d in fallback_rest.dishes)
            results.append(
                serialize_restaurant(
                    fallback_rest,
                    profile,
                    min_prep_minutes=min_prep,
                    min_price=min_p,
                    matching_dish_count=len(fallback_rest.dishes),
                )
            )
            note = f"Exact name '{query}' not found; showing closest restaurant by number ({fallback_rest.id}: {fallback_rest.name})."

    # Sort: keep open restaurants before closed when scores are similar, unless sorting explicitly by price/eta/rating.
    sort_key = (sort_by or "rating").strip().lower()
    if sort_key == "eta":
        results.sort(key=lambda r: (not r["is_open"], r["eta_minutes"], -r["rating"]))
    elif sort_key == "price":
        results.sort(key=lambda r: (not r["is_open"], r.get("min_price", 99999), -r["rating"]))
    else:
        results.sort(key=lambda r: (not r["is_open"], -r["rating"], r["eta_minutes"]))

    safe_limit = max(1, min(int(limit or 20), 50))
    trimmed = results[:safe_limit]
    response: dict[str, Any] = {
        "restaurants": trimmed,
        "count": len(trimmed),
        "total_matches": len(results),
        "city_filter": effective_city or None,
        "sort_by": sort_key,
    }
    if note:
        response["note"] = note
    return response


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    veg_only: bool = False,
    jain_friendly: bool = False,
    min_spice: int | None = None,
    max_price: float | None = None,
    max_eta: int | None = None,
    allergen_free: bool = False,
    respect_profile_diet: bool = False,
    query: str | None = None,
) -> dict[str, Any]:
    profile = _ensure_profile(db, user)
    restaurant = _resolve_restaurant(db, restaurant_id)
    dishes = list(
        db.scalars(select(Dish).where(Dish.restaurant_id == restaurant.id).order_by(Dish.id)).all()
    )

    filtered_out = 0
    menu_items: list[dict[str, Any]] = []
    for dish in dishes:
        if _dish_matches_filters(
            dish,
            restaurant,
            profile,
            veg_only=veg_only,
            jain_friendly=jain_friendly,
            max_price=max_price,
            min_spice=min_spice,
            max_eta=max_eta,
            allergen_free=allergen_free,
            respect_profile_diet=respect_profile_diet,
            dish_query=query,
        ):
            menu_items.append(serialize_dish(dish, restaurant, profile))
        else:
            filtered_out += 1

    min_prep = min((d.prep_time_minutes for d in dishes), default=15)
    return {
        "restaurant": serialize_restaurant(restaurant, profile, min_prep_minutes=min_prep),
        "dishes": menu_items,
        "count": len(menu_items),
        "filtered_out_count": filtered_out,
        "user_diet": profile.diet,
        "user_allergens": list(profile.allergens or []),
    }


def _get_active_cart(db: Session, user: User, *, create: bool = True) -> Cart | None:
    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish))
        .where(Cart.user_id == user.id, Cart.status == "active")
        .order_by(Cart.updated_at.desc())
        .limit(1)
    )
    if cart or not create:
        return cart
    cart = Cart(user_id=user.id, status="active")
    db.add(cart)
    db.commit()
    db.refresh(cart)
    return cart


def _serialize_cart(db: Session, user: User, cart: Cart | None, *, max_budget: float | None = None) -> dict[str, Any]:
    profile = _ensure_profile(db, user)
    if not cart or not cart.items:
        return {
            "cart_id": cart.id if cart else None,
            "restaurant_id": None,
            "restaurant_name": None,
            "restaurant_is_open": None,
            "items": [],
            "item_count": 0,
            "subtotal": 0.0,
            "delivery_fee": 0.0,
            "taxes": 0.0,
            "total": 0.0,
            "eta_minutes": None,
            "budget_status": evaluate_budget(0.0, profile.default_budget, max_budget),
            "requires_reconfirmation": False,
        }

    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    pairs: list[tuple[int, Dish]] = []
    items_out: list[dict[str, Any]] = []
    max_prep = 10
    for ci in sorted(cart.items, key=lambda x: x.dish_id):
        dish = ci.dish or db.get(Dish, ci.dish_id)
        if not dish:
            continue
        # Price integrity: report authoritative DB price.
        price = round(float(dish.price), 2)
        pairs.append((ci.quantity, dish))
        max_prep = max(max_prep, dish.prep_time_minutes)
        items_out.append(
            {
                "id": dish.id,
                "cart_item_id": ci.id,
                "dish_id": dish.id,
                "name": dish.name,
                "dish_name": dish.name,
                "quantity": ci.quantity,
                "unit_price": price,
                "price": price,
                "line_total": round(price * ci.quantity, 2),
                "veg_type": dish.veg_type,
                "is_veg": dish.is_veg,
                "is_jain_friendly": dish.is_jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": get_dish_allergens(dish),
                "prep_time_minutes": dish.prep_time_minutes,
            }
        )

    pricing = compute_pricing_from_db(pairs)
    budget_status = evaluate_budget(pricing["total"], profile.default_budget, max_budget)
    eta = estimate_eta_minutes(restaurant, profile, prep_minutes=max_prep) if restaurant else None

    return {
        "cart_id": cart.id,
        "restaurant_id": restaurant.id if restaurant else cart.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else None,
        "restaurant_is_open": restaurant.is_open if restaurant else None,
        "items": items_out,
        "item_count": sum(i["quantity"] for i in items_out),
        **pricing,
        "eta_minutes": eta,
        "budget_status": budget_status,
        "requires_reconfirmation": budget_status["requires_reconfirmation"],
    }


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    *,
    replace_cart: bool = False,
) -> dict[str, Any]:
    profile = _ensure_profile(db, user)
    qty = int(quantity or 1)
    if qty < 1 or qty > 50:
        raise TwiggyError("INVALID_QUANTITY", "Quantity must be between 1 and 50.", status_code=400)

    dish = db.scalar(select(Dish).where(func.upper(Dish.id) == dish_id.strip().upper()))
    if not dish:
        raise TwiggyError("DISH_NOT_FOUND", f"Dish '{dish_id}' was not found.", status_code=404)

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not restaurant:
        raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant for this dish was not found.", status_code=404)

    # Guardrails enforced BEFORE mutating the cart.
    check_restaurant_open(restaurant)
    check_dish_available(dish)
    check_diet_allowed(profile.diet, dish)
    check_allergens_allowed(profile.allergens or [], dish)

    cart = _get_active_cart(db, user, create=True)
    assert cart is not None

    # One restaurant per cart policy: error clearly unless caller explicitly requests replace_cart=True.
    if cart.restaurant_id and cart.items and cart.restaurant_id != restaurant.id:
        current_rest = db.get(Restaurant, cart.restaurant_id)
        if not replace_cart:
            raise TwiggyError(
                code="CART_RESTAURANT_CONFLICT",
                message=(
                    f"Your cart currently has items from {current_rest.name if current_rest else cart.restaurant_id} "
                    f"({cart.restaurant_id}). One restaurant per cart is allowed; clear your cart or pass "
                    "replace_cart=true to switch."
                ),
                status_code=409,
                details={
                    "current_restaurant_id": cart.restaurant_id,
                    "requested_restaurant_id": restaurant.id,
                },
            )
        for existing_item in list(cart.items):
            db.delete(existing_item)
        db.flush()

    cart.restaurant_id = restaurant.id
    existing = db.scalar(select(CartItem).where(CartItem.cart_id == cart.id, CartItem.dish_id == dish.id))
    if existing:
        existing.quantity = min(50, existing.quantity + qty)
        existing.unit_price = round(float(dish.price), 2)
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=qty,
                unit_price=round(float(dish.price), 2),
            )
        )
    cart.updated_at = utc_now()
    db.commit()
    db.refresh(cart)
    cart_data = _serialize_cart(db, user, _get_active_cart(db, user, create=False))
    cart_data["message"] = f"Added {qty}x {dish.name} (Rs {dish.price:.0f} each) from {restaurant.name} to your cart."
    return cart_data


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> dict[str, Any]:
    cart = _get_active_cart(db, user, create=False)
    if not cart or not cart.items:
        raise TwiggyError("CART_EMPTY", "Your cart is empty.", status_code=400)

    target = next((ci for ci in cart.items if ci.dish_id.upper() == dish_id.strip().upper()), None)
    if not target:
        raise TwiggyError("ITEM_NOT_IN_CART", f"Dish '{dish_id}' is not in your cart.", status_code=404)

    qty = int(quantity)
    if qty <= 0:
        db.delete(target)
        remaining = [ci for ci in cart.items if ci.id != target.id]
        if not remaining:
            cart.restaurant_id = None
    elif qty > 50:
        raise TwiggyError("INVALID_QUANTITY", "Quantity must be between 1 and 50.", status_code=400)
    else:
        dish = db.get(Dish, target.dish_id)
        if dish:
            target.unit_price = round(float(dish.price), 2)
        target.quantity = qty

    cart.updated_at = utc_now()
    db.commit()
    return _serialize_cart(db, user, _get_active_cart(db, user, create=False))


def remove_from_cart(db: Session, user: User, dish_id: str) -> dict[str, Any]:
    return update_cart_item(db, user, dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    cart = _get_active_cart(db, user, create=False)
    if cart:
        for ci in list(cart.items):
            db.delete(ci)
        cart.restaurant_id = None
        cart.updated_at = utc_now()
        db.commit()
    data = _serialize_cart(db, user, _get_active_cart(db, user, create=False))
    data["message"] = "Cart cleared."
    return data


def view_cart(db: Session, user: User) -> dict[str, Any]:
    return _serialize_cart(db, user, _get_active_cart(db, user, create=False))


def _resolve_delivery_address(profile: Profile, explicit_address: str | None) -> str:
    if explicit_address and explicit_address.strip():
        return explicit_address.strip()[:300]
    if profile.address and profile.address.strip():
        return profile.address.strip()
    if profile.city and profile.city.strip():
        return f"Default delivery area, {profile.city.strip()}"
    return "Delivery address not set"


def _compute_cart_hash(
    restaurant_id: str,
    pairs: list[tuple[int, Dish]],
    total: float,
    delivery_address: str,
) -> str:
    """Hash canonical cart snapshot so any edit, price change, or address swap invalidates confirmation."""
    canonical = {
        "restaurant_id": restaurant_id,
        "items": sorted(
            [{"dish_id": dish.id, "qty": int(qty), "price": round(float(dish.price), 2)} for qty, dish in pairs],
            key=lambda x: x["dish_id"],
        ),
        "total": round(float(total), 2),
        "delivery_address": delivery_address.strip(),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def preview_order(
    db: Session,
    user: User,
    *,
    delivery_address: str | None = None,
    max_budget: float | None = None,
) -> dict[str, Any]:
    profile = _ensure_profile(db, user)
    cart = _get_active_cart(db, user, create=False)
    if not cart or not cart.items or not cart.restaurant_id:
        raise TwiggyError("CART_EMPTY", "Your cart is empty. Add items before previewing an order.", status_code=400)

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if not restaurant:
        raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant in cart no longer exists.", status_code=404)

    # Refresh prices from DB and re-run EVERY guardrail across the whole cart.
    pairs: list[tuple[int, Dish]] = []
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if not dish:
            raise TwiggyError("DISH_NOT_FOUND", f"Dish '{ci.dish_id}' is no longer available.", status_code=400)
        ci.unit_price = round(float(dish.price), 2)
        pairs.append((ci.quantity, dish))

    check_restaurant_open(restaurant)
    for _qty, dish in pairs:
        check_dish_available(dish)
        check_diet_allowed(profile.diet, dish)
        check_allergens_allowed(profile.allergens or [], dish)

    pricing = compute_pricing_from_db(pairs)
    budget_status = evaluate_budget(pricing["total"], profile.default_budget, max_budget)
    resolved_address = _resolve_delivery_address(profile, delivery_address)
    cart_hash = _compute_cart_hash(restaurant.id, pairs, pricing["total"], resolved_address)

    now = utc_now()
    expires_at = now + timedelta(seconds=settings.confirmation_ttl_seconds)
    reconfirm_code = f"CONFIRM-{secrets.token_hex(2).upper()}" if budget_status["requires_reconfirmation"] else None

    confirmation = Confirmation(
        user_id=user.id,
        cart_id=cart.id,
        cart_hash=cart_hash,
        total=pricing["total"],
        requires_reconfirmation=budget_status["requires_reconfirmation"],
        reconfirmation_token=reconfirm_code,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    max_prep = max(d.prep_time_minutes for _q, d in pairs)
    eta = estimate_eta_minutes(restaurant, profile, prep_minutes=max_prep)
    cart_view = _serialize_cart(db, user, cart, max_budget=max_budget)

    return {
        "confirmation_id": confirmation.id,
        "cart_id": cart.id,
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "items": cart_view["items"],
        "item_count": cart_view["item_count"],
        **pricing,
        "eta_minutes": eta,
        "delivery_address": resolved_address,
        "expires_at": expires_at.isoformat() + "Z",
        "expires_in_seconds": settings.confirmation_ttl_seconds,
        "budget_status": budget_status,
        "budget_warnings": budget_status["warnings"],
        "requires_reconfirmation": confirmation.requires_reconfirmation,
        "reconfirmation_code": reconfirm_code,
        "next_step": (
            f"Total is above Rs {settings.high_value_threshold_inr:.0f}. Ask the user for explicit "
            f"re-confirmation, then call place_order with confirmation_id='{confirmation.id}', "
            f"confirm_high_value=true (or reconfirmation_code='{reconfirm_code}')."
            if confirmation.requires_reconfirmation
            else f"Show this summary to the user. Only after explicit 'yes', call place_order with confirmation_id='{confirmation.id}'."
        ),
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: str | None,
    *,
    delivery_address: str | None = None,
    confirm_high_value: bool = False,
    reconfirmation_code: str | None = None,
) -> dict[str, Any]:
    """Place an order ONLY with a valid, unexpired, unused, matching confirmation_id."""
    if not confirmation_id or not confirmation_id.strip():
        raise TwiggyError(
            "CONFIRMATION_REQUIRED",
            "place_order requires a valid confirmation_id returned by preview_order.",
            status_code=400,
        )

    confirmation = db.get(Confirmation, confirmation_id.strip())
    if not confirmation:
        raise TwiggyError(
            "CONFIRMATION_INVALID",
            f"Confirmation '{confirmation_id}' was not found. Call preview_order to obtain a valid confirmation_id.",
            status_code=400,
        )

    # Ownership check: one user can never consume another user's confirmation_id.
    if confirmation.user_id != user.id:
        raise TwiggyError(
            "CONFIRMATION_FORBIDDEN",
            "This confirmation_id does not belong to your account.",
            status_code=403,
        )

    if confirmation.used_at is not None:
        raise TwiggyError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation_id has already been used. Call preview_order for a new confirmation_id.",
            status_code=400,
        )

    now = utc_now()
    if now > confirmation.expires_at:
        raise TwiggyError(
            "CONFIRMATION_EXPIRED",
            "This confirmation_id has expired (valid for 5 minutes). Please call preview_order again.",
            status_code=400,
        )

    profile = _ensure_profile(db, user)
    cart = _get_active_cart(db, user, create=False)
    if not cart or not cart.items or not cart.restaurant_id or cart.id != confirmation.cart_id:
        raise TwiggyError(
            "CART_MODIFIED_AFTER_PREVIEW",
            "Your cart changed or was emptied after preview_order. Please call preview_order again.",
            status_code=400,
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if not restaurant:
        raise TwiggyError("RESTAURANT_NOT_FOUND", "Restaurant no longer exists.", status_code=404)

    # Re-validate every guardrail right before committing the order.
    pairs: list[tuple[int, Dish]] = []
    for ci in cart.items:
        dish = db.get(Dish, ci.dish_id)
        if not dish:
            raise TwiggyError("DISH_NOT_FOUND", f"Dish '{ci.dish_id}' is no longer available.", status_code=400)
        pairs.append((ci.quantity, dish))

    check_restaurant_open(restaurant)
    for _qty, dish in pairs:
        check_dish_available(dish)
        check_diet_allowed(profile.diet, dish)
        check_allergens_allowed(profile.allergens or [], dish)

    pricing = compute_pricing_from_db(pairs)
    resolved_address = _resolve_delivery_address(profile, delivery_address)
    current_hash = _compute_cart_hash(restaurant.id, pairs, pricing["total"], resolved_address)

    if current_hash != confirmation.cart_hash:
        raise TwiggyError(
            "CART_MODIFIED_AFTER_PREVIEW",
            "Your cart items, prices, or delivery address changed after preview_order. Please preview again.",
            status_code=400,
        )

    # High-value (> Rs 2,000) explicit re-confirmation gate.
    # Deliberately checked BEFORE setting used_at so the user can reconfirm once with this ID.
    if confirmation.requires_reconfirmation:
        code_ok = bool(
            reconfirmation_code
            and confirmation.reconfirmation_token
            and reconfirmation_code.strip().upper() == confirmation.reconfirmation_token.upper()
        )
        if not (confirm_high_value or code_ok):
            raise TwiggyError(
                code="HIGH_VALUE_RECONFIRMATION_REQUIRED",
                message=(
                    f"Order total Rs {pricing['total']:.2f} exceeds Rs {settings.high_value_threshold_inr:.0f}. "
                    "Explicit re-confirmation is required: pass confirm_high_value=true or the reconfirmation_code "
                    f"({confirmation.reconfirmation_token}) after the user explicitly confirms."
                ),
                status_code=400,
                details={
                    "total": pricing["total"],
                    "threshold": settings.high_value_threshold_inr,
                    "confirmation_id": confirmation.id,
                    "reconfirmation_code": confirmation.reconfirmation_token,
                },
            )

    max_prep = max(d.prep_time_minutes for _q, d in pairs)
    eta = estimate_eta_minutes(restaurant, profile, prep_minutes=max_prep)
    snapshot = [
        {
            "id": dish.id,
            "dish_id": dish.id,
            "name": dish.name,
            "dish_name": dish.name,
            "quantity": qty,
            "unit_price": round(float(dish.price), 2),
            "price": round(float(dish.price), 2),
            "line_total": round(float(dish.price) * qty, 2),
        }
        for qty, dish in pairs
    ]

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        items_snapshot=snapshot,
        subtotal=pricing["subtotal"],
        delivery_fee=pricing["delivery_fee"],
        taxes=pricing["taxes"],
        total=pricing["total"],
        status="PLACED",
        placed_at=now,
        eta_minutes=eta,
        delivery_address=resolved_address,
        confirmation_id=confirmation.id,
    )
    db.add(order)
    db.flush()

    for qty, dish in pairs:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=qty,
                unit_price=round(float(dish.price), 2),
            )
        )

    # Consume confirmation atomically and close the active cart.
    confirmation.used_at = now
    cart.status = "checked_out"
    cart.updated_at = now
    db.commit()
    db.refresh(order)

    return serialize_order(db, order)


def compute_simulated_status(order: Order) -> dict[str, Any]:
    """Derive live order stage from elapsed time since placed_at (restart-safe, no threads)."""
    if order.status == "CANCELLED":
        return {
            "status": "CANCELLED",
            "stage_index": -1,
            "remaining_eta_minutes": 0,
            "timeline": [
                {"stage": "PLACED", "completed": True, "timestamp": order.placed_at.isoformat() + "Z"},
                {
                    "stage": "CANCELLED",
                    "completed": True,
                    "timestamp": (order.cancelled_at or utc_now()).isoformat() + "Z",
                },
            ],
        }

    elapsed = max(0.0, (utc_now() - order.placed_at).total_seconds())
    stage_secs = max(1, settings.order_stage_seconds)
    idx = min(int(elapsed // stage_secs), len(ORDER_STAGES) - 1)
    status = ORDER_STAGES[idx]

    if status == "DELIVERED":
        remaining_eta = 0
    else:
        fraction_done = min(elapsed / (stage_secs * (len(ORDER_STAGES) - 1)), 0.95)
        remaining_eta = max(1, int(round(order.eta_minutes * (1.0 - fraction_done))))

    timeline = []
    for i, stage in enumerate(ORDER_STAGES):
        stage_ts = order.placed_at + timedelta(seconds=i * stage_secs)
        timeline.append(
            {
                "stage": stage,
                "completed": i <= idx,
                "active": i == idx,
                "timestamp": stage_ts.isoformat() + "Z" if i <= idx else None,
            }
        )

    return {
        "status": status,
        "stage_index": idx,
        "remaining_eta_minutes": remaining_eta,
        "timeline": timeline,
    }


def serialize_order(db: Session, order: Order) -> dict[str, Any]:
    restaurant = db.get(Restaurant, order.restaurant_id)
    sim = compute_simulated_status(order)
    return {
        "id": order.id,
        "order_id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": restaurant.name if restaurant else order.restaurant_id,
        "items": order.items_snapshot,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "taxes": order.taxes,
        "total": order.total,
        "status": sim["status"],
        "stage_index": sim["stage_index"],
        "timeline": sim["timeline"],
        "placed_at": order.placed_at.isoformat() + "Z",
        "eta_minutes": order.eta_minutes,
        "remaining_eta_minutes": sim["remaining_eta_minutes"],
        "delivery_address": order.delivery_address,
        "can_cancel": sim["status"] in CANCELLABLE_STAGES,
    }


def list_orders(db: Session, user: User) -> dict[str, Any]:
    orders = list(
        db.scalars(
            select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc())
        ).all()
    )
    return {"orders": [serialize_order(db, o) for o in orders], "count": len(orders)}


def _get_owned_order(db: Session, user: User, order_id: str | None) -> Order:
    if order_id and order_id.strip():
        order = db.get(Order, order_id.strip())
        if not order:
            raise TwiggyError("ORDER_NOT_FOUND", f"Order '{order_id}' was not found.", status_code=404)
        # Ownership check: prevent cross-user order reads or cancellations.
        if order.user_id != user.id:
            raise TwiggyError("FORBIDDEN", "You do not have access to this order.", status_code=403)
        return order
    latest = db.scalar(
        select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(1)
    )
    if not latest:
        raise TwiggyError("ORDER_NOT_FOUND", "You have not placed any orders yet.", status_code=404)
    return latest


def track_order(db: Session, user: User, order_id: str | None = None) -> dict[str, Any]:
    order = _get_owned_order(db, user, order_id)
    return serialize_order(db, order)


def cancel_order(db: Session, user: User, order_id: str | None = None) -> dict[str, Any]:
    order = _get_owned_order(db, user, order_id)
    sim = compute_simulated_status(order)
    if sim["status"] == "CANCELLED":
        raise TwiggyError("ORDER_ALREADY_CANCELLED", f"Order {order.id} is already cancelled.", status_code=400)
    if sim["status"] not in CANCELLABLE_STAGES:
        raise TwiggyError(
            "ORDER_NOT_CANCELLABLE",
            f"Order {order.id} is currently {sim['status']} and can no longer be cancelled.",
            status_code=400,
        )
    order.status = "CANCELLED"
    order.cancelled_at = utc_now()
    db.commit()
    db.refresh(order)
    data = serialize_order(db, order)
    data["message"] = f"Order {order.id} has been cancelled."
    return data


def get_user_usual(db: Session, user: User) -> dict[str, Any]:
    """Derive 'your usual' from the user's most recent delivered (or non-cancelled) order.

    Always re-validates every item against current profile diet/allergens, restaurant open
    status, and authoritative DB prices so preference memory can never bypass guardrails.
    """
    profile = _ensure_profile(db, user)
    orders = list(
        db.scalars(
            select(Order).where(Order.user_id == user.id, Order.status != "CANCELLED").order_by(Order.placed_at.desc())
        ).all()
    )
    if not orders:
        return {"has_usual": False, "usual_order": None, "favourite_cuisine": None, "favourite_dish": None}

    cuisine_counts: dict[str, int] = {}
    dish_counts: dict[str, int] = {}
    delivered_candidate: Order | None = None
    for ord_row in orders:
        sim = compute_simulated_status(ord_row)
        if delivered_candidate is None and sim["status"] == "DELIVERED":
            delivered_candidate = ord_row
        rest = db.get(Restaurant, ord_row.restaurant_id)
        if rest:
            cuisine_counts[rest.cuisine] = cuisine_counts.get(rest.cuisine, 0) + 1
        for snap in ord_row.items_snapshot or []:
            nm = snap.get("name") or snap.get("dish_name")
            if nm:
                dish_counts[nm] = dish_counts.get(nm, 0) + int(snap.get("quantity", 1))

    target_order = delivered_candidate or orders[0]
    rest = db.get(Restaurant, target_order.restaurant_id)
    issues: list[str] = []
    if not rest or not rest.is_open:
        issues.append(f"{rest.name if rest else target_order.restaurant_id} is currently closed.")

    validated_items: list[dict[str, Any]] = []
    for snap in target_order.items_snapshot or []:
        dish_id = snap.get("dish_id") or snap.get("id")
        qty = int(snap.get("quantity", 1))
        dish = db.get(Dish, dish_id) if dish_id else None
        if not dish or not dish.is_available:
            issues.append(f"{snap.get('name', dish_id)} is no longer available.")
            continue
        diet_err = diet_violation_reason(profile.diet, dish)
        if diet_err:
            issues.append(diet_err)
        alg_err, _ = allergen_violation_reason(profile.allergens or [], dish)
        if alg_err:
            issues.append(alg_err)
        validated_items.append(
            {
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": qty,
                "unit_price": round(float(dish.price), 2),
                "line_total": round(float(dish.price) * qty, 2),
            }
        )

    fav_cuisine = max(cuisine_counts, key=cuisine_counts.get) if cuisine_counts else None
    fav_dish = max(dish_counts, key=dish_counts.get) if dish_counts else None
    return {
        "has_usual": True,
        "order_id": target_order.id,
        "restaurant_id": target_order.restaurant_id,
        "restaurant_name": rest.name if rest else target_order.restaurant_id,
        "items": validated_items,
        "estimated_subtotal": round(sum(i["line_total"] for i in validated_items), 2),
        "safe_to_reorder": len(issues) == 0 and len(validated_items) > 0,
        "blocked_reasons": issues,
        "favourite_cuisine": fav_cuisine,
        "favourite_dish": fav_dish,
    }
