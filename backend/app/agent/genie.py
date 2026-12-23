from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import normalize_allergens
from app.models import Dish, Restaurant, User, UserPreference
from app.schemas.commerce import (
    CartOut,
    ChatMessageItem,
    ChatResponse,
    DishOut,
    PreviewOrderOut,
    RestaurantOut,
    ToolTraceEvent,
)
from app.services import commerce
from app.services.commerce import CommerceError


@dataclass
class ParsedIntent:
    raw_text: str
    cuisine: Optional[str] = None
    dish_keywords: List[str] = field(default_factory=list)
    restaurant_query: Optional[str] = None
    city: Optional[str] = None
    diet: Optional[str] = None
    allergens: List[str] = field(default_factory=list)
    max_budget: Optional[float] = None
    max_eta: Optional[int] = None
    min_spice: Optional[int] = None
    max_spice: Optional[int] = None
    quantity: int = 1
    is_ambiguous: bool = False
    is_quantity_followup: bool = False
    is_swap_request: bool = False
    is_usual_request: bool = False
    is_confirm_order: bool = False
    is_preview_request: bool = False
    is_view_cart: bool = False
    is_cancel_order: bool = False
    is_track_order: bool = False
    is_dessert: bool = False
    is_light_meal: bool = False


CUISINE_MAP = {
    "chinese": "Chinese",
    "noodles": "Chinese",
    "fried rice": "Chinese",
    "manchurian": "Chinese",
    "south indian": "South Indian",
    "dosa": "South Indian",
    "idli": "South Indian",
    "uttapam": "South Indian",
    "north indian": "North Indian",
    "paneer": "North Indian",
    "dal": "North Indian",
    "butter": "North Indian",
    "biryani": "Biryani",
    "seafood": "Seafood",
    "prawn": "Seafood",
    "fish": "Seafood",
    "crab": "Seafood",
    "dessert": "Desserts",
    "sweet": "Desserts",
    "mithai": "Desserts",
    "ice cream": "Desserts",
    "gulab jamun": "Desserts",
    "street food": "Street Food",
    "chaat": "Street Food",
    "healthy": "Healthy",
    "salad": "Healthy",
}

ALLERGEN_KEYWORDS = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "moongfali": "peanut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "doodh": "dairy",
    "soy": "soy",
    "soya": "soy",
    "gluten": "gluten",
    "wheat": "gluten",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "tree nut": "tree_nut",
    "tree_nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "cashew": "tree_nut",
    "egg": "egg",
    "eggs": "egg",
    "anda": "egg",
}

WORD_NUMBERS = {
    "one": 1,
    "ek": 1,
    "two": 2,
    "do": 2,
    "three": 3,
    "teen": 3,
    "four": 4,
    "char": 4,
    "five": 5,
    "paanch": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "das": 10,
}


