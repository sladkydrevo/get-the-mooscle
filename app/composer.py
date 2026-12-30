"""Compose meal page (docs/pages/COMPOSER.md): build a custom meal from ingredients.

The page is rendered with the meal in its config (when one is edited); the browser
(static/composer.js) shows the values live and saves the whole meal with POST /api/meals.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, jsonify, redirect, render_template, request
from pydantic import BaseModel
from sqlalchemy import func, null, select
from sqlalchemy.orm import Session

from db.create_connection import engine
from db.models import (
    NUTRIENT_CODES,
    AllergenPresence,
    DailyEntry,
    Favorite,
    FoodAllergen,
    FoodItem,
    FoodPiece,
    FoodSource,
    ItemType,
    MealIngredient,
    MealIngredientOverride,
    MealType,
    NutritionBasis,
    PortionUnit,
    QuantityUnit,
    VegetarianStatus,
    Visibility,
)
from db.nutrients import round_to_column
from app.home import (
    NUTRIENT_LABELS,
    Amount,
    ApiError,
    FoodAmount,
    Id,
    Typed,
    amount_in_grams,
    current_user_id,
    food_details,
    has_portion,
    hidden_copy,
    json_body,
    keep_journal_values,
    num,
    nutrients_for,
    own_entry,
    page_config,
    parse_amount,
    piece_data,
    usable_item,
    user_targets,
    visible,
)
from app.translations import t

bp = Blueprint("composer", __name__)

NAME_MAX = 255
BRAND_MAX = 255


def own_custom_meal(db: Session, meal_id: int | None, user_id: int) -> FoodItem | None:
    """Only the user's own meals can be edited."""
    meal = db.get(FoodItem, meal_id) if meal_id is not None else None
    if meal is None or meal.item_type != ItemType.MEAL or meal.owner_user_id != user_id or meal.deleted_at:
        return None
    return meal


def meal_data(db: Session, meal: FoodItem, user_id: int) -> dict:
    """The meal as the page edits it. Portions aren't stored: one portion is the total weight
    of the ingredients / Portions, so they're calculated back from the portion size."""
    weight = sum((amount_in_grams(i.food, i.quantity, i.unit, i.food_piece) or 0) for i in meal.ingredients)
    portions = weight / meal.portion_size if meal.ingredients and meal.portion_size else 1
    return {
        "id": meal.id,
        "name": meal.name,
        "portions": round(float(portions), 2),
        "meal_type": meal.meal_type.value if meal.meal_type else None,
        "brand": meal.brand,
        "vegetarian_status": meal.vegetarian_status.value,
        "is_public": meal.visibility == Visibility.PUBLIC,
        "is_favorite": db.get(Favorite, (user_id, meal.id)) is not None,
        "recipe_steps": meal.recipe_steps or [],
        "info": meal.info,
        "ingredients": [
            {
                "food": food_details(i.food, False, user_id),
                "quantity": num(i.quantity),
                "unit": i.unit.value,
                "food_piece_id": i.food_piece_id,
                "overrides": {o.nutrient_code: num(o.value) for o in i.overrides},
            }
            for i in meal.ingredients
        ],
        # One portion's stored values and the allergens: shown while the meal has no ingredients
        # (saving keeps them).
        "portion_values": nutrients_for(meal, Decimal(1), QuantityUnit.PORTION),
        "allergens": [{"name": t(a.allergen.name), "presence": a.presence.value} for a in meal.allergens],
    }


@bp.get("/compose-meal")
def composer_page():
    """?meal=<id> opens the user's own meal for editing; without it, a new meal."""
    user_id = current_user_id()
    with Session(engine) as db:
        meal = None
        if "meal" in request.args:
            meal = own_custom_meal(db, request.args.get("meal", type=int), user_id)
            if meal is None:
                flash(t("Meal not found"))
                return redirect("/home")
        config = page_config() | {
            "extra_heart": user_targets(db, user_id)["extra_heart"],  # no targets: the hearts show only values
            "meal": meal and meal_data(db, meal, user_id),
        }
    return render_template("composer.html", config=config)


