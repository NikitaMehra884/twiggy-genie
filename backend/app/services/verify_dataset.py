"""
Official Dataset Integrity Verification Script (Phase 2).

Validates data/twiggy_genie_v1/:
- Presence of all 6 official files (README.md, restaurants.json, restaurants.csv, dishes.json, dishes.csv, intents.json)
- JSON and CSV parsing and cross-format reconciliation
- Exact counts (120 restaurants R001-R120, 3000 dishes D0001-D3000, 40 intents)
- Unique IDs, valid foreign keys, valid prices, prep_minutes, coordinates, veg_type, spice_level
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_DATASET_DIR = PROJECT_ROOT / "data" / "twiggy_genie_v1"

REQUIRED_FILES = [
    "README.md",
    "restaurants.json",
    "restaurants.csv",
    "dishes.json",
    "dishes.csv",
    "intents.json",
]


def verify_dataset(dataset_dir: Path | str | None = None) -> Dict[str, Any]:
    base = Path(dataset_dir) if dataset_dir else DEFAULT_DATASET_DIR
    errors: List[str] = []

    missing_files = [f for f in REQUIRED_FILES if not (base / f).exists()]
    if missing_files:
        return {
            "ok": False,
            "dataset_dir": str(base),
            "errors": [f"Missing required files: {', '.join(missing_files)}"],
        }

    rests_json = json.loads((base / "restaurants.json").read_text(encoding="utf-8"))
    dishes_json = json.loads((base / "dishes.json").read_text(encoding="utf-8"))
    intents_json = json.loads((base / "intents.json").read_text(encoding="utf-8"))

    with (base / "restaurants.csv").open("r", encoding="utf-8", newline="") as f:
        rests_csv = list(csv.DictReader(f))
    with (base / "dishes.csv").open("r", encoding="utf-8", newline="") as f:
        dishes_csv = list(csv.DictReader(f))

    # Count checks
    if len(rests_json) != 120:
        errors.append(f"Expected 120 restaurants in JSON, got {len(rests_json)}")
    if len(rests_csv) != 120:
        errors.append(f"Expected 120 restaurants in CSV, got {len(rests_csv)}")
    if len(dishes_json) != 3000:
        errors.append(f"Expected 3000 dishes in JSON, got {len(dishes_json)}")
    if len(dishes_csv) != 3000:
        errors.append(f"Expected 3000 dishes in CSV, got {len(dishes_csv)}")
    if len(intents_json) != 40:
        errors.append(f"Expected 40 intents in intents.json, got {len(intents_json)}")

    # Restaurant uniqueness & field validation
    rest_ids = set()
    rest_by_id: Dict[str, Dict[str, Any]] = {}
    for idx, r in enumerate(rests_json):
        rid = r.get("id")
        if not rid:
            errors.append(f"Restaurant at index {idx} missing id")
            continue
        if rid in rest_ids:
            errors.append(f"Duplicate restaurant id: {rid}")
        rest_ids.add(rid)
        rest_by_id[rid] = r
        for req_field in ["name", "city", "cuisine", "lat", "lng", "rating", "is_open", "price_band"]:
            if req_field not in r:
                errors.append(f"Restaurant {rid} missing field '{req_field}'")
        lat, lng = float(r.get("lat", 0)), float(r.get("lng", 0))
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            errors.append(f"Restaurant {rid} has invalid coordinates ({lat}, {lng})")

    # Reconcile restaurants JSON vs CSV
    csv_rest_ids = {r["id"] for r in rests_csv}
    if csv_rest_ids != rest_ids:
        errors.append(f"Restaurant ID mismatch between JSON and CSV: {rest_ids ^ csv_rest_ids}")

    # Dish uniqueness & FK validation
    dish_ids = set()
    for idx, d in enumerate(dishes_json):
        did = d.get("id")
        if not did:
            errors.append(f"Dish at index {idx} missing id")
            continue
        if did in dish_ids:
            errors.append(f"Duplicate dish id: {did}")
        dish_ids.add(did)
        rid = d.get("restaurant_id")
        if rid not in rest_ids:
            errors.append(f"Dish {did} references unknown restaurant '{rid}'")
        if d.get("veg_type") not in {"veg", "egg", "nonveg"}:
            errors.append(f"Dish {did} has invalid veg_type '{d.get('veg_type')}'")
        if float(d.get("price", 0)) <= 0:
            errors.append(f"Dish {did} has invalid price {d.get('price')}")
        if int(d.get("prep_minutes", 0)) <= 0:
            errors.append(f"Dish {did} has invalid prep_minutes {d.get('prep_minutes')}")
        if not (0 <= int(d.get("spice_level", -1)) <= 5):
            errors.append(f"Dish {did} has invalid spice_level {d.get('spice_level')}")

    csv_dish_ids = {d["id"] for d in dishes_csv}
    if csv_dish_ids != dish_ids:
        errors.append(f"Dish ID mismatch between JSON and CSV: {len(dish_ids ^ csv_dish_ids)} diffs")

    # Reconcile sample fields JSON vs CSV for dishes
    csv_dish_map = {d["id"]: d for d in dishes_csv}
    for d in dishes_json:
        cd = csv_dish_map.get(d["id"])
        if cd:
            if cd["name"] != d["name"] or float(cd["price"]) != float(d["price"]):
                errors.append(f"Dish {d['id']} mismatch between JSON and CSV")

    return {
        "ok": len(errors) == 0,
        "dataset_dir": str(base),
        "restaurants_json_count": len(rests_json),
        "restaurants_csv_count": len(rests_csv),
        "dishes_json_count": len(dishes_json),
        "dishes_csv_count": len(dishes_csv),
        "intents_count": len(intents_json),
        "unique_restaurant_ids": len(rest_ids),
        "unique_dish_ids": len(dish_ids),
        "errors": errors,
    }


if __name__ == "__main__":
    report = verify_dataset()
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["ok"] else 1)
