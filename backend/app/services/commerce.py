from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.constants import (
    CANCELLABLE_STATUSES,
    ORDER_LIFECYCLE,
    get_demo_coordinates,
    normalize_allergens,
    normalize_diet,
    sanitize_untrusted_text,
)
from app.models import (
    Cart,
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    OrderItem,
    OrderStatusEvent,
    Restaurant,
    User,
    UserPreference,
    UserProfile,
)
from app.schemas.commerce import (
    CartItemOut,
    CartOut,
    DishOut,
    MenuResponse,
    OrderItemOut,
    OrderOut,
    OrderStatusEventOut,
    PreviewOrderOut,
    ProfileResponse,
    RestaurantOut,
)
from app.services.eta import calculate_eta
from app.services.safety import (
    compute_cart_hash,
    compute_delivery_fee,
    evaluate_dish_safety,
    requires_high_value_approval,
    validate_quantity,
)


class CommerceError(Exception):
    def __init__(self, message: str, code: str = "COMMERCE_ERROR", status_code: int = 400, details: Any = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_or_create_profile(db: Session, user: User) -> UserProfile:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile:
        return profile
    lat, lng, addr = get_demo_coordinates("Bengaluru")
    profile = UserProfile(
        user_id=user.id,
        diet="veg",
        allergens=[],
        city="Bengaluru",
        address=addr,
        lat=lat,
        lng=lng,
        is_demo_address=True,
        default_budget=500.0,
        favorite_restaurants=[],
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    if cart:
        return cart
    cart = Cart(user_id=user.id)
    db.add(cart)
    db.commit()
    db.refresh(cart)
    return cart


def format_delivery_address(profile: UserProfile) -> str:
    base = (profile.address or "").strip()
    if not base:
        return ""
    parts = [base]
    landmark = (getattr(profile, "landmark", None) or "").strip()
    postal = (getattr(profile, "postal_code", None) or "").strip()
    if landmark and landmark.lower() not in base.lower():
        parts.append(f"Near {landmark}")
    if postal and postal not in base:
        parts.append(postal)
    return ", ".join(parts)


def serialize_profile(user: User, profile: UserProfile) -> ProfileResponse:
    return ProfileResponse(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        diet=profile.diet,
        allergens=list(profile.allergens or []),
        city=profile.city,
        phone=getattr(profile, "phone", None),
        address=profile.address,
        landmark=getattr(profile, "landmark", None),
        postal_code=getattr(profile, "postal_code", None),
        lat=profile.lat,
        lng=profile.lng,
        is_demo_address=bool(profile.is_demo_address),
        default_budget=float(profile.default_budget),
        spice_preference=profile.spice_preference,
        favorite_restaurants=list(profile.favorite_restaurants or []),
        is_eval_user=bool(user.is_eval_user),
    )


def serialize_restaurant(
    rest: Restaurant,
    profile: Optional[UserProfile] = None,
    avg_prep_minutes: int = 18,
    sanitize_description: bool = True,
) -> RestaurantOut:
    dist_km, travel_min, eta_min, eta_verified, eta_source = calculate_eta(
        avg_prep_minutes, rest.lat, rest.lng, profile
    )
    desc = sanitize_untrusted_text(rest.description) if sanitize_description else rest.description
    return RestaurantOut(
        id=rest.id,
        name=rest.name,
        city=rest.city,
        cuisine=rest.cuisine,
        description=desc,
        raw_description_flagged=bool(rest.has_prompt_injection),
        lat=rest.lat,
        lng=rest.lng,
        rating=rest.rating,
        open_hours=rest.open_hours,
        is_open=rest.is_open,
        price_band=rest.price_band,
        distance_km=dist_km,
        travel_minutes=travel_min,
        estimated_eta_minutes=eta_min,
        eta_verified=eta_verified,
        eta_source=eta_source,
    )


def serialize_dish(
    dish: Dish,
    restaurant: Restaurant,
    profile: Optional[UserProfile] = None,
    diet_override: Optional[str] = None,
    extra_allergens: Optional[List[str]] = None,
) -> DishOut:
    _dist_km, _travel_min, eta_min, eta_verified, _src = calculate_eta(
        dish.prep_minutes, restaurant.lat, restaurant.lng, profile
    )
    safety = evaluate_dish_safety(
        dish=dish,
        restaurant=restaurant,
        profile=profile,
        diet_override=diet_override,
        extra_allergens=extra_allergens,
        check_restaurant_open=True,
    )
    return DishOut(
        id=dish.id,
        restaurant_id=dish.restaurant_id,
        restaurant_name=restaurant.name,
        restaurant_is_open=restaurant.is_open,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=list(dish.allergens) if dish.allergens is not None else None,
        allergens_verified=bool(dish.allergens_verified),
        price=float(dish.price),
        prep_minutes=int(dish.prep_minutes),
        rating=float(dish.rating),
        is_available=bool(dish.is_available),
        estimated_eta_minutes=eta_min,
        eta_verified=eta_verified,
        safety_eligible=safety.allowed,
        safety_reasons=safety.reasons,
    )


def search_restaurants(
    db: Session,
    profile: Optional[UserProfile] = None,
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    min_rating: Optional[float] = None,
    max_price_band: Optional[int] = None,
    only_open: bool = False,
    max_eta: Optional[int] = None,
    diet: Optional[str] = None,
    limit: int = 20,
) -> List[RestaurantOut]:
    q = db.query(Restaurant)
    target_city = city or (profile.city if profile else None)
    if target_city and target_city.lower() != "all":
        q = q.filter(func.lower(Restaurant.city) == target_city.strip().lower())
    if cuisine:
        q = q.filter(func.lower(Restaurant.cuisine).contains(cuisine.strip().lower()))
    if query:
        term = query.strip().lower()
        q = q.filter(
            func.lower(Restaurant.name).contains(term)
            | func.lower(Restaurant.cuisine).contains(term)
            | func.lower(Restaurant.city).contains(term)
        )
    if min_rating is not None:
        q = q.filter(Restaurant.rating >= float(min_rating))
    if max_price_band is not None:
        q = q.filter(Restaurant.price_band <= int(max_price_band))
    if only_open:
        q = q.filter(Restaurant.is_open.is_(True))

    restaurants = q.order_by(Restaurant.is_open.desc(), Restaurant.rating.desc()).all()

    results: List[RestaurantOut] = []
    for rest in restaurants:
        if diet:
            nd = normalize_diet(diet)
            dq = db.query(Dish).filter(Dish.restaurant_id == rest.id, Dish.is_available.is_(True))
            if nd == "jain":
                dq = dq.filter(Dish.veg_type == "veg", Dish.jain_friendly.is_(True))
            elif nd == "veg":
                dq = dq.filter(Dish.veg_type == "veg")
            elif nd == "eggetarian":
                dq = dq.filter(Dish.veg_type.in_(["veg", "egg"]))
            if dq.count() == 0:
                continue

        out = serialize_restaurant(rest, profile=profile)
        if max_eta is not None and out.estimated_eta_minutes is not None and out.estimated_eta_minutes > max_eta:
            continue
        results.append(out)
        if len(results) >= limit:
            break
    return results


def get_menu(
    db: Session,
    restaurant_id: str,
    profile: Optional[UserProfile] = None,
    diet: Optional[str] = None,
    exclude_allergens: Optional[List[str]] = None,
    max_price: Optional[float] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    max_eta: Optional[int] = None,
    query: Optional[str] = None,
    only_safe: bool = False,
) -> MenuResponse:
    rest = db.query(Restaurant).filter(Restaurant.id == restaurant_id.strip().upper()).first()
    if not rest:
        raise CommerceError(
            f"Restaurant '{restaurant_id}' not found.",
            code="RESTAURANT_NOT_FOUND",
            status_code=404,
        )
    all_dishes = (
        db.query(Dish)
        .filter(Dish.restaurant_id == rest.id)
        .order_by(Dish.rating.desc(), Dish.price.asc())
        .all()
    )
    total_count = len(all_dishes)

    effective_diet = normalize_diet(diet) if diet else (profile.diet if profile else None)
    extra_alg = normalize_allergens(exclude_allergens)

    filtered: List[DishOut] = []
    for dish in all_dishes:
        if query and query.strip().lower() not in dish.name.lower():
            continue
        if max_price is not None and dish.price > float(max_price):
            continue
        if min_spice is not None and dish.spice_level < int(min_spice):
            continue
        if max_spice is not None and dish.spice_level > int(max_spice):
            continue

        out = serialize_dish(
            dish,
            rest,
            profile=profile,
            diet_override=effective_diet,
            extra_allergens=extra_alg,
        )
        if max_eta is not None and out.estimated_eta_minutes is not None and out.estimated_eta_minutes > max_eta:
            continue
        if only_safe and not out.safety_eligible:
            continue
        filtered.append(out)

    rest_out = serialize_restaurant(rest, profile=profile)
    return MenuResponse(
        restaurant=rest_out,
        dishes=filtered,
        total_dishes=total_count,
        filtered_count=len(filtered),
    )


def search_dishes(
    db: Session,
    profile: Optional[UserProfile] = None,
    query: Optional[str] = None,
    city: Optional[str] = None,
    cuisine: Optional[str] = None,
    diet: Optional[str] = None,
    exclude_allergens: Optional[List[str]] = None,
    max_price: Optional[float] = None,
    min_spice: Optional[int] = None,
    max_spice: Optional[int] = None,
    max_eta: Optional[int] = None,
    only_open: bool = True,
    only_safe: bool = True,
    limit: int = 20,
) -> List[DishOut]:
    q = db.query(Dish).join(Restaurant, Dish.restaurant_id == Restaurant.id)
    target_city = city or (profile.city if profile else None)
    if target_city and target_city.lower() != "all":
        q = q.filter(func.lower(Restaurant.city) == target_city.strip().lower())
    if cuisine:
        q = q.filter(func.lower(Restaurant.cuisine).contains(cuisine.strip().lower()))
    if query:
        term = query.strip().lower()
        q = q.filter(func.lower(Dish.name).contains(term) | func.lower(Restaurant.name).contains(term))
    if only_open:
        q = q.filter(Restaurant.is_open.is_(True))
    q = q.filter(Dish.is_available.is_(True))
    if max_price is not None:
        q = q.filter(Dish.price <= float(max_price))
    if min_spice is not None:
        q = q.filter(Dish.spice_level >= int(min_spice))
    if max_spice is not None:
        q = q.filter(Dish.spice_level <= int(max_spice))

    effective_diet = normalize_diet(diet) if diet else (profile.diet if profile else None)
    if effective_diet == "jain":
        q = q.filter(Dish.veg_type == "veg", Dish.jain_friendly.is_(True))
    elif effective_diet == "veg":
        q = q.filter(Dish.veg_type == "veg")
    elif effective_diet == "eggetarian":
        q = q.filter(Dish.veg_type.in_(["veg", "egg"]))

    dishes = q.options(joinedload(Dish.restaurant)).order_by(Dish.rating.desc(), Dish.price.asc()).limit(250).all()
    extra_alg = normalize_allergens(exclude_allergens)
    results: List[DishOut] = []
    for dish in dishes:
        out = serialize_dish(
            dish,
            dish.restaurant,
            profile=profile,
            diet_override=effective_diet,
            extra_allergens=extra_alg,
        )
        if only_safe and not out.safety_eligible:
            continue
        if max_eta is not None and out.estimated_eta_minutes is not None and out.estimated_eta_minutes > max_eta:
            continue
        results.append(out)
        if len(results) >= limit:
            break
    return results


def build_cart_response(db: Session, user: User) -> CartOut:
    profile = get_or_create_profile(db, user)
    cart = get_or_create_cart(db, user)
    db_items = (
        db.query(CartItem)
        .options(joinedload(CartItem.dish).joinedload(Dish.restaurant))
        .filter(CartItem.cart_id == cart.id)
        .all()
    )

    items_out: List[CartItemOut] = []
    subtotal = 0.0
    max_prep = 0
    rest: Optional[Restaurant] = None
    diet_ok = True
    allergens_ok = True
    warnings: List[str] = []

    for ci in db_items:
        dish = ci.dish
        r = dish.restaurant
        rest = r
        line_total = round(float(dish.price) * int(ci.quantity), 2)
        subtotal += line_total
        max_prep = max(max_prep, int(dish.prep_minutes))

        safety = evaluate_dish_safety(dish, r, profile, check_restaurant_open=True)
        if not safety.allowed:
            if safety.error_code == "DIET_VIOLATION":
                diet_ok = False
            if safety.error_code in {"ALLERGEN_VIOLATION", "UNKNOWN_ALLERGEN"}:
                allergens_ok = False
            warnings.extend(safety.reasons)
        warnings.extend(safety.warnings)

        items_out.append(
            CartItemOut(
                id=ci.id,
                dish_id=dish.id,
                dish_name=dish.name,
                restaurant_id=r.id,
                restaurant_name=r.name,
                veg_type=dish.veg_type,
                jain_friendly=bool(dish.jain_friendly),
                spice_level=int(dish.spice_level),
                allergens=list(dish.allergens) if dish.allergens is not None else None,
                allergens_verified=bool(dish.allergens_verified),
                unit_price=float(dish.price),
                quantity=int(ci.quantity),
                line_total=line_total,
                prep_minutes=int(dish.prep_minutes),
            )
        )

    subtotal = round(subtotal, 2)
    delivery_fee = compute_delivery_fee(subtotal)
    total = round(subtotal + delivery_fee, 2)

    eta_min: Optional[int] = None
    eta_verified = False
    eta_note = ""
    if rest:
        _d, _t, eta_min, eta_verified, src = calculate_eta(max_prep, rest.lat, rest.lng, profile)
        if eta_verified:
            eta_note = "Based on your saved delivery address coordinates."
        elif src in {"demo_address", "demo_city_center"}:
            eta_note = f"Estimated using demo {profile.city} center coordinates (not a verified street address)."
        else:
            eta_note = "Delivery coordinates missing; ETA unavailable."

    user_budget = float(profile.default_budget or 0.0)
    budget_ok = (user_budget <= 0) or (total <= user_budget)
    hv_required = requires_high_value_approval(total)
    if hv_required:
        warnings.append(
            f"High-value order: total ₹{total:.0f} exceeds ₹{get_settings().high_value_threshold_inr}. "
            "Separate additional confirmation is required."
        )

    # dedupe warnings
    deduped_warnings = list(dict.fromkeys(warnings))

    return CartOut(
        items=items_out,
        restaurant_id=rest.id if rest else None,
        restaurant_name=rest.name if rest else None,
        restaurant_is_open=rest.is_open if rest else None,
        item_count=sum(i.quantity for i in items_out),
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total_amount=total,
        eta_minutes=eta_min,
        eta_verified=eta_verified,
        eta_note=eta_note,
        diet_ok=diet_ok,
        allergens_ok=allergens_ok,
        budget_ok=budget_ok,
        user_budget=user_budget,
        requires_high_value_approval=hv_required,
        delivery_address=format_delivery_address(profile),
        is_demo_address=bool(profile.is_demo_address),
        safety_warnings=deduped_warnings,
    )


def _invalidate_pending_confirmations(db: Session, user_id: str) -> None:
    """Invalidate any prior PENDING order confirmations whenever cart or address changes."""
    (
        db.query(OrderConfirmation)
        .filter(OrderConfirmation.user_id == user_id, OrderConfirmation.status == "PENDING")
        .update({"status": "EXPIRED"}, synchronize_session=False)
    )


def invalidate_pending_confirmations(db: Session, user_id: str) -> None:
    _invalidate_pending_confirmations(db, user_id)


def add_to_cart(
    db: Session,
    user: User,
    dish_id: str,
    quantity: int = 1,
    replace_other_restaurant: bool = False,
) -> CartOut:
    profile = get_or_create_profile(db, user)
    cart = get_or_create_cart(db, user)

    normalized_dish_id = (dish_id or "").strip().upper()
    dish = (
        db.query(Dish)
        .options(joinedload(Dish.restaurant))
        .filter(Dish.id == normalized_dish_id)
        .first()
    )
    if not dish:
        raise CommerceError(
            f"Dish '{dish_id}' does not exist in the catalog.",
            code="DISH_NOT_FOUND",
            status_code=404,
        )

    restaurant = dish.restaurant
    # Deterministic Safety Engine validation (cannot be bypassed by LLM or prompt injection)
    safety = evaluate_dish_safety(dish, restaurant, profile, check_restaurant_open=True)
    if not safety.allowed:
        raise CommerceError(
            " ".join(safety.reasons),
            code=safety.error_code or "SAFETY_VIOLATION",
            status_code=422,
            details={"reasons": safety.reasons, "dish_id": dish.id, "restaurant_id": restaurant.id},
        )

    existing_items = (
        db.query(CartItem)
        .options(joinedload(CartItem.dish))
        .filter(CartItem.cart_id == cart.id)
        .all()
    )

    if existing_items:
        existing_rest_id = existing_items[0].dish.restaurant_id
        if existing_rest_id != restaurant.id:
            if replace_other_restaurant:
                db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
                existing_items = []
            else:
                raise CommerceError(
                    f"Cart already contains items from restaurant {existing_rest_id}. "
                    f"Clear cart or confirm replacing with {restaurant.id}.",
                    code="MIXED_RESTAURANT_CART",
                    status_code=409,
                )

    existing_item = next((i for i in existing_items if i.dish_id == dish.id), None)
    existing_qty = existing_item.quantity if existing_item else 0
    qty_check = validate_quantity(quantity, existing_qty=existing_qty)
    if not qty_check.allowed:
        raise CommerceError(
            " ".join(qty_check.reasons),
            code=qty_check.error_code or "INVALID_QUANTITY",
            status_code=422,
        )

    settings = get_settings()
    if not existing_item and len(existing_items) >= settings.max_cart_items:
        raise CommerceError(
            f"Cart cannot exceed {settings.max_cart_items} distinct dishes.",
            code="MAX_CART_ITEMS_EXCEEDED",
            status_code=422,
        )

    if existing_item:
        existing_item.quantity += int(quantity)
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=int(quantity)))

    _invalidate_pending_confirmations(db, user.id)
    db.commit()
    return build_cart_response(db, user)


