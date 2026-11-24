from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import FoodItem, ItemType


def get_food_items(engine, none_char: str | None = None) -> list[dict[str, Any]]:
    """All non-deleted food items (foods and meals) as dicts, sorted by name."""
    with Session(engine) as session:
        items = session.scalars(
            select(FoodItem).where(FoodItem.deleted_at.is_(None)).order_by(FoodItem.name)
        )
        return [food_item_to_dict(item, none_char) for item in items]


def food_item_to_dict(item: FoodItem, none_char: str | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {
        column.name: getattr(item, column.name) for column in FoodItem.__table__.columns
    }
    row["is_ingredient"] = item.item_type == ItemType.FOOD
    if none_char:
        row = {k: none_char if v is None else v for k, v in row.items()}
    return row
