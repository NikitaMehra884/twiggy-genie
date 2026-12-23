# Deployment Guide — Twiggy Genie

## Docker Compose (Backend + PostgreSQL)
```bash
docker compose up --build
```

## Vercel (Frontend)
1. Import `frontend/` in Vercel.
2. Set `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_MCP_URL` to your deployed FastAPI backend URL.
3. Deploy (`npm run build`).

## Environment Variables
See `.env.example` for all supported configuration variables (`DATABASE_URL`, `JWT_SECRET`, `CORS_ORIGINS`, `LLM_PROVIDER`, `OPENAI_API_KEY`).
