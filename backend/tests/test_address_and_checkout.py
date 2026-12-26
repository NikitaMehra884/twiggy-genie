import uuid

from fastapi.testclient import TestClient


def _headers(token: str):
    return {"Authorization": f"Bearer {token}"}


def test_real_signup_without_address_cannot_preview_or_place_order(client: TestClient):
    email = f"noaddr_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword123",
            "full_name": "No Address User",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": [],
            "default_budget": 1000,
        },
    )
    assert r.status_code == 201, r.text
    token = r.json()["token"]
    assert r.json()["user"]["address"] == ""

    # Add a safe dish
    add = client.post("/api/cart/items", json={"dish_id": "D0011", "quantity": 1}, headers=_headers(token))
    assert add.status_code == 200, add.text

    # Preview must fail with ADDRESS_REQUIRED
    prev = client.post("/api/orders/preview", headers=_headers(token))
    assert prev.status_code == 422, prev.text
    assert prev.json()["detail"]["code"] == "ADDRESS_REQUIRED"


def test_address_snapshot_and_invalidation_on_change(client: TestClient):
    email = f"addr_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": "StrongPassword123",
            "full_name": "Address User",
            "phone": "+91 98765 43210",
            "address": "42 Indiranagar 100ft Rd, Bengaluru",
            "landmark": "Near Metro",
            "postal_code": "560038",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": [],
            "default_budget": 1000,
        },
    )
    assert r.status_code == 201, r.text
    token = r.json()["token"]
    assert r.json()["user"]["phone"] == "+91 98765 43210"
    assert r.json()["user"]["is_demo_address"] is False

    # Add safe dish and preview
    add = client.post("/api/cart/items", json={"dish_id": "D0011", "quantity": 1}, headers=_headers(token))
    assert add.status_code == 200
    prev1 = client.post("/api/orders/preview", headers=_headers(token))
    assert prev1.status_code == 200
    conf1 = prev1.json()["confirmation_id"]
    assert "42 Indiranagar 100ft Rd" in prev1.json()["delivery_address"]
    assert "Near Metro" in prev1.json()["delivery_address"]
    assert "560038" in prev1.json()["delivery_address"]

    # Change address -> old confirmation must be invalidated
    upd = client.put(
        "/api/profile",
        json={"address": "99 Koramangala 4th Block, Bengaluru", "landmark": "Sony Signal", "postal_code": "560034"},
        headers=_headers(token),
    )
    assert upd.status_code == 200
    stale = client.post("/api/orders", json={"confirmation_id": conf1}, headers=_headers(token))
    assert stale.status_code in (409, 410), stale.text

    # Fresh preview & place order stores the new address snapshot
    prev2 = client.post("/api/orders/preview", headers=_headers(token))
    assert prev2.status_code == 200
    conf2 = prev2.json()["confirmation_id"]
    placed = client.post("/api/orders", json={"confirmation_id": conf2}, headers=_headers(token))
    assert placed.status_code == 201
    order_id = placed.json()["id"]
    assert "99 Koramangala 4th Block" in placed.json()["delivery_address"]

    # Editing profile address later MUST NOT modify the placed order snapshot
    client.put(
        "/api/profile",
        json={"address": "10 Whitefield Main Rd, Bengaluru", "landmark": "", "postal_code": "560066"},
        headers=_headers(token),
    )
    tracked = client.get(f"/api/orders/{order_id}", headers=_headers(token))
    assert tracked.status_code == 200
    assert "99 Koramangala 4th Block" in tracked.json()["delivery_address"]
