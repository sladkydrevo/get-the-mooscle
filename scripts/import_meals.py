"""Import your own meals from data/meals.csv into food_items.

The meals are private custom meals of the user with the given username. The CSV is the
source of truth for them: edit it and re-run, and the database is updated to match.

    uv run python -m scripts.import_meals <username>

The CSV has no weights, so the meals are stored per portion (nutrition_basis 'portion')
and are added to the journal in portions only.

CSV columns:
  * name: required. Rows are matched to your meals by name, so renaming a meal adds a
    new one; the old one stays (journal entries may use it).
  * meal_type: breakfast, main, snack, side, drink or other. Empty = other.
  * brand: optional, e.g. McDonald's.
  * servings: how many portions the nutrient values are for (empty = 1). The database
    gets the values of one portion: Baked oatmeal 1200 kcal / 4 servings = 300 kcal.
  * nutrients: any of the columns named like NUTRIENT_CODES in db/models.py (kcal,
    fat_g, ...), in the unit the column name ends with. Empty cell = unknown (NULL).
  * id: ignored.
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import insert, select, update

from config import logger, settings as cfg
from db.create_connection import engine
from db.models import NUTRIENT_CODES, FoodItem, FoodSource, ItemType, MealType, NutritionBasis, User, Visibility
from scripts.import_ingredients import nutrient_values

CSV_PATH = Path(cfg.DATA_FOLDER) / "meals.csv"
OTHER_COLUMNS = {"id", "name", "meal_type", "brand", "servings"}
MEAL_TYPES = [meal_type.value for meal_type in MealType]


def csv_to_row(line: dict[str, str], owner_id: int) -> dict:
    """One CSV line -> food_items row. Raises ValueError naming the row and column."""
    name = (line["name"] or "").strip()
    if not name or len(name) > 255:
        raise ValueError(f"id {line.get('id')}: name must be 1-255 characters")
    meal_type = (line.get("meal_type") or "").strip()
    if meal_type and meal_type not in MEAL_TYPES:
        raise ValueError(f"{name}: meal_type must be one of {MEAL_TYPES} or empty, not {meal_type!r}")
    brand = (line.get("brand") or "").strip()
    if len(brand) > 255:
        raise ValueError(f"{name}: brand must be at most 255 characters")
    text = (line.get("servings") or "").strip().replace(",", ".")
    try:
        servings = Decimal(text) if text else Decimal(1)
    except InvalidOperation:
        servings = None
    if servings is None or not servings > 0:
        raise ValueError(f"{name}: servings must be a number greater than 0, not {text!r}")

    return {
        "item_type": ItemType.MEAL,
        "source": FoodSource.USER,
        "visibility": Visibility.PRIVATE,
        "owner_user_id": owner_id,
        "name": name,
        "brand": brand or None,
        "meal_type": MealType(meal_type) if meal_type else None,
        "nutrition_basis": NutritionBasis.PER_PORTION,
        **nutrient_values(name, line, servings),
    }


def import_csv(nickname: str, path: Path = CSV_PATH) -> None:
    with engine.connect() as conn:
        owner_id = conn.scalar(select(User.id).where(User.nickname == nickname))
    if owner_id is None:
        raise ValueError(f"No user with the username {nickname!r}")
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        unknown = set(reader.fieldnames) - OTHER_COLUMNS - set(NUTRIENT_CODES)
        if unknown:
            raise ValueError(
                f"Unknown columns in {path}: {sorted(unknown)}. "
                "Nutrient columns must be named like NUTRIENT_CODES in db/models.py."
            )
        rows = [csv_to_row(line, owner_id) for line in reader]

    duplicates = [name for name, count in Counter(row["name"] for row in rows).items() if count > 1]
    if duplicates:
        raise ValueError(f"Names must be unique in {path}: {duplicates}")

    with engine.begin() as conn:  # one transaction: a failed import changes nothing
        existing = dict(conn.execute(
            select(FoodItem.name, FoodItem.id).where(
                FoodItem.owner_user_id == owner_id,
                FoodItem.nutrition_basis == NutritionBasis.PER_PORTION,  # not meals made in the composer
                FoodItem.deleted_at.is_(None),
            )
        ).all())
        new = [row for row in rows if row["name"] not in existing]
        if new:
            conn.execute(insert(FoodItem), new)
        for row in rows:
            if row["name"] in existing:
                conn.execute(update(FoodItem).where(FoodItem.id == existing[row["name"]]).values(row))

    logger.info(f"Meals import done: {len(new)} added, {len(rows) - len(new)} updated")


if __name__ == "__main__":
    import_csv(sys.argv[1])
