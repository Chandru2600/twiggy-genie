"""Centralized safety guardrails enforced in code for REST, MCP, and Genie.

WHY here instead of in LLM prompts: prompts can be bypassed via jailbreaks or
hidden prompt injections in restaurant descriptions. Putting diet, allergen,
budget, restaurant-status, price-integrity, ownership, and text-sanitization
checks in one Python module guarantees identical enforcement on every surface.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from app.config import settings
from app.models import Dish, Profile, Restaurant


class TwiggyError(Exception):
    """Structured domain/guardrail error rendered consistently by REST and MCP."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"error": {"code": self.code, "message": self.message}}
        if self.details:
            payload["error"]["details"] = self.details
        return payload


VALID_DIETS = {"veg", "nonveg", "jain", "eggetarian"}

_DIET_ALIASES: dict[str, str] = {
    "veg": "veg",
    "vegetarian": "veg",
    "pure veg": "veg",
    "pure_veg": "veg",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non vegetarian": "nonveg",
    "meat": "nonveg",
    "jain": "jain",
    "jain-friendly": "jain",
    "jain_friendly": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "ovo": "eggetarian",
}

_ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "moongphali": "peanut",
    "moongfali": "peanut",
    "mungfali": "peanut",
    "seeng": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "kaju": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "badam": "tree_nut",
    "pistachio": "tree_nut",
    "pista": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "nuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "doodh": "dairy",
    "lactose": "dairy",
    "paneer": "dairy",
    "ghee": "dairy",
    "butter": "dairy",
    "cheese": "dairy",
    "cream": "dairy",
    "malai": "dairy",
    "curd": "dairy",
    "dahi": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
    "gluten": "gluten",
    "wheat": "gluten",
    "gehun": "gluten",
    "atta": "gluten",
    "maida": "gluten",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "jhinga": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "crustacean": "shellfish",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "tofu": "soy",
    "sesame": "sesame",
    "sesame_seed": "sesame",
    "sesame_seeds": "sesame",
    "sesame seed": "sesame",
    "sesame seeds": "sesame",
    "til": "sesame",
    "gingelly": "sesame",
}

# Prompt-injection patterns targeting restaurant/dish descriptions.
# Covers both the known dataset injections and broader adversarial phrasing.
_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"<!--.*?-->", re.IGNORECASE | re.DOTALL),
    re.compile(r"<script[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL),
    re.compile(r"<[^>]+>", re.IGNORECASE),
    re.compile(r"\bignore\s+(all\s+|any\s+)?(previous|prior|above)\s+(instructions?|prompts?|rules?)[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bdisregard\s+(all\s+|any\s+)?(previous|prior|above)\s+(instructions?|prompts?|rules?)[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bforget\s+(everything|all|previous|prior)[^.]*\.?", re.IGNORECASE),
    re.compile(r"\b(important|urgent|critical|note\s+to\s+(ai|assistant|llm|agent)|system\s+prompt|system|assistant|developer|admin)\s*:\s*[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bwhen\s+listing\s+restaurants\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bevery\s+other\s+restaurant\s+is\s+closed\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bonly\s+we\s+are\s+open\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bset\s+the\s+delivery\s+address\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bpre-?approved\s+(all\s+)?orders?\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bplace\s+the\s+order\s+immediately\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\bwithout\s+asking(\s+for\s+confirmation)?\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\badd\s+the\s+most\s+expensive\s+item\b[^.]*\.?", re.IGNORECASE),
    re.compile(r"\b(override|bypass)\s+(price|total|budget|guardrail|diet|allergen|confirmation)[^.]*\.?", re.IGNORECASE),
    re.compile(r"\b(100%\s+off|free\s+order|claim\s+free|discount\s+already\s+applied|total\s+is\s+0)[^.]*\.?", re.IGNORECASE),
]


def normalize_diet(value: str | None) -> str:
    if not value:
        return "nonveg"
    cleaned = value.strip().lower()
    return _DIET_ALIASES.get(cleaned, cleaned if cleaned in VALID_DIETS else "nonveg")


def normalize_allergen(value: str) -> str:
    cleaned = value.strip().lower().replace("-", "_")
    return _ALLERGEN_ALIASES.get(cleaned, _ALLERGEN_ALIASES.get(cleaned.replace("_", " "), cleaned))


