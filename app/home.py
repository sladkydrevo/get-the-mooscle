"""Home page (docs/pages/HOME.md): food search on the left, the selected day's
hearts and journal on the right.

The page is rendered once; after that the browser (static/home.js) uses the JSON
API below. After every change the browser reloads the whole day, so the page
never shows anything that isn't in the database.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from flask import (
    Blueprint,
    get_flashed_messages,
    jsonify,
    render_template,
    request,
    session,
)
from pydantic import BaseModel, StrictInt, ValidationError
from sqlalchemy import and_, case, delete, func, null, or_, select
from sqlalchemy.orm import Session, selectinload

from db.create_connection import engine
from db.models import (
    NUTRIENT_CODES,
    DailyEntry,
    Favorite,
    FoodAllergen,
    FoodItem,
    FoodPiece,
    FoodSource,
    ItemType,
    JournalMeal,
    MealIngredient,
    MealIngredientOverride,
    MealType,
    NutritionBasis,
    QuantityUnit,
    User,
    UserNutrientTarget,
    Visibility,
)
from app.translations import t

bp = Blueprint("home", __name__)

PAGE_SIZE = 30
MEAL_NAME_MAX = 80
TILE_NUTRIENTS = ("kcal", "protein_g", "fat_g", "carbohydrates_g", "fibre_g")
# The seven fixed small hearts, in page order (the 8th is chosen in Settings).
HEART_NUTRIENTS = ("protein_g", "fat_g", "carbohydrates_g", "fibre_g", "saturated_fat_g", "sugar_g", "salt_g")

NUTRIENT_LABELS = {
    "kcal": "Calories", "kj": "Energy", "protein_g": "Protein", "carbohydrates_g": "Carbs",
    "sugar_g": "Sugar", "fibre_g": "Fibre", "fat_g": "Fats", "saturated_fat_g": "Saturated fats",
    "monounsaturated_fat_g": "Monounsaturated fats", "polyunsaturated_fat_g": "Polyunsaturated fats",
    "trans_fat_g": "Trans fats", "omega3_g": "Omega-3", "omega6_g": "Omega-6", "omega9_g": "Omega-9",
    "cholesterol_mg": "Cholesterol", "salt_g": "Salt", "sodium_mg": "Sodium",
    "vitamin_a_ug": "Vitamin A", "vitamin_d_ug": "Vitamin D", "vitamin_e_mg": "Vitamin E",
    "vitamin_k_ug": "Vitamin K", "vitamin_c_mg": "Vitamin C", "vitamin_b1_mg": "Vitamin B1",
    "vitamin_b2_mg": "Vitamin B2", "vitamin_b3_mg": "Vitamin B3", "vitamin_b5_mg": "Vitamin B5",
    "vitamin_b6_mg": "Vitamin B6", "vitamin_b7_ug": "Vitamin B7", "vitamin_b9_ug": "Vitamin B9",
    "vitamin_b12_ug": "Vitamin B12", "calcium_mg": "Calcium", "phosphorus_mg": "Phosphorus",
    "magnesium_mg": "Magnesium", "potassium_mg": "Potassium", "iron_mg": "Iron", "zinc_mg": "Zinc",
    "iodine_ug": "Iodine", "selenium_ug": "Selenium", "copper_mg": "Copper", "caffeine_mg": "Caffeine",
}
assert set(NUTRIENT_LABELS) == set(NUTRIENT_CODES), "every nutrient needs a label"


class ApiError(Exception):
    """A message for the user; returned as {"error": message} with the status code."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@bp.app_errorhandler(ApiError)  # also for the composer's API
def api_error(error: ApiError):
    return jsonify(error=str(error)), error.status


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def current_user_id() -> int:
    """The logged-in user (auth.py lets only logged-in users reach the pages and the API)."""
    return session["user_id"]


def unit_of(code: str) -> str:
    if code in ("kcal", "kj"):
        return {"kcal": "kcal", "kj": "kJ"}[code]
    return {"g": "g", "mg": "mg", "ug": "µg"}[code.rsplit("_", 1)[1]]


