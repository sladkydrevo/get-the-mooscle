"""Import the shared ingredients from data/ingredients.csv into food_items.

The CSV is the source of truth for these ingredients (source = 'system', public to
everyone): edit it and re-run, and the database is updated to match.

    uv run python -m scripts.import_ingredients

CSV columns:
  * name: required. Rows are matched to the database by name, so renaming an
    ingredient adds a new item; the old one stays (journal entries may use it).
  * nutrition_basis: 100g or 100ml.
  * nutrients: any of the 40 columns, named exactly like in food_items (kcal, fat_g,
    vitamin_c_mg, iron_mg, ... see NUTRIENT_CODES in db/models.py). Values per 100 g
    or 100 ml, in the unit the column name ends with. Empty cell = unknown (NULL).
    To add a micronutrient, add a column; a misspelled column name stops the import.
  * id: ignored.
"""

from __future__ import annotations

import csv
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import insert, select, update

from config import logger, settings as cfg
from db.create_connection import engine
from db.models import NUTRIENT_CODES, FoodItem, FoodSource, ItemType, NutritionBasis, Visibility
from db.nutrients import fill_derived, round_to_column

CSV_PATH = Path(cfg.DATA_FOLDER) / "ingredients.csv"
OTHER_COLUMNS = {"id", "name", "nutrition_basis"}
BASES = [NutritionBasis.PER_100G.value, NutritionBasis.PER_100ML.value]  # ingredients need a weight


def nutrient_values(name: str, line: dict[str, str], servings: Decimal = Decimal(1)) -> dict[str, Decimal | None]:
    """The CSV line's nutrient cells divided by `servings` (empty cell = None), with the other
    energy unit and salt/sodium filled in, rounded to their columns. Raises ValueError naming
    the row and column. Also used by import_meals.py."""
    values = {}
    for column in NUTRIENT_CODES:
        text = (line.get(column) or "").strip().replace(",", ".")
        try:
            values[column] = Decimal(text) / servings if text else None
        except InvalidOperation:
            raise ValueError(f"{name}: {column}={text!r} is not a number") from None

    fill_derived(values)
    for column, value in values.items():
        if value is not None:
            values[column] = round_to_column(column, value)
            if values[column] is None:
                raise ValueError(f"{name}: {column}={value} is negative or too big")
    return values


def csv_to_row(line: dict[str, str]) -> dict:
    """One CSV line -> food_items row. Raises ValueError naming the row and column."""
    name = (line["name"] or "").strip()
    if not name or len(name) > 255:
        raise ValueError(f"id {line.get('id')}: name must be 1-255 characters")
    basis = (line["nutrition_basis"] or "").strip()
    if basis not in BASES:
        raise ValueError(f"{name}: nutrition_basis must be one of {BASES}, not {basis!r}")
    values = nutrient_values(name, line)

    return {
        "item_type": ItemType.FOOD,
        "source": FoodSource.SYSTEM,
        "visibility": Visibility.PUBLIC,
        "name": name,
        "nutrition_basis": NutritionBasis(basis),
        **values,
    }


def import_csv(path: Path = CSV_PATH) -> None:
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        unknown = set(reader.fieldnames) - OTHER_COLUMNS - set(NUTRIENT_CODES)
        if unknown:
            raise ValueError(
                f"Unknown columns in {path}: {sorted(unknown)}. "
                "Nutrient columns must be named like NUTRIENT_CODES in db/models.py."
            )
        rows = [csv_to_row(line) for line in reader]

    duplicates = [name for name, count in Counter(row["name"] for row in rows).items() if count > 1]
    if duplicates:
        raise ValueError(f"Names must be unique in {path}: {duplicates}")

    with engine.begin() as conn:  # one transaction: a failed import changes nothing
        existing = dict(conn.execute(
            select(FoodItem.name, FoodItem.id)
            .where(FoodItem.source == FoodSource.SYSTEM, FoodItem.deleted_at.is_(None))
        ).all())
        new = [row for row in rows if row["name"] not in existing]
        if new:
            conn.execute(insert(FoodItem), new)
        for row in rows:
            if row["name"] in existing:
                conn.execute(update(FoodItem).where(FoodItem.id == existing[row["name"]]).values(row))

    logger.info(f"Ingredients import done: {len(new)} added, {len(rows) - len(new)} updated")


if __name__ == "__main__":
    import_csv()