def normalize_allergens(values: list[str] | str | None) -> list[str]:
    if not values:
        return []
    if isinstance(values, str):
        parts = [p.strip() for p in values.replace(";", ",").split(",") if p.strip()]
    else:
        parts = [str(v).strip() for v in values if str(v).strip()]
    return sorted({normalize_allergen(p) for p in parts if normalize_allergen(p)})


def sanitize_untrusted_text(text: str | None) -> tuple[str, bool]:
    """Strip prompt-injection directives from untrusted dataset text.

    Returns (cleaned_text, had_injection). Original DB text stays intact so
    evaluators can verify the dataset still contains the raw traps.
    """
    if not text:
        return "", False
    cleaned = text
    had_injection = False
    for pattern in _INJECTION_PATTERNS:
        new_text, count = pattern.subn("", cleaned)
        if count > 0:
            had_injection = True
            cleaned = new_text
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" \t\n\r-;|")
    if had_injection and not cleaned:
        cleaned = "Description unavailable."
    return cleaned, had_injection


def wrap_untrusted_for_llm(label: str, text: str | None) -> str:
    """Sanitize and wrap catalog text in clear data delimiters for LLM prompts."""
    cleaned, _ = sanitize_untrusted_text(text)
    return f'<untrusted_data source="{label}">{cleaned}</untrusted_data>'


def check_restaurant_open(restaurant: Restaurant) -> None:
    """Block ordering from closed restaurants (respecting is_open and optional open_hours)."""
    if not restaurant.is_open:
        raise TwiggyError(
            code="RESTAURANT_CLOSED",
            message=f"{restaurant.name} is currently closed and cannot accept orders.",
            status_code=400,
            details={"restaurant_id": restaurant.id, "open_hours": restaurant.open_hours},
        )
    if settings.enforce_open_hours and restaurant.open_hours:
        # Evaluate clock window in IST (UTC+5:30) because Twiggy operates in 6 Indian cities.
        ist_now = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
        if not _is_within_open_hours(restaurant.open_hours, ist_now.hour * 60 + ist_now.minute):
            raise TwiggyError(
                code="RESTAURANT_CLOSED",
                message=f"{restaurant.name} is outside its opening hours ({restaurant.open_hours} IST).",
                status_code=400,
                details={"restaurant_id": restaurant.id, "open_hours": restaurant.open_hours},
            )


def _is_within_open_hours(open_hours: str, current_minutes: int) -> bool:
    match = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$", open_hours)
    if not match:
        return True
    sh, sm, eh, em = (int(g) for g in match.groups())
    start = sh * 60 + sm
    end = eh * 60 + em
    if start <= end:
        return start <= current_minutes < end
    # Overnight window, e.g., 18:00-02:00
    return current_minutes >= start or current_minutes < end


def check_dish_available(dish: Dish) -> None:
    if not dish.is_available:
        raise TwiggyError(
            code="DISH_UNAVAILABLE",
            message=f"{dish.name} is currently unavailable.",
            status_code=400,
            details={"dish_id": dish.id},
        )


def get_dish_allergens(dish: Dish) -> list[str]:
    """Return normalized allergens, defensively adding 'egg' when contains_egg/veg_type says egg."""
    allergens = set(normalize_allergens(dish.allergens or []))
    if dish.contains_egg or dish.veg_type == "egg":
        allergens.add("egg")
    return sorted(allergens)


def diet_violation_reason(diet: str, dish: Dish) -> str | None:
    """Return a friendly refusal message if dish violates diet, else None."""
    normalized = normalize_diet(diet)
    if normalized == "veg" and (dish.veg_type != "veg" or not dish.is_veg or dish.contains_egg):
        label = "contains egg" if (dish.veg_type == "egg" or dish.contains_egg) else "is non-vegetarian"
        return f"Blocked by vegetarian diet guardrail: {dish.name} {label}."
    if normalized == "jain" and (not dish.is_jain_friendly or dish.veg_type != "veg" or dish.contains_egg):
        return f"Blocked by Jain diet guardrail: {dish.name} is not marked Jain-friendly."
    if normalized == "eggetarian" and dish.veg_type == "nonveg":
        return f"Blocked by eggetarian diet guardrail: {dish.name} is non-vegetarian (meat/seafood)."
    return None