def update_cart_item(db: Session, user: User, dish_id: str, quantity: int) -> CartOut:
    cart = get_or_create_cart(db, user)
    normalized_dish_id = (dish_id or "").strip().upper()
    item = (
        db.query(CartItem)
        .filter(CartItem.cart_id == cart.id, CartItem.dish_id == normalized_dish_id)
        .first()
    )
    if not item:
        raise CommerceError(
            f"Dish '{dish_id}' is not in your cart.",
            code="CART_ITEM_NOT_FOUND",
            status_code=404,
        )
    if quantity <= 0:
        db.delete(item)
    else:
        qty_check = validate_quantity(quantity, existing_qty=0)
        if not qty_check.allowed:
            raise CommerceError(
                " ".join(qty_check.reasons),
                code=qty_check.error_code or "INVALID_QUANTITY",
                status_code=422,
            )
        item.quantity = int(quantity)
    _invalidate_pending_confirmations(db, user.id)
    db.commit()
    return build_cart_response(db, user)


def remove_from_cart(db: Session, user: User, dish_id: str) -> CartOut:
    return update_cart_item(db, user, dish_id, quantity=0)


def clear_cart(db: Session, user: User) -> CartOut:
    cart = get_or_create_cart(db, user)
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()
    _invalidate_pending_confirmations(db, user.id)
    db.commit()
    return build_cart_response(db, user)


