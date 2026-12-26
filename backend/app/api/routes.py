from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agent.genie import run_agent_turn
from app.api.deps import get_current_user, get_optional_user
from app.core.config import get_settings
from app.core.constants import get_demo_coordinates, normalize_allergens, normalize_diet
from app.core.database import get_db
from app.core.rate_limit import rate_limit_auth, rate_limit_chat
from app.core.security import create_access_token, hash_password, verify_password
from app.models import (
    Cart,
    Dish,
    EvaluationRun,
    Restaurant,
    User,
    UserPreference,
    UserProfile,
)
from app.schemas.commerce import (
    AuthResponse,
    CancelOrderRequest,
    CartAddRequest,
    CartOut,
    CartUpdateRequest,
    ChatRequest,
    ChatResponse,
    DishOut,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    MenuResponse,
    OrderOut,
    PlaceOrderRequest,
    PreviewOrderOut,
    ProfileResponse,
    ProfileUpdateRequest,
    RestaurantOut,
    SignupRequest,
)
from app.services import commerce
from app.services.commerce import CommerceError


router = APIRouter()


def _handle_commerce_error(err: CommerceError) -> HTTPException:
    return HTTPException(
        status_code=err.status_code,
        detail={"code": err.code, "message": err.message, "details": err.details},
    )


# ---------------------------------------------------------------------------
# Health & Metadata
# ---------------------------------------------------------------------------

from pathlib import Path


@router.get("/", tags=["System"])
def root_info() -> Dict[str, Any]:
    settings = get_settings()
    return {
        "service": settings.app_name,
        "status": "ok",
        "environment": settings.app_env,
        "health": "/health",
        "docs": "/docs",
        "mcp_endpoint": "/mcp",
    }


@router.get("/health", tags=["System"])
def health_check(db: Session = Depends(get_db)) -> Dict[str, Any]:
    settings = get_settings()
    try:
        rest_count = db.query(Restaurant).count()
        dish_count = db.query(Dish).count()
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "error", "message": f"Database unavailable: {err}"},
        )

    intents_count = 0
    intents_path = Path(settings.dataset_dir) / "intents.json"
    if intents_path.exists():
        try:
            intents_count = len(json.loads(intents_path.read_text(encoding="utf-8")))
        except Exception:
            intents_count = 0

    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
        "database": "sqlite" if settings.is_sqlite else "postgresql",
        "restaurants_seeded": rest_count,
        "dishes_seeded": dish_count,
        "intents_available": intents_count,
        "mcp_endpoint": "/mcp",
        "llm_provider": settings.llm_provider,
    }


# ---------------------------------------------------------------------------
# Auth & Eval Token Contract (M1)
# ---------------------------------------------------------------------------

@router.post("/api/auth/signup", response_model=AuthResponse, status_code=201, tags=["Auth"], dependencies=[Depends(rate_limit_auth)])
def signup(req: SignupRequest, db: Session = Depends(get_db)) -> AuthResponse:
    existing = db.query(User).filter(User.email == req.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EMAIL_EXISTS", "message": "An account with this email already exists."},
        )
    user = User(
        email=req.email.lower(),
        full_name=req.full_name.strip(),
        password_hash=hash_password(req.password),
        is_active=True,
        is_eval_user=False,
    )
    db.add(user)
    db.flush()

    demo_lat, demo_lng, _demo_addr = get_demo_coordinates(req.city)
    has_custom_coords = req.lat is not None and req.lng is not None
    clean_address = (req.address or "").strip()
    profile = UserProfile(
        user_id=user.id,
        diet=req.diet,
        allergens=req.allergens,
        city=req.city,
        phone=(req.phone or "").strip() or None,
        address=clean_address,
        landmark=(req.landmark or "").strip() or None,
        postal_code=(req.postal_code or "").strip() or None,
        lat=req.lat if has_custom_coords else demo_lat,
        lng=req.lng if has_custom_coords else demo_lng,
        is_demo_address=not bool(clean_address),
        default_budget=req.default_budget,
        favorite_restaurants=[],
    )
    db.add(profile)
    db.add(Cart(user_id=user.id))
    db.commit()
    db.refresh(user)
    db.refresh(profile)

    token = create_access_token(user_id=user.id, email=user.email, is_eval=False)
    return AuthResponse(token=token, user=commerce.serialize_profile(user, profile))


