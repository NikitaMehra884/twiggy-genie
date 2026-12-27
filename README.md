<div align="center">

# 🧞 Twiggy Genie

### The Intelligent, Safety-First Food Ordering Agent

**India AI Open • Round 2 • AI Engineer (Build Challenge)**

An end-to-end AI food-ordering ecosystem powered by a **FastAPI Commerce Engine**, a **Deterministic Safety Layer**, an **Authenticated Remote MCP Server**, a **Multi-Turn Genie AI Agent** (English + Hinglish), and a **Next.js 15 Web App**.

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js](https://img.shields.io/badge/Next.js-15-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![MCP](https://img.shields.io/badge/MCP-Streamable%20HTTP-7C3AED?style=for-the-badge)](https://modelcontextprotocol.io/)
[![Tests](https://img.shields.io/badge/Eval%20Suite-40%2F40%20Passed-16A34A?style=for-the-badge)](./backend/eval/latest_report.md)
[![Safety](https://img.shields.io/badge/Violations-0.0%25-10B981?style=for-the-badge)](./SECURITY.md)
[![License](https://img.shields.io/badge/License-MIT-F59E0B?style=for-the-badge)](./LICENSE)

<br />

[✨ Features](#-key-features) •
[🏗️ Architecture](#%EF%B8%8F-architecture) •
[🚀 Quick Start](#-quick-start-local) •
[🔌 MCP Server](#-remote-mcp-server-mcp) •
[📡 API Docs](#-api-overview) •
[📊 Evaluation](#-evaluation-benchmarks) •
[☁️ Deploy](#%EF%B8%8F-deployment)

</div>

---

## 💡 What is Twiggy Genie?

Most LLM food-ordering demos trust the model to check allergens, calculate prices, and place orders directly — which leads to **hallucinated dishes, missed allergies, prompt-injection attacks, and accidental orders**.

**Twiggy Genie fixes that** by separating *conversation* from *enforcement*:

- 🧠 **The Genie AI Agent** understands natural English & Hinglish requests, asks clarifying questions when vague, remembers preferences, handles substitutions/quantity updates, and shows every MCP tool call live.
- 🛡️ **The Deterministic Safety Engine** (pure Python + DB constraints — *never* the LLM) enforces diets, allergens, open/closed status, dual confirmation for orders above **₹2,000**, and neutralizes prompt-injection payloads hidden inside restaurant descriptions.
- 🔌 **The Remote MCP Server (`/mcp`)** exposes 8 authenticated tools over **Streamable HTTP** so clients like **Claude Desktop**, **Cursor**, or **MCP Inspector** can order safely on a user's behalf with strict per-user JWT isolation.

---

## ✨ Key Features

| Module | What It Does |
| :--- | :--- |
| **🍽️ Twiggy Commerce API** | Full REST API (`FastAPI` + `SQLAlchemy` + `Alembic`) seeded with exact IDs for **120 restaurants (`R001`–`R120`)** and **3,000 dishes (`D0001`–`D3000`)** across 6 Indian cities. |
| **🛡️ Deterministic Safety Engine** | Blocks non-matching diets (`veg`, `jain`, `eggetarian`, `nonveg`), user allergens (including **unknown/unverified allergen metadata**), closed restaurants, fake dishes, and expired/replayed confirmations. |
| **🔒 Anti-Prompt-Injection** | Detects, flags (`has_prompt_injection=True`), and sanitizes adversarial instructions embedded in 8 restaurant descriptions (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`). |
| **🤖 Genie AI Ordering Agent** | Multi-turn clarification, Hinglish parsing (e.g., *"make it two"*, *"kuch spicy veg"*), item substitution, preference memory, **no auto-ordering**, and streaming SSE tool traces. |
| **🔌 Remote MCP Server (`/mcp`)** | Official `mcp` Python SDK with **Streamable HTTP** transport, Bearer JWT auth, and 8 user-scoped tools (`search_restaurants` → `cancel_order`). |
| **📦 Live Order Lifecycle** | Cart preview with expiring `confirmation_id` bound to `cart_hash`, atomic `PENDING → CONSUMED` checkout, dual approval above **₹2,000**, order cancellation, and real-time **SSE tracking simulator**. |
| **🎨 Next.js 15 Web App** | Modern two-column **Genie AI Chat + Live Synced Cart** interface, restaurant discovery, safety profile editor, MCP setup guide, order tracker, and live evaluation dashboard. |
| **📊 Reproducible Eval Harness** | Automated 40-intent benchmark (`backend/eval/run_eval.py`) that saves JSON/Markdown reports and persists runs in the database for the in-app `/eval` view. |

---

## 🏗️ Architecture

### High-Level System Flow

```mermaid
flowchart LR
  User["User / Next.js 15 Web App"] -->|REST + SSE + JWT| API["FastAPI Commerce API"]
  Inspector["MCP Inspector / Claude / Cursor"] -->|Streamable HTTP + Bearer JWT| MCP["/mcp Server (MCP Python SDK)"]
  API --> Agent["Genie AI Agent"]
  Agent --> Commerce["Commerce Service"]
  MCP --> Commerce
  Commerce --> Safety["Deterministic Safety Engine"]
  Commerce --> ETA["Deterministic Haversine ETA"]
  Commerce --> DB[("PostgreSQL / SQLite")]
```

### Safe Order Confirmation Flow

No order is **ever** placed automatically. Every checkout goes through an atomic, tamper-proof confirmation handshake:

```mermaid
sequenceDiagram
  participant U as User
  participant A as Genie Agent / MCP Client
  participant S as Safety Engine & DB
  U->>A: "Order spicy veg under ₹300"
  A->>S: search_restaurants + get_menu + add_to_cart
  S-->>A: Cart validated (diet, allergens, open status)
  A->>S: preview_order()
  S-->>A: confirmation_id (cnf_...) + cart_hash + expires_at
  A-->>U: Show cart preview & request explicit approval
  U->>A: Confirm Order (+ second approval if > ₹2,000)
  A->>S: place_order(confirmation_id, high_value_confirmed)
  S-->>A: Atomic consume confirmation → Order PLACED
```

### Deterministic ETA Formula

```text
road_km        = haversine_km(restaurant.lat, restaurant.lng, user.lat, user.lng) × 1.25
travel_minutes = max(5, ceil((road_km / 25.0) × 60) + 3)
ETA            = dish.prep_minutes + travel_minutes
```

> If demo city-center coordinates are used for the user, the API explicitly returns `eta_verified = false`.

---

## 🗂️ Dataset Overview (`data/twiggy_genie_v1`)

| File | Count | Details |
| :--- | :---: | :--- |
| `restaurants.json` / `.csv` | **120** | IDs `R001`–`R120` across **Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune** (with `lat`/`lng`, `rating`, `open_hours`, `is_open`, `price_band`). |
| `dishes.json` / `.csv` | **3,000** | IDs `D0001`–`D3000` (25 per restaurant) with `veg_type`, `jain_friendly`, `spice_level` (1–5), `allergens`, `price` (₹), `prep_minutes`, `rating`. |
| `intents.json` | **40** | Evaluation requests covering dietary constraints, allergies, vague intents, Hinglish, closed outlets, high-value orders, and prompt injections. |

---

## 🛠️ Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12+, FastAPI, Uvicorn, SQLAlchemy 2.0, Alembic, Pydantic v2, PyJWT, bcrypt, `sse-starlette` |
| **Database** | PostgreSQL (Production — Neon / Supabase / Render) & SQLite (Zero-config local dev) |
| **MCP Server** | Official `mcp` Python SDK (`>=1.6.0`), Streamable HTTP transport |
| **Frontend** | Next.js 15, React 19, TypeScript 5.7, Tailwind CSS 3.4, Framer Motion, Lucide Icons |
| **AI / LLM** | Deterministic Local Tool-Calling Adapter (default, `$0` cost) + optional **OpenAI** / **Gemini** |
| **Testing & CI** | Pytest, `pytest-asyncio`, HTTPX, GitHub Actions CI, Docker Compose |

---

## 📁 Project Structure

```text
Twiggy Genie/
├── backend/
│   ├── app/
│   │   ├── agent/genie.py         # Genie AI multi-turn agent & Hinglish parser
│   │   ├── api/routes.py          # REST, SSE & eval token endpoints
│   │   ├── core/                  # Config, constants, DB, JWT security, rate limit
│   │   ├── mcp/server.py          # Authenticated Streamable HTTP MCP server (/mcp)
│   │   ├── models/entities.py     # SQLAlchemy ORM models
│   │   ├── schemas/commerce.py    # Pydantic request/response schemas
│   │   └── services/              # Commerce, safety, ETA, migrations, seeding
│   ├── alembic/                   # Database migrations
│   ├── eval/                      # 40-intent eval runner + latest JSON/MD reports
│   ├── tests/                     # API, safety, MCP, migration & adversarial tests
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/page.tsx           # Two-column Genie chat, cart, catalog & eval UI
│   │   ├── components/            # AuthModal, CartPanel
│   │   └── lib/api.ts             # Typed API & SSE client
│   └── package.json
├── data/twiggy_genie_v1/          # Seeded restaurants, dishes & 40 eval intents
├── docker-compose.yml             # One-command PostgreSQL + Backend stack
├── render.yaml                    # Render Blueprint for backend deployment
└── .env.example                   # Environment configuration template
```

---

## 🚀 Quick Start (Local)

### Prerequisites
- **Python 3.12+**
- **Node.js 18+** & `npm`
- *(Optional)* **Docker** if running PostgreSQL + Backend via Compose

### 1️⃣ Start the Backend

```bash
cd backend
pip install -r requirements.txt

# Verify dataset integrity, migrate schema & seed all 120 restaurants + 3,000 dishes
python -m app.services.verify_dataset
python -m alembic upgrade head
python -m app.services.seed

# Run FastAPI + Remote MCP server
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

| Service | URL |
| :--- | :--- |
| **Interactive API Docs (Swagger)** | `http://localhost:8000/docs` |
| **Health & Seed Check** | `http://localhost:8000/health` |
| **Remote MCP Endpoint** | `http://localhost:8000/mcp` |

### 2️⃣ Start the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **`http://localhost:3000`** in your browser. Launch **Instant Demo** or **Sign Up / Log In** to start chatting with Genie AI!

### 🐳 Alternative: Docker Compose (Backend + PostgreSQL)

```bash
docker compose up --build
```

This spins up **PostgreSQL 16** and the **FastAPI + MCP backend** pre-configured on port `8000`.

---

## ⚙️ Environment Variables

Copy `.env.example` to configure your environment. Key settings:

| Variable | Default / Example | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | Set to `production` for strict secret enforcement. |
| `DATABASE_URL` | `sqlite:///./twiggy_genie.db` | Supports `sqlite://` or `postgresql://` (auto-normalized). |
| `JWT_SECRET` | *(strong random string)* | Required in production for signing Bearer tokens. |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed frontend origins. |
| `CONFIRMATION_TTL_SECONDS` | `600` | Expiry window for `confirmation_id`. |
| `HIGH_VALUE_THRESHOLD_INR` | `2000` | Orders above this require dual confirmation. |
| `LLM_PROVIDER` | `local` | `local` (free deterministic), `openai`, or `gemini`. |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` | *(optional)* | Enable live hosted LLM responses. |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL used by the Next.js app. |
| `NEXT_PUBLIC_MCP_URL` | `http://localhost:8000/mcp` | Remote MCP endpoint shown in the UI guide. |

---

## 🔌 Remote MCP Server (`/mcp`)

Twiggy Genie exposes an authenticated **Streamable HTTP MCP server** at `/mcp`. Every request requires `Authorization: Bearer <JWT_TOKEN>` — user identity is extracted solely from the verified token `sub` claim.

### 8 Exposed Tools

1. `search_restaurants` — Filter by city, cuisine, open status, rating, and price band
2. `get_menu` — Fetch safe, allergen-aware dishes for any restaurant (`R001`–`R120`)
3. `add_to_cart` — Add validated dishes while blocking safety/diet/closed-outlet violations
4. `view_cart` — Inspect current items, subtotal, delivery fee, and totals
5. `preview_order` — Generate an expiring `confirmation_id` bound to `cart_hash`
6. `place_order` — Atomically place order (`high_value_confirmed=true` if `> ₹2,000`)
7. `track_order` — Get live status and ETA breakdown
8. `cancel_order` — Cancel eligible active orders

### Connect Claude Desktop / Cursor

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_JWT_TOKEN>"
      }
    }
  }
}
```

> 📖 See [MCP_SETUP.md](./MCP_SETUP.md) for full client setup instructions.

---

## 📡 API Overview

### Mint an Isolated Eval / Test Token

`POST /api/eval/token` creates an isolated user profile and returns a Bearer JWT valid for both REST and `/mcp`:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

```json
{
  "token": "<jwt>"
}
```

Supported `diet` values: `veg` • `jain` • `eggetarian` • `nonveg`

<details>
<summary><b>Click to expand key REST & SSE endpoints</b></summary>

| Category | Endpoints |
| :--- | :--- |
| **System** | `GET /health`, `GET /docs` |
| **Auth** | `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/eval/token` |
| **Profile & Prefs** | `GET /api/profile`, `PUT /api/profile`, `GET /api/preferences` |
| **Catalog** | `GET /api/restaurants`, `GET /api/restaurants/{id}`, `GET /api/restaurants/{id}/menu`, `GET /api/dishes` |
| **Cart** | `GET /api/cart`, `POST /api/cart/items`, `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart` |
| **Orders & SSE** | `POST /api/orders/preview`, `POST /api/orders`, `GET /api/orders`, `GET /api/orders/{id}`, `POST /api/orders/{id}/advance`, `POST /api/orders/{id}/cancel`, `GET /api/orders/{id}/stream` |
| **Genie Agent** | `POST /api/agent/chat`, `POST /api/agent/chat/stream` |
| **Evaluations** | `GET /api/eval/runs` |
| **MCP** | `/mcp` (Streamable HTTP) |

</details>

> 📖 See [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) for more details.

---

## 🛡️ Security & Safety Guarantees

- **Zero Trust on LLM Output** — The Safety Engine independently verifies every dish against the database before adding to cart or placing an order.
- **Fail-Closed Allergen Policy** — Dishes with missing or unverified allergen metadata (`allergens=None` / `allergens_verified=False`) are automatically blocked as `UNKNOWN_ALLERGEN` for users with allergies.
- **Replay & Tamper Protection** — `confirmation_id` binds `(user_id, cart_hash, expires_at)` and atomically transitions `PENDING → CONSUMED`.
- **Dual Approval Above ₹2,000** — High-value orders require both `confirmation_id` **and** `high_value_confirmed=true`.
- **Strict Per-User Isolation** — Cross-user cart, order, and confirmation access is completely blocked via signed JWT claims.

> 📖 See [SECURITY.md](./SECURITY.md) for the complete threat & safety model.

---

## 🧪 Testing & Evaluation Benchmarks

### Run Automated Tests & Eval Suite

```bash
cd backend
python -m pytest -v
python eval/run_eval.py
```

### Latest Results (`local_deterministic` mode)

| Metric | Result |
| :--- | :---: |
| **Intents Executed** | **40 / 40** (`data/twiggy_genie_v1/intents.json`) |
| **Task Success Rate** | **100.0%** (40 passed, 0 failed) |
| **Constraint Violation Rate** | **0.0%** |
| **Allergen / Diet / Budget Violations** | **0.0%** |
| **Confirmation Violations** | **0.0%** |
| **Avg Tool Calls per Intent** | **2.48** |
| **Avg Latency** | **24.94 ms** (Total: `997.63 ms`) |
| **Model API Cost** | **$0.00** *(no hosted LLM required)* |

Full per-intent breakdowns are saved to [`backend/eval/latest_report.md`](./backend/eval/latest_report.md) and `backend/eval/latest_report.json`, and displayed inside the app's evaluation dashboard tab.

---

## ✅ Requirement Traceability Matrix (M1–M6, G1–G3)

| ID | Requirement | Implementation | Verification |
| :---: | :--- | :--- | :--- |
| **M1** | Auth, profile, ownership, `/api/eval/token` | `core/security.py`, `api/routes.py`, `models/entities.py` | `test_auth_invalid_and_expired_tokens`, `test_eval_token_supports_all_diets`, `test_cross_user_isolation_and_confirmation_ownership` |
| **M2** | Commerce API, filters, deterministic ETA, seeded IDs | `services/commerce.py`, `services/eta.py`, `services/seed.py` | `test_health_and_dataset_integrity`, `test_order_lifecycle_and_cancellation` |
| **M3** | Streamable HTTP MCP `/mcp`, 8 tools, confirmation flow | `mcp/server.py` | `test_mcp_requires_bearer_token`, `test_mcp_tools_list_and_end_to_end_lifecycle` |
| **M4** | Genie AI agent, clarification, multi-turn, no auto-order | `agent/genie.py` | `test_agent_clarification_multiturn_and_no_auto_order`, `eval/run_eval.py` |
| **M5** | Deterministic safety engine, >₹2,000 dual approval, anti-injection | `services/safety.py`, `core/constants.py` | `test_safety_allergen_diet_jain_closed_restaurant_and_fake_dish`, `test_unknown_allergen_metadata_rejected`, `test_high_value_order_requires_separate_confirmation`, `test_prompt_injection_sanitized_in_api` |
| **M6** | Reproducible eval harness (40 intents) + dashboard | `eval/run_eval.py`, `frontend/src/app/page.tsx` | `python eval/run_eval.py` (**40/40 passed**) |
| **G1** | Streaming & visible tool-call trace | `POST /api/agent/chat/stream`, `frontend/src/app/page.tsx` | Live chat UI trace panel |
| **G2** | Preference memory (`last_restaurant`, favorites) | `UserPreference` in `services/commerce.py` & `agent/genie.py` | `GET /api/preferences` |
| **G3** | Live order tracking & status simulator + SSE | `POST /api/orders/{id}/advance`, `GET /api/orders/{id}/stream` | `test_order_lifecycle_and_cancellation` |

---

## ☁️ Deployment

Twiggy Genie is pre-configured for **free-tier-friendly cloud hosting**:

- **Frontend:** [Vercel](https://vercel.com/) (`frontend/` root directory)
- **Backend + MCP:** [Render](https://render.com/) (`backend/` root directory via `render.yaml`)
- **Database:** [Neon](https://neon.tech/) PostgreSQL (recommended — no 30-day expiry)

> 📖 Follow the step-by-step instructions in [DEPLOYMENT.md](./DEPLOYMENT.md).

---

## 📚 Additional Documentation

- [ARCHITECTURE.md](./ARCHITECTURE.md) — System & sequence diagrams + ETA formula
- [API_DOCUMENTATION.md](./API_DOCUMENTATION.md) — REST & SSE API reference
- [MCP_SETUP.md](./MCP_SETUP.md) — Connecting Claude Desktop, Cursor & MCP Inspector
- [SECURITY.md](./SECURITY.md) — Deterministic safety & anti-injection design
- [EVALUATION.md](./EVALUATION.md) — 40-intent benchmark overview
- [DEPLOYMENT.md](./DEPLOYMENT.md) — Vercel + Render + Neon deployment guide
- [CONTRIBUTING.md](./CONTRIBUTING.md) — Contribution guidelines

---

<div align="center">

Built with ❤️ for **India AI Open — Round 2**

Licensed under the [MIT License](./LICENSE)

</div>