@bp.get("/api/brands")
def brands():
    """?q= -> up to 20 brands containing the text, for the Brand field's suggestions."""
    text = request.args.get("q", "").strip()
    if not text:
        return jsonify(brands=[])
    user_id = current_user_id()
    with Session(engine) as db:
        found = db.scalars(
            select(FoodItem.brand)
            .where(visible(user_id), FoodItem.brand.contains(text, autoescape=True))
            .distinct()
            .order_by(FoodItem.brand)
            .limit(20)
        ).all()
    return jsonify(brands=found)


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------

def clean_text(value, max_length: int, label: str) -> str | None:
    text = str(value or "").strip()
    if len(text) > max_length:
        raise ApiError(t("{label} can have at most {n} characters", label=t(label), n=max_length))
    return text or None


def parse_number(value, label: str) -> Decimal:
    try:
        number = Decimal(str(value).strip().replace(",", "."))
    except InvalidOperation:
        raise ApiError(t("{label} must be a number", label=t(label))) from None
    if not number.is_finite():
        raise ApiError(t("{label} must be a number", label=t(label)))
    return number


def parse_overrides(given: dict[str, Typed]) -> dict[str, Decimal]:
    """{code: value} per 100 g / 100 ml of the ingredient; 0 or more."""
    if not set(given) <= set(NUTRIENT_CODES):
        raise ApiError(t("Invalid request"))
    overrides = {}
    for code, value in given.items():
        number = parse_number(value, NUTRIENT_LABELS[code]).quantize(Decimal("0.001"))
        if not 0 <= number < 10**6:  # meal_ingredient_overrides.value is DECIMAL(9,3)
            raise ApiError(t("{label} must be from 0 to 999999.999", label=t(NUTRIENT_LABELS[code])))
        overrides[code] = number
    return overrides


# An ingredient as saved: (food, quantity, unit, piece, overrides)
Ingredient = tuple[FoodItem, Decimal, QuantityUnit, FoodPiece | None, dict]


def meal_values(ingredients: list[Ingredient], weight: Decimal) -> dict:
    """The meal's values per 100 g (ml counted as g), from its ingredients and their overrides.
    Unknown values are left out of the sum; a value no ingredient knows stays unknown."""
    values = {}
    for code in NUTRIENT_CODES:
        known = [
            (overrides.get(code, getattr(item, code)), amount_in_grams(item, quantity, unit, piece))
            for item, quantity, unit, piece, overrides in ingredients
        ]
        known = [value * grams / 100 for value, grams in known if value is not None]
        values[code] = round_to_column(code, sum(known) / weight * 100) if known else None
    return values


def meal_allergens(ingredients: list[Ingredient]) -> list[FoodAllergen]:
    """The ingredients' allergens; "contains" wins over "may contain"."""
    presence = {}
    for item, *_ in ingredients:
        for allergen in item.allergens:
            if presence.get(allergen.allergen_id) != AllergenPresence.CONTAINS:
                presence[allergen.allergen_id] = allergen.presence
    return [FoodAllergen(allergen_id=a, presence=p) for a, p in presence.items()]


class IngredientAmount(FoodAmount):
    overrides: dict[str, Typed] = {}


class MealBody(BaseModel):
    id: Id | None = None  # None: a new meal
    name: str | None = None
    portions: Typed = None
    meal_type: MealType | None = None
    brand: str | None = None
    vegetarian_status: VegetarianStatus = VegetarianStatus.UNKNOWN
    is_public: bool = False
    is_favorite: bool = False
    recipe_steps: list[str] = []
    info: str | None = None
    ingredients: list[IngredientAmount] = []