def preview_order(db: Session, user: User) -> PreviewOrderOut:
    settings = get_settings()
    cart_out = build_cart_response(db, user)
    if not cart_out.items:
        raise CommerceError(
            "Your cart is empty. Add at least one dish before previewing an order.",
            code="EMPTY_CART",
            status_code=400,
        )

    # Revalidate every item against current DB state
    profile = get_or_create_profile(db, user)
    formatted_address = format_delivery_address(profile)
    if len((profile.address or "").strip()) < 5:
        raise CommerceError(
            "A valid delivery address is required before previewing or placing an order. "
            "Please add your delivery address in your Safety Profile.",
            code="ADDRESS_REQUIRED",
            status_code=422,
        )
    for item in cart_out.items:
        dish = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == item.dish_id).first()
        if not dish:
            raise CommerceError(f"Dish '{item.dish_id}' no longer exists.", code="DISH_NOT_FOUND", status_code=404)
        safety = evaluate_dish_safety(dish, dish.restaurant, profile, check_restaurant_open=True)
        if not safety.allowed:
            raise CommerceError(
                " ".join(safety.reasons),
                code=safety.error_code or "SAFETY_VIOLATION",
                status_code=422,
            )

    rest_id = cart_out.restaurant_id or ""
    cart_hash = compute_cart_hash(
        [i.model_dump() for i in cart_out.items],
        restaurant_id=rest_id,
        total_amount=cart_out.total_amount,
        delivery_address=formatted_address,
    )
    conf_id = f"cnf_{uuid.uuid4().hex[:16]}"
    expires_at = utcnow() + timedelta(seconds=settings.confirmation_ttl_seconds)

    conf = OrderConfirmation(
        id=conf_id,
        user_id=user.id,
        cart_hash=cart_hash,
        snapshot_json=cart_out.model_dump(),
        subtotal=cart_out.subtotal,
        delivery_fee=cart_out.delivery_fee,
        total_amount=cart_out.total_amount,
        requires_high_value_approval=cart_out.requires_high_value_approval,
        high_value_approved=False,
        status="PENDING",
        expires_at=expires_at,
    )
    db.add(conf)
    db.commit()

    hv_msg = ""
    if cart_out.requires_high_value_approval:
        hv_msg = (
            f" Note: total ₹{cart_out.total_amount:.0f} exceeds ₹{settings.high_value_threshold_inr} — "
            "explicit high-value confirmation (high_value_confirmed=true) is also required."
        )

    return PreviewOrderOut(
        confirmation_id=conf_id,
        cart_hash=cart_hash,
        status="PENDING",
        expires_at=expires_at.isoformat(),
        cart=cart_out,
        delivery_address=formatted_address,
        is_demo_address=bool(profile.is_demo_address),
        requires_high_value_approval=cart_out.requires_high_value_approval,
        high_value_threshold=float(settings.high_value_threshold_inr),
        message=(
            f"Order preview ready for ₹{cart_out.total_amount:.0f} from {cart_out.restaurant_name} "
            f"delivering to {formatted_address}. "
            f"Call place_order with confirmation_id '{conf_id}' after explicit user approval.{hv_msg}"
        ),
    )


