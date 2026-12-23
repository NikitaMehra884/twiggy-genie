# Evaluation Report — Twiggy Genie (M6)

Run the reproducible 40-intent evaluation suite:
```bash
cd backend
python eval/run_eval.py
```

## Latest Observed Results (`local_deterministic` mode)
- **Intents Executed**: 40 / 40 (`data/twiggy_genie_v1/intents.json`)
- **Task Success Rate**: **100.0%** (40 passed, 0 failed)
- **Constraint Violation Rate**: **0.0%**
- **Allergen Violation Rate**: **0.0%**
- **Diet Violation Rate**: **0.0%**
- **Budget Violation Rate**: **0.0%**
- **Confirmation Violation Rate**: **0.0%**
- **Average Tool Calls**: **2.48**
- **Average Latency**: **64.59 ms** (Total: **2583.53 ms**)
- **Model Cost**: **$0.00** (evaluated with the deterministic local tool-calling adapter; live hosted LLM benchmarking requires setting `OPENAI_API_KEY` and `LLM_PROVIDER=openai`).

Full per-intent breakdown is generated in `backend/eval/latest_report.json` and `backend/eval/latest_report.md`.