@router.post("/api/auth/login", response_model=AuthResponse, tags=["Auth"], dependencies=[Depends(rate_limit_auth)])
def login(req: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    user = db.query(User).filter(User.email == req.email.lower()).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )
    profile = commerce.get_or_create_profile(db, user)
    token = create_access_token(user_id=user.id, email=user.email, is_eval=user.is_eval_user)
    return AuthResponse(token=token, user=commerce.serialize_profile(user, profile))


@router.post("/api/auth/logout", tags=["Auth"])
def logout(_user: User = Depends(get_current_user)) -> Dict[str, Any]:
    # Stateless JWT logout acknowledgement; client clears stored bearer token.
    return {"ok": True, "message": "Logged out successfully. Discard your bearer token on the client."}


@router.post("/api/eval/token", response_model=EvalTokenResponse, tags=["Evaluation Contract"])
def create_eval_token(req: EvalTokenRequest, db: Session = Depends(get_db)) -> EvalTokenResponse:
    """
    Exact automated test token contract:
    Creates a fresh isolated test user with the requested diet, allergens, city and budget
    and returns {"token": "..."} usable against both the Commerce API and /mcp.
    """
    uid = uuid.uuid4().hex[:12]
    email = f"eval_{uid}@twiggy-eval.local"
    user = User(
        email=email,
        full_name=f"Eval User {uid}",
        password_hash=hash_password(uuid.uuid4().hex),
        is_active=True,
        is_eval_user=True,
    )
    db.add(user)
    db.flush()

    demo_lat, demo_lng, demo_addr = get_demo_coordinates(req.city)
    has_custom_coords = req.lat is not None and req.lng is not None
    profile = UserProfile(
        user_id=user.id,
        diet=req.diet,
        allergens=req.allergens,
        city=req.city,
        address=demo_addr,
        lat=req.lat if has_custom_coords else demo_lat,
        lng=req.lng if has_custom_coords else demo_lng,
        is_demo_address=not has_custom_coords,
        default_budget=req.budget,
        favorite_restaurants=[],
    )
    db.add(profile)
    db.add(Cart(user_id=user.id))
    db.commit()

    token = create_access_token(user_id=user.id, email=user.email, is_eval=True)
    return EvalTokenResponse(token=token)


