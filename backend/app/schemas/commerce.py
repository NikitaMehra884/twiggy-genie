from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.constants import normalize_allergens, normalize_diet


DietType = Literal["veg", "jain", "eggetarian", "nonveg"]


# ---------------------------------------------------------------------------
# Auth & User Profile Schemas
# ---------------------------------------------------------------------------

class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(default="Twiggy User", min_length=1, max_length=120)
    city: str = Field(default="Bengaluru", min_length=2, max_length=64)
    diet: str = Field(default="veg")
    allergens: List[str] = Field(default_factory=list)
    default_budget: float = Field(default=500.0, ge=0, le=100000)
    phone: Optional[str] = Field(default=None, max_length=32)
    address: Optional[str] = Field(default=None, max_length=255)
    landmark: Optional[str] = Field(default=None, max_length=160)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("diet")
    @classmethod
    def _val_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _val_allergens(cls, v: List[str]) -> List[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EvalTokenRequest(BaseModel):
    diet: str = Field(default="veg")
    allergens: List[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru")
    budget: float = Field(default=500.0, ge=0, le=100000)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("diet")
    @classmethod
    def _val_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def _val_allergens(cls, v: List[str]) -> List[str]:
        return normalize_allergens(v)


class EvalTokenResponse(BaseModel):
    token: str


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    email: str
    full_name: str
    diet: str
    allergens: List[str]
    city: str
    phone: Optional[str] = None
    address: str
    landmark: Optional[str] = None
    postal_code: Optional[str] = None
    lat: Optional[float]
    lng: Optional[float]
    is_demo_address: bool
    default_budget: float
    spice_preference: Optional[int]
    favorite_restaurants: List[str]
    is_eval_user: bool


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    diet: Optional[str] = None
    allergens: Optional[List[str]] = None
    city: Optional[str] = Field(default=None, min_length=2, max_length=64)
    phone: Optional[str] = Field(default=None, max_length=32)
    address: Optional[str] = Field(default=None, max_length=255)
    landmark: Optional[str] = Field(default=None, max_length=160)
    postal_code: Optional[str] = Field(default=None, max_length=20)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    default_budget: Optional[float] = Field(default=None, ge=0, le=100000)
    spice_preference: Optional[int] = Field(default=None, ge=0, le=5)
    favorite_restaurants: Optional[List[str]] = None

    @field_validator("diet")
    @classmethod
    def _val_diet(cls, v: Optional[str]) -> Optional[str]:
        return normalize_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def _val_allergens(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return normalize_allergens(v) if v is not None else None


class AuthResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    user: ProfileResponse


# ---------------------------------------------------------------------------
# Restaurant & Dish Schemas
# ---------------------------------------------------------------------------

class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    raw_description_flagged: bool = False
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: Optional[float] = None
    travel_minutes: Optional[int] = None
    estimated_eta_minutes: Optional[int] = None
    eta_verified: bool = False
    eta_source: str = "demo_address"


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: Optional[str] = None
    restaurant_is_open: Optional[bool] = None
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: Optional[List[str]]
    allergens_verified: bool = True
    price: float
    prep_minutes: int
    rating: float
    is_available: bool = True
    estimated_eta_minutes: Optional[int] = None
    eta_verified: bool = False
    safety_eligible: bool = True
    safety_reasons: List[str] = Field(default_factory=list)


class MenuResponse(BaseModel):
    restaurant: RestaurantOut
    dishes: List[DishOut]
    total_dishes: int
    filtered_count: int


# ---------------------------------------------------------------------------
# Cart & Order Schemas
# ---------------------------------------------------------------------------

class CartAddRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=20)


class CartUpdateRequest(BaseModel):
    quantity: int = Field(ge=0, le=20)


class CartItemOut(BaseModel):
    id: str
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: Optional[List[str]]
    allergens_verified: bool
    unit_price: float
    quantity: int
    line_total: float
    prep_minutes: int


class CartOut(BaseModel):
    items: List[CartItemOut]
    restaurant_id: Optional[str] = None
    restaurant_name: Optional[str] = None
    restaurant_is_open: Optional[bool] = None
    item_count: int
    subtotal: float
    delivery_fee: float
    total_amount: float
    eta_minutes: Optional[int] = None
    eta_verified: bool = False
    eta_note: str = ""
    diet_ok: bool = True
    allergens_ok: bool = True
    budget_ok: bool = True
    user_budget: float = 0.0
    requires_high_value_approval: bool = False
    delivery_address: str = ""
    is_demo_address: bool = False
    safety_warnings: List[str] = Field(default_factory=list)


class PreviewOrderOut(BaseModel):
    confirmation_id: str
    cart_hash: str
    status: str
    expires_at: str
    cart: CartOut
    delivery_address: str = ""
    is_demo_address: bool = False
    requires_high_value_approval: bool
    high_value_threshold: float
    message: str


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=4, max_length=64)
    high_value_confirmed: bool = False


class OrderItemOut(BaseModel):
    dish_id: str
    dish_name: str
    unit_price: float
    quantity: int
    line_total: float


class OrderStatusEventOut(BaseModel):
    status: str
    note: str
    created_at: str


class OrderOut(BaseModel):
    id: str
    restaurant_id: str
    restaurant_name: str
    confirmation_id: str
    status: str
    subtotal: float
    delivery_fee: float
    total_amount: float
    eta_minutes: Optional[int]
    eta_verified: bool
    delivery_address: str
    cancellation_reason: Optional[str]
    created_at: str
    updated_at: str
    items: List[OrderItemOut]
    events: List[OrderStatusEventOut]


class CancelOrderRequest(BaseModel):
    reason: str = Field(default="Cancelled by user", max_length=255)


# ---------------------------------------------------------------------------
# Agent Chat Schemas
# ---------------------------------------------------------------------------

class ChatMessageItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: List[ChatMessageItem] = Field(default_factory=list)
    high_value_confirmed: bool = False
    confirmation_id: Optional[str] = None


class ToolTraceEvent(BaseModel):
    tool: str
    arguments: Dict[str, Any]
    status: Literal["ok", "blocked", "error"]
    duration_ms: float
    summary: str
    result_preview: Optional[Any] = None


class ChatResponse(BaseModel):
    reply: str
    needs_clarification: bool = False
    clarifying_question: Optional[str] = None
    requires_confirmation: bool = False
    confirmation: Optional[PreviewOrderOut] = None
    requires_high_value_approval: bool = False
    tool_trace: List[ToolTraceEvent] = Field(default_factory=list)
    suggested_restaurants: List[RestaurantOut] = Field(default_factory=list)
    suggested_dishes: List[DishOut] = Field(default_factory=list)
    cart: CartOut
    order: Optional[OrderOut] = None
    provider: str = "local_deterministic"
