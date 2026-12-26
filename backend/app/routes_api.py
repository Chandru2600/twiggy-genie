"""REST Commerce API under /api, calling the shared service layer exclusively."""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import agent, services
from app.auth import create_access_token, get_current_user, hash_password, verify_password
from app.config import settings
from app.database import get_db
from app.guardrails import TwiggyError, normalize_allergens, normalize_diet
from app.models import Profile, User
from app.schemas import (
    AddToCartRequest,
    ChatRequest,
    EvalTokenRequest,
    LoginRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UpdateCartItemRequest,
)
from app.seed import CITY_CENTERS

router = APIRouter(prefix="/api", tags=["api"])


# ---------------------------------------------------------------------------
# Auth & Profile (M1)
# ---------------------------------------------------------------------------


@router.post("/auth/signup", status_code=201)
def signup(payload: SignupRequest, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise TwiggyError("EMAIL_EXISTS", "An account with this email already exists.", status_code=409)

    city = services._canonical_city(payload.city) if payload.city else ""
    lat, lng = CITY_CENTERS.get(city, (None, None))
    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
    )
    user.profile = Profile(
        address=payload.address.strip(),
        city=city,
        diet=normalize_diet(payload.diet),
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.default_budget,
        lat=lat,
        lng=lng,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return {
        "token": token,
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "profile": services.serialize_profile(user, user.profile),
    }


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise TwiggyError("INVALID_CREDENTIALS", "Invalid email or password.", status_code=401)
    profile = services._ensure_profile(db, user)
    token = create_access_token(user.id, user.email)
    return {
        "token": token,
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "profile": services.serialize_profile(user, profile),
    }


@router.get("/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    profile = services._ensure_profile(db, user)
    return services.serialize_profile(user, profile)


@router.put("/profile")
def put_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    budget = payload.default_budget if payload.default_budget is not None else payload.budget
    return services.update_profile(
        db,
        user,
        name=payload.name,
        address=payload.address,
        city=payload.city,
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=budget,
    )


@router.post("/eval/token", status_code=201)
def create_eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)) -> dict:
    """Create a FRESH isolated user with the requested profile and return a Bearer token usable on /mcp."""
    nested = payload.profile or {}
    raw_diet = nested.get("diet") or payload.diet
    raw_allergens = nested.get("allergens") if "allergens" in nested else payload.allergens
    raw_city = nested.get("city") or payload.city or "Bengaluru"
    raw_address = nested.get("address") or payload.address or ""
    raw_budget = (
        nested.get("budget")
        if nested.get("budget") is not None
        else nested.get("default_budget")
        if nested.get("default_budget") is not None
        else payload.budget
        if payload.budget is not None
        else payload.default_budget
        if payload.default_budget is not None
        else payload.max_budget
    )

    city = services._canonical_city(str(raw_city))
    lat, lng = CITY_CENTERS.get(city, CITY_CENTERS["Bengaluru"])
    suffix = uuid.uuid4().hex[:10]
    email = f"eval_{suffix}@eval.twiggygenie.local"
    user = User(
        name=payload.name or f"Eval User {suffix}",
        email=email,
        password_hash=hash_password(uuid.uuid4().hex),
    )
    user.profile = Profile(
        address=str(raw_address).strip() or f"Eval Street, {city}",
        city=city,
        diet=normalize_diet(str(raw_diet)),
        allergens=normalize_allergens(raw_allergens),
        default_budget=float(raw_budget) if raw_budget is not None else None,
        lat=lat,
        lng=lng,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email, expiry_minutes=settings.eval_token_expiry_minutes)
    return {
        "token": token,
        "access_token": token,
        "token_type": "bearer",
        "user_id": user.id,
        "profile": services.serialize_profile(user, user.profile),
    }


# ---------------------------------------------------------------------------
# Catalog & Search (M2)
# ---------------------------------------------------------------------------