@router.get("/api/profile", response_model=ProfileResponse, tags=["Profile"])
def get_profile(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    profile = commerce.get_or_create_profile(db, user)
    return commerce.serialize_profile(user, profile)


@router.put("/api/profile", response_model=ProfileResponse, tags=["Profile"])
def update_profile(
    req: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    profile = commerce.get_or_create_profile(db, user)
    address_changed = False
    if req.full_name is not None:
        user.full_name = req.full_name.strip()
    if req.phone is not None:
        profile.phone = req.phone.strip() or None
    if req.diet is not None:
        profile.diet = req.diet
    if req.allergens is not None:
        profile.allergens = req.allergens
    if req.city is not None:
        if req.city != profile.city:
            address_changed = True
        profile.city = req.city
        if req.lat is None and req.lng is None and profile.is_demo_address:
            lat, lng, addr = get_demo_coordinates(req.city)
            profile.lat = lat
            profile.lng = lng
            if req.address is None and user.is_eval_user:
                profile.address = addr
    if req.address is not None:
        new_addr = req.address.strip()
        if new_addr != (profile.address or "").strip():
            address_changed = True
        profile.address = new_addr
        profile.is_demo_address = False if new_addr else True
    if req.landmark is not None:
        new_lm = req.landmark.strip() or None
        if new_lm != getattr(profile, "landmark", None):
            address_changed = True
        profile.landmark = new_lm
    if req.postal_code is not None:
        new_pc = req.postal_code.strip() or None
        if new_pc != getattr(profile, "postal_code", None):
            address_changed = True
        profile.postal_code = new_pc
    if req.lat is not None and req.lng is not None:
        profile.lat = req.lat
        profile.lng = req.lng
        profile.is_demo_address = False
        address_changed = True
    if req.default_budget is not None:
        profile.default_budget = req.default_budget
    if req.spice_preference is not None:
        profile.spice_preference = req.spice_preference
    if req.favorite_restaurants is not None:
        profile.favorite_restaurants = req.favorite_restaurants

    if address_changed:
        commerce.invalidate_pending_confirmations(db, user.id)

    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return commerce.serialize_profile(user, profile)


@router.get("/api/preferences", tags=["Profile"])
def get_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    prefs = db.query(UserPreference).filter(UserPreference.user_id == user.id).all()
    return {
        "preferences": [
            {"key": p.key, "value": p.value_json, "source": p.source, "updated_at": p.updated_at.isoformat()}
            for p in prefs
        ]
    }


# ---------------------------------------------------------------------------
# Commerce API — Restaurants & Dishes (M2)
# ---------------------------------------------------------------------------

@router.get("/api/restaurants", response_model=List[RestaurantOut], tags=["Commerce"])
def list_restaurants(
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    max_price_band: Optional[int] = Query(default=None, ge=1, le=4),
    only_open: bool = False,
    max_eta: Optional[int] = Query(default=None, ge=5, le=180),
    diet: Optional[str] = None,
    limit: int = Query(default=30, ge=1, le=120),
    user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> List[RestaurantOut]:
    profile = commerce.get_or_create_profile(db, user) if user else None
    try:
        return commerce.search_restaurants(
            db=db,
            profile=profile,
            query=query,
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            max_price_band=max_price_band,
            only_open=only_open,
            max_eta=max_eta,
            diet=diet,
            limit=limit,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail={"code": "INVALID_INPUT", "message": str(err)})


@router.get("/api/restaurants/{restaurant_id}", response_model=RestaurantOut, tags=["Commerce"])
def get_restaurant(
    restaurant_id: str,
    user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> RestaurantOut:
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id.strip().upper()).first()
    if not rest:
        raise HTTPException(status_code=404, detail={"code": "RESTAURANT_NOT_FOUND", "message": "Restaurant not found."})
    profile = commerce.get_or_create_profile(db, user) if user else None
    return commerce.serialize_restaurant(rest, profile=profile)


@router.get("/api/restaurants/{restaurant_id}/menu", response_model=MenuResponse, tags=["Commerce"])
def get_restaurant_menu(
    restaurant_id: str,
    diet: Optional[str] = None,
    exclude_allergens: Optional[str] = Query(default=None, description="Comma-separated allergens"),
    max_price: Optional[float] = None,
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_eta: Optional[int] = None,
    query: Optional[str] = None,
    only_safe: bool = False,
    user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> MenuResponse:
    profile = commerce.get_or_create_profile(db, user) if user else None
    alg_list = [a.strip() for a in exclude_allergens.split(",")] if exclude_allergens else None
    try:
        return commerce.get_menu(
            db=db,
            restaurant_id=restaurant_id,
            profile=profile,
            diet=diet,
            exclude_allergens=alg_list,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            max_eta=max_eta,
            query=query,
            only_safe=only_safe,
        )
    except CommerceError as err:
        raise _handle_commerce_error(err)
    except ValueError as err:
        raise HTTPException(status_code=400, detail={"code": "INVALID_INPUT", "message": str(err)})


@router.get("/api/dishes", response_model=List[DishOut], tags=["Commerce"])
def list_dishes(
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    diet: Optional[str] = None,
    exclude_allergens: Optional[str] = None,
    max_price: Optional[float] = None,
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_eta: Optional[int] = None,
    only_open: bool = True,
    only_safe: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
    user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> List[DishOut]:
    profile = commerce.get_or_create_profile(db, user) if user else None
    alg_list = [a.strip() for a in exclude_allergens.split(",")] if exclude_allergens else None
    try:
        return commerce.search_dishes(
            db=db,
            profile=profile,
            query=query,
            city=city,
            cuisine=cuisine,
            diet=diet,
            exclude_allergens=alg_list,
            max_price=max_price,
            min_spice=min_spice,
            max_spice=max_spice,
            max_eta=max_eta,
            only_open=only_open,
            only_safe=only_safe,
            limit=limit,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail={"code": "INVALID_INPUT", "message": str(err)})


# ---------------------------------------------------------------------------
# Cart & Order Lifecycle (M2 + M5)
# ---------------------------------------------------------------------------

@router.get("/api/cart", response_model=CartOut, tags=["Cart"])
def get_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return commerce.build_cart_response(db, user)


@router.post("/api/cart/items", response_model=CartOut, tags=["Cart"])
def add_cart_item(
    req: CartAddRequest,
    replace_other_restaurant: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.add_to_cart(
            db, user, req.dish_id, req.quantity, replace_other_restaurant=replace_other_restaurant
        )
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.patch("/api/cart/items/{dish_id}", response_model=CartOut, tags=["Cart"])
def update_cart_item(
    dish_id: str,
    req: CartUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.update_cart_item(db, user, dish_id, req.quantity)
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.delete("/api/cart/items/{dish_id}", response_model=CartOut, tags=["Cart"])
def remove_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    try:
        return commerce.remove_from_cart(db, user, dish_id)
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.delete("/api/cart", response_model=CartOut, tags=["Cart"])
def clear_user_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    return commerce.clear_cart(db, user)


@router.post("/api/orders/preview", response_model=PreviewOrderOut, tags=["Orders"])
def preview_user_order(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreviewOrderOut:
    try:
        return commerce.preview_order(db, user)
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.post("/api/orders", response_model=OrderOut, status_code=201, tags=["Orders"])
def place_user_order(
    req: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.place_order(
            db, user, req.confirmation_id, high_value_confirmed=req.high_value_confirmed
        )
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.get("/api/orders", response_model=List[OrderOut], tags=["Orders"])
def get_order_history(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[OrderOut]:
    return commerce.list_orders(db, user)


@router.get("/api/orders/{order_id}", response_model=OrderOut, tags=["Orders"])
def get_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.track_order(db, user, order_id)
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.post("/api/orders/{order_id}/advance", response_model=OrderOut, tags=["Orders"])
def advance_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.advance_order_status(db, user, order_id)
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.post("/api/orders/{order_id}/cancel", response_model=OrderOut, tags=["Orders"])
def cancel_user_order(
    order_id: str,
    req: CancelOrderRequest = CancelOrderRequest(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    try:
        return commerce.cancel_order(db, user, order_id, reason=req.reason)
    except CommerceError as err:
        raise _handle_commerce_error(err)


@router.get("/api/orders/{order_id}/stream", tags=["Orders"])
async def stream_order_status(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """SSE endpoint emitting current order status snapshots (G3)."""
    try:
        order = commerce.track_order(db, user, order_id)
    except CommerceError as err:
        raise _handle_commerce_error(err)

    async def event_gen():
        yield f"data: {json.dumps(order.model_dump())}\n\n"
        await asyncio.sleep(0.1)

    return StreamingResponse(event_gen(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Genie AI Agent (M4 + G1)
# ---------------------------------------------------------------------------

@router.post("/api/agent/chat", response_model=ChatResponse, tags=["Agent"], dependencies=[Depends(rate_limit_chat)])
def agent_chat(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    return run_agent_turn(
        db=db,
        user=user,
        message=req.message,
        history=req.history,
        high_value_confirmed=req.high_value_confirmed,
        confirmation_id=req.confirmation_id,
    )


@router.post("/api/agent/chat/stream", tags=["Agent"], dependencies=[Depends(rate_limit_chat)])
async def agent_chat_stream(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """SSE streaming endpoint emitting tool traces, reply tokens, and final structured payload."""
    result = run_agent_turn(
        db=db,
        user=user,
        message=req.message,
        history=req.history,
        high_value_confirmed=req.high_value_confirmed,
        confirmation_id=req.confirmation_id,
    )

    async def generate():
        for trace in result.tool_trace:
            yield f"event: trace\ndata: {json.dumps(trace.model_dump())}\n\n"
            await asyncio.sleep(0.03)
        words = result.reply.split(" ")
        for idx, word in enumerate(words):
            chunk = word if idx == 0 else " " + word
            yield f"event: token\ndata: {json.dumps({'text': chunk})}\n\n"
            await asyncio.sleep(0.015)
        yield f"event: done\ndata: {json.dumps(result.model_dump())}\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Evaluation Reports (M6)
# ---------------------------------------------------------------------------

@router.get("/api/eval/runs", tags=["Evaluation"])
def list_eval_runs(db: Session = Depends(get_db)) -> Dict[str, Any]:
    runs = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(20).all()
    return {
        "runs": [
            {
                "id": r.id,
                "mode": r.mode,
                "total_intents": r.total_intents,
                "passed_intents": r.passed_intents,
                "task_success_rate": r.task_success_rate,
                "metrics": r.metrics_json,
                "results": r.results_json,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ]
    }
