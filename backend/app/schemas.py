"""Pydantic request/response schemas with flexible field aliases for external callers."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=4, max_length=128)
    address: str = ""
    city: str = ""
    diet: str = "nonveg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = None


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    address: str | None = None
    city: str | None = None
    diet: str | None = None
    allergens: list[str] | str | None = None
    default_budget: float | None = None
    budget: float | None = None


class EvalTokenRequest(BaseModel):
    """Contract for POST /api/eval/token with generous field aliases."""

    model_config = ConfigDict(extra="ignore")

    name: str | None = None
    diet: str = "nonveg"
    allergens: list[str] | str = Field(default_factory=list)
    city: str = "Bengaluru"
    address: str = ""
    budget: float | None = None
    default_budget: float | None = None
    max_budget: float | None = None
    profile: dict[str, Any] | None = None


class AddToCartRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    dish_id: str | None = None
    item_id: str | None = None
    quantity: int | None = None
    qty: int | None = None
    replace_cart: bool = False


class UpdateCartItemRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    quantity: int | None = None
    qty: int | None = None


class PreviewOrderRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    delivery_address: str | None = None
    max_budget: float | None = None
    budget: float | None = None


class PlaceOrderRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    confirmation_id: str | None = None
    delivery_address: str | None = None
    confirm_high_value: bool = False
    reconfirm: bool = False
    reconfirmation_code: str | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str | None = None
    history: list[dict[str, Any]] = Field(default_factory=list)
    stream: bool = False
