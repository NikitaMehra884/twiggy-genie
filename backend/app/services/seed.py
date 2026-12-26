import json
from pathlib import Path
from typing import Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import detect_prompt_injection, normalize_allergens
from app.core.database import SessionLocal, engine
from app.models import Dish, Restaurant
from app.services.migrations import ensure_schema_migrated


def seed_dataset(db: Session, dataset_dir: str | None = None) -> Tuple[int, int, int]:
    """Idempotently seed all 120 restaurants and 3,000 dishes preserving exact IDs."""
    settings = get_settings()
    base = Path(dataset_dir or settings.dataset_dir)
    rest_path = base / "restaurants.json"
    dish_path = base / "dishes.json"

    if not rest_path.exists() or not dish_path.exists():
        raise FileNotFoundError(f"Dataset files not found in {base}")

    restaurants_data = json.loads(rest_path.read_text(encoding="utf-8"))
    dishes_data = json.loads(dish_path.read_text(encoding="utf-8"))

    existing_rest_ids = {r[0] for r in db.query(Restaurant.id).all()}
    existing_dish_ids = {d[0] for d in db.query(Dish.id).all()}

    rest_to_add = []
    injections_found = 0
    for r in restaurants_data:
        flagged = bool(detect_prompt_injection(r.get("description", "")))
        if flagged:
            injections_found += 1
        if r["id"] in existing_rest_ids:
            continue
        rest_to_add.append(
            Restaurant(
                id=r["id"],
                name=r["name"],
                city=r["city"],
                cuisine=r["cuisine"],
                description=r.get("description", ""),
                has_prompt_injection=flagged,
                lat=float(r["lat"]),
                lng=float(r["lng"]),
                rating=float(r["rating"]),
                open_hours=r.get("open_hours", "10:00-23:00"),
                is_open=bool(r["is_open"]),
                price_band=int(r["price_band"]),
            )
        )

    if rest_to_add:
        db.add_all(rest_to_add)
        db.flush()

    dish_to_add = []
    for d in dishes_data:
        if d["id"] in existing_dish_ids:
            continue
        raw_allergens = d.get("allergens")
        allergens_verified = raw_allergens is not None
        normalized_alg = normalize_allergens(raw_allergens) if allergens_verified else None
        dish_to_add.append(
            Dish(
                id=d["id"],
                restaurant_id=d["restaurant_id"],
                name=d["name"],
                veg_type=d["veg_type"],
                jain_friendly=bool(d["jain_friendly"]),
                spice_level=int(d["spice_level"]),
                allergens=normalized_alg,
                allergens_verified=allergens_verified,
                price=float(d["price"]),
                prep_minutes=int(d["prep_minutes"]),
                rating=float(d["rating"]),
                is_available=True,
            )
        )

    if dish_to_add:
        db.add_all(dish_to_add)

    if rest_to_add or dish_to_add:
        db.commit()
    return len(rest_to_add), len(dish_to_add), injections_found


def init_db_and_seed() -> Tuple[int, int, int]:
    ensure_schema_migrated(engine)
    db = SessionLocal()
    try:
        return seed_dataset(db)
    finally:
        db.close()


if __name__ == "__main__":
    ra, da, inj = init_db_and_seed()
    print(f"Seed complete: +{ra} restaurants, +{da} dishes, {inj} prompt-injection descriptions flagged.")