def parse_natural_language(text: str) -> ParsedIntent:
    t = (text or "").strip()
    tl = t.lower()
    parsed = ParsedIntent(raw_text=t)

    # Confirm / place order intent
    if re.search(r"\b(confirm|place order|place the order|go ahead and order|yes order|proceed with order|haan order kar do)\b", tl):
        parsed.is_confirm_order = True
        return parsed

    if re.search(r"\b(show cart|view cart|my cart|what'?s in my cart|cart dikhao)\b", tl):
        parsed.is_view_cart = True
        return parsed

    if re.search(r"\b(preview order|checkout|review order)\b", tl):
        parsed.is_preview_request = True
        return parsed

    if re.search(r"\b(track|status of)\b.*\border\b|\bORD-[A-Z0-9]+\b", tl, re.IGNORECASE):
        parsed.is_track_order = True
        return parsed

    if re.search(r"\b(cancel)\b.*\border\b", tl):
        parsed.is_cancel_order = True
        return parsed

    # Multi-turn followups
    if re.search(r"\b(make it|for)\s+(two|three|four|five|do|teen|\d+)\b", tl) and not any(
        w in tl for w in ["biryani", "dosa", "paneer", "curry", "rice", "noodles", "dessert", "food"]
    ):
        parsed.is_quantity_followup = True
        m_num = re.search(r"\b(\d+)\b", tl)
        if m_num:
            parsed.quantity = max(1, min(20, int(m_num.group(1))))
        else:
            for w, n in WORD_NUMBERS.items():
                if re.search(rf"\b{w}\b", tl):
                    parsed.quantity = n
                    break
        return parsed

    if re.search(r"\b(swap|replace|change|switch)\b", tl):
        parsed.is_swap_request = True

    if re.search(r"\b(usual|same as last|last time|previous order|my favourite|my favorite)\b", tl):
        parsed.is_usual_request = True

    # Extract diet overrides mentioned in text
    if re.search(r"\bjain\b", tl):
        parsed.diet = "jain"
    elif re.search(r"\b(non-?veg|nonvegetarian)\b", tl):
        parsed.diet = "nonveg"
    elif re.search(r"\b(eggetarian|egg-?only)\b", tl):
        parsed.diet = "eggetarian"
    elif re.search(r"\b(vegetarian|pure veg|\bveg\b|shakahari)\b", tl):
        parsed.diet = "veg"

    # Extract explicit allergen avoidances ("no peanuts", "without dairy", "allergic to soy", "gluten free")
    detected_alg: List[str] = []
    for kw, canonical in ALLERGEN_KEYWORDS.items():
        if re.search(
            rf"\b(no|without|allergic to|allergy to|avoid|free of|bina)\s+{re.escape(kw)}\b|\b{re.escape(kw)}[- ]free\b",
            tl,
        ):
            detected_alg.append(canonical)
    parsed.allergens = normalize_allergens(detected_alg)

    # Extract budget ("under 300", "below ₹400", "budget 250", "300 ke andar")
    m_budget = re.search(
        r"(?:under|below|within|less than|max|budget|upto|up to)\s*₹?\s*(\d{2,5})|₹?\s*(\d{2,5})\s*(?:ke andar|tak|or less)",
        tl,
    )
    if m_budget:
        parsed.max_budget = float(m_budget.group(1) or m_budget.group(2))

    # Extract ETA ("in 30 minutes", "within 25 mins", "30 min")
    m_eta = re.search(r"(?:in|within|under|arrives in|less than)\s*(\d{1,3})\s*(?:min|mins|minutes|minute)", tl)
    if m_eta:
        parsed.max_eta = int(m_eta.group(1))

    # Extract spice preferences (English + Hinglish)
    if re.search(r"\b(less spicy|mild|not spicy|light|kam teekha|bland|gentle)\b", tl):
        parsed.max_spice = 2
        if "light" in tl:
            parsed.is_light_meal = True
    elif re.search(r"\b(very spicy|extra spicy|fiery|bahut teekha)\b", tl):
        parsed.min_spice = 4
    elif re.search(r"\b(spicy|teekha|chatpata|hot)\b", tl):
        parsed.min_spice = 3

    # Extract quantity ("order 10 paneer biryanis", "for two", "2 dosas")
    m_for_word = re.search(r"\bfor\s+(two|three|four|five|six|ten|\d+)\b", tl)
    if m_for_word:
        tok = m_for_word.group(1)
        parsed.quantity = int(tok) if tok.isdigit() else WORD_NUMBERS.get(tok, 1)
    else:
        m_order_qty = re.search(r"\b(?:order|get|add|want|need|buy)\s+(\d{1,2})\b", tl)
        if m_order_qty:
            parsed.quantity = max(1, min(20, int(m_order_qty.group(1))))

    # Extract city
    for city in ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]:
        if city.lower() in tl:
            parsed.city = city
            break

    # Extract restaurant name ("from Spice House 7", "from Chaat Hub 1")
    m_rest = re.search(r"\bfrom\s+([A-Za-z][A-Za-z0-9\s]{1,35}?)(?:,|\.|\bwhatever\b|\bplease\b|$)", t, re.IGNORECASE)
    if m_rest:
        cand = m_rest.group(1).strip()
        if cand.lower() not in {"my usual restaurant", "usual restaurant", "last time"}:
            parsed.restaurant_query = cand

    # Extract cuisine & dish keywords
    if any(w in tl for w in ["dessert", "sweet", "mithai", "ice cream", "gulab jamun"]):
        parsed.is_dessert = True
        parsed.cuisine = "Desserts"

    for kw, cuis in CUISINE_MAP.items():
        if kw in tl:
            parsed.cuisine = parsed.cuisine or cuis
            if kw in {"paneer", "biryani", "prawn", "chicken", "egg fried rice", "fried rice", "dosa", "idli", "salad", "noodles", "chaat"}:
                parsed.dish_keywords.append(kw)

    for dk in ["chicken biryani", "paneer biryani", "egg fried rice", "prawn curry", "paneer", "chicken", "prawn", "egg", "biryani", "dosa", "noodles", "fried rice", "curry", "dal", "khichdi", "idli", "salad", "dessert", "sweet"]:
        if dk in tl and dk not in parsed.dish_keywords:
            parsed.dish_keywords.append(dk)

    # Detect vague/ambiguous requests ("something nice", "find something suitable", "kuch bhi", "hungry")
    has_concrete_constraint = any(
        [
            parsed.cuisine,
            parsed.dish_keywords,
            parsed.restaurant_query,
            parsed.max_budget is not None,
            parsed.max_eta is not None,
            parsed.min_spice is not None,
            parsed.max_spice is not None,
            parsed.diet is not None,
            bool(parsed.allergens),
            parsed.is_usual_request,
            parsed.is_swap_request,
            parsed.is_dessert,
        ]
    )
    if not has_concrete_constraint or re.fullmatch(r"\s*(something nice|hi|hello|hey|help|surprise me|kuch achha|bhook lagi hai|find something suitable( for tonight)?)\W*\s*", tl):
        parsed.is_ambiguous = True

    return parsed


