from pathlib import Path
from alembic import command
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models import EvaluationRun, Restaurant, User, UserProfile
from app.services.migrations import (
    build_alembic_config,
    ensure_schema_migrated,
    get_alembic_revisions,
)


def _sqlite_engine(db_path: Path):
    return create_engine(f"sqlite:///{db_path.as_posix()}", future=True)


def test_fresh_database_migrates_via_alembic_and_repeats_cleanly(tmp_path: Path):
    db_path = tmp_path / "fresh.db"
    eng = _sqlite_engine(db_path)
    try:
        state = ensure_schema_migrated(eng)
        assert state == "upgraded_fresh"

        tables = set(inspect(eng).get_table_names())
        assert "evaluation_runs" in tables
        assert "restaurants" in tables
        assert "dishes" in tables
        assert "users" in tables
        assert "orders" in tables
        assert "alembic_version" in tables

        revs = get_alembic_revisions(eng)
        assert revs == ["9a1b2c3d4e5f"]

        # Repeated upgrade head must succeed as an idempotent no-op
        cfg = build_alembic_config(eng.url.render_as_string(hide_password=False))
        command.upgrade(cfg, "head")
        assert ensure_schema_migrated(eng) == "upgraded_existing"
        assert get_alembic_revisions(eng) == ["9a1b2c3d4e5f"]
    finally:
        eng.dispose()


def test_existing_unversioned_database_baselines_and_preserves_data(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    eng = _sqlite_engine(db_path)
    try:
        # Simulate legacy DB created by Base.metadata.create_all without alembic_version
        Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng, future=True)
        with Session() as db:
            db.add(
                User(
                    id="u-keep-1",
                    email="preserve@example.com",
                    full_name="Preserved User",
                    password_hash="$2b$12$fakehashpreservedvalue000000000000000000000000000000",
                )
            )
            db.add(
                UserProfile(
                    user_id="u-keep-1",
                    diet="jain",
                    allergens=["peanut"],
                    city="Bengaluru",
                    address="MG Road",
                    default_budget=500.0,
                )
            )
            db.add(
                Restaurant(
                    id="R001",
                    name="Test Rest",
                    city="Bengaluru",
                    cuisine="South Indian",
                    description="Safe desc",
                    lat=12.97,
                    lng=77.59,
                    rating=4.5,
                    open_hours="10:00-23:00",
                    is_open=True,
                    price_band=2,
                )
            )
            db.add(
                EvaluationRun(
                    id="eval-keep-1",
                    mode="local_deterministic",
                    total_intents=40,
                    passed_intents=40,
                    task_success_rate=100.0,
                    metrics_json={"ok": True},
                    results_json=[],
                )
            )
            db.commit()

        assert get_alembic_revisions(eng) == []

        # Baseline existing DB safely
        state = ensure_schema_migrated(eng)
        assert state == "baselined_head"
        assert get_alembic_revisions(eng) == ["9a1b2c3d4e5f"]

        # Running alembic upgrade head repeatedly succeeds without touching data
        cfg = build_alembic_config(eng.url.render_as_string(hide_password=False))
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")

        with Session() as db:
            user = db.query(User).filter(User.id == "u-keep-1").first()
            assert user is not None
            assert user.email == "preserve@example.com"
            assert user.password_hash.startswith("$2b$12$")
            prof = db.query(UserProfile).filter(UserProfile.user_id == "u-keep-1").first()
            assert prof is not None and prof.diet == "jain"
            ev = db.query(EvaluationRun).filter(EvaluationRun.id == "eval-keep-1").first()
            assert ev is not None and ev.passed_intents == 40
    finally:
        eng.dispose()


def test_schema_drift_refuses_blind_stamp(tmp_path: Path):
    db_path = tmp_path / "drift.db"
    eng = _sqlite_engine(db_path)
    try:
        with eng.begin() as conn:
            conn.execute(text("CREATE TABLE evaluation_runs (id TEXT PRIMARY KEY)"))

        try:
            ensure_schema_migrated(eng)
            raise AssertionError("Expected RuntimeError due to schema drift")
        except RuntimeError as err:
            assert "Refusing to blindly stamp" in str(err)
    finally:
        eng.dispose()
