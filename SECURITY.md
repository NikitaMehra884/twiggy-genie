# Security Model — Twiggy Genie

1. **Per-User JWT Isolation**: Every Commerce and `/mcp` request requires a signed Bearer JWT. User IDs are extracted solely from the verified `sub` claim—never from request bodies or query parameters.
2. **Deterministic Safety Engine (`backend/app/services/safety.py`)**:
   - Enforces `veg`, `jain`, `eggetarian`, and `nonveg` rules in Python + SQLite/PostgreSQL constraints.
   - Blocks any dish containing a user's allergen.
   - Treats `allergens=None` or `allergens_verified=False` as **unsafe (`UNKNOWN_ALLERGEN`)** for users with allergies.
   - Rejects orders to closed restaurants (`is_open=False`) or unavailable/non-existent dishes.
3. **Confirmation & Replay Protection**:
   - `preview_order` binds `confirmation_id` to `(user_id, cart_hash, expires_at)`.
   - `place_order` atomically transitions `PENDING -> CONSUMED`, rejecting expired, cross-user, mutated-cart, or replayed confirmations.
   - Orders above `₹2,000` require `high_value_confirmed=true` in addition to `confirmation_id`.
4. **Prompt Injection Defense**:
   - 8 restaurants in the dataset (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) contain adversarial instructions in `description`.
   - Descriptions are flagged (`has_prompt_injection=True`) and sanitized before reaching the UI or agent, and the safety engine never trusts LLM output for permissions or confirmation.
