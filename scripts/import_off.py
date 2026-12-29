"""Import Czech products from the Open Food Facts (OFF) dump into food_items.

Download the dump first (Parquet, ~8 GB, refreshed by OFF):
    curl -L -o data/off/food.parquet \\
        https://huggingface.co/datasets/openfoodfacts/product-database/resolve/main/food.parquet

Run:
    uv run python -m scripts.import_off      # import/update every product sold in Czechia
    uv run python -m scripts.import_off 20000233  # show how one barcode is mapped; writes nothing

Safe to re-run: products are matched by barcode and updated.

What's kept: only products with kcal, protein, carbs and fat. Products that look the same
to the user (same name, brand and those four values) are merged into the most complete one.
Other OFF products in the DB are removed; see remove_dropped.

How OFF data looks (checked against the dump in Dec 2026):
  * nutriments is a list of {name, 100g, unit, ...}. "100g" is the value per 100 g,
    or per 100 ml for liquids, ALWAYS in grams whatever the label says ("unit" is only
    what the contributor typed). Energy is the exception: kcal or kJ.
  * product_name / ingredients_text are lists of {lang, text}; "main" = main language.
"""

from __future__ import annotations

import html
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pyarrow.compute as pc
import pyarrow.parquet as pq
from sqlalchemy import delete, exists, insert, literal, select, update
from sqlalchemy.dialects.mysql import insert as mysql_insert

from config import logger, settings as cfg
from db.create_connection import engine
from db.models import (
    NUTRIENT_CODES,
    Allergen,
    AllergenPresence,
    DailyEntry,
    Favorite,
    FoodAllergen,
    FoodItem,
    FoodPiece,
    FoodSource,
    ItemType,
    MealIngredient,
    NutritionBasis,
    PortionUnit,
    VegetarianStatus,
    Visibility,
)
from db.nutrients import fill_derived, round_to_column

DUMP_PATH = Path(cfg.DATA_FOLDER) / "off" / "food.parquet"
COUNTRY_TAG = "en:czech-republic"
BATCH_SIZE = 1000

# ---------------------------------------------------------------------------
# Nutrients: our column -> (OFF names, the first one present is used; multiplier).
# The multiplier converts OFF grams into the unit our column name ends in.
# ---------------------------------------------------------------------------

G, MG, UG = 1, 1_000, 1_000_000

NUTRIENTS = {
    "kcal": (["energy-kcal"], 1),
    "kj": (["energy-kj", "energy"], 1),  # OFF "energy" is in kJ
    "protein_g": (["proteins"], G),
    "carbohydrates_g": (["carbohydrates"], G),
    "sugar_g": (["sugars"], G),
    "fibre_g": (["fiber"], G),
    "fat_g": (["fat"], G),
    "saturated_fat_g": (["saturated-fat"], G),
    "monounsaturated_fat_g": (["monounsaturated-fat"], G),
    "polyunsaturated_fat_g": (["polyunsaturated-fat"], G),
    "trans_fat_g": (["trans-fat"], G),
    "omega3_g": (["omega-3-fat"], G),
    "omega6_g": (["omega-6-fat"], G),
    "omega9_g": (["omega-9-fat"], G),
    "cholesterol_mg": (["cholesterol"], MG),
    "salt_g": (["salt"], G),
    "sodium_mg": (["sodium"], MG),
    "vitamin_a_ug": (["vitamin-a"], UG),
    "vitamin_d_ug": (["vitamin-d"], UG),
    "vitamin_e_mg": (["vitamin-e"], MG),
    "vitamin_k_ug": (["vitamin-k", "phylloquinone"], UG),  # phylloquinone = vitamin K1
    "vitamin_c_mg": (["vitamin-c"], MG),
    "vitamin_b1_mg": (["vitamin-b1"], MG),
    "vitamin_b2_mg": (["vitamin-b2"], MG),
    "vitamin_b3_mg": (["vitamin-pp"], MG),  # OFF calls niacin "vitamin-pp"
    "vitamin_b5_mg": (["pantothenic-acid"], MG),
    "vitamin_b6_mg": (["vitamin-b6"], MG),
    "vitamin_b7_ug": (["biotin"], UG),
    "vitamin_b9_ug": (["vitamin-b9", "folates"], UG),
    "vitamin_b12_ug": (["vitamin-b12"], UG),
    "calcium_mg": (["calcium"], MG),
    "phosphorus_mg": (["phosphorus"], MG),
    "magnesium_mg": (["magnesium"], MG),
    "potassium_mg": (["potassium"], MG),
    "iron_mg": (["iron"], MG),
    "zinc_mg": (["zinc"], MG),
    "iodine_ug": (["iodine"], UG),
    "selenium_ug": (["selenium"], UG),
    "copper_mg": (["copper"], MG),
    "caffeine_mg": (["caffeine"], MG),
}
assert set(NUTRIENTS) == set(NUTRIENT_CODES), "every nutrient column needs an OFF mapping"

