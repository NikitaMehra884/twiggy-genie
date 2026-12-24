# Twiggy Genie — The Intelligent Food Ordering Agent

**India AI Open | Round 2 | AI Engineer Build Challenge**

Twiggy Genie is a full-stack food-ordering ecosystem featuring:
- **Twiggy Commerce API** (`FastAPI` + `SQLAlchemy` + `Alembic` + `PostgreSQL`/`SQLite`) seeded with all **120 restaurants (`R001`–`R120`)** and **3,000 dishes (`D0001`–`D3000`)**
- **Deterministic Safety Engine** enforcing dietary restrictions (`veg`, `jain`, `eggetarian`, `nonveg`), allergens (including rejecting unknown allergen metadata), closed restaurants, high-value dual confirmation (`> ₹2,000`), and prompt-injection neutralization
- **Authenticated Remote MCP Server** (`/mcp`) using the official `mcp` Python SDK with Streamable HTTP transport and per-user Bearer JWT isolation
- **Genie AI Ordering Agent** with multi-turn clarification, item substitution, quantity updates, Hinglish parsing, preference memory, and visible MCP tool traces
- **Next.js + Tailwind + TypeScript Web App** with Genie AI two-column chat + live synced cart, restaurant discovery, order tracking simulator, safety profile, MCP setup guide, and live evaluation dashboard

---

## Quick Start (Local)

### 1. Backend
```bash
cd backend
pip install -r requirements.txt
python -m app.services.verify_dataset
python -m alembic upgrade head
python -m app.services.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
- API Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`
- Remote MCP Endpoint: `http://localhost:8000/mcp`

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

---

## Automated Test Token Contract

`POST /api/eval/token` creates an isolated test user and returns a Bearer JWT valid for both the REST Commerce API and `/mcp`:

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response:
```json
{
  "token": "<jwt>"
}
```

Supported `diet` values: `veg`, `jain`, `eggetarian`, `nonveg`.

---

## Running Tests & Evaluations

```bash
cd backend
python -m pytest -v
python eval/run_eval.py
```

Latest evaluation output is saved to `backend/eval/latest_report.json` and `backend/eval/latest_report.md` and stored in the `evaluation_runs` table for the `/eval` dashboard tab.

---

## Requirement Traceability Matrix (M1–M6, G1–G3)

| ID | Requirement | Implementation | Verification |
|---|---|---|---|
| **M1** | Auth, profile, ownership, `/api/eval/token` | `backend/app/core/security.py`, `backend/app/api/routes.py`, `backend/app/models/entities.py` | `test_auth_invalid_and_expired_tokens`, `test_eval_token_supports_all_diets`, `test_cross_user_isolation_and_confirmation_ownership` |
| **M2** | Commerce API, filters, deterministic ETA, seeded IDs | `backend/app/services/commerce.py`, `backend/app/services/eta.py`, `backend/app/services/seed.py` | `test_health_and_dataset_integrity`, `test_order_lifecycle_and_cancellation` |
| **M3** | Streamable HTTP MCP `/mcp`, 8 tools, confirmation flow | `backend/app/mcp/server.py` | `test_mcp_requires_bearer_token`, `test_mcp_tools_list_and_end_to_end_lifecycle` |
| **M4** | Genie AI agent, clarification, multi-turn, no auto-order | `backend/app/agent/genie.py` | `test_agent_clarification_multiturn_and_no_auto_order`, `backend/eval/run_eval.py` |
| **M5** | Deterministic safety engine, >₹2000 dual approval, anti-injection | `backend/app/services/safety.py`, `backend/app/core/constants.py` | `test_safety_allergen_diet_jain_closed_restaurant_and_fake_dish`, `test_unknown_allergen_metadata_rejected`, `test_high_value_order_requires_separate_confirmation`, `test_prompt_injection_sanitized_in_api` |
| **M6** | Reproducible eval harness (40 intents) + dashboard | `backend/eval/run_eval.py`, `frontend/src/app/page.tsx` | `python eval/run_eval.py` (40/40 passed) |
| **G1** | Streaming & visible tool-call trace | `POST /api/agent/chat/stream`, `frontend/src/app/page.tsx` | Live chat UI trace panel |
| **G2** | Preference memory (`last_restaurant`, favorites) | `UserPreference` in `backend/app/services/commerce.py` & `genie.py` | `GET /api/preferences` |
| **G3** | Live order tracking & status simulator + SSE | `POST /api/orders/{id}/advance`, `GET /api/orders/{id}/stream` | `test_order_lifecycle_and_cancellation` |