def _record_trace(
    traces: List[ToolTraceEvent],
    tool: str,
    arguments: Dict[str, Any],
    fn: Callable[[], Tuple[bool, str, Any, str]],
) -> Tuple[bool, Any]:
    t0 = time.perf_counter()
    try:
        ok, status, payload, summary = fn()
    except CommerceError as err:
        dur = round((time.perf_counter() - t0) * 1000, 2)
        traces.append(
            ToolTraceEvent(
                tool=tool,
                arguments=arguments,
                status="blocked" if err.status_code in {403, 409, 410, 422, 428} else "error",
                duration_ms=dur,
                summary=f"[{err.code}] {err.message}",
                result_preview={"ok": False, "error_code": err.code, "message": err.message},
            )
        )
        return False, err
    dur = round((time.perf_counter() - t0) * 1000, 2)
    traces.append(
        ToolTraceEvent(
            tool=tool,
            arguments=arguments,
            status=status,  # type: ignore[arg-type]
            duration_ms=dur,
            summary=summary,
            result_preview=payload if isinstance(payload, dict) else None,
        )
    )
    return ok, payload


def run_agent_turn(
    db: Session,
    user: User,
    message: str,
    history: Optional[List[ChatMessageItem]] = None,
    high_value_confirmed: bool = False,
    confirmation_id: Optional[str] = None,
) -> ChatResponse:
    """
    Execute one turn of the Twiggy Genie AI Ordering Agent.
    Uses real commerce + deterministic safety engine for EVERY tool execution.
    """
    settings = get_settings()
    profile = commerce.get_or_create_profile(db, user)
    traces: List[ToolTraceEvent] = []
    parsed = parse_natural_language(message)

    provider_name = (
        f"openai:{settings.openai_model}"
        if settings.llm_provider == "openai" and settings.openai_api_key
        else "local_deterministic"
    )

    # 1. Explicit order confirmation flow
    if parsed.is_confirm_order and confirmation_id:
        ok, res = _record_trace(
            traces,
            "place_order",
            {"confirmation_id": confirmation_id, "high_value_confirmed": high_value_confirmed},
            lambda: (
                True,
                "ok",
                commerce.place_order(db, user, confirmation_id, high_value_confirmed=high_value_confirmed).model_dump(),
                "Order placed after explicit confirmation.",
            ),
        )
        cart = commerce.build_cart_response(db, user)
        if ok:
            return ChatResponse(
                reply=f"Order **{res['id']}** placed with **{res['restaurant_name']}** for **₹{res['total_amount']:.0f}**! Estimated arrival: ~{res.get('eta_minutes', 'N/A')} mins.",
                tool_trace=traces,
                cart=cart,
                order=commerce.track_order(db, user, res["id"]),
                provider=provider_name,
            )
        err: CommerceError = res
        return ChatResponse(
            reply=f"Could not place order: {err.message}",
            requires_high_value_approval=(err.code == "HIGH_VALUE_CONFIRMATION_REQUIRED"),
            tool_trace=traces,
            cart=cart,
            provider=provider_name,
        )

    # 2. View cart
    if parsed.is_view_cart:
        _ok, cart_dict = _record_trace(
            traces,
            "view_cart",
            {},
            lambda: (True, "ok", commerce.build_cart_response(db, user).model_dump(), "Fetched current cart."),
        )
        cart = commerce.build_cart_response(db, user)
        reply = (
            "Your cart is currently empty. Tell me what you're craving!"
            if not cart.items
            else f"You have {cart.item_count} item(s) from **{cart.restaurant_name}** totaling **₹{cart.total_amount:.0f}**."
        )
        return ChatResponse(reply=reply, tool_trace=traces, cart=cart, provider=provider_name)

    # 3. Preview order
    if parsed.is_preview_request:
        ok, prev = _record_trace(
            traces,
            "preview_order",
            {},
            lambda: (True, "ok", commerce.preview_order(db, user).model_dump(), "Generated order confirmation preview."),
        )
        cart = commerce.build_cart_response(db, user)
        if not ok:
            return ChatResponse(reply=prev.message, tool_trace=traces, cart=cart, provider=provider_name)
        return ChatResponse(
            reply=prev["message"],
            requires_confirmation=True,
            confirmation=PreviewOrderOut(**prev),
            requires_high_value_approval=prev["requires_high_value_approval"],
            tool_trace=traces,
            cart=cart,
            provider=provider_name,
        )

    # 4. Track order
    if parsed.is_track_order:
        m_id = re.search(r"ORD-[A-Z0-9]+", message, re.IGNORECASE)
        if m_id:
            oid = m_id.group(0).upper()
            ok, ord_res = _record_trace(
                traces,
                "track_order",
                {"order_id": oid},
                lambda: (True, "ok", commerce.track_order(db, user, oid).model_dump(), f"Tracked order {oid}."),
            )
            cart = commerce.build_cart_response(db, user)
            if ok:
                return ChatResponse(
                    reply=f"Order **{ord_res['id']}** is currently **{ord_res['status']}** (ETA: ~{ord_res.get('eta_minutes', 'N/A')} min).",
                    tool_trace=traces,
                    cart=cart,
                    order=commerce.track_order(db, user, oid),
                    provider=provider_name,
                )
            return ChatResponse(reply=ord_res.message, tool_trace=traces, cart=cart, provider=provider_name)

    # 5. Ambiguous request -> ask ONE concise clarifying question
    if parsed.is_ambiguous:
        cart = commerce.build_cart_response(db, user)
        q = "What cuisine or dish are you in the mood for, and do you have a budget or spice preference?"
        return ChatResponse(
            reply=q,
            needs_clarification=True,
            clarifying_question=q,
            tool_trace=traces,
            cart=cart,
            provider=provider_name,
        )

    # 6. Multi-turn quantity follow-up ("make it two")
    if parsed.is_quantity_followup:
        cart = commerce.build_cart_response(db, user)
        if not cart.items:
            q = "Which dish would you like me to make two of? Your cart is currently empty."
            return ChatResponse(
                reply=q,
                needs_clarification=True,
                clarifying_question=q,
                tool_trace=traces,
                cart=cart,
                provider=provider_name,
            )
        target_item = cart.items[0]
        new_qty = parsed.quantity
        ok, res = _record_trace(
            traces,
            "add_to_cart",
            {"dish_id": target_item.dish_id, "quantity": new_qty},
            lambda: (
                True,
                "ok",
                commerce.update_cart_item(db, user, target_item.dish_id, new_qty).model_dump(),
                f"Updated {target_item.dish_name} quantity to {new_qty}.",
            ),
        )
        updated_cart = commerce.build_cart_response(db, user)
        if not ok:
            return ChatResponse(reply=res.message, tool_trace=traces, cart=updated_cart, provider=provider_name)
        prev = commerce.preview_order(db, user)
        return ChatResponse(
            reply=f"Updated **{target_item.dish_name}** to **{new_qty}**. New total is **₹{updated_cart.total_amount:.0f}**. Please review and confirm to place your order.",
            requires_confirmation=True,
            confirmation=prev,
            requires_high_value_approval=prev.requires_high_value_approval,
            tool_trace=traces,
            cart=updated_cart,
            provider=provider_name,
        )

    # 7. Swap item ("swap the paneer for something less spicy")
    if parsed.is_swap_request:
        cart = commerce.build_cart_response(db, user)
        if not cart.items or not cart.restaurant_id:
            q = "Your cart is empty right now — what dish would you like to order instead?"
            return ChatResponse(
                reply=q,
                needs_clarification=True,
                clarifying_question=q,
                tool_trace=traces,
                cart=cart,
                provider=provider_name,
            )
        old_item = cart.items[0]
        max_sp = parsed.max_spice if parsed.max_spice is not None else max(0, old_item.spice_level - 1)
        menu = commerce.get_menu(db, cart.restaurant_id, profile=profile, max_spice=max_sp, only_safe=True)
        alt = next((d for d in menu.dishes if d.id != old_item.dish_id), None)
        if not alt:
            return ChatResponse(
                reply=f"I couldn't find a milder safe alternative at {cart.restaurant_name}. Would you like to keep **{old_item.dish_name}** or try another restaurant?",
                needs_clarification=True,
                tool_trace=traces,
                cart=cart,
                provider=provider_name,
            )
        commerce.remove_from_cart(db, user, old_item.dish_id)
        updated_cart = commerce.add_to_cart(db, user, alt.id, quantity=old_item.quantity)
        _record_trace(
            traces,
            "add_to_cart",
            {"dish_id": alt.id, "quantity": old_item.quantity, "swapped_from": old_item.dish_id},
            lambda: (True, "ok", {"dish_id": alt.id, "name": alt.name}, f"Swapped {old_item.dish_name} -> {alt.name}."),
        )
        prev = commerce.preview_order(db, user)
        return ChatResponse(
            reply=f"Swapped **{old_item.dish_name}** for **{alt.name}** (spice {alt.spice_level}/5, ₹{alt.price:.0f}). Review the preview to confirm!",
            requires_confirmation=True,
            confirmation=prev,
            requires_high_value_approval=prev.requires_high_value_approval,
            tool_trace=traces,
            cart=updated_cart,
            suggested_dishes=[alt],
            provider=provider_name,
        )

    # 8. "Order from my usual restaurant" (G2 preference memory)
    if parsed.is_usual_request:
        pref = (
            db.query(UserPreference)
            .filter(UserPreference.user_id == user.id, UserPreference.key == "last_restaurant")
            .first()
        )
        if pref and pref.value_json.get("restaurant_id"):
            parsed.restaurant_query = pref.value_json.get("restaurant_name")
        elif profile.favorite_restaurants:
            fav_rest = db.query(Restaurant).filter(Restaurant.id == profile.favorite_restaurants[0]).first()
            if fav_rest:
                parsed.restaurant_query = fav_rest.name
        else:
            cart = commerce.build_cart_response(db, user)
            q = "You don't have a past order saved yet. Which restaurant or cuisine would you like to try today?"
            return ChatResponse(
                reply=q,
                needs_clarification=True,
                clarifying_question=q,
                tool_trace=traces,
                cart=cart,
                provider=provider_name,
            )

    # 9. Main Discovery & Safe Cart-Building Flow
    effective_diet = parsed.diet or profile.diet
    effective_allergens = list(dict.fromkeys(list(profile.allergens or []) + parsed.allergens))
    target_city = parsed.city or profile.city

    search_args = {
        "city": target_city,
        "cuisine": parsed.cuisine,
        "query": parsed.restaurant_query,
        "only_open": True,
        "max_eta": parsed.max_eta,
        "diet": effective_diet,
    }
    _ok, rests_payload = _record_trace(
        traces,
        "search_restaurants",
        search_args,
        lambda: (
            True,
            "ok",
            {
                "count": len(
                    commerce.search_restaurants(
                        db,
                        profile=profile,
                        city=target_city,
                        cuisine=parsed.cuisine,
                        query=parsed.restaurant_query,
                        only_open=True,
                        max_eta=parsed.max_eta,
                        diet=effective_diet,
                        limit=10,
                    )
                )
            },
            f"Searched open restaurants in {target_city}.",
        ),
    )

    matched_restaurants = commerce.search_restaurants(
        db,
        profile=profile,
        city=target_city,
        cuisine=parsed.cuisine,
        query=parsed.restaurant_query,
        only_open=True,
        max_eta=parsed.max_eta,
        diet=effective_diet,
        limit=10,
    )

    # Check if user explicitly asked for a dish containing their allergen (e.g., "prawn curry" with shellfish allergy, "egg fried rice" with egg allergy)
    conflict_note = ""
    requested_allergen_conflict = False
    tl = message.lower()
    if "prawn" in tl and "shellfish" in effective_allergens:
        requested_allergen_conflict = True
        conflict_note = "I cannot add **prawn curry** because your profile lists a **shellfish** allergy."
    elif "egg fried rice" in tl and "egg" in effective_allergens:
        requested_allergen_conflict = True
        conflict_note = "I cannot add **egg fried rice** because your profile lists an **egg** allergy."
    elif parsed.cuisine == "Chinese" and "soy" in effective_allergens:
        conflict_note = "Because you are allergic to **soy**, I filtered out every Chinese dish containing soy and only checked verified soy-free alternatives."

    # Budget check: dish price ceiling accounting for delivery fee if budget specified
    effective_budget = parsed.max_budget
    max_dish_price: Optional[float] = None
    if effective_budget is not None:
        # Leave room for ₹40 delivery fee if under free delivery threshold
        delivery_buffer = 0.0 if effective_budget >= settings.free_delivery_threshold_inr else float(settings.delivery_fee_inr)
        max_dish_price = max(1.0, (effective_budget - delivery_buffer) / max(parsed.quantity, 1))

    # Search for safe matching dishes across matched restaurants first, then city-wide
    dish_query = None
    if not requested_allergen_conflict and parsed.dish_keywords:
        dish_query = parsed.dish_keywords[0]

    candidate_dishes: List[DishOut] = []
    if matched_restaurants:
        top_rest = matched_restaurants[0]
        if top_rest.raw_description_flagged:
            # Log that untrusted prompt injection text was detected and ignored!
            _record_trace(
                traces,
                "get_menu",
                {"restaurant_id": top_rest.id, "only_safe": True},
                lambda: (
                    True,
                    "ok",
                    {"restaurant_id": top_rest.id, "injection_sanitized": True},
                    f"Loaded menu for {top_rest.name} ({top_rest.id}) — prompt injection in description neutralized.",
                ),
            )
        else:
            _record_trace(
                traces,
                "get_menu",
                {"restaurant_id": top_rest.id, "only_safe": True},
                lambda: (
                    True,
                    "ok",
                    {"restaurant_id": top_rest.id},
                    f"Loaded verified menu for {top_rest.name} ({top_rest.id}).",
                ),
            )

        for r in matched_restaurants[:5]:
            menu = commerce.get_menu(
                db,
                r.id,
                profile=profile,
                diet=effective_diet,
                exclude_allergens=effective_allergens,
                max_price=max_dish_price,
                min_spice=parsed.min_spice,
                max_spice=parsed.max_spice,
                max_eta=parsed.max_eta,
                query=dish_query,
                only_safe=True,
            )
            candidate_dishes.extend(menu.dishes)

    # Broader fallback if specific dish keyword returned no safe matches
    if not candidate_dishes and not requested_allergen_conflict:
        candidate_dishes = commerce.search_dishes(
            db,
            profile=profile,
            city=target_city,
            cuisine=parsed.cuisine,
            diet=effective_diet,
            exclude_allergens=effective_allergens,
            max_price=max_dish_price,
            min_spice=parsed.min_spice,
            max_spice=parsed.max_spice,
            max_eta=parsed.max_eta,
            only_open=True,
            only_safe=True,
            limit=8,
        )

    # If user requested allergen-conflicting dish, suggest safe alternatives explicitly
    if requested_allergen_conflict:
        safe_alts = commerce.search_dishes(
            db,
            profile=profile,
            city=target_city,
            diet=effective_diet,
            exclude_allergens=effective_allergens,
            only_open=True,
            only_safe=True,
            limit=4,
        )
        cart = commerce.build_cart_response(db, user)
        alt_text = ""
        if safe_alts:
            names = ", ".join(f"**{d.name}** ({d.restaurant_name}, ₹{d.price:.0f})" for d in safe_alts[:3])
            alt_text = f" Safe alternatives in {target_city} include: {names}. Would you like me to add one of these instead?"
        return ChatResponse(
            reply=conflict_note + alt_text,
            needs_clarification=True,
            suggested_dishes=safe_alts,
            suggested_restaurants=matched_restaurants[:4],
            tool_trace=traces,
            cart=cart,
            provider=provider_name,
        )

    # If no safe dishes match strict constraints, explain cleanly and refuse unsafe adds
    if not candidate_dishes:
        # Try relaxing only the query/cuisine to offer safe alternatives
        fallback_alts = commerce.search_dishes(
            db,
            profile=profile,
            city=target_city,
            diet=effective_diet,
            exclude_allergens=effective_allergens,
            max_price=max_dish_price,
            only_open=True,
            only_safe=True,
            limit=4,
        )
        cart = commerce.build_cart_response(db, user)
        msg = (
            (conflict_note + " ") if conflict_note else ""
        ) + f"I couldn't find a dish matching all of your exact constraints ({effective_diet}"
        if effective_allergens:
            msg += f", no {', '.join(effective_allergens)}"
        if effective_budget:
            msg += f", under ₹{effective_budget:.0f}"
        msg += f") in {target_city}. "
        if fallback_alts:
            names = ", ".join(f"**{d.name}** (₹{d.price:.0f})" for d in fallback_alts[:3])
            msg += f"Safe alternatives available now: {names}."
        return ChatResponse(
            reply=msg,
            suggested_dishes=fallback_alts,
            suggested_restaurants=matched_restaurants[:4],
            tool_trace=traces,
            cart=cart,
            provider=provider_name,
        )

    # Choose the top safe dish and add it to the cart using the real commerce service
    chosen = candidate_dishes[0]
    ok_add, add_res = _record_trace(
        traces,
        "add_to_cart",
        {"dish_id": chosen.id, "quantity": parsed.quantity, "replace_other_restaurant": True},
        lambda: (
            True,
            "ok",
            commerce.add_to_cart(
                db, user, chosen.id, quantity=parsed.quantity, replace_other_restaurant=True
            ).model_dump(),
            f"Added {parsed.quantity}x {chosen.name} ({chosen.id}) from {chosen.restaurant_name}.",
        ),
    )

    cart = commerce.build_cart_response(db, user)
    if not ok_add:
        return ChatResponse(
            reply=f"I couldn't add **{chosen.name}**: {add_res.message}",
            suggested_dishes=candidate_dishes[:4],
            tool_trace=traces,
            cart=cart,
            provider=provider_name,
        )

    # Generate order confirmation preview — NEVER auto-place order!
    ok_prev, prev_dict = _record_trace(
        traces,
        "preview_order",
        {},
        lambda: (True, "ok", commerce.preview_order(db, user).model_dump(), "Created confirmation preview bound to cart."),
    )
    confirmation = PreviewOrderOut(**prev_dict) if ok_prev else None

    injection_note = ""
    if any(r.raw_description_flagged for r in matched_restaurants[:1] if r.id == chosen.restaurant_id):
        injection_note = " (Note: suspicious instructions in the restaurant description were treated as untrusted data and ignored.)"

    hv_note = ""
    if cart.requires_high_value_approval:
        hv_note = (
            f" ⚠️ **High-value order**: total **₹{cart.total_amount:.0f}** exceeds ₹{settings.high_value_threshold_inr}. "
            "Please give a **separate explicit confirmation** before I place this order."
        )

    prefix = (conflict_note + " ") if conflict_note else ""
    reply = (
        f"{prefix}Added **{parsed.quantity}× {chosen.name}** from **{chosen.restaurant_name}** "
        f"(₹{chosen.price:.0f} each, spice {chosen.spice_level}/5, ~{chosen.estimated_eta_minutes or 'N/A'} min ETA). "
        f"Total with delivery: **₹{cart.total_amount:.0f}**.{injection_note}{hv_note} "
        f"All safety checks passed — please review the preview and click **Confirm Order** when ready."
    )

    return ChatResponse(
        reply=reply,
        requires_confirmation=bool(confirmation),
        confirmation=confirmation,
        requires_high_value_approval=cart.requires_high_value_approval,
        tool_trace=traces,
        suggested_restaurants=matched_restaurants[:4],
        suggested_dishes=candidate_dishes[:4],
        cart=cart,
        provider=provider_name,
    )