# Products missing any of these can't be tracked, so they aren't imported.
REQUIRED = ("kcal", "protein_g", "carbohydrates_g", "fat_g")

# OFF allergen tag -> allergens.code (the 14 EU allergens). Other tags are ignored.
ALLERGENS = {
    "en:gluten": "gluten_cereals",
    "en:crustaceans": "crustaceans",
    "en:eggs": "eggs",
    "en:fish": "fish",
    "en:peanuts": "peanuts",
    "en:soybeans": "soybeans",
    "en:milk": "milk",
    "en:nuts": "nuts",
    "en:celery": "celery",
    "en:mustard": "mustard",
    "en:sesame-seeds": "sesame",
    "en:sulphur-dioxide-and-sulphites": "sulphites",
    "en:lupin": "lupin",
    "en:molluscs": "molluscs",
}

OFF_COLUMNS = [
    "code", "product_name", "brands", "countries_tags", "quantity", "product_quantity_unit",
    "nutrition_data_per", "serving_size", "serving_quantity", "nutriments",
    "ingredients_text", "ingredients_analysis_tags", "allergens_tags", "traces_tags", "images",
]

VOLUME = re.compile(r"\d\s*(ml|cl|dl|l)\b", re.IGNORECASE)
MASS = re.compile(r"\d\s*(mg|g|kg)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Reading the dump
# ---------------------------------------------------------------------------

def read_products(path: Path, barcode: str | None = None):
    """Yield OFF products sold in Czechia (or the one product with `barcode`) as dicts."""
    for batch in pq.ParquetFile(path).iter_batches(batch_size=50_000, columns=OFF_COLUMNS):
        if barcode:
            yield from batch.filter(pc.equal(batch.column("code"), barcode)).to_pylist()
            continue
        countries = batch.column("countries_tags")
        is_czech = pc.equal(pc.list_flatten(countries), COUNTRY_TAG)
        rows = pc.unique(pc.filter(pc.list_parent_indices(countries), is_czech))
        yield from batch.take(rows).to_pylist()


# ---------------------------------------------------------------------------
# Mapping one OFF product to our columns
# ---------------------------------------------------------------------------

def pick_text(texts: list[dict] | None) -> str | None:
    """Czech text first, then the product's main language, then English, then any."""
    by_lang = {t["lang"]: t["text"].strip() for t in texts or [] if t["text"] and t["text"].strip()}
    for lang in ("cs", "main", "en"):
        if by_lang.get(lang):
            return by_lang[lang]
    return next(iter(by_lang.values()), None)


def clean_ingredients(text: str | None) -> str | None:
    """OFF marks allergens as <span class="allergen">mléko</span> or _mléko_ and escapes
    some characters (&quot;). Keep plain text only; a real "<" (Ø<8 mm) stays."""
    if not text:
        return None
    text = re.sub(r'<span class="allergen">|</span>', "", text)
    return html.unescape(re.sub(r"_([^_]+)_", r"\1", text))


def fit(code: str, column: str, value: Decimal | None) -> Decimal | None:
    """Round to the column's decimal places; NULL if negative or too big for the column."""
    if value is None:
        return None
    rounded = round_to_column(column, value)
    if rounded is None:
        logger.warning(f"{code}: {column}={value} is out of range, stored as NULL")
    return rounded


def nutrients(code: str, nutriments: list[dict] | None) -> dict[str, Decimal | None]:
    per_100 = {n["name"]: n["100g"] for n in nutriments or [] if n["100g"] is not None}
    values = {}
    for column, (off_names, multiplier) in NUTRIENTS.items():
        value = next((per_100[name] for name in off_names if name in per_100), None)
        # str() keeps the float's digits exactly; Decimal(float) would add binary noise.
        values[column] = None if value is None else Decimal(str(value)) * multiplier

    fill_derived(values)
    return {column: fit(code, column, value) for column, value in values.items()}


def is_liquid(product: dict) -> bool:
    """OFF values are per 100 ml for liquids. Many products lack the unit, so fall back
    to the quantity text ("1,5 l")."""
    if product["nutrition_data_per"] == "100ml" or product["product_quantity_unit"] == "ml":
        return True
    return product["product_quantity_unit"] is None and bool(VOLUME.search(product["quantity"] or ""))


def portion(product: dict, unit: PortionUnit) -> tuple[Decimal | None, PortionUnit | None, str | None]:
    """(portion_size, portion_unit, portion_label). OFF's serving_quantity is in g or ml as
    written in serving_size; it's kept only when that matches the nutrition basis unit
    (the schema requires it). Otherwise there's no portion. The portion becomes the product's
    piece in portions_to_pieces."""
    label = (product["serving_size"] or "").strip()
    serving_unit = PortionUnit.ML if VOLUME.search(label) else PortionUnit.G if MASS.search(label) else None
    if not product["serving_quantity"] or serving_unit != unit:
        return None, None, None
    size = Decimal(product["serving_quantity"]).quantize(Decimal("0.01"))
    if not 0 < size < 10**7:  # portion_size is DECIMAL(9,2) and must be > 0
        return None, None, None
    return size, unit, label[:60]


def image_url(code: str, images: list[dict] | None) -> str | None:
    """Front photo (Czech one first). URL format from the OFF docs: barcodes longer than
    8 digits are padded to 13 and split into folders, e.g. 005/430/009/1114."""
    fronts = {i["key"]: i["rev"] for i in images or [] if i["key"].startswith("front_") and i["rev"]}
    key = next((k for k in ("front_cs", "front_en") if k in fronts), next(iter(fronts), None))
    if key is None:
        return None
    folder = code if len(code) <= 8 else re.sub(r"^(...)(...)(...)(.*)$", r"\1/\2/\3/\4", code.zfill(13))
    return f"https://images.openfoodfacts.org/images/products/{folder}/{key}.{fronts[key]}.400.jpg"


def vegetarian_status(analysis_tags: list[str] | None) -> VegetarianStatus:
    """From OFF's ingredient analysis. "maybe-…" and "…-status-unknown" mean unknown."""
    tags = set(analysis_tags or [])
    if "en:vegan" in tags:
        return VegetarianStatus.VEGAN
    if "en:vegetarian" in tags:
        return VegetarianStatus.VEGETARIAN
    if "en:non-vegetarian" in tags:
        return VegetarianStatus.NON_VEGETARIAN
    return VegetarianStatus.UNKNOWN


def product_allergens(product: dict) -> dict[str, AllergenPresence]:
    """allergens.code -> presence. Declared allergens win over traces ("may contain")."""
    found = {ALLERGENS[t]: AllergenPresence.MAY_CONTAIN for t in product["traces_tags"] or [] if t in ALLERGENS}
    found |= {ALLERGENS[t]: AllergenPresence.CONTAINS for t in product["allergens_tags"] or [] if t in ALLERGENS}
    return found


def product_to_row(product: dict, synced_at: datetime) -> dict | None:
    """One food_items row, or None when the product can't be imported: no name, a REQUIRED
    nutrient missing, or a reason that is logged."""
    code = product["code"]
    name = pick_text(product["product_name"])
    if not name:
        return None
    if len(code) > 32:  # barcode is VARCHAR(32)
        logger.warning(f"{code}: barcode longer than 32 characters, skipped")
        return None
    values = nutrients(code, product["nutriments"])
    if any(values[column] is None for column in REQUIRED):
        return None

    liquid = is_liquid(product)
    # No drink has over 1000 mg caffeine per 100 ml (espresso has ~200): such a value was typed
    # in g instead of mg on OFF (e.g. "30 g" for an energy drink), so it's unknown.
    if liquid and values["caffeine_mg"] is not None and values["caffeine_mg"] > 1000:
        logger.warning(f"{code}: caffeine_mg={values['caffeine_mg']} per 100 ml is impossible, stored as NULL")
        values["caffeine_mg"] = None
    portion_size, portion_unit, portion_label = portion(product, PortionUnit.ML if liquid else PortionUnit.G)
    return {
        "item_type": ItemType.FOOD,
        "source": FoodSource.OPEN_FOOD_FACTS,
        "visibility": Visibility.PUBLIC,
        "name": name[:255],
        "brand": (product["brands"] or "").strip()[:255] or None,
        "barcode": code,
        "off_synced_at": synced_at,
        "nutrition_basis": NutritionBasis.PER_100ML if liquid else NutritionBasis.PER_100G,
        "portion_size": portion_size,
        "portion_unit": portion_unit,
        "portion_label": portion_label,
        "ingredients_text": clean_ingredients(pick_text(product["ingredients_text"])),
        "image_url": image_url(code, product["images"]),
        "vegetarian_status": vegetarian_status(product["ingredients_analysis_tags"]),
        **values,
    }


# ---------------------------------------------------------------------------
# Duplicates
# ---------------------------------------------------------------------------

def simplify(text: str | None) -> str:
    """Lowercase letters and digits only, without accents: "K-Classic" -> "kclassic"."""
    decomposed = unicodedata.normalize("NFKD", (text or "").casefold())  # "č" -> "c" + "ˇ"
    return "".join(ch for ch in decomposed if ch.isalnum())


def duplicate_key(row: dict) -> tuple:
    """Products with the same key look the same to the user."""
    return simplify(row["name"]), simplify(row["brand"]), row["nutrition_basis"], *(row[c] for c in REQUIRED)


def merge_duplicates(rows: dict[str, tuple[dict, dict]]) -> tuple[dict, dict[str, str]]:
    """Keep the most complete product of each duplicate group (the first one on a tie).
    Returns ({barcode: (row, allergens)} kept, {merged barcode: barcode it was merged into})."""
    groups = defaultdict(list)
    for entry in rows.values():
        groups[duplicate_key(entry[0])].append(entry)
    kept, merged = {}, {}
    for entries in groups.values():
        best = max(entries, key=lambda entry: sum(value is not None for value in entry[0].values()))
        kept[best[0]["barcode"]] = best
        merged |= {row["barcode"]: best[0]["barcode"] for row, _ in entries if row is not best[0]}
    return kept, merged


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def save(conn, batch: dict[str, tuple[dict, dict]], allergen_ids: dict[str, int]) -> None:
    """Upsert a batch of {barcode: (row, allergens)} and replace their allergens."""
    rows = [row for row, _ in batch.values()]
    stmt = mysql_insert(FoodItem.__table__)
    conn.execute(stmt.on_duplicate_key_update({c: stmt.inserted[c] for c in rows[0]}), rows)

    food_ids = dict(conn.execute(
        select(FoodItem.off_barcode, FoodItem.id).where(FoodItem.off_barcode.in_(list(batch)))
    ).all())
    conn.execute(delete(FoodAllergen).where(FoodAllergen.food_id.in_(food_ids.values())))
    links = [
        {"food_id": food_ids[code], "allergen_id": allergen_ids[allergen], "presence": presence}
        for code, (_, allergens) in batch.items()
        for allergen, presence in allergens.items()
    ]
    if links:
        conn.execute(insert(FoodAllergen), links)


def remove_dropped(conn, kept: dict, merged: dict[str, str]) -> tuple[int, int]:
    """Delete the OFF products in the DB that this import didn't keep: merged duplicates,
    products now missing a REQUIRED nutrient and products gone from the dump.
    Journal entries, meal ingredients and favorites of a merged product move to the product it
    was merged into. Other products someone logged or used in a meal stay.
    Returns (removed, left because they're used)."""
    ids = dict(conn.execute(select(FoodItem.off_barcode, FoodItem.id).where(FoodItem.off_barcode.is_not(None))).all())
    for barcode, into in merged.items():
        if barcode in ids:
            old, new = ids[barcode], ids[into]
            conn.execute(update(DailyEntry).where(DailyEntry.food_item_id == old).values(food_item_id=new))
            conn.execute(update(MealIngredient).where(MealIngredient.food_id == old).values(food_id=new))
            # their amounts in pieces keep their piece: it moves along
            conn.execute(update(FoodPiece).where(FoodPiece.food_item_id == old).values(food_item_id=new))
            # IGNORE: skips users who already have the kept product as a favorite
            conn.execute(
                update(Favorite).prefix_with("IGNORE").where(Favorite.food_item_id == old).values(food_item_id=new)
            )

    unused = (
        ~exists().where(DailyEntry.food_item_id == FoodItem.id)
        & ~exists().where(MealIngredient.food_id == FoodItem.id)
    )
    dropped = [food_id for barcode, food_id in ids.items() if barcode not in kept]
    removed = 0
    for i in range(0, len(dropped), BATCH_SIZE):
        removed += conn.execute(delete(FoodItem).where(FoodItem.id.in_(dropped[i:i + BATCH_SIZE]), unused)).rowcount
    return removed, len(dropped) - removed


def portions_to_pieces(conn) -> None:
    """Foods have piece sizes, not a portion (db/models.py): a product's OFF portion becomes its
    piece "piece", unless it has pieces already (an admin may have changed them)."""
    has_pieces = exists().where(FoodPiece.food_item_id == FoodItem.id)
    conn.execute(insert(FoodPiece).from_select(
        ["food_item_id", "name", "size", "position"],
        select(FoodItem.id, literal("piece"), FoodItem.portion_size, literal(1))
        .where(FoodItem.source == FoodSource.OPEN_FOOD_FACTS, FoodItem.portion_size.is_not(None), ~has_pieces),
    ))
    conn.execute(
        update(FoodItem)
        .where(FoodItem.source == FoodSource.OPEN_FOOD_FACTS, FoodItem.portion_size.is_not(None))
        .values(portion_size=None, portion_unit=None)
    )


def import_all() -> None:
    synced_at = datetime.now(UTC).replace(tzinfo=None)  # UTC, like the DB's CURRENT_TIMESTAMP
    rows, skipped = {}, 0
    for product in read_products(DUMP_PATH):
        row = product_to_row(product, synced_at)
        if row is None:
            skipped += 1
        else:
            rows[row["barcode"]] = (row, product_allergens(product))  # duplicate barcode: last wins
    kept, merged = merge_duplicates(rows)

    items = list(kept.items())
    with engine.begin() as conn:  # one transaction: a failed import changes nothing
        allergen_ids = dict(conn.execute(select(Allergen.code, Allergen.id)).all())
        for i in range(0, len(items), BATCH_SIZE):
            save(conn, dict(items[i:i + BATCH_SIZE]), allergen_ids)
        removed, used = remove_dropped(conn, kept, merged)
        portions_to_pieces(conn)
    logger.info(
        f"OFF import done: {len(kept)} imported/updated, {len(merged)} merged into a duplicate, "
        f"{skipped} skipped (no name or missing kcal/protein/carbs/fat), "
        f"{removed} removed from the DB, {used} not kept but left in the DB because they're used"
    )


def show(barcode: str) -> None:
    """Print the raw OFF data next to the row it becomes, for debugging the mapping."""
    product = next(read_products(DUMP_PATH, barcode), None)
    if product is None:
        print(f"{barcode} is not in the dump")
        return
    print(f"sold in Czechia: {COUNTRY_TAG in (product['countries_tags'] or [])}")
    for key in ("quantity", "product_quantity_unit", "nutrition_data_per", "serving_size", "serving_quantity"):
        print(f"  {key:<22} {product[key]!r}")
    print("OFF nutrients (100g = per 100 g/ml in grams; unit = what the contributor typed):")
    for n in sorted(product["nutriments"] or [], key=lambda n: n["name"]):
        print(f"  {n['name']:<30} 100g={n['100g']!s:<24} unit={n['unit']}")
    print("\nfood_items row:")
    row = product_to_row(product, datetime.now(UTC).replace(tzinfo=None))
    not_imported = {"(not imported)": "no name, missing kcal/protein/carbs/fat, or see the warning above"}
    for column, value in (row or not_imported).items():
        print(f"  {column:<22} {value}")
    print(f"allergens: {product_allergens(product)}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        show(sys.argv[1])
    else:
        import_all()