@bp.post("/api/meals")
def save_meal():
    """{id (null = new meal), name, portions, meal_type, brand, vegetarian_status, is_public,
    is_favorite, recipe_steps, info, ingredients: [{food_item_id, quantity, unit, food_piece_id, overrides}]} -> {id}.

    With ingredients, the meal's values are calculated from them and stored per 100 g, with one
    portion = total weight / portions. Without ingredients its values, portion and allergens are
    kept as they are (meals imported from meals.csv have values but no ingredients).
    Journal days that already have the meal keep its old values (keep_journal_values)."""
    user_id = current_user_id()
    data = json_body(MealBody)
    with Session(engine) as db:
        if data.id is None:
            meal = FoodItem(
                item_type=ItemType.MEAL,
                source=FoodSource.USER,
                owner_user_id=user_id,
                nutrition_basis=NutritionBasis.PER_PORTION,
            )
            db.add(meal)
        else:
            meal = own_custom_meal(db, data.id, user_id)
            if meal is None:
                raise ApiError(t("Meal not found"), 404)
            keep_journal_values(db, meal)

        meal.name = clean_text(data.name, NAME_MAX, "Name")
        if meal.name is None:
            raise ApiError(t("Name can't be empty"))
        meal.brand = clean_text(data.brand, BRAND_MAX, "Brand")
        meal.meal_type = data.meal_type
        meal.vegetarian_status = data.vegetarian_status
        meal.visibility = Visibility.PUBLIC if data.is_public else Visibility.PRIVATE
        # null(): SQL NULL, not the JSON value null (the column's CHECK allows only an array or NULL).
        meal.recipe_steps = [s.strip() for s in data.recipe_steps if s.strip()] or null()
        meal.info = clean_text(data.info, 60_000, "Info")  # TEXT column
        portions = parse_number(data.portions, "Portions")
        if portions <= 0:
            raise ApiError(t("Portions must be a number greater than 0"))

        ingredients = []
        for given in data.ingredients:
            item = usable_item(db, given.food_item_id, user_id)
            if item.item_type != ItemType.FOOD:
                raise ApiError(t("A meal can't contain another meal"))
            ingredients.append((item, *parse_amount(given, item), parse_overrides(given.overrides)))

        meal.ingredients = [
            MealIngredient(
                food=item,
                position=position,
                quantity=quantity,
                unit=unit,
                food_piece=piece,
                overrides=[MealIngredientOverride(nutrient_code=c, value=v) for c, v in overrides.items()],
            )
            for position, (item, quantity, unit, piece, overrides) in enumerate(ingredients, start=1)
        ]
        if ingredients:
            weight = sum(amount_in_grams(item, quantity, unit, piece) for item, quantity, unit, piece, _ in ingredients)
            portion_size = (weight / portions).quantize(Decimal("0.01"))
            if not 0 < portion_size < 10**7:  # food_items.portion_size is DECIMAL(9,2)
                raise ApiError(t("Portions don't fit the meal's weight"))
            for code, value in meal_values(ingredients, weight).items():
                setattr(meal, code, value)
            meal.nutrition_basis = NutritionBasis.PER_100G
            meal.portion_size = portion_size
            meal.portion_unit = PortionUnit.G
            meal.allergens.clear()
            db.flush()  # delete the old allergen rows before the new ones (same keys) are added
            meal.allergens.extend(meal_allergens(ingredients))
        db.flush()  # a new meal gets its id

        favorite = db.get(Favorite, (user_id, meal.id))
        if data.is_favorite and favorite is None:
            db.add(Favorite(user_id=user_id, food_item_id=meal.id))
        elif not data.is_favorite and favorite is not None:
            db.delete(favorite)
        db.commit()
        return jsonify(id=meal.id)


