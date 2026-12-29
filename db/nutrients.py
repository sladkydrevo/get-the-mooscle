"""Nutrient value rules from docs/data-model/NUTRIENTS.md, shared by the importers
(and the Add ingredient page, which needs the same rules when saving)."""

from __future__ import annotations

from decimal import Decimal

from db.models import FoodItem

KJ_PER_KCAL = Decimal("4.184")
SALT_PER_SODIUM = Decimal("2.5")  # salt (g) = sodium (g) x 2.5


def fill_derived(values: dict[str, Decimal | None]) -> None:
    """Both energy units and both salt and sodium are stored. When only one of a
    pair is known, calculate the other (changes `values` in place)."""
    if values["kj"] is None and values["kcal"] is not None:
        values["kj"] = values["kcal"] * KJ_PER_KCAL
    if values["kcal"] is None and values["kj"] is not None:
        values["kcal"] = values["kj"] / KJ_PER_KCAL
    if values["salt_g"] is None and values["sodium_mg"] is not None:
        values["salt_g"] = values["sodium_mg"] / 1000 * SALT_PER_SODIUM
    if values["sodium_mg"] is None and values["salt_g"] is not None:
        values["sodium_mg"] = values["salt_g"] / SALT_PER_SODIUM * 1000


def round_to_column(column: str, value: Decimal) -> Decimal | None:
    """Round to the column's decimal places (2 for kcal/kj, 3 for the rest).
    None if the value is negative or too big for the column."""
    column_type = FoodItem.__table__.c[column].type
    value = value.quantize(Decimal(1).scaleb(-column_type.scale))
    if value < 0 or value >= 10 ** (column_type.precision - column_type.scale):
        return None
    return value