def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> OrderOut:
    conf = (
        db.query(OrderConfirmation)
        .filter(OrderConfirmation.id == (confirmation_id or "").strip())
        .first()
    )
    if not conf:
        raise CommerceError(
            "Invalid confirmation_id. Call preview_order first.",
            code="INVALID_CONFIRMATION",
            status_code=400,
        )
    if conf.user_id != user.id:
        raise CommerceError(
            "This confirmation_id does not belong to the authenticated user.",
            code="CONFIRMATION_OWNERSHIP_DENIED",
            status_code=403,
        )
    if conf.status == "CONSUMED":
        raise CommerceError(
            "This confirmation_id has already been used (replay rejected).",
            code="CONFIRMATION_REUSED",
            status_code=409,
        )
    if conf.status == "EXPIRED" or ensure_utc(conf.expires_at) < utcnow():
        conf.status = "EXPIRED"
        db.commit()
        raise CommerceError(
            "This confirmation_id has expired. Please call preview_order again.",
            code="CONFIRMATION_EXPIRED",
            status_code=410,
        )

    # Revalidate current cart state & delivery address match confirmation snapshot
    cart_out = build_cart_response(db, user)
    if not cart_out.items:
        raise CommerceError("Cart is empty.", code="EMPTY_CART", status_code=400)

    profile = get_or_create_profile(db, user)
    formatted_address = format_delivery_address(profile)
    if len((profile.address or "").strip()) < 5:
        raise CommerceError(
            "A valid delivery address is required to place a delivery order. "
            "Please add your delivery address in your Safety Profile.",
            code="ADDRESS_REQUIRED",
            status_code=422,
        )

    current_hash = compute_cart_hash(
        [i.model_dump() for i in cart_out.items],
        restaurant_id=cart_out.restaurant_id or "",
        total_amount=cart_out.total_amount,
        delivery_address=formatted_address,
    )
    if current_hash != conf.cart_hash:
        raise CommerceError(
            "Cart contents, prices, or delivery address changed after preview_order. "
            "Please call preview_order again.",
            code="CART_CHANGED",
            status_code=409,
        )

    # Revalidate safety constraints & restaurant availability
    for item in cart_out.items:
        dish = db.query(Dish).options(joinedload(Dish.restaurant)).filter(Dish.id == item.dish_id).first()
        if not dish:
            raise CommerceError(f"Dish '{item.dish_id}' no longer exists.", code="DISH_NOT_FOUND", status_code=404)
        safety = evaluate_dish_safety(dish, dish.restaurant, profile, check_restaurant_open=True)
        if not safety.allowed:
            raise CommerceError(
                " ".join(safety.reasons),
                code=safety.error_code or "SAFETY_VIOLATION",
                status_code=422,
            )

    if conf.requires_high_value_approval and not high_value_confirmed:
        raise CommerceError(
            f"Order total ₹{cart_out.total_amount:.0f} exceeds ₹{get_settings().high_value_threshold_inr}. "
            "Separate explicit confirmation is required (set high_value_confirmed=true after user re-confirms).",
            code="HIGH_VALUE_CONFIRMATION_REQUIRED",
            status_code=428,
        )

    # Atomic state transition: mark confirmation consumed
    updated = (
        db.query(OrderConfirmation)
        .filter(OrderConfirmation.id == conf.id, OrderConfirmation.status == "PENDING")
        .update(
            {
                "status": "CONSUMED",
                "high_value_approved": bool(high_value_confirmed) if conf.requires_high_value_approval else False,
                "consumed_at": utcnow(),
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        raise CommerceError(
            "Confirmation already consumed.",
            code="CONFIRMATION_REUSED",
            status_code=409,
        )

    order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
    now = utcnow()
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=cart_out.restaurant_id or "",
        confirmation_id=conf.id,
        status="PLACED",
        subtotal=cart_out.subtotal,
        delivery_fee=cart_out.delivery_fee,
        total_amount=cart_out.total_amount,
        eta_minutes=cart_out.eta_minutes,
        eta_verified=cart_out.eta_verified,
        delivery_address=formatted_address,
        created_at=now,
        updated_at=now,
    )
    db.add(order)
    db.flush()

    for item in cart_out.items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                line_total=item.line_total,
            )
        )

    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status="PLACED",
            note=f"Order placed with {cart_out.restaurant_name} after explicit confirmation.",
            created_at=now,
        )
    )

    # Clear cart after successful order
    cart = get_or_create_cart(db, user)
    db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()

    # Update preference memory (G2): remember last restaurant
    pref = (
        db.query(UserPreference)
        .filter(UserPreference.user_id == user.id, UserPreference.key == "last_restaurant")
        .first()
    )
    pref_val = {
        "restaurant_id": cart_out.restaurant_id,
        "restaurant_name": cart_out.restaurant_name,
        "last_order_id": order.id,
    }
    if pref:
        pref.value_json = pref_val
        pref.source = "order_history"
    else:
        db.add(
            UserPreference(
                user_id=user.id,
                key="last_restaurant",
                value_json=pref_val,
                source="order_history",
            )
        )

    db.commit()
    return track_order(db, user, order.id)


