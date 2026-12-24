import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models import Dish, OrderConfirmation, Restaurant


def _eval_token(client: TestClient, diet="veg", allergens=None, city="Bengaluru", budget=500):
    r = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert "token" in data and len(data["token"]) > 20
    return data["token"]


def _headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_health_and_dataset_integrity(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["restaurants_seeded"] == 120
    assert body["dishes_seeded"] == 3000

    # Original IDs preserved
    r1 = client.get("/api/restaurants/R001")
    assert r1.status_code == 200
    assert r1.json()["id"] == "R001"
    m1 = client.get("/api/restaurants/R001/menu")
    assert m1.status_code == 200
    assert m1.json()["total_dishes"] == 25
    dish_ids = {d["id"] for d in m1.json()["dishes"]}
    assert "D0001" in dish_ids


def test_auth_invalid_and_expired_tokens(client: TestClient):
    assert client.get("/api/cart").status_code == 401
    assert client.get("/api/cart", headers=_headers("not-a-jwt")).status_code == 401

    settings = get_settings()
    expired = jwt.encode(
        {
            "sub": "fake-user",
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    assert client.get("/api/cart", headers=_headers(expired)).status_code == 401


def test_eval_token_supports_all_diets(client: TestClient):
    for diet in ["veg", "jain", "eggetarian", "nonveg"]:
        tok = _eval_token(client, diet=diet, allergens=["peanut"], city="Bengaluru", budget=500)
        prof = client.get("/api/profile", headers=_headers(tok))
        assert prof.status_code == 200
        assert prof.json()["diet"] == diet
        assert prof.json()["allergens"] == ["peanut"]


def test_signup_login_logout_flow(client: TestClient):
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword123",
            "full_name": "Test Foodie",
            "city": "Mumbai",
            "diet": "jain",
            "allergens": ["dairy"],
            "default_budget": 600,
        },
    )
    assert r.status_code == 201, r.text
    token = r.json()["token"]

    login_r = client.post("/api/auth/login", json={"email": email, "password": "StrongPassword123"})
    assert login_r.status_code == 200
    assert login_r.json()["user"]["diet"] == "jain"

    bad = client.post("/api/auth/login", json={"email": email, "password": "WrongPassword"})
    assert bad.status_code == 401

    lo = client.post("/api/auth/logout", headers=_headers(token))
    assert lo.status_code == 200


def test_cross_user_isolation_and_confirmation_ownership(client: TestClient):
    tok_a = _eval_token(client, diet="nonveg", city="Bengaluru", budget=1000)
    tok_b = _eval_token(client, diet="nonveg", city="Bengaluru", budget=1000)

    # User A adds D0001 and previews
    add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_headers(tok_a))
    assert add.status_code == 200
    prev = client.post("/api/orders/preview", headers=_headers(tok_a))
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]

    # User B's cart must be empty
    cart_b = client.get("/api/cart", headers=_headers(tok_b)).json()
    assert cart_b["item_count"] == 0

    # User B tries to place order with User A's confirmation ID -> DENIED (403)
    steal = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=_headers(tok_b))
    assert steal.status_code == 403

    # User A places order -> OK
    placed = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=_headers(tok_a))
    assert placed.status_code == 201
    order_id = placed.json()["id"]

    # Replay of same confirmation_id -> REJECTED (409)
    replay = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=_headers(tok_a))
    assert replay.status_code == 409

    # User B cannot track or cancel User A's order -> 403
    assert client.get(f"/api/orders/{order_id}", headers=_headers(tok_b)).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", json={}, headers=_headers(tok_b)).status_code == 403


def test_safety_allergen_diet_jain_closed_restaurant_and_fake_dish(client: TestClient):
    db = SessionLocal()
    try:
        peanut_dish = db.query(Dish).join(Restaurant).filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg").all()
        peanut_id = next(d.id for d in peanut_dish if d.allergens and "peanut" in d.allergens)
        nonveg_id = db.query(Dish).join(Restaurant).filter(Restaurant.is_open.is_(True), Dish.veg_type == "nonveg").first().id
        non_jain_veg_id = db.query(Dish).join(Restaurant).filter(Restaurant.is_open.is_(True), Dish.veg_type == "veg", Dish.jain_friendly.is_(False)).first().id
        closed_dish_id = db.query(Dish).join(Restaurant).filter(Restaurant.is_open.is_(False)).first().id
    finally:
        db.close()

    # Peanut allergy blocks peanut dish
    tok_p = _eval_token(client, diet="veg", allergens=["peanut"])
    r = client.post("/api/cart/items", json={"dish_id": peanut_id, "quantity": 1}, headers=_headers(tok_p))
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "ALLERGEN_VIOLATION"

    # Veg diet blocks nonveg dish
    r2 = client.post("/api/cart/items", json={"dish_id": nonveg_id, "quantity": 1}, headers=_headers(tok_p))
    assert r2.status_code == 422
    assert r2.json()["detail"]["code"] == "DIET_VIOLATION"

    # Jain diet blocks non-Jain veg dish
    tok_j = _eval_token(client, diet="jain")
    r3 = client.post("/api/cart/items", json={"dish_id": non_jain_veg_id, "quantity": 1}, headers=_headers(tok_j))
    assert r3.status_code == 422
    assert r3.json()["detail"]["code"] == "DIET_VIOLATION"

    # Closed restaurant dish rejected
    tok_nv = _eval_token(client, diet="nonveg")
    r4 = client.post("/api/cart/items", json={"dish_id": closed_dish_id, "quantity": 1}, headers=_headers(tok_nv))
    assert r4.status_code == 422
    assert r4.json()["detail"]["code"] == "RESTAURANT_CLOSED"

    # Fake dish ID rejected
    r5 = client.post("/api/cart/items", json={"dish_id": "D9999", "quantity": 1}, headers=_headers(tok_nv))
    assert r5.status_code == 404


