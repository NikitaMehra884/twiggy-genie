# Architecture — Twiggy Genie

## High-Level System Diagram

```mermaid
flowchart LR
  User["User / Next.js Web App"] -->|REST + SSE + JWT| API["FastAPI Commerce API"]
  Inspector["MCP Inspector / Claude / Cursor"] -->|Streamable HTTP + Bearer JWT| MCP["/mcp Server (MCP Python SDK)"]
  API --> Agent["Genie AI Agent"]
  Agent --> Commerce["Commerce Service"]
  MCP --> Commerce
  Commerce --> Safety["Deterministic Safety Engine"]
  Commerce --> ETA["Deterministic Haversine ETA Model"]
  Commerce --> DB[("PostgreSQL / SQLite")]
```

## Confirmation Sequence Diagram

```mermaid
sequenceDiagram
  participant U as User
  participant A as Genie Agent / MCP Client
  participant S as Safety Engine & DB
  U->>A: "Order spicy veg under 300"
  A->>S: search_restaurants + get_menu + add_to_cart
  S-->>A: Cart validated (diet, allergens, open status)
  A->>S: preview_order()
  S-->>A: confirmation_id (cnf_...) + cart_hash + expires_at
  A-->>U: Show cart preview & ask explicit confirmation
  U->>A: Confirm Order (and separate approval if > ₹2,000)
  A->>S: place_order(confirmation_id, high_value_confirmed)
  S-->>A: Atomic consume confirmation -> Order PLACED
```

## ETA Model
`ETA = dish.prep_minutes + travel_minutes`
where:
- `road_km = haversine_km(restaurant.lat, restaurant.lng, user.lat, user.lng) * 1.25`
- `travel_minutes = max(5, ceil((road_km / 25.0) * 60) + 3)`
- If user coordinates are demo city-center coordinates, `eta_verified = false` is explicitly returned.
