"""Add ingredient page (docs/pages/ADD-INGREDIENT.md): a form for the user's own ingredients,
also for editing one (an admin can edit every ingredient).

The browser (static/add_ingredient.js) marks wrong fields as they're typed; POST /api/ingredients
checks everything again and stores the values per 100 g / 100 ml.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from flask import Blueprint, flash, jsonify, redirect, render_template, request
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.composer import BRAND_MAX, NAME_MAX, clean_text, parse_number
from db.create_connection import engine
from db.models import (
    NUTRIENT_CODES,
    Allergen,
    AllergenPresence,
    Favorite,
    FoodAllergen,
    FoodItem,
    FoodPiece,
    FoodSource,
    ItemType,
    MealIngredient,
    MealType,
    NutritionBasis,
    QuantityUnit,
    VegetarianStatus,
    Visibility,
)
from db.nutrients import fill_derived, round_to_column
from app.home import (
    NUTRIENT_LABELS,
    ApiError,
    Id,
    Typed,
    current_user_id,
    is_admin,
    json_body,
    keep_journal_values,
    num,
    page_config,
)
from app.translations import t

bp = Blueprint("add_ingredient", __name__)

MAX_VALUE = Decimal("999999.999")
MACROS = ("protein_g", "carbohydrates_g", "fat_g", "fibre_g")
PIECE_NAME_MAX = 40


def editable_ingredient(db: Session, item_id, user_id: int) -> FoodItem | None:
    """An ingredient the user may edit: their own, or any for an admin."""
    item = db.get(FoodItem, item_id) if item_id is not None else None
    if item is None or item.item_type != ItemType.FOOD or item.deleted_at:
        return None
    return item if item.owner_user_id == user_id or is_admin(db, user_id) else None


def ingredient_data(db: Session, item: FoodItem, user_id: int) -> dict:
    """The ingredient as the form edits it: values per 100 g / 100 ml, as typed text."""
    return {
        "id": item.id,
        "name": item.name,
        "meal_type": item.meal_type.value if item.meal_type else None,
        "brand": item.brand,
        "vegetarian_status": item.vegetarian_status.value,
        "basis": item.nutrition_basis.value,
        "pieces": [{"id": p.id, "name": p.name, "size": num(p.size)} for p in item.pieces],
        "values": {
            code: "" if getattr(item, code) is None else f"{getattr(item, code).normalize():f}" for code in NUTRIENT_CODES
        },
        "allergen_ids": [a.allergen_id for a in item.allergens],
        "is_public": item.visibility == Visibility.PUBLIC,
        "always_public": item.source != FoodSource.USER,  # Open Food Facts and the app's own foods
        "is_favorite": db.get(Favorite, (user_id, item.id)) is not None,
        "info": item.info,
    }


@bp.get("/add-ingredient")
def add_ingredient_page():
    """?ingredient=<id> opens an ingredient for editing; without it, a new one."""
    user_id = current_user_id()
    with Session(engine) as db:
        ingredient = None
        if "ingredient" in request.args:
            ingredient = editable_ingredient(db, request.args.get("ingredient", type=int), user_id)
            if ingredient is None:
                flash(t("Ingredient not found"))
                return redirect("/home")
        allergens = [{"id": a.id, "name": a.name} for a in db.scalars(select(Allergen).order_by(Allergen.id))]
        config = page_config() | {
            "allergens": allergens,
            "ingredient": ingredient and ingredient_data(db, ingredient, user_id),
        }
    return render_template("add_ingredient.html", config=config)


def parse_value(text, label: str, decimals: int) -> Decimal | None:
    """A value as typed: empty -> None (unknown), else a number from 0 to 999999.999
    with at most `decimals` decimal places."""
    if str(text or "").strip() == "":
        return None
    number = parse_number(text, label)
    if not 0 <= number <= MAX_VALUE or number != number.quantize(Decimal(1).scaleb(-decimals)):
        raise ApiError(t("{label} must be from 0 to {highest} with at most {n} decimals", label=t(label), highest=MAX_VALUE, n=decimals))
    return number


class PieceBody(BaseModel):
    id: Id | None = None  # None: a new piece
    name: str | None = None
    size: Typed = None


def parse_pieces(given: list[PieceBody]) -> list[tuple[int | None, str, Decimal]]:
    """[{id (null = new), name, size}] -> [(id, name, size)]; an empty name is "piece"."""
    pieces = []
    for piece in given:
        name = clean_text(piece.name, PIECE_NAME_MAX, "A piece's name") or "piece"
        size = parse_value(piece.size, t("Size of {name}", name=name), 2)
        if not size:
            raise ApiError(t("Size of {name} must be greater than 0", name=name))
        pieces.append((piece.id, name, size))
    return pieces


def save_pieces(db: Session, item: FoodItem, pieces: list[tuple[int | None, str, Decimal]]) -> None:
    """The item's pieces become `pieces` (kept ones by id). Meal ingredients measured in a removed
    piece are changed to the same amount in g or ml. (Journal entries were moved to a copy by
    keep_journal_values.)"""
    old = {p.id: p for p in item.pieces}
    kept = []
    for position, (piece_id, name, size) in enumerate(pieces, start=1):
        piece = old.pop(piece_id, None) if piece_id is not None else None
        piece = piece or FoodPiece()
        piece.name, piece.size, piece.position = name, size, position
        kept.append(piece)
    unit = QuantityUnit.ML if item.nutrition_basis == NutritionBasis.PER_100ML else QuantityUnit.G
    for piece in old.values():
        db.execute(
            update(MealIngredient)
            .where(MealIngredient.food_piece_id == piece.id)
            .values(quantity=MealIngredient.quantity * piece.size, unit=unit, food_piece_id=None)
        )
    item.pieces = kept


class IngredientBody(BaseModel):
    id: Id | None = None  # None: a new ingredient
    name: str | None = None
    meal_type: MealType | None = None
    brand: str | None = None
    vegetarian_status: VegetarianStatus = VegetarianStatus.UNKNOWN
    basis: Literal["100g", "100ml", "piece"]
    piece_unit: Literal["g", "ml"] | None = None
    pieces: list[PieceBody] = []
    values: dict[str, Typed] = {}
    allergen_ids: list[Id] = []
    is_public: bool = False
    is_favorite: bool = False
    info: str | None = None


@bp.post("/api/ingredients")
def save_ingredient():
    """{id (null = new ingredient), name, meal_type, brand, vegetarian_status, basis ('100g' | '100ml' | 'piece'),
    piece_unit, pieces: [{id, name, size}], values: {code: text}, allergen_ids, is_public, is_favorite, info} -> {id}.

    Values entered per piece are per the first piece and are converted to per 100 g / 100 ml of the
    pieces' unit. Journal days that already have the ingredient keep its old values."""
    user_id = current_user_id()
    data = json_body(IngredientBody)
    name = clean_text(data.name, NAME_MAX, "Name")
    if name is None:
        raise ApiError(t("Name can't be empty"))

    basis = data.basis
    pieces = parse_pieces(data.pieces)
    if basis == "piece":
        unit = data.piece_unit
        if unit is None:
            raise ApiError(t("Invalid request"))
        if not pieces:
            raise ApiError(t("Add a piece: the values are per the first piece"))
    else:
        unit = "g" if basis == "100g" else "ml"
    per_piece = pieces[0][2] if basis == "piece" else None

    given = data.values
    if not set(given) <= set(NUTRIENT_CODES):
        raise ApiError(t("Invalid request"))
    values = {
        code: parse_value(given.get(code), NUTRIENT_LABELS[code], 2 if code in ("kcal", "kj") else 3)
        for code in NUTRIENT_CODES
    }
    if values["kcal"] is None and values["kj"] is None:
        raise ApiError(t("Fill in kcal or kJ"))
    # The macros can't weigh more than the amount the values are for. Only checked in grams:
    # 100 ml of a liquid can weigh more than 100 g.
    if unit == "g":
        limit = per_piece or 100
        if sum(values[code] or 0 for code in MACROS) > limit:
            raise ApiError(t("Protein + carbs + fats + fibre can't be more than {limit} g", limit=limit))

    if per_piece:
        values = {code: None if v is None else v * 100 / per_piece for code, v in values.items()}
    fill_derived(values)
    for code, value in values.items():
        if value is not None:
            values[code] = round_to_column(code, value)
            if values[code] is None:
                raise ApiError(t("{label} is too big for this piece size", label=t(NUTRIENT_LABELS[code])))

    allergen_ids = set(data.allergen_ids)

    with Session(engine) as db:
        if not allergen_ids <= set(db.scalars(select(Allergen.id))):
            raise ApiError(t("Invalid allergen"))
        if data.id is None:
            item = FoodItem(item_type=ItemType.FOOD, source=FoodSource.USER, owner_user_id=user_id)
            db.add(item)
        else:
            item = editable_ingredient(db, data.id, user_id)
            if item is None:
                raise ApiError(t("Ingredient not found"), 404)
            keep_journal_values(db, item)
        if item.source == FoodSource.USER:  # the others are always public
            item.visibility = Visibility.PUBLIC if data.is_public else Visibility.PRIVATE
        item.name = name
        item.brand = clean_text(data.brand, BRAND_MAX, "Brand")
        item.meal_type = data.meal_type
        item.vegetarian_status = data.vegetarian_status
        item.nutrition_basis = NutritionBasis.PER_100G if unit == "g" else NutritionBasis.PER_100ML
        item.info = clean_text(data.info, 60_000, "Info")  # TEXT column
        for code, value in values.items():
            setattr(item, code, value)
        # A ticked allergen "contains"; one the ingredient already had keeps its presence ("may contain").
        presence = {a.allergen_id: a.presence for a in item.allergens}
        item.allergens.clear()
        db.flush()  # delete the old allergen rows before the new ones (same keys) are added
        item.allergens.extend(
            FoodAllergen(allergen_id=a, presence=presence.get(a, AllergenPresence.CONTAINS)) for a in allergen_ids
        )
        save_pieces(db, item, pieces)
        db.flush()  # a new ingredient gets its id

        favorite = db.get(Favorite, (user_id, item.id))
        if data.is_favorite and favorite is None:
            db.add(Favorite(user_id=user_id, food_item_id=item.id))
        elif not data.is_favorite and favorite is not None:
            db.delete(favorite)
        db.commit()
        return jsonify(id=item.id)