@bp.delete("/api/meals/<int:meal_id>")
def delete_meal(meal_id: int):
    """Soft delete: search, favorites and the composer don't find the meal any more, journal days
    that already have it keep it. The message is shown on Home, where the page goes next."""
    user_id = current_user_id()
    with Session(engine) as db:
        meal = own_custom_meal(db, meal_id, user_id)
        if meal is None:
            raise ApiError(t("Meal not found"), 404)
        meal.deleted_at = func.now()
        db.commit()
    flash(t("Meal deleted"))
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# Home: a meal's ingredients in one journal entry, changed for that day only
# ---------------------------------------------------------------------------

@bp.get("/api/entries/<int:entry_id>/ingredients")
def entry_ingredients(entry_id: int):
    """The ingredients of a meal in the journal, in the amounts eaten (the recipe scaled to the entry)."""
    user_id = current_user_id()
    with Session(engine) as db:
        entry = own_entry(db, entry_id, user_id)
        meal = entry.food_item
        total = sum(amount_in_grams(i.food, i.quantity, i.unit, i.food_piece) for i in meal.ingredients)
        eaten = amount_in_grams(meal, entry.quantity, entry.unit) / total
        return jsonify(ingredients=[
            {
                "id": i.id,
                "name": i.food.name,
                "basis": i.food.nutrition_basis.value,  # these 3 for the unit select (static/common.js)
                "has_portion": has_portion(i.food),
                "pieces": [piece_data(p) for p in i.food.pieces],
                "quantity": num((i.quantity * eaten).quantize(Decimal("0.001"))),
                "unit": i.unit.value,
                "food_piece_id": i.food_piece_id,
            }
            for i in meal.ingredients
        ])


class DayIngredient(Amount):
    id: Id  # one of the meal's ingredients (GET above)


class DayIngredientsBody(BaseModel):
    ingredients: list[DayIngredient]


@bp.post("/api/entries/<int:entry_id>/ingredients")
def change_entry_ingredients(entry_id: int):
    """{ingredients: [{id, quantity, unit, food_piece_id}]}: the amounts eaten; an ingredient left out
    is removed. The entry moves to a hidden copy of its meal with these ingredients, so the saved
    meal and other days don't change. In g the entry's amount becomes their weight; in portions it
    stays and the portion is their weight / the portions."""
    user_id = current_user_id()
    data = json_body(DayIngredientsBody)
    with Session(engine) as db:
        entry = own_entry(db, entry_id, user_id)
        meal = entry.food_item
        current = {i.id: i for i in meal.ingredients}
        if not data.ingredients:
            raise ApiError(t("Keep at least one ingredient"))
        ingredients = []
        for given in data.ingredients:
            if given.id not in current:
                raise ApiError(t("Invalid request"))
            food, overrides = current[given.id].food, current[given.id].overrides
            ingredients.append((food, *parse_amount(given, food), {o.nutrient_code: o.value for o in overrides}))

        copy, _ = hidden_copy(meal)
        copy.ingredients = [
            MealIngredient(
                food=food,
                position=position,
                quantity=quantity,
                unit=unit,
                food_piece=piece,
                overrides=[MealIngredientOverride(nutrient_code=c, value=v) for c, v in overrides.items()],
            )
            for position, (food, quantity, unit, piece, overrides) in enumerate(ingredients, start=1)
        ]
        weight = sum(amount_in_grams(food, quantity, unit, piece) for food, quantity, unit, piece, _ in ingredients)
        for code, value in meal_values(ingredients, weight).items():
            setattr(copy, code, value)
        copy.allergens = meal_allergens(ingredients)
        if entry.unit == QuantityUnit.PORTION:
            copy.portion_size = (weight / entry.quantity).quantize(Decimal("0.01"))
        else:
            entry.quantity = weight.quantize(Decimal("0.001"))
        db.add(copy)
        entry.food_item = copy
        db.flush()
        # The entry's old item, if it's a hidden copy no journal entry uses any more.
        if meal.copy_of_id and db.scalar(select(DailyEntry.id).where(DailyEntry.food_item_id == meal.id).limit(1)) is None:
            db.delete(meal)
        db.commit()
    return jsonify(ok=True)