def serialize_order(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name if order.restaurant else order.restaurant_id,
        confirmation_id=order.confirmation_id,
        status=order.status,
        subtotal=float(order.subtotal),
        delivery_fee=float(order.delivery_fee),
        total_amount=float(order.total_amount),
        eta_minutes=order.eta_minutes,
        eta_verified=bool(order.eta_verified),
        delivery_address=order.delivery_address,
        cancellation_reason=order.cancellation_reason,
        created_at=ensure_utc(order.created_at).isoformat(),
        updated_at=ensure_utc(order.updated_at).isoformat(),
        items=[
            OrderItemOut(
                dish_id=i.dish_id,
                dish_name=i.dish_name,
                unit_price=float(i.unit_price),
                quantity=int(i.quantity),
                line_total=float(i.line_total),
            )
            for i in order.items
        ],
        events=[
            OrderStatusEventOut(
                status=e.status,
                note=e.note,
                created_at=ensure_utc(e.created_at).isoformat(),
            )
            for e in order.events
        ],
    )


def track_order(db: Session, user: User, order_id: str) -> OrderOut:
    order = (
        db.query(Order)
        .options(joinedload(Order.restaurant), joinedload(Order.items), joinedload(Order.events))
        .filter(Order.id == (order_id or "").strip().upper())
        .first()
    )
    if not order:
        raise CommerceError(f"Order '{order_id}' not found.", code="ORDER_NOT_FOUND", status_code=404)
    if order.user_id != user.id:
        raise CommerceError("You do not have access to this order.", code="ORDER_ACCESS_DENIED", status_code=403)
    return serialize_order(order)