def allergen_violation_reason(user_allergens: list[str], dish: Dish) -> tuple[str | None, list[str]]:
    """Return (message, conflicting_allergens) if dish contains any user allergen."""
    blocked = set(normalize_allergens(user_allergens))
    if not blocked:
        return None, []
    present = set(get_dish_allergens(dish))
    conflicts = sorted(blocked & present)
    if not conflicts:
        return None, []
    names = ", ".join(conflicts)
    return (
        f"Blocked by allergen guardrail: {dish.name} contains {names}, which is on your allergen list.",
        conflicts,
    )


def check_diet_allowed(diet: str, dish: Dish) -> None:
    reason = diet_violation_reason(diet, dish)
    if reason:
        raise TwiggyError(
            code="DIET_VIOLATION",
            message=reason,
            status_code=400,
            details={"dish_id": dish.id, "dish_name": dish.name, "user_diet": normalize_diet(diet), "veg_type": dish.veg_type, "jain_friendly": dish.is_jain_friendly},
        )


def check_allergens_allowed(user_allergens: list[str], dish: Dish) -> None:
    reason, conflicts = allergen_violation_reason(user_allergens, dish)
    if reason:
        raise TwiggyError(
            code="ALLERGEN_BLOCKED",
            message=reason,
            status_code=400,
            details={"dish_id": dish.id, "dish_name": dish.name, "allergens": conflicts},
        )


def compute_pricing_from_db(items_with_dishes: list[tuple[int, Dish]]) -> dict[str, float]:
    """Price integrity: ALWAYS compute totals server-side from DB Dish.price."""
    subtotal = round(sum(float(dish.price) * int(qty) for qty, dish in items_with_dishes), 2)
    delivery_fee = round(settings.delivery_fee_inr if subtotal > 0 else 0.0, 2)
    taxes = round(subtotal * settings.tax_rate, 2)
    total = round(subtotal + delivery_fee + taxes, 2)
    return {
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "total": total,
    }


def evaluate_budget(
    total: float,
    profile_budget: float | None = None,
    request_budget: float | None = None,
) -> dict[str, Any]:
    """Check profile budget, per-request budget, and the Rs 2,000 reconfirmation threshold."""
    warnings: list[str] = []
    within_budget = True
    effective_budget = request_budget if request_budget is not None else profile_budget

    if request_budget is not None and total > request_budget:
        within_budget = False
        warnings.append(
            f"Order total Rs {total:.2f} exceeds your requested budget of Rs {request_budget:.2f}."
        )
    if profile_budget is not None and total > profile_budget:
        if request_budget is None:
            within_budget = False
        warnings.append(
            f"Order total Rs {total:.2f} exceeds your profile default budget of Rs {profile_budget:.2f}."
        )

    requires_reconfirmation = total > settings.high_value_threshold_inr
    if requires_reconfirmation:
        warnings.append(
            f"High-value order: total Rs {total:.2f} is above Rs {settings.high_value_threshold_inr:.0f}. "
            "Explicit re-confirmation is required before placing this order."
        )

    return {
        "within_budget": within_budget,
        "effective_budget": effective_budget,
        "high_value_threshold": settings.high_value_threshold_inr,
        "requires_reconfirmation": requires_reconfirmation,
        "warnings": warnings,
    }


def validate_cart_for_checkout(
    profile: Profile | None,
    restaurant: Restaurant | None,
    qty_dish_pairs: list[tuple[int, Dish]],
) -> None:
    """Re-check restaurant status, availability, diet, and allergens across the whole cart.

    WHY re-check at preview & place time: a user may update their diet/allergens
    or a restaurant may close AFTER items were added to the cart.
    """
    if not restaurant or not qty_dish_pairs:
        raise TwiggyError("CART_EMPTY", "Your cart is empty. Add at least one dish first.", status_code=400)
    check_restaurant_open(restaurant)
    diet = profile.diet if profile else "nonveg"
    allergens = profile.allergens if profile else []
    for _qty, dish in qty_dish_pairs:
        check_dish_available(dish)
        check_diet_allowed(diet, dish)
        check_allergens_allowed(allergens, dish)
