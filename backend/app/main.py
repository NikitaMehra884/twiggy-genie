from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.core.config import get_settings
from app.mcp.server import build_mcp_asgi_app, mcp_server
from app.services.seed import init_db_and_seed


settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_runtime_security()
    # Ensure database schema exists and dataset is seeded idempotently
    init_db_and_seed()
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    version="1.0.0",
    description=(
        "Twiggy Commerce API, Deterministic Safety Engine, Genie AI Agent, "
        "and authenticated Streamable HTTP MCP Server (/mcp)."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex.strip() or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)

app.include_router(api_router)

# Mount real authenticated Streamable HTTP MCP Server at /mcp
mcp_asgi_app = build_mcp_asgi_app()
app.mount("/mcp", mcp_asgi_app)