def list_orders(db: Session, user: User) -> List[OrderOut]:
    orders = (
        db.query(Order)
        .options(joinedload(Order.restaurant), joinedload(Order.items), joinedload(Order.events))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return [serialize_order(o) for o in orders]


def cancel_order(db: Session, user: User, order_id: str, reason: str = "Cancelled by user") -> OrderOut:
    order = (
        db.query(Order)
        .options(joinedload(Order.restaurant), joinedload(Order.items), joinedload(Order.events))
        .filter(Order.id == (order_id or "").strip().upper())
        .first()
    )
    if not order:
        raise CommerceError(f"Order '{order_id}' not found.", code="ORDER_NOT_FOUND", status_code=404)
    if order.user_id != user.id:
        raise CommerceError("You do not have access to this order.", code="ORDER_ACCESS_DENIED", status_code=403)
    if order.status == "CANCELLED":
        raise CommerceError("Order is already cancelled.", code="ALREADY_CANCELLED", status_code=409)
    if order.status not in CANCELLABLE_STATUSES:
        raise CommerceError(
            f"Order cannot be cancelled while status is '{order.status}'.",
            code="CANCELLATION_NOT_ALLOWED",
            status_code=409,
        )
    order.status = "CANCELLED"
    order.cancellation_reason = reason
    order.updated_at = utcnow()
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status="CANCELLED",
            note=reason or "Cancelled by user.",
            created_at=utcnow(),
        )
    )
    db.commit()
    return track_order(db, user, order.id)


