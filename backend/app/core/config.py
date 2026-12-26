from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BASE_DIR.parent

INSECURE_DEFAULT_SECRETS = {
    "",
    "dev-only-change-me-in-production-twiggy-genie-2026",
    "change-this-to-a-long-random-secret-in-production",
    "change-this-in-production",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Twiggy Genie"
    app_env: str = "development"
    debug: bool = False

    database_url: str = f"sqlite:///{(BASE_DIR / 'twiggy_genie.db').as_posix()}"

    jwt_secret: str = "dev-only-change-me-in-production-twiggy-genie-2026"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    cors_origin_regex: str = ""

    confirmation_ttl_seconds: int = 600
    high_value_threshold_inr: int = 2000
    max_item_quantity: int = 20
    max_cart_items: int = 50
    delivery_fee_inr: int = 40
    free_delivery_threshold_inr: int = 499
    avg_delivery_speed_kmph: float = 25.0
    road_winding_factor: float = 1.25

    llm_provider: str = "local"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    mcp_public_url: str = "http://localhost:8000/mcp"
    dataset_dir: str = str(PROJECT_ROOT / "data" / "twiggy_genie_v1")

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg2://" + url[len("postgres://"):]
        if url.startswith("postgresql://"):
            return "postgresql+psycopg2://" + url[len("postgresql://"):]
        return url

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() == "production"

    def validate_runtime_security(self) -> None:
        if self.is_production and self.jwt_secret.strip() in INSECURE_DEFAULT_SECRETS:
            raise ValueError(
                "JWT_SECRET must be set to a strong random secret when APP_ENV=production."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