def visible(user_id: int):
    """Items the user can find and use: not deleted, and public or their own."""
    return and_(
        FoodItem.deleted_at.is_(None),
        or_(FoodItem.visibility == Visibility.PUBLIC, FoodItem.owner_user_id == user_id),
    )


def num(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def amount_in_grams(
    item: FoodItem, quantity: Decimal, unit: QuantityUnit, piece: FoodPiece | None = None
) -> Decimal | None:
    """g and ml are used as they are; a portion is the meal's portion size (None if it has none),
    a piece its size."""
    if unit == QuantityUnit.PIECE:
        return quantity * piece.size
    if unit == QuantityUnit.PORTION:
        return None if item.portion_size is None else quantity * item.portion_size
    return quantity


def nutrients_for(
    item: FoodItem, quantity: Decimal, unit: QuantityUnit, piece: FoodPiece | None = None
) -> dict[str, float | None]:
    """The item's nutrients for an amount. The database stores them per 100 g/ml, or per 1 portion
    for meals without a weight (nutrition_basis 'portion', measured only in portions)."""
    if item.nutrition_basis == NutritionBasis.PER_PORTION:
        times = quantity
    else:
        grams = amount_in_grams(item, quantity, unit, piece)
        times = None if grams is None else grams / 100
    return {
        code: None if times is None or getattr(item, code) is None else float(getattr(item, code) * times)
        for code in NUTRIENT_CODES
    }


def has_portion(item: FoodItem) -> bool:
    """Can be measured in portions: it has a portion size, or its values are per portion."""
    return item.portion_size is not None or item.nutrition_basis == NutritionBasis.PER_PORTION


def shows_portion(item: FoodItem) -> bool:
    """Custom meals are shown per portion, everything else per 100 g / 100 ml."""
    return item.item_type == ItemType.MEAL and has_portion(item)


def shown_values(item: FoodItem) -> dict[str, float | None]:
    """The values in tiles and the info window, for the size shows_portion picks."""
    if shows_portion(item):
        return nutrients_for(item, Decimal(1), QuantityUnit.PORTION)
    return nutrients_for(item, Decimal(100), QuantityUnit.G)  # g and ml count the same


def piece_data(piece: FoodPiece | None) -> dict | None:
    """A piece size; unit is the food's: g or ml."""
    if piece is None:
        return None
    unit = "ml" if piece.food_item.nutrition_basis == NutritionBasis.PER_100ML else "g"
    return {"id": piece.id, "name": piece.name, "size": num(piece.size), "unit": unit}


def edit_url(item: FoodItem, user_id: int, admin: bool) -> str | None:
    """The page that edits the item, if the user may: their own meals, ingredients that are
    their own or, for an admin, every ingredient."""
    if item.item_type == ItemType.MEAL:
        return f"/compose-meal?meal={item.id}" if item.owner_user_id == user_id else None
    return f"/add-ingredient?ingredient={item.id}" if admin or item.owner_user_id == user_id else None


def is_admin(db: Session, user_id: int) -> bool:
    return db.scalar(select(User.is_admin).where(User.id == user_id))


def tile(item: FoodItem, is_favorite: bool, user_id: int, admin: bool = False) -> dict:
    values = shown_values(item)
    return {
        "id": item.id,
        "name": item.name,
        "brand": item.brand,
        "item_type": item.item_type.value,
        "edit_url": edit_url(item, user_id, admin),
        "is_favorite": bool(is_favorite),
        "basis": item.nutrition_basis.value,
        "has_portion": has_portion(item),
        "pieces": [piece_data(p) for p in item.pieces],
        "size": "portion" if shows_portion(item) else item.nutrition_basis.value,
        "values": {code: values[code] for code in TILE_NUTRIENTS},
    }


Id = StrictInt  # an id in a request: a whole number (not "5", 5.0 or true)
Typed = str | int | float | None  # a value as the user typed it: the parse functions check it


def json_body[M: BaseModel](model: type[M]) -> M:
    """The request's JSON as `model`. A wrong shape (a missing field, a wrong type) is "Invalid request":
    the pages always send the right one. What the user typed is checked by the parse functions,
    with a message that says what's wrong."""
    try:
        return model.model_validate(request.get_json(silent=True))
    except ValidationError:
        raise ApiError(t("Invalid request")) from None


def parse_date(text) -> date:
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        raise ApiError(t("Invalid date")) from None


class Amount(BaseModel):
    quantity: Typed
    unit: QuantityUnit
    food_piece_id: Id | None = None


class FoodAmount(Amount):
    food_item_id: Id


def parse_amount(amount: Amount, item: FoodItem) -> tuple[Decimal, QuantityUnit, FoodPiece | None]:
    """quantity > 0 (decimal comma or dot), a unit the item supports and, for unit 'piece',
    which of the item's pieces (food_piece_id)."""
    try:
        quantity = Decimal(str(amount.quantity).strip().replace(",", "."))
    except InvalidOperation:
        raise ApiError(t("Amount must be a number greater than 0")) from None
    if not quantity.is_finite() or not 0 < quantity < 10**7:
        raise ApiError(t("Amount must be a number greater than 0"))
    quantity = quantity.quantize(Decimal("0.001"))  # daily_entries.quantity is DECIMAL(10,3)
    if quantity == 0:
        raise ApiError(t("Amount must be a number greater than 0"))

    units = {QuantityUnit.PORTION} if has_portion(item) else set()
    if item.nutrition_basis != NutritionBasis.PER_PORTION:  # per-portion meals have no weight
        units.add(QuantityUnit.ML if item.nutrition_basis == NutritionBasis.PER_100ML else QuantityUnit.G)
    if item.pieces:
        units.add(QuantityUnit.PIECE)
    if amount.unit not in units:
        raise ApiError(t("{name} can't be measured in {unit}", name=item.name, unit=amount.unit))
    piece = None
    if amount.unit == QuantityUnit.PIECE:
        piece = next((p for p in item.pieces if p.id == amount.food_piece_id), None)
        if piece is None:
            raise ApiError(t("{name} doesn't have this piece size", name=item.name))
    return quantity, amount.unit, piece


def usable_item(db: Session, item_id: int, user_id: int) -> FoodItem:
    item = db.scalar(select(FoodItem).where(FoodItem.id == item_id, visible(user_id)))
    if item is None:
        raise ApiError(t("Food not found"), 404)
    return item


def journal_item(db: Session, item_id: int, user_id: int) -> FoodItem:
    """An item to paste into the journal: a usable one, a hidden copy of one (copied from an
    old journal day, with the values it had then), or one already in the user's journal
    (e.g. a deleted meal: the journal keeps it)."""
    item = db.get(FoodItem, item_id)
    if item is None:
        raise ApiError(t("Food not found"), 404)
    in_journal = db.scalar(
        select(DailyEntry.id).join(JournalMeal)
        .where(JournalMeal.user_id == user_id, DailyEntry.food_item_id == item.id).limit(1)
    )
    if in_journal is None:
        usable_item(db, item.copy_of_id or item.id, user_id)
    return item


def own_meal(db: Session, meal_id: int, user_id: int) -> JournalMeal:
    meal = db.get(JournalMeal, meal_id)
    if meal is None or meal.user_id != user_id:
        raise ApiError(t("Meal not found"), 404)
    return meal


def own_entry(db: Session, entry_id: int, user_id: int) -> DailyEntry:
    entry = db.get(DailyEntry, entry_id)
    if entry is None or entry.journal_meal.user_id != user_id:
        raise ApiError(t("Food not found in the journal"), 404)
    return entry


def day_meals(db: Session, user_id: int, journal_date: date) -> list[JournalMeal]:
    return db.scalars(
        select(JournalMeal)
        .where(JournalMeal.user_id == user_id, JournalMeal.journal_date == journal_date)
        .order_by(JournalMeal.position, JournalMeal.id)
        .options(
            selectinload(JournalMeal.entries).selectinload(DailyEntry.food_item).selectinload(FoodItem.pieces),
            selectinload(JournalMeal.entries).selectinload(DailyEntry.food_piece),
        )
    ).all()


def check_meal_name(db: Session, user_id: int, journal_date: date, name, renaming: JournalMeal | None = None) -> str:
    """Names are unique per date (ignoring case) and at most 80 characters.
    An empty name for a new meal becomes "MEAL" (in the page's language) + the lowest unused number."""
    name = (name or "").strip()
    taken = {m.name.casefold() for m in day_meals(db, user_id, journal_date) if m is not renaming}
    if not name:
        if renaming:
            raise ApiError(t("Name can't be empty"))
        word = t("MEAL")
        number = 1
        while f"{word} {number}".casefold() in taken:
            number += 1
        return f"{word} {number}"
    if len(name) > MEAL_NAME_MAX:
        raise ApiError(t("Name can have at most {n} characters", n=MEAL_NAME_MAX))
    if name.casefold() in taken:
        raise ApiError(t("There's already a meal with this name on this day"))
    return name


def create_meal(db: Session, user_id: int, journal_date: date, name) -> JournalMeal:
    position = db.scalar(
        select(func.max(JournalMeal.position))
        .where(JournalMeal.user_id == user_id, JournalMeal.journal_date == journal_date)
    )
    meal = JournalMeal(
        user_id=user_id,
        journal_date=journal_date,
        name=check_meal_name(db, user_id, journal_date, name),
        position=(position or 0) + 1,
    )
    db.add(meal)
    db.flush()
    return meal


def add_entry(
    db: Session, meal: JournalMeal, item: FoodItem, quantity: Decimal, unit: QuantityUnit, piece: FoodPiece | None
) -> None:
    position = db.scalar(select(func.max(DailyEntry.position)).where(DailyEntry.journal_meal_id == meal.id))
    db.add(DailyEntry(
        journal_meal_id=meal.id, food_item=item, quantity=quantity, unit=unit, food_piece=piece,
        position=(position or 0) + 1,
    ))
    db.flush()


# Not copied to a hidden copy: its own id and timestamps, the barcode (an OFF barcode must be unique).
NOT_COPIED = {"id", "created_at", "updated_at", "barcode", "off_barcode", "deleted_at", "copy_of_id"}


def hidden_copy(item: FoodItem) -> tuple[FoodItem, dict[int, FoodPiece]]:
    """A copy of the item as it is now (with its pieces, ingredients and allergens) for journal entries.
    The copy is deleted (not found by search) and copy_of_id leads back to the live item.
    Also returns {the item's piece id: the copy's piece}."""
    copy = FoodItem(
        **{c.key: getattr(item, c.key) for c in FoodItem.__table__.columns if c.key not in NOT_COPIED},
        deleted_at=func.now(),
        copy_of_id=item.copy_of_id or item.id,
    )
    if item.recipe_steps is None:
        copy.recipe_steps = null()  # SQL NULL, not JSON null (the column's CHECK allows only an array)
    pieces = {p.id: FoodPiece(name=p.name, size=p.size, position=p.position) for p in item.pieces}
    copy.pieces = list(pieces.values())
    copy.ingredients = [
        MealIngredient(
            food_id=i.food_id, position=i.position, quantity=i.quantity, unit=i.unit, note=i.note,
            food_piece_id=i.food_piece_id,
            overrides=[MealIngredientOverride(nutrient_code=o.nutrient_code, value=o.value) for o in i.overrides],
        )
        for i in item.ingredients
    ]
    copy.allergens = [FoodAllergen(allergen_id=a.allergen_id, presence=a.presence) for a in item.allergens]
    return copy, pieces


def keep_journal_values(db: Session, item: FoodItem) -> None:
    """Call before changing an item: if it's in journals, those entries move to a hidden copy of
    the item as it is now, so old days don't change."""
    entries = db.scalars(select(DailyEntry).where(DailyEntry.food_item_id == item.id)).all()
    if not entries:
        return
    copy, pieces = hidden_copy(item)
    db.add(copy)
    for entry in entries:
        entry.food_item = copy
        entry.food_piece = pieces.get(entry.food_piece_id)
    db.flush()


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

def page_config() -> dict:
    """What the pages with Tiles and hearts need (static/common.js reads it)."""
    return {
        "nutrients": [{"code": c, "label": t(NUTRIENT_LABELS[c]), "unit": unit_of(c)} for c in NUTRIENT_CODES],
        "heart_nutrients": HEART_NUTRIENTS,
        "meal_types": [t.value for t in MealType],
    }


def user_targets(db: Session, user_id: int) -> dict:
    """{targets: {code: {value, type}}, extra_heart: the 8th heart's nutrient or None}"""
    targets = {
        t.nutrient_code: {"value": float(t.target_value), "type": t.target_type.value}
        for t in db.scalars(select(UserNutrientTarget).where(UserNutrientTarget.user_id == user_id))
    }
    extra_heart = db.scalar(select(User.extra_heart_nutrient).where(User.id == user_id))
    return {"targets": targets, "extra_heart": extra_heart}


@bp.get("/home")
def home_page():
    config = page_config() | {
        "message": next(iter(get_flashed_messages()), None),  # e.g. "Meal not found" from the composer
    }
    return render_template("home.html", config=config)


# ---------------------------------------------------------------------------
# Search and food info
# ---------------------------------------------------------------------------

# Filter tickboxes. Ticked ones are combined with OR; none ticked = no filter.
CATEGORIES = {
    "my_meals": lambda u: and_(FoodItem.item_type == ItemType.MEAL, FoodItem.owner_user_id == u),
    "public_meals": lambda u: and_(FoodItem.item_type == ItemType.MEAL, FoodItem.owner_user_id != u),
    "ingredients": lambda u: FoodItem.item_type == ItemType.FOOD,
    "my_ingredients": lambda u: and_(FoodItem.item_type == ItemType.FOOD, FoodItem.owner_user_id == u),
    "public_ingredients": lambda u: and_(
        FoodItem.item_type == ItemType.FOOD, FoodItem.source == FoodSource.USER, FoodItem.owner_user_id != u
    ),
}


@bp.get("/api/foods")
def search_foods():
    """?q=&categories=a,b&types=a,b&favorites=1&sort=<nutrient>&dir=asc|desc&offset=0&items=food
    (items=food: no meals, for the composer)"""
    user_id = current_user_id()
    args = request.args
    text = args.get("q", "").strip()
    categories = [c for c in args.get("categories", "").split(",") if c in CATEGORIES]
    types = [t for t in args.get("types", "").split(",") if t in {m.value for m in MealType}]
    is_favorite = Favorite.user_id.is_not(None)

    query = (
        select(FoodItem, is_favorite)
        .outerjoin(Favorite, and_(Favorite.food_item_id == FoodItem.id, Favorite.user_id == user_id))
        .where(visible(user_id))
    )
    if text:
        # Every word must be in the name or the brand, so "madeta tvaroh" finds Madeta's tvaroh.
        # The table's collation ignores case and accents, so "mleko" finds "Mléko".
        query = query.where(*(
            or_(FoodItem.name.contains(word, autoescape=True), FoodItem.brand.contains(word, autoescape=True))
            for word in text.split()
        ))
    else:  # empty search bar: the user's own meals and their favorites
        query = query.where(or_(
            and_(FoodItem.item_type == ItemType.MEAL, FoodItem.owner_user_id == user_id), is_favorite
        ))
    if args.get("favorites") == "1":
        query = query.where(is_favorite)
    if args.get("items") == "food":
        query = query.where(FoodItem.item_type == ItemType.FOOD)
    if categories:
        query = query.where(or_(*(CATEGORIES[c](user_id) for c in categories)))
    if types:  # items without a type count as "other"
        has_type = FoodItem.meal_type.in_(types)
        query = query.where(or_(has_type, FoodItem.meal_type.is_(None)) if "other" in types else has_type)

    sort = args.get("sort")
    if sort in NUTRIENT_CODES:
        column = getattr(FoodItem, sort)
        direction = column.asc() if args.get("dir") == "asc" else column.desc()
        query = query.order_by(column.is_(None), direction, FoodItem.name)  # unknown values always last
    else:
        group = case(
            (or_(FoodItem.owner_user_id == user_id, is_favorite), 0),
            (FoodItem.source == FoodSource.SYSTEM, 1),
            (FoodItem.source == FoodSource.USER, 2),  # other users' public items
            else_=3,  # Open Food Facts
        )
        starts_with = case((FoodItem.name.startswith(text, autoescape=True), 0), else_=1)
        query = query.order_by(group, starts_with, FoodItem.name)

    offset = max(int(args.get("offset", 0) or 0), 0)
    with Session(engine) as db:
        rows = db.execute(query.options(selectinload(FoodItem.pieces)).offset(offset).limit(PAGE_SIZE + 1)).all()
        admin = is_admin(db, user_id)
        tiles = [tile(item, favorite, user_id, admin) for item, favorite in rows[:PAGE_SIZE]]
    return jsonify(tiles=tiles, has_more=len(rows) > PAGE_SIZE)


def food_details(item: FoodItem, is_favorite: bool, user_id: int) -> dict:
    """Everything the Food info window shows; the composer also uses it for its ingredients.
    per_100: the values per 100 g/ml (None for meals without a weight), for other amounts."""
    weighed = item.nutrition_basis != NutritionBasis.PER_PORTION
    return tile(item, is_favorite, user_id) | {
        "live_id": item.copy_of_id or item.id,  # a hidden copy's item (favorites are on it)
        "meal_type": item.meal_type.value if item.meal_type else None,
        "vegetarian_status": item.vegetarian_status.value,
        "portion_size": num(item.portion_size),
        "nutrients": shown_values(item),
        "per_100": nutrients_for(item, Decimal(100), QuantityUnit.G) if weighed else None,
        "allergens": [{"name": t(a.allergen.name), "presence": a.presence.value} for a in item.allergens],
        "ingredients": [
            {"name": i.food.name, "quantity": num(i.quantity), "unit": i.unit.value, "piece": piece_data(i.food_piece)}
            for i in item.ingredients
        ],
        "recipe_steps": item.recipe_steps or [],
        "ingredients_text": item.ingredients_text,
        "info": item.info,
    }


@bp.get("/api/foods/<int:item_id>")
def food_info(item_id: int):
    user_id = current_user_id()
    with Session(engine) as db:
        item = usable_item(db, item_id, user_id)
        is_favorite = db.get(Favorite, (user_id, item.id)) is not None
        return jsonify(food_details(item, is_favorite, user_id))


@bp.get("/api/entries/<int:entry_id>/food")
def entry_food_info(entry_id: int):
    """The Food info window of a journal food: its item (also a hidden copy, see keep_journal_values)
    and the amount in the journal."""
    user_id = current_user_id()
    with Session(engine) as db:
        entry = own_entry(db, entry_id, user_id)
        item = entry.food_item
        live = db.get(FoodItem, item.copy_of_id) if item.copy_of_id else item
        is_favorite = db.get(Favorite, (user_id, live.id)) is not None
        amount = {"quantity": num(entry.quantity), "unit": entry.unit.value, "piece": piece_data(entry.food_piece)}
        return jsonify(food_details(item, is_favorite, user_id) | {"amount": amount, "edit_meal_id": edit_meal_id(live, user_id)})


@bp.post("/api/favorites/<int:item_id>")
def add_favorite(item_id: int):
    user_id = current_user_id()
    with Session(engine) as db:
        item = usable_item(db, item_id, user_id)
        if db.get(Favorite, (user_id, item.id)) is None:
            db.add(Favorite(user_id=user_id, food_item_id=item.id))
            db.commit()
    return jsonify(ok=True)


@bp.delete("/api/favorites/<int:item_id>")
def remove_favorite(item_id: int):
    user_id = current_user_id()
    with Session(engine) as db:
        db.execute(delete(Favorite).where(Favorite.user_id == user_id, Favorite.food_item_id == item_id))
        db.commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------------------
# The selected day: hearts, micros, journal
# ---------------------------------------------------------------------------

def edit_meal_id(live: FoodItem, user_id: int) -> int | None:
    """For "Edit custom meal": the meal's id if it's the user's own and not deleted. live: not a hidden copy."""
    is_own_meal = live.item_type == ItemType.MEAL and live.owner_user_id == user_id and live.deleted_at is None
    return live.id if is_own_meal else None


def journal_entry(db: Session, entry: DailyEntry, favorites: set[int], user_id: int) -> dict:
    """A food in the journal. Its item can be a hidden copy (keep_journal_values): favorites and
    "Edit custom meal" (edit_meal_id) are on the item it's a copy of (live_id).
    has_ingredients: a meal whose ingredients can be changed for this day (composer.py)."""
    item = entry.food_item
    live = db.get(FoodItem, item.copy_of_id) if item.copy_of_id else item
    return {
        "id": entry.id,
        "food_item_id": item.id,
        "live_id": live.id,
        "edit_meal_id": edit_meal_id(live, user_id),
        "has_ingredients": bool(item.ingredients),
        "name": item.name,
        "item_type": item.item_type.value,
        "quantity": num(entry.quantity),
        "unit": entry.unit.value,
        "piece": piece_data(entry.food_piece),
        "basis": item.nutrition_basis.value,
        "has_portion": has_portion(item),
        "pieces": [piece_data(p) for p in item.pieces],
        "is_favorite": live.id in favorites,
        "nutrients": nutrients_for(item, entry.quantity, entry.unit, entry.food_piece),
    }


@bp.get("/api/day/<day>")
def get_day(day: str):
    user_id = current_user_id()
    journal_date = parse_date(day)
    with Session(engine) as db:
        favorites = set(db.scalars(select(Favorite.food_item_id).where(Favorite.user_id == user_id)))
        meals = [
            {
                "id": meal.id,
                "name": meal.name,
                "entries": [journal_entry(db, entry, favorites, user_id) for entry in meal.entries],
            }
            for meal in day_meals(db, user_id, journal_date)
        ]
        targets = user_targets(db, user_id)
    return jsonify(date=journal_date.isoformat(), meals=meals, **targets)


class JournalMealBody(BaseModel):
    date: str | None = None  # only for a new meal
    name: str | None = None


@bp.post("/api/journal-meals")
def create_journal_meal():
    """{date, name}: empty name = "MEAL" + number."""
    user_id = current_user_id()
    data = json_body(JournalMealBody)
    with Session(engine) as db:
        meal = create_meal(db, user_id, parse_date(data.date), data.name)
        db.commit()
        return jsonify(id=meal.id)


@bp.patch("/api/journal-meals/<int:meal_id>")
def rename_journal_meal(meal_id: int):
    """{name}"""
    user_id = current_user_id()
    data = json_body(JournalMealBody)
    with Session(engine) as db:
        meal = own_meal(db, meal_id, user_id)
        meal.name = check_meal_name(db, user_id, meal.journal_date, data.name, renaming=meal)
        db.commit()
    return jsonify(ok=True)


class EntryBody(FoodAmount):
    date: str | None = None
    journal_meal_id: Id | None = None


@bp.post("/api/entries")
def add_journal_entry():
    """{date, journal_meal_id, food_item_id, quantity, unit, food_piece_id}. Without journal_meal_id,
    the food goes into a new meal ("MEAL" + number)."""
    user_id = current_user_id()
    data = json_body(EntryBody)
    with Session(engine) as db:
        item = usable_item(db, data.food_item_id, user_id)
        amount = parse_amount(data, item)
        if data.journal_meal_id is not None:
            meal = own_meal(db, data.journal_meal_id, user_id)
        else:
            meal = create_meal(db, user_id, parse_date(data.date), "")
        add_entry(db, meal, item, *amount)
        db.commit()
    return jsonify(ok=True)


@bp.patch("/api/entries/<int:entry_id>")
def change_journal_entry(entry_id: int):
    """{quantity, unit, food_piece_id}"""
    user_id = current_user_id()
    data = json_body(Amount)
    with Session(engine) as db:
        entry = own_entry(db, entry_id, user_id)
        entry.quantity, entry.unit, entry.food_piece = parse_amount(data, entry.food_item)
        db.commit()
    return jsonify(ok=True)


class RemoveBody(BaseModel):
    meal_ids: list[Id] = []
    entry_ids: list[Id] = []


@bp.post("/api/journal/remove")
def remove_from_journal():
    """{meal_ids, entry_ids}: removes them all, or nothing if one can't be removed."""
    user_id = current_user_id()
    data = json_body(RemoveBody)
    with Session(engine) as db:
        for entry_id in data.entry_ids:
            db.delete(own_entry(db, entry_id, user_id))
        for meal_id in data.meal_ids:
            db.delete(own_meal(db, meal_id, user_id))  # its entries are deleted by the database (CASCADE)
        db.commit()
    return jsonify(ok=True)


class PasteBody(BaseModel):
    journal_meal_id: Id
    entries: list[FoodAmount] = []


@bp.post("/api/journal/paste")
def paste_into_journal():
    """{journal_meal_id, entries: [{food_item_id, quantity, unit, food_piece_id}]}: the copied foods
    (also the foods of copied meals) are added to the meal journal_meal_id, as they were in the
    journal (a hidden copy stays the copy, with the values it had)."""
    user_id = current_user_id()
    data = json_body(PasteBody)
    with Session(engine) as db:
        meal = own_meal(db, data.journal_meal_id, user_id)
        for copied in data.entries:
            item = journal_item(db, copied.food_item_id, user_id)
            add_entry(db, meal, item, *parse_amount(copied, item))
        db.commit()
    return jsonify(ok=True)


class MealOrder(BaseModel):
    id: Id | None = None
    entry_ids: list[Id] = []


class OrderBody(BaseModel):
    date: str | None = None
    meals: list[MealOrder] = []


@bp.post("/api/journal/order")
def order_journal():
    """{date, meals: [{id, entry_ids}]}: a date's meals in their new order, each with its foods
    in their new order. A food listed under another meal is moved there; id null = a new
    meal ("MEAL" + number)."""
    user_id = current_user_id()
    data = json_body(OrderBody)
    with Session(engine) as db:
        for meal_position, ordered in enumerate(data.meals, start=1):
            if ordered.id is None:
                meal = create_meal(db, user_id, parse_date(data.date), "")
            else:
                meal = own_meal(db, ordered.id, user_id)
            meal.position = meal_position
            for position, entry_id in enumerate(ordered.entry_ids, start=1):
                entry = own_entry(db, entry_id, user_id)
                entry.journal_meal = meal
                entry.position = position
        db.commit()
    return jsonify(ok=True)


class EntryIdsBody(BaseModel):
    entry_ids: list[Id] = []


@bp.post("/api/composer-draft")
def composer_draft():
    """{entry_ids} -> the ingredients for "Create custom meal". A meal can't contain
    another meal, so a custom meal in the journal is replaced by its ingredients,
    scaled to the amount that was eaten. A food that is a hidden copy (keep_journal_values)
    becomes the food it's a copy of; an amount in the copy's pieces becomes g or ml.
    skipped: the names of custom meals without saved ingredients (e.g. from meals.csv)."""
    user_id = current_user_id()
    data = json_body(EntryIdsBody)
    draft = []
    skipped = []
    with Session(engine) as db:
        for entry_id in data.entry_ids:
            entry = own_entry(db, entry_id, user_id)
            item = entry.food_item
            if item.item_type == ItemType.FOOD:
                quantity, unit, piece = entry.quantity, entry.unit, entry.food_piece
                if item.copy_of_id and piece:
                    quantity, unit, piece = quantity * piece.size, QuantityUnit(piece_data(piece)["unit"]), None
                draft.append({"food_item_id": item.copy_of_id or item.id, "name": item.name, "quantity": num(quantity),
                              "unit": unit.value, "food_piece_id": piece and piece.id})
                continue
            if not item.ingredients:
                if item.name not in skipped:
                    skipped.append(item.name)
                continue
            total = sum((amount_in_grams(i.food, i.quantity, i.unit, i.food_piece) or 0) for i in item.ingredients)
            eaten = amount_in_grams(item, entry.quantity, entry.unit)
            if not total or eaten is None:
                continue
            for ingredient in item.ingredients:
                quantity = (ingredient.quantity * eaten / total).quantize(Decimal("0.001"))
                draft.append({"food_item_id": ingredient.food.id, "name": ingredient.food.name,
                              "quantity": num(quantity), "unit": ingredient.unit.value,
                              "food_piece_id": ingredient.food_piece_id})
    return jsonify(ingredients=draft, skipped=skipped)
