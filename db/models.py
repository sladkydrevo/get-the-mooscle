"""SQLAlchemy models: the single source of truth for the mooscle database.

Change a table here, then create a migration:
    uv run alembic revision --autogenerate -m "what changed"
    uv run alembic upgrade head

Conventions (see also the implementation notes at the bottom of this file):
  * Nutrient values are per 100 g or 100 ml, according to nutrition_basis.
  * NULL nutrient values mean "unknown"; 0 means "known to be zero".
  * Journal nutrition is kept: before a food/meal that is in a journal is edited, its journal
    entries move to a hidden copy of the old version (copy_of_id), so old days don't change.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.mysql import BIGINT, INTEGER, SMALLINT, TINYINT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


# ---------------------------------------------------------------------------
# Column types and helpers
# ---------------------------------------------------------------------------

ID = BIGINT(unsigned=True)
SMALL_UINT = SMALLINT(unsigned=True)
INT_UINT = INTEGER(unsigned=True)

NUTRIENT = Numeric(9, 3)  # most nutrient columns
ENERGY = Numeric(9, 2)    # kcal, kj

CREATED_AT = text("CURRENT_TIMESTAMP")
UPDATED_AT = text("CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP")


def enum_column(enum_cls: type[StrEnum]) -> Enum:
    """MySQL ENUM storing the enum *values* ('open_food_facts'), not member names."""
    return Enum(
        enum_cls,
        values_callable=lambda e: [member.value for member in e],
        native_enum=True,
        validate_strings=True,
    )


class Base(DeclarativeBase):
    pass


TABLE_ARGS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ItemType(StrEnum):
    FOOD = "food"
    MEAL = "meal"


class FoodSource(StrEnum):
    OPEN_FOOD_FACTS = "open_food_facts"
    USER = "user"
    SYSTEM = "system"


class Visibility(StrEnum):
    PRIVATE = "private"
    PUBLIC = "public"


class NutritionBasis(StrEnum):
    PER_100G = "100g"
    PER_100ML = "100ml"
    PER_PORTION = "portion"  # meals known only per portion, without a weight


class PortionUnit(StrEnum):
    G = "g"
    ML = "ml"


class QuantityUnit(StrEnum):
    G = "g"
    ML = "ml"
    PORTION = "portion"  # a meal's portion (food_items.portion_size)
    PIECE = "piece"  # one of a food's piece sizes (food_pieces)


class MealType(StrEnum):
    BREAKFAST = "breakfast"
    MAIN = "main"
    SNACK = "snack"
    SIDE = "side"
    DRINK = "drink"
    OTHER = "other"


class VegetarianStatus(StrEnum):
    VEGAN = "vegan"
    VEGETARIAN = "vegetarian"
    NON_VEGETARIAN = "non_vegetarian"
    UNKNOWN = "unknown"


class AllergenPresence(StrEnum):
    CONTAINS = "contains"
    MAY_CONTAIN = "may_contain"


class TargetType(StrEnum):
    MINIMUM = "minimum"
    MAXIMUM = "maximum"
    EXACT = "exact"


class WorkoutSource(StrEnum):
    CSV_IMPORT = "csv_import"
    MANUAL = "manual"


class Sex(StrEnum):
    FEMALE = "female"
    MALE = "male"
    OTHER = "other"  # the BMR formula uses the average of the female and male ones


class ActivityLevel(StrEnum):
    SEDENTARY = "sedentary"
    LIGHT = "light"
    MODERATE = "moderate"
    ACTIVE = "active"
    VERY_ACTIVE = "very_active"


# ---------------------------------------------------------------------------
# Nutrient codes
# Every nutrient column on FoodItem, in display order. Use it to validate
# user_nutrient_targets.nutrient_code, build sort menus, and sum journal totals.
# Adding a nutrient column means adding it here too, and the migration must
# update chk_users_extra_heart_nutrient.
# ---------------------------------------------------------------------------

NUTRIENT_CODES: tuple[str, ...] = (
    "kcal", "kj", "protein_g", "carbohydrates_g", "sugar_g", "fibre_g",
    "fat_g", "saturated_fat_g", "monounsaturated_fat_g", "polyunsaturated_fat_g",
    "trans_fat_g", "omega3_g", "omega6_g", "omega9_g", "cholesterol_mg",
    "salt_g", "sodium_mg",
    "vitamin_a_ug", "vitamin_d_ug", "vitamin_e_mg", "vitamin_k_ug", "vitamin_c_mg",
    "vitamin_b1_mg", "vitamin_b2_mg", "vitamin_b3_mg", "vitamin_b5_mg",
    "vitamin_b6_mg", "vitamin_b7_ug", "vitamin_b9_ug", "vitamin_b12_ug",
    "calcium_mg", "phosphorus_mg", "magnesium_mg", "potassium_mg",
    "iron_mg", "zinc_mg", "iodine_ug", "selenium_ug", "copper_mg",
    "caffeine_mg",
)


def sql_in_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
        UniqueConstraint("nickname", name="uq_users_nickname"),
        CheckConstraint(
            f"extra_heart_nutrient IS NULL OR extra_heart_nutrient IN ({sql_in_list(NUTRIENT_CODES)})",
            name="chk_users_extra_heart_nutrient",
        ),
        CheckConstraint("age IS NULL OR age > 0", name="chk_users_age"),
        CheckConstraint("height_cm IS NULL OR height_cm > 0", name="chk_users_height"),
        CheckConstraint("bmr_kcal IS NULL OR bmr_kcal > 0", name="chk_users_bmr"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100))
    nickname: Mapped[str] = mapped_column(String(40))
    email: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str] = mapped_column(String(255))  # never the plaintext password
    # Home page: the optional 8th small heart, next to the 7 fixed ones (protein,
    # fats, carbs, fibre, saturated fat, sugar, salt). A NUTRIENT_CODES value;
    # NULL = the user hasn't picked one, so the 8th heart isn't shown.
    extra_heart_nutrient: Mapped[str | None] = mapped_column(String(40))
    # Settings page: the profile the default nutrient targets are calculated from (all optional).
    # Weight, body fat and muscle are in body_logs.
    age: Mapped[int | None] = mapped_column(TINYINT(unsigned=True))
    sex: Mapped[Sex | None] = mapped_column(enum_column(Sex))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    activity_level: Mapped[ActivityLevel | None] = mapped_column(enum_column(ActivityLevel))
    bmr_kcal: Mapped[int | None] = mapped_column(SMALL_UINT)  # the user's measured BMR; NULL = calculated
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=CREATED_AT)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=UPDATED_AT)
    # An admin can edit every ingredient (other users only their own). Set in the database.
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    food_items: Mapped[list[FoodItem]] = relationship(back_populates="owner")
    favorites: Mapped[list[Favorite]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    journal_meals: Mapped[list[JournalMeal]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    nutrient_targets: Mapped[list[UserNutrientTarget]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    body_logs: Mapped[list[BodyLog]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    workout_sessions: Mapped[list[WorkoutSession]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


# ---------------------------------------------------------------------------
# Food catalogue
# A row is either a regular food or a custom meal. This keeps search,
# favourites, and journal references simple.
# ---------------------------------------------------------------------------

class FoodItem(Base):
    __tablename__ = "food_items"
    __table_args__ = (
        # An OFF product is imported only once. User foods may share barcodes
        # (each user can make their own version of a product).
        UniqueConstraint("off_barcode", name="uq_food_items_off_barcode"),
        Index("ix_food_items_barcode", "barcode"),
        Index("ix_food_items_owner", "owner_user_id"),
        Index("ix_food_items_type_visibility", "item_type", "visibility"),
        Index("ix_food_items_name", "name"),
        Index("ft_food_items_search", "name", "brand", mysql_prefix="FULLTEXT"),
        CheckConstraint(
            "(source = 'user' AND owner_user_id IS NOT NULL)"
            " OR (source IN ('open_food_facts', 'system')"
            " AND owner_user_id IS NULL AND visibility = 'public')",
            name="chk_food_items_owner",
        ),
        CheckConstraint(
            "portion_size IS NULL OR portion_size > 0",
            name="chk_food_items_portion",
        ),
        CheckConstraint(
            "(portion_size IS NULL AND portion_unit IS NULL)"
            " OR (portion_size IS NOT NULL AND"
            " ((nutrition_basis = '100g' AND portion_unit = 'g')"
            " OR (nutrition_basis = '100ml' AND portion_unit = 'ml')))",
            name="chk_food_items_nutrition_basis",
        ),
        CheckConstraint(
            "recipe_steps IS NULL OR JSON_TYPE(recipe_steps) = 'ARRAY'",
            name="chk_food_items_recipe_steps",
        ),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    item_type: Mapped[ItemType] = mapped_column(
        enum_column(ItemType), default=ItemType.FOOD, server_default=ItemType.FOOD.value
    )
    name: Mapped[str] = mapped_column(String(255))
    brand: Mapped[str | None] = mapped_column(String(255))

    source: Mapped[FoodSource] = mapped_column(
        enum_column(FoodSource), default=FoodSource.USER, server_default=FoodSource.USER.value
    )
    # No ON DELETE CASCADE on purpose: a user's foods are referenced by journal
    # entries and meals (possibly other users'), so account deletion is an app
    # procedure (see implementation note 7).
    owner_user_id: Mapped[int | None] = mapped_column(
        ID, ForeignKey("users.id", name="fk_food_items_owner")
    )
    visibility: Mapped[Visibility] = mapped_column(
        enum_column(Visibility), default=Visibility.PRIVATE, server_default=Visibility.PRIVATE.value
    )

    barcode: Mapped[str | None] = mapped_column(String(32))
    off_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
    # Copy of barcode for OFF rows only, so the unique key applies just to OFF.
    off_barcode: Mapped[str | None] = mapped_column(
        String(32), Computed("IF(source = 'open_food_facts', barcode, NULL)", persisted=True)
    )

    # Nutrition is expressed per 100 g or 100 ml, or per 1 portion for meals without a weight.
    nutrition_basis: Mapped[NutritionBasis] = mapped_column(
        enum_column(NutritionBasis),
        default=NutritionBasis.PER_100G,
        server_default=NutritionBasis.PER_100G.value,
    )
    # A meal's portion, e.g. 350 g. Per-portion values are calculated from it.
    # (Foods have piece sizes instead: food_pieces.)
    portion_size: Mapped[Decimal | None] = mapped_column(Numeric(9, 2))
    portion_unit: Mapped[PortionUnit | None] = mapped_column(enum_column(PortionUnit))
    portion_label: Mapped[str | None] = mapped_column(String(60))

    # Meals and ingredients can have a type; without one, they count as 'other'.
    meal_type: Mapped[MealType | None] = mapped_column(enum_column(MealType))
    # Used for custom meals/recipes.
    # Ordered list of step texts, e.g. ["Boil water.", "Add pasta."].
    recipe_steps: Mapped[list[str] | None] = mapped_column(JSON)
    ingredients_text: Mapped[str | None] = mapped_column(Text)
    info: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(1000))

    # For a meal, this is calculated from its ingredients by the app.
    vegetarian_status: Mapped[VegetarianStatus] = mapped_column(
        enum_column(VegetarianStatus),
        default=VegetarianStatus.UNKNOWN,
        server_default=VegetarianStatus.UNKNOWN.value,
    )

    # Energy and macros (per 100 g/ml, or per portion; see nutrition_basis).
    kcal: Mapped[Decimal | None] = mapped_column(ENERGY)
    kj: Mapped[Decimal | None] = mapped_column(ENERGY)
    protein_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    carbohydrates_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    sugar_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    fibre_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    fat_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    saturated_fat_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    monounsaturated_fat_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    polyunsaturated_fat_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    trans_fat_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    omega3_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    omega6_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    omega9_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    cholesterol_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    salt_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    sodium_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)

    # Vitamins.
    vitamin_a_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_d_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_e_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_k_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_c_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b1_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b2_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b3_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b5_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b6_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b7_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b9_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    vitamin_b12_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)

    # Minerals.
    calcium_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    phosphorus_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    magnesium_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    potassium_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    iron_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    zinc_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    iodine_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    selenium_ug: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    copper_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)

    caffeine_mg: Mapped[Decimal | None] = mapped_column(NUTRIENT)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=CREATED_AT)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=UPDATED_AT)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)
    # Set on a hidden copy of an item as it was before an edit (deleted_at is set too): the old
    # journal entries point to the copy, and through this to the item they came from.
    copy_of_id: Mapped[int | None] = mapped_column(ID, ForeignKey("food_items.id", name="fk_food_items_copy_of"))

    owner: Mapped[User | None] = relationship(back_populates="food_items")
    ingredients: Mapped[list[MealIngredient]] = relationship(
        back_populates="meal",
        foreign_keys="MealIngredient.meal_id",
        order_by="MealIngredient.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    allergens: Mapped[list[FoodAllergen]] = relationship(
        back_populates="food", cascade="all, delete-orphan", passive_deletes=True
    )
    pieces: Mapped[list[FoodPiece]] = relationship(
        back_populates="food_item",
        order_by="FoodPiece.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


# A food's piece size, e.g. "big piece" 60 g or "slice" 25 g; size is in the food's unit
# (g for 100g foods, ml for 100ml foods). Journal entries and meal ingredients can be measured in them.
class FoodPiece(Base):
    __tablename__ = "food_pieces"
    __table_args__ = (
        Index("ix_food_pieces_food_item", "food_item_id", "position"),
        CheckConstraint("size > 0", name="chk_food_pieces_size"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    food_item_id: Mapped[int] = mapped_column(
        ID, ForeignKey("food_items.id", name="fk_food_pieces_food_item", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(40))
    size: Mapped[Decimal] = mapped_column(Numeric(9, 2))
    position: Mapped[int] = mapped_column(SMALL_UINT, default=1, server_default=text("1"))

    food_item: Mapped[FoodItem] = relationship(back_populates="pieces")


# ---------------------------------------------------------------------------
# Ingredients for custom meals.
# V1 allows a meal to contain regular foods, not other meals. The app must
# enforce item_type='meal' for meal_id and 'food' for food_id; MySQL foreign
# keys cannot enforce that cross-row condition.
# ---------------------------------------------------------------------------

class MealIngredient(Base):
    __tablename__ = "meal_ingredients"
    __table_args__ = (
        Index("ix_meal_ingredients_meal", "meal_id", "position"),
        Index("ix_meal_ingredients_food", "food_id"),
        CheckConstraint("quantity > 0", name="chk_meal_ingredients_quantity"),
        CheckConstraint("meal_id <> food_id", name="chk_meal_ingredients_not_self"),
        CheckConstraint("(unit = 'piece') = (food_piece_id IS NOT NULL)", name="chk_meal_ingredients_piece"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    meal_id: Mapped[int] = mapped_column(
        ID, ForeignKey("food_items.id", name="fk_meal_ingredients_meal", ondelete="CASCADE")
    )
    food_id: Mapped[int] = mapped_column(
        ID, ForeignKey("food_items.id", name="fk_meal_ingredients_food")
    )
    position: Mapped[int] = mapped_column(SMALL_UINT, default=1, server_default=text("1"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    unit: Mapped[QuantityUnit] = mapped_column(
        enum_column(QuantityUnit), default=QuantityUnit.G, server_default=QuantityUnit.G.value
    )
    note: Mapped[str | None] = mapped_column(String(255))
    # Which piece size, when unit is 'piece' (one of food_id's pieces).
    food_piece_id: Mapped[int | None] = mapped_column(
        ID, ForeignKey("food_pieces.id", name="fk_meal_ingredients_food_piece")
    )

    meal: Mapped[FoodItem] = relationship(back_populates="ingredients", foreign_keys=[meal_id])
    food: Mapped[FoodItem] = relationship(foreign_keys=[food_id])
    food_piece: Mapped[FoodPiece | None] = relationship()
    overrides: Mapped[list[MealIngredientOverride]] = relationship(
        back_populates="meal_ingredient", cascade="all, delete-orphan", passive_deletes=True
    )


# A user's correction of one nutrient of an ingredient, for this meal only.
# value is per 100 g / 100 ml of the ingredient (its nutrition_basis), so it
# scales with quantity. No row = use the ingredient's own value.
# nutrient_code must be one of NUTRIENT_CODES (checked by the app).
class MealIngredientOverride(Base):
    __tablename__ = "meal_ingredient_overrides"
    __table_args__ = (
        CheckConstraint("value >= 0", name="chk_meal_ingredient_overrides_value"),
        TABLE_ARGS,
    )

    meal_ingredient_id: Mapped[int] = mapped_column(
        ID,
        ForeignKey(
            "meal_ingredients.id", name="fk_meal_ingredient_overrides_ingredient", ondelete="CASCADE"
        ),
        primary_key=True,
    )
    nutrient_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[Decimal] = mapped_column(NUTRIENT)

    meal_ingredient: Mapped[MealIngredient] = relationship(back_populates="overrides")


# ---------------------------------------------------------------------------
# Allergens
# Declared on regular foods. Meal allergens are derived from the ingredients.
# The 14 EU allergens are seeded by the first migration.
# ---------------------------------------------------------------------------

class Allergen(Base):
    __tablename__ = "allergens"
    __table_args__ = (
        UniqueConstraint("code", name="uq_allergens_code"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(TINYINT(unsigned=True), primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(100))


class FoodAllergen(Base):
    __tablename__ = "food_allergens"
    __table_args__ = (TABLE_ARGS,)

    food_id: Mapped[int] = mapped_column(
        ID,
        ForeignKey("food_items.id", name="fk_food_allergens_food", ondelete="CASCADE"),
        primary_key=True,
    )
    allergen_id: Mapped[int] = mapped_column(
        TINYINT(unsigned=True),
        ForeignKey("allergens.id", name="fk_food_allergens_allergen"),
        primary_key=True,
    )
    presence: Mapped[AllergenPresence] = mapped_column(
        enum_column(AllergenPresence),
        default=AllergenPresence.CONTAINS,
        server_default=AllergenPresence.CONTAINS.value,
    )

    food: Mapped[FoodItem] = relationship(back_populates="allergens")
    allergen: Mapped[Allergen] = relationship()


# ---------------------------------------------------------------------------
# Favorites
# ---------------------------------------------------------------------------

class Favorite(Base):
    __tablename__ = "favorites"
    __table_args__ = (TABLE_ARGS,)

    user_id: Mapped[int] = mapped_column(
        ID, ForeignKey("users.id", name="fk_favorites_user", ondelete="CASCADE"), primary_key=True
    )
    food_item_id: Mapped[int] = mapped_column(
        ID,
        ForeignKey("food_items.id", name="fk_favorites_item", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=CREATED_AT)

    user: Mapped[User] = relationship(back_populates="favorites")
    food_item: Mapped[FoodItem] = relationship()


# ---------------------------------------------------------------------------
# Food journal
# A user can create any number of named groups for a date (e.g. Breakfast,
# Lunch, Snack). Entries can be edited or deleted for past dates as well.
# ---------------------------------------------------------------------------

class JournalMeal(Base):
    __tablename__ = "journal_meals"
    __table_args__ = (
        Index("ix_journal_meals_user_date", "user_id", "journal_date"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ID, ForeignKey("users.id", name="fk_journal_meals_user", ondelete="CASCADE")
    )
    journal_date: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(80))
    position: Mapped[int] = mapped_column(SMALL_UINT, default=1, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=CREATED_AT)

    user: Mapped[User] = relationship(back_populates="journal_meals")
    entries: Mapped[list[DailyEntry]] = relationship(
        back_populates="journal_meal",
        order_by="DailyEntry.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class DailyEntry(Base):
    __tablename__ = "daily_entries"
    __table_args__ = (
        Index("ix_daily_entries_journal_meal", "journal_meal_id"),
        Index("ix_daily_entries_food_item", "food_item_id"),
        CheckConstraint("quantity > 0", name="chk_daily_entries_quantity"),
        CheckConstraint("(unit = 'piece') = (food_piece_id IS NOT NULL)", name="chk_daily_entries_piece"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    journal_meal_id: Mapped[int] = mapped_column(
        ID,
        ForeignKey("journal_meals.id", name="fk_daily_entries_journal_meal", ondelete="CASCADE"),
    )
    food_item_id: Mapped[int] = mapped_column(
        ID, ForeignKey("food_items.id", name="fk_daily_entries_food_item")
    )
    position: Mapped[int] = mapped_column(SMALL_UINT, default=1, server_default=text("1"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 3))
    unit: Mapped[QuantityUnit] = mapped_column(
        enum_column(QuantityUnit), default=QuantityUnit.G, server_default=QuantityUnit.G.value
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=CREATED_AT)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=UPDATED_AT)
    # Which piece size, when unit is 'piece' (one of food_item_id's pieces).
    food_piece_id: Mapped[int | None] = mapped_column(
        ID, ForeignKey("food_pieces.id", name="fk_daily_entries_food_piece")
    )

    journal_meal: Mapped[JournalMeal] = relationship(back_populates="entries")
    food_item: Mapped[FoodItem] = relationship()
    food_piece: Mapped[FoodPiece | None] = relationship()


# ---------------------------------------------------------------------------
# Nutrient targets. nutrient_code must be one of NUTRIENT_CODES (app-enforced).
# ---------------------------------------------------------------------------

class UserNutrientTarget(Base):
    __tablename__ = "user_nutrient_targets"
    __table_args__ = (TABLE_ARGS,)

    user_id: Mapped[int] = mapped_column(
        ID,
        ForeignKey("users.id", name="fk_user_nutrient_targets_user", ondelete="CASCADE"),
        primary_key=True,
    )
    nutrient_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    target_value: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    target_type: Mapped[TargetType] = mapped_column(
        enum_column(TargetType), default=TargetType.MINIMUM, server_default=TargetType.MINIMUM.value
    )
    # Calculated by the Settings page from the profile (recalculated on every save);
    # false = typed by the user.
    is_calculated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    user: Mapped[User] = relationship(back_populates="nutrient_targets")


# ---------------------------------------------------------------------------
# Optional body measurements.
# ---------------------------------------------------------------------------

class BodyLog(Base):
    __tablename__ = "body_logs"
    __table_args__ = (
        Index("ix_body_logs_user_date", "user_id", "log_date"),
        CheckConstraint("weight_kg IS NULL OR weight_kg > 0", name="chk_body_logs_weight"),
        CheckConstraint(
            "body_fat_pct IS NULL OR body_fat_pct BETWEEN 0 AND 100",
            name="chk_body_logs_body_fat",
        ),
        CheckConstraint(
            "muscle_pct IS NULL OR muscle_pct BETWEEN 0 AND 100",
            name="chk_body_logs_muscle",
        ),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ID, ForeignKey("users.id", name="fk_body_logs_user", ondelete="CASCADE")
    )
    log_date: Mapped[date] = mapped_column(Date)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    body_fat_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=CREATED_AT)
    muscle_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))

    user: Mapped[User] = relationship(back_populates="body_logs")


# ---------------------------------------------------------------------------
# Training journal
# One session contains ordered exercises; each exercise contains ordered sets.
# A set can have reps, weight, distance and/or duration.
# CSV import: one row becomes one workout_sets row.
# ---------------------------------------------------------------------------

class WorkoutSession(Base):
    __tablename__ = "workout_sessions"
    __table_args__ = (
        Index("ix_workout_sessions_user_date", "user_id", "workout_date"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ID, ForeignKey("users.id", name="fk_workout_sessions_user", ondelete="CASCADE")
    )
    workout_date: Mapped[date] = mapped_column(Date)
    workout_name: Mapped[str | None] = mapped_column(String(150))
    duration_seconds: Mapped[int | None] = mapped_column(INT_UINT)
    source: Mapped[WorkoutSource] = mapped_column(
        enum_column(WorkoutSource),
        default=WorkoutSource.MANUAL,
        server_default=WorkoutSource.MANUAL.value,
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=CREATED_AT)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=UPDATED_AT)

    user: Mapped[User] = relationship(back_populates="workout_sessions")
    exercises: Mapped[list[WorkoutExercise]] = relationship(
        back_populates="session",
        order_by="WorkoutExercise.exercise_order",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class WorkoutExercise(Base):
    __tablename__ = "workout_exercises"
    __table_args__ = (
        Index("ix_workout_exercises_session", "workout_session_id", "exercise_order"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    workout_session_id: Mapped[int] = mapped_column(
        ID,
        ForeignKey("workout_sessions.id", name="fk_workout_exercises_session", ondelete="CASCADE"),
    )
    exercise_name: Mapped[str] = mapped_column(String(150))
    exercise_order: Mapped[int] = mapped_column(SMALL_UINT, default=1, server_default=text("1"))

    session: Mapped[WorkoutSession] = relationship(back_populates="exercises")
    sets: Mapped[list[WorkoutSet]] = relationship(
        back_populates="exercise",
        order_by="WorkoutSet.set_order",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class WorkoutSet(Base):
    __tablename__ = "workout_sets"
    __table_args__ = (
        Index("ix_workout_sets_exercise", "workout_exercise_id", "set_order"),
        TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(ID, primary_key=True, autoincrement=True)
    workout_exercise_id: Mapped[int] = mapped_column(
        ID,
        ForeignKey("workout_exercises.id", name="fk_workout_sets_exercise", ondelete="CASCADE"),
    )
    set_order: Mapped[int] = mapped_column(SMALL_UINT)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(9, 3))
    reps: Mapped[int | None] = mapped_column(SMALL_UINT)
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric(12, 3))
    seconds: Mapped[int | None] = mapped_column(INT_UINT)
    is_warmup: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    notes: Mapped[str | None] = mapped_column(String(500))

    exercise: Mapped[WorkoutExercise] = relationship(back_populates="sets")


# ---------------------------------------------------------------------------
# Implementation notes
# 1. Validate that meal_ingredients.meal_id points to item_type='meal' and
#    food_id points to item_type='food'; also prevent ingredient cycles.
# 2. Validate that a unit is compatible with nutrition_basis:
#    g for 100g items, ml for 100ml items; 'portion' uses portion_size (meals),
#    'piece' one of the item's food_pieces.
# 3. Calculate meal nutrition from meal_ingredients (using
#    meal_ingredient_overrides where set) when a meal is saved and store the
#    result in the meal's nutrient columns.
# 4. Journal totals use the food_items row an entry points to. Before an item that
#    is in a journal is edited, those entries move to a hidden copy of the item as
#    it was (deleted_at and copy_of_id set; its pieces, ingredients and allergens
#    copied too), so old journal days don't change.
# 5. CSV workout import: group rows into sessions and exercises, then insert
#    each row as a set, preserving CSV row order.
# 6. Hash passwords (werkzeug.security.generate_password_hash).
# 7. Account deletion: food_items.owner_user_id does not cascade. Before
#    deleting a user, hard-delete their private foods nobody else uses, and
#    soft-delete (deleted_at) or reassign the rest.
# 8. Ordering columns (position, exercise_order, set_order) are not unique,
#    so items can be inserted and reordered freely; the app sorts by them.
# ---------------------------------------------------------------------------