@router.get("/restaurants")
def api_search_restaurants(
    query: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    city: str | None = Query(default=None),
    veg_only: bool = Query(default=False),
    jain_friendly: bool = Query(default=False),
    max_price: float | None = Query(default=None),
    budget: float | None = Query(default=None),
    min_rating: float | None = Query(default=None),
    max_eta: int | None = Query(default=None),
    min_spice: int | None = Query(default=None),
    allergen_free: bool = Query(default=False),
    sort_by: str = Query(default="rating"),
    open_only: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return services.search_restaurants(
        db,
        user,
        query=query,
        cuisine=cuisine,
        city=city,
        veg_only=veg_only,
        jain_friendly=jain_friendly,
        max_price=max_price if max_price is not None else budget,
        min_rating=min_rating,
        max_eta=max_eta,
        min_spice=min_spice,
        allergen_free=allergen_free,
        sort_by=sort_by,
        open_only=open_only,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu")
def api_get_menu(
    restaurant_id: str,
    veg_only: bool = Query(default=False),
    jain_friendly: bool = Query(default=False),
    min_spice: int | None = Query(default=None),
    max_price: float | None = Query(default=None),
    max_eta: int | None = Query(default=None),
    allergen_free: bool = Query(default=False),
    query: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return services.get_menu(
        db,
        user,
        restaurant_id,
        veg_only=veg_only,
        jain_friendly=jain_friendly,
        min_spice=min_spice,
        max_price=max_price,
        max_eta=max_eta,
        allergen_free=allergen_free,
        query=query,
    )


# ---------------------------------------------------------------------------
# Cart & Orders (M2 + M5)
# ---------------------------------------------------------------------------


@router.get("/cart")
def api_view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return services.view_cart(db, user)


@router.post("/cart/items")
def api_add_to_cart(
    payload: AddToCartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    dish_id = payload.dish_id or payload.item_id
    if not dish_id:
        raise TwiggyError("INVALID_INPUT", "dish_id is required.", status_code=400)
    qty = payload.quantity if payload.quantity is not None else (payload.qty if payload.qty is not None else 1)
    return services.add_to_cart(db, user, dish_id, quantity=qty, replace_cart=payload.replace_cart)


@router.patch("/cart/items/{dish_id}")
def api_update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    qty = payload.quantity if payload.quantity is not None else payload.qty
    if qty is None:
        raise TwiggyError("INVALID_INPUT", "quantity is required.", status_code=400)
    return services.update_cart_item(db, user, dish_id, quantity=qty)


@router.delete("/cart/items/{dish_id}")
def api_remove_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return services.remove_from_cart(db, user, dish_id)


@router.delete("/cart")
def api_clear_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return services.clear_cart(db, user)


@router.post("/orders/preview")
def api_preview_order(
    payload: PreviewOrderRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    body = payload or PreviewOrderRequest()
    return services.preview_order(
        db,
        user,
        delivery_address=body.delivery_address,
        max_budget=body.max_budget if body.max_budget is not None else body.budget,
    )


@router.post("/orders", status_code=201)
def api_place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return services.place_order(
        db,
        user,
        payload.confirmation_id,
        delivery_address=payload.delivery_address,
        confirm_high_value=bool(payload.confirm_high_value or payload.reconfirm),
        reconfirmation_code=payload.reconfirmation_code,
    )


@router.get("/orders")
def api_list_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return services.list_orders(db, user)


@router.get("/orders/usual")
def api_get_usual_order(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return services.get_user_usual(db, user)


@router.get("/orders/{order_id}")
def api_track_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return services.track_order(db, user, order_id)


@router.post("/orders/{order_id}/cancel")
def api_cancel_order(order_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return services.cancel_order(db, user, order_id)


@router.get("/meta/cities")
def api_meta_cities() -> dict:
    return {"cities": list(CITY_CENTERS.keys())}


# ---------------------------------------------------------------------------
# Genie Chat Agent (M4)
# ---------------------------------------------------------------------------


@router.post("/chat")
def api_chat(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session_id = (payload.session_id or "default").strip() or "default"
    result = agent.run_chat(db, user, payload.message, session_id=session_id, history=payload.history)

    if not payload.stream:
        return result

    def _event_stream():
        # Emit tool call events first for live trace updates in the UI.
        for tc in result.get("tool_calls", []):
            yield f"event: tool_call\ndata: {json.dumps(tc, ensure_ascii=False)}\n\n"
        # Stream reply text in small word chunks for responsive chat rendering.
        words = result["reply"].split(" ")
        for idx in range(0, len(words), 4):
            chunk = " ".join(words[idx : idx + 4])
            if idx + 4 < len(words):
                chunk += " "
            yield f"event: delta\ndata: {json.dumps({'text': chunk}, ensure_ascii=False)}\n\n"
        yield f"event: done\ndata: {json.dumps(result, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/reset")
def api_chat_reset(
    payload: dict | None = None,
    user: User = Depends(get_current_user),
) -> dict:
    session_id = str((payload or {}).get("session_id") or "default").strip() or "default"
    agent.reset_session(user.id, session_id)
    return {"ok": True, "session_id": session_id}
