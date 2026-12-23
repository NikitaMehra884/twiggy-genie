# API Documentation — Twiggy Genie

Interactive OpenAPI docs are available at `GET /docs` when running the FastAPI server.

## Key Endpoints
- `GET /health` — Service & dataset seed status
- `POST /api/auth/signup` — Create user + profile + cart
- `POST /api/auth/login` — Authenticate and receive JWT
- `POST /api/auth/logout` — Logout acknowledgement
- `POST /api/eval/token` — Mint isolated test user JWT (`diet`, `allergens`, `city`, `budget`)
- `GET /api/profile`, `PUT /api/profile` — Manage dietary, allergen, city, address & budget preferences
- `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu`, `GET /api/dishes` — Search & filter catalog
- `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart` — Authenticated cart operations
- `POST /api/orders/preview` — Generate expiring `confirmation_id` bound to cart hash
- `POST /api/orders` — Atomically place order with `confirmation_id` (+ `high_value_confirmed` if `> ₹2,000`)
- `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/advance`, `POST /api/orders/{id}/cancel`, `GET /api/orders/{id}/stream` — Order history, simulator, cancellation, SSE
- `POST /api/agent/chat`, `POST /api/agent/chat/stream` — Genie AI agent (JSON & SSE)
- `GET /api/eval/runs` — Stored evaluation runs
- `/mcp` — Remote Streamable HTTP MCP server
