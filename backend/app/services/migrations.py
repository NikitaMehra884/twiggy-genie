"""
Safe Alembic migration & baseline helper.

Handles three database states without ever dropping or wiping existing data:
1. Fresh database (no application tables): runs `alembic upgrade head`.
2. Legacy database created via `Base.metadata.create_all` (tables exist,
   `alembic_version` missing or empty): verifies the schema matches
   `Base.metadata` via `compare_metadata`, then safely stamps `head`.
   If schema drift is detected, raises RuntimeError instead of blindly stamping.
3. Versioned database (`alembic_version` already populated): runs
   `alembic upgrade head` (idempotent no-op when already at head).
"""
from __future__ import annotations

from pathlib import Path
from typing import List

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from app.core.config import BASE_DIR
from app.core.database import Base
import app.models  # noqa: F401  ensure all models are registered


ALEMBIC_INI_PATH = BASE_DIR / "alembic.ini"
ALEMBIC_SCRIPT_LOCATION = BASE_DIR / "alembic"


def build_alembic_config(database_url: str) -> Config:
    """Build an Alembic Config pointed explicitly at the given database_url."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(ALEMBIC_SCRIPT_LOCATION))
    # Escape '%' for ConfigParser interpolation safety
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return cfg


def get_schema_diffs(engine: Engine) -> List[tuple]:
    """Compare live DB schema against SQLAlchemy Base.metadata."""
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn)
        return compare_metadata(ctx, Base.metadata)


def get_alembic_revisions(engine: Engine) -> List[str]:
    inspector = inspect(engine)
    if "alembic_version" not in inspector.get_table_names():
        return []
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT version_num FROM alembic_version")).fetchall()
        return [r[0] for r in rows]


def ensure_schema_migrated(engine: Engine) -> str:
    """
    Safely bring the target engine's database to Alembic `head`.
    Returns one of: 'upgraded_fresh', 'baselined_head', 'upgraded_existing'.
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    app_tables = existing_tables - {"alembic_version"}
    revisions = get_alembic_revisions(engine)

    cfg = build_alembic_config(engine.url.render_as_string(hide_password=False))

    if not app_tables:
        command.upgrade(cfg, "head")
        return "upgraded_fresh"

    if not revisions:
        diffs = get_schema_diffs(engine)
        if diffs:
            formatted = "; ".join(str(d) for d in diffs[:10])
            raise RuntimeError(
                "Existing database has unversioned tables whose schema differs from "
                f"SQLAlchemy models. Refusing to blindly stamp Alembic head. Diffs: {formatted}"
            )
        command.stamp(cfg, "head")
        return "baselined_head"

    command.upgrade(cfg, "head")
    return "upgraded_existing"