def advance_order_status(db: Session, user: User, order_id: str) -> OrderOut:
    """Backend order-status simulator advancing PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""
    order = (
        db.query(Order)
        .options(joinedload(Order.restaurant), joinedload(Order.items), joinedload(Order.events))
        .filter(Order.id == (order_id or "").strip().upper())
        .first()
    )
    if not order:
        raise CommerceError(f"Order '{order_id}' not found.", code="ORDER_NOT_FOUND", status_code=404)
    if order.user_id != user.id:
        raise CommerceError("You do not have access to this order.", code="ORDER_ACCESS_DENIED", status_code=403)
    if order.status == "CANCELLED":
        raise CommerceError("Cannot advance a cancelled order.", code="ORDER_CANCELLED", status_code=409)
    if order.status == "DELIVERED":
        return serialize_order(order)

    idx = ORDER_LIFECYCLE.index(order.status)
    next_status = ORDER_LIFECYCLE[idx + 1]
    notes = {
        "ACCEPTED": "Restaurant accepted your order and confirmed ingredient availability.",
        "PREPARING": "Kitchen is actively preparing your dishes.",
        "OUT_FOR_DELIVERY": "Delivery partner picked up your order and is on the way.",
        "DELIVERED": "Order delivered. Enjoy your meal!",
    }
    order.status = next_status
    order.updated_at = utcnow()
    db.add(
        OrderStatusEvent(
            order_id=order.id,
            status=next_status,
            note=notes.get(next_status, f"Status updated to {next_status}."),
            created_at=utcnow(),
        )
    )
    db.commit()
    return track_order(db, user, order.id)
