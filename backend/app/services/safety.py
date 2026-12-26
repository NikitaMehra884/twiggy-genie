from dataclasses import dataclass, field
import hashlib
import json
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.core.constants import normalize_allergens, normalize_diet
from app.models import Dish, Restaurant, UserProfile


@dataclass
class SafetyCheckResult:
    allowed: bool
    reasons: List[str] = field(default_factory=list)
    error_code: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


def is_diet_compatible(user_diet: str, dish: Dish) -> tuple[bool, Optional[str]]:
    diet = normalize_diet(user_diet)
    veg_type = (dish.veg_type or "").lower()
    if diet == "jain":
        if veg_type != "veg":
            return False, f"Jain diet violation: '{dish.name}' is {veg_type}, not vegetarian."
        if not dish.jain_friendly:
            return False, f"Jain diet violation: '{dish.name}' is not Jain-friendly."
        return True, None
    if diet == "veg":
        if veg_type != "veg":
            return False, f"Vegetarian diet violation: '{dish.name}' is {veg_type}."
        return True, None
    if diet == "eggetarian":
        if veg_type not in {"veg", "egg"}:
            return False, f"Eggetarian diet violation: '{dish.name}' is {veg_type}."
        return True, None
    # nonveg allows veg, egg, nonveg
    return True, None


def is_allergen_safe(user_allergens: List[str], dish: Dish) -> tuple[bool, List[str], List[str]]:
    """
    Strict allergen enforcement:
    - If user has allergens and dish allergen metadata is None / unverified -> REJECT (cannot claim safe).
    - If any user allergen is present in dish.allergens -> REJECT.
    """
    required_free = normalize_allergens(user_allergens)
    if not required_free:
        if not dish.allergens_verified or dish.allergens is None:
            return True, [], [f"Allergen information for '{dish.name}' is unknown/unverified."]
        return True, [], []

    if not dish.allergens_verified or dish.allergens is None:
        return (
            False,
            [
                f"Cannot verify allergen safety for '{dish.name}': allergen metadata is unknown "
                f"(user is allergic to: {', '.join(required_free)})."
            ],
            [],
        )

    dish_alg = set(normalize_allergens(dish.allergens))
    conflicts = [a for a in required_free if a in dish_alg]
    if conflicts:
        return (
            False,
            [f"Allergen violation: '{dish.name}' contains {', '.join(conflicts)}."],
            [],
        )
    return True, [], []


def evaluate_dish_safety(
    dish: Dish,
    restaurant: Restaurant,
    profile: Optional[UserProfile],
    diet_override: Optional[str] = None,
    extra_allergens: Optional[List[str]] = None,
    check_restaurant_open: bool = True,
) -> SafetyCheckResult:
    reasons: List[str] = []
    warnings: List[str] = []
    error_code: Optional[str] = None

    if check_restaurant_open and not restaurant.is_open:
        reasons.append(f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed.")
        error_code = error_code or "RESTAURANT_CLOSED"

    if not dish.is_available:
        reasons.append(f"Dish '{dish.name}' ({dish.id}) is currently unavailable.")
        error_code = error_code or "DISH_UNAVAILABLE"

    effective_diet = diet_override or (profile.diet if profile else "veg")
    diet_ok, diet_reason = is_diet_compatible(effective_diet, dish)
    if not diet_ok and diet_reason:
        reasons.append(diet_reason)
        error_code = error_code or "DIET_VIOLATION"

    combined_allergens: List[str] = []
    if profile and profile.allergens:
        combined_allergens.extend(profile.allergens)
    if extra_allergens:
        combined_allergens.extend(extra_allergens)

    alg_ok, alg_reasons, alg_warnings = is_allergen_safe(combined_allergens, dish)
    warnings.extend(alg_warnings)
    if not alg_ok:
        reasons.extend(alg_reasons)
        error_code = error_code or (
            "UNKNOWN_ALLERGEN" if (not dish.allergens_verified or dish.allergens is None) else "ALLERGEN_VIOLATION"
        )

    return SafetyCheckResult(
        allowed=len(reasons) == 0,
        reasons=reasons,
        error_code=error_code,
        warnings=warnings,
    )


def validate_quantity(quantity: int, existing_qty: int = 0) -> SafetyCheckResult:
    settings = get_settings()
    if quantity <= 0:
        return SafetyCheckResult(
            allowed=False,
            reasons=["Quantity must be at least 1."],
            error_code="INVALID_QUANTITY",
        )
    if existing_qty + quantity > settings.max_item_quantity:
        return SafetyCheckResult(
            allowed=False,
            reasons=[
                f"Maximum quantity per dish is {settings.max_item_quantity}. "
                f"Requested total would be {existing_qty + quantity}."
            ],
            error_code="MAX_QUANTITY_EXCEEDED",
        )
    return SafetyCheckResult(allowed=True)


def compute_delivery_fee(subtotal: float) -> float:
    settings = get_settings()
    if subtotal <= 0:
        return 0.0
    if subtotal >= settings.free_delivery_threshold_inr:
        return 0.0
    return float(settings.delivery_fee_inr)


def compute_cart_hash(
    items: List[Dict[str, Any]],
    restaurant_id: str,
    total_amount: float,
    delivery_address: str = "",
) -> str:
    canonical = {
        "restaurant_id": restaurant_id,
        "delivery_address": (delivery_address or "").strip(),
        "items": sorted(
            [
                {
                    "dish_id": i["dish_id"],
                    "quantity": int(i["quantity"]),
                    "unit_price": round(float(i["unit_price"]), 2),
                }
                for i in items
            ],
            key=lambda x: x["dish_id"],
        ),
        "total_amount": round(float(total_amount), 2),
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def requires_high_value_approval(total_amount: float) -> bool:
    settings = get_settings()
    return float(total_amount) > float(settings.high_value_threshold_inr)