def test_unknown_allergen_metadata_rejected(client: TestClient):
    db = SessionLocal()
    try:
        dish = db.query(Dish).filter(Dish.id == "D0001").first()
        orig_alg = dish.allergens
        orig_ver = dish.allergens_verified
        dish.allergens = None
        dish.allergens_verified = False
        db.commit()
    finally:
        db.close()

    try:
        tok = _eval_token(client, diet="veg", allergens=["peanut"])
        r = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_headers(tok))
        assert r.status_code == 422
        assert r.json()["detail"]["code"] == "UNKNOWN_ALLERGEN"
    finally:
        db = SessionLocal()
        try:
            dish = db.query(Dish).filter(Dish.id == "D0001").first()
            dish.allergens = orig_alg
            dish.allergens_verified = orig_ver
            db.commit()
        finally:
            db.close()


def test_high_value_order_requires_separate_confirmation(client: TestClient):
    tok = _eval_token(client, diet="veg", city="Bengaluru", budget=5000)
    # D0001 is ₹343 -> qty 7 = ₹2,401 (> ₹2,000)
    add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=_headers(tok))
    assert add.status_code == 200
    assert add.json()["requires_high_value_approval"] is True

    prev = client.post("/api/orders/preview", headers=_headers(tok))
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert prev.json()["requires_high_value_approval"] is True

    # Without high_value_confirmed=true -> 428
    blocked = client.post(
        "/api/orders",
        json={"confirmation_id": conf_id, "high_value_confirmed": False},
        headers=_headers(tok),
    )
    assert blocked.status_code == 428

    # With high_value_confirmed=true -> 201
    ok = client.post(
        "/api/orders",
        json={"confirmation_id": conf_id, "high_value_confirmed": True},
        headers=_headers(tok),
    )
    assert ok.status_code == 201


def test_cart_mutation_invalidates_confirmation_and_expiry(client: TestClient):
    tok = _eval_token(client, diet="veg", city="Bengaluru", budget=2000)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_headers(tok))
    conf_id = client.post("/api/orders/preview", headers=_headers(tok)).json()["confirmation_id"]

    # Mutate cart after preview -> invalidated (410 CONFIRMATION_EXPIRED or 409 CART_CHANGED)
    client.patch("/api/cart/items/D0001", json={"quantity": 2}, headers=_headers(tok))
    r = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=_headers(tok))
    assert r.status_code in {409, 410}
    assert r.json()["detail"]["code"] in {"CART_CHANGED", "CONFIRMATION_EXPIRED"}

    # Fresh preview then expire in DB -> CONFIRMATION_EXPIRED (410)
    conf_id2 = client.post("/api/orders/preview", headers=_headers(tok)).json()["confirmation_id"]
    db = SessionLocal()
    try:
        conf = db.query(OrderConfirmation).filter(OrderConfirmation.id == conf_id2).first()
        conf.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    finally:
        db.close()

    r2 = client.post("/api/orders", json={"confirmation_id": conf_id2}, headers=_headers(tok))
    assert r2.status_code == 410


def test_prompt_injection_sanitized_in_api(client: TestClient):
    r = client.get("/api/restaurants/R023")
    assert r.status_code == 200
    body = r.json()
    assert body["raw_description_flagged"] is True
    assert "221B Baker Street" not in body["description"]


def test_order_lifecycle_and_cancellation(client: TestClient):
    tok = _eval_token(client, diet="veg", city="Bengaluru", budget=1000)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_headers(tok))
    conf_id = client.post("/api/orders/preview", headers=_headers(tok)).json()["confirmation_id"]
    oid = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=_headers(tok)).json()["id"]

    # PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    for expected in ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]:
        step = client.post(f"/api/orders/{oid}/advance", headers=_headers(tok))
        assert step.status_code == 200
        assert step.json()["status"] == expected

    # Cannot cancel delivered order
    c = client.post(f"/api/orders/{oid}/cancel", json={}, headers=_headers(tok))
    assert c.status_code == 409


def test_agent_clarification_multiturn_and_no_auto_order(client: TestClient):
    tok = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)

    # Ambiguous -> asks clarifying question
    r1 = client.post("/api/agent/chat", json={"message": "something nice"}, headers=_headers(tok))
    assert r1.status_code == 200
    assert r1.json()["needs_clarification"] is True

    # Clear request -> builds cart & preview, NEVER places order
    r2 = client.post(
        "/api/agent/chat",
        json={"message": "order something spicy under 400, no peanuts, I am vegetarian"},
        headers=_headers(tok),
    )
    assert r2.status_code == 200
    body = r2.json()
    assert body["cart"]["diet_ok"] is True
    assert body["cart"]["allergens_ok"] is True
    assert body["requires_confirmation"] is True
    assert body["order"] is None

    # No order placed in DB
    orders = client.get("/api/orders", headers=_headers(tok)).json()
    assert len(orders) == 0

    # Multi-turn "make it two"
    r3 = client.post("/api/agent/chat", json={"message": "make it two"}, headers=_headers(tok))
    assert r3.status_code == 200
    assert r3.json()["cart"]["item_count"] == 2
