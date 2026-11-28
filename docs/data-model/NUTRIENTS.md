# Nutritional Data Dictionary

Every nutrient is a column on `food_items` (40 in total). The authoritative list is
`FoodItem` in `db/models.py`; `NUTRIENT_CODES` in the same file lists the column
names in display order.

## General rules

- Nutritional values of ingredients are stored per 100 g or per 100 ml of edible food, as set by the
  item's `nutrition_basis` (`100g` or `100ml`).
- Values use DECIMAL, not FLOAT: `DECIMAL(9,2)` for `kcal` and `kj`, `DECIMAL(9,3)`
  for everything else.
- Missing nutritional information is NULL, never automatically 0 – that means the value
  is known to be zero.
- Every column name ends in its unit: `_g`, `_mg` or `_ug` (µg). The energy columns
  are `kcal` and `kj`.
- `kcal` and `kj` are both stored. When a source gives only one, the app calculates
  the other (1 kcal = 4.184 kJ) before saving.
- `salt_g` and `sodium_mg` are both stored. When a source gives only one, the app
  calculates the other (salt = sodium × 2.5).
- The same columns apply to foods and custom meals.

## Energy and macronutrients

| Column | Unit |
|---|---|
| kcal | kcal |
| kj | kJ |
| protein_g | g |
| fats_g | g |
| carbs_g | g |
| sugar_g | g |
| fibre_g | g |
| salt_g | g |

## Fats

| Column | Unit |
|---|---|
| saturated_fat_g | g |
| monounsaturated_fat_g | g |
| polyunsaturated_fat_g | g |
| trans_fat_g | g |
| omega3_g | g |
| omega6_g | g |
| omega9_g | g |
| cholesterol_mg | mg |

`fats_g` is total fat. Omega-3 and omega-6 are part of polyunsaturated fat; omega-9 is
mostly part of monounsaturated fat. Don't add them on top of the totals.

## Vitamins

| Column | Unit |
|---|---|
| vitamin_a_ug | µg |
| vitamin_d_ug | µg |
| vitamin_e_mg | mg |
| vitamin_k_ug | µg |
| vitamin_c_mg | mg |
| vitamin_b1_mg | mg |
| vitamin_b2_mg | mg |
| vitamin_b3_mg | mg |
| vitamin_b5_mg | mg |
| vitamin_b6_mg | mg |
| vitamin_b7_ug | µg |
| vitamin_b9_ug | µg |
| vitamin_b12_ug | µg |

## Minerals

### Macrominerals

| Column | Unit |
|---|---|
| calcium_mg | mg |
| phosphorus_mg | mg |
| magnesium_mg | mg |
| sodium_mg | mg |
| potassium_mg | mg |

### Trace minerals

| Column | Unit |
|---|---|
| iron_mg | mg |
| zinc_mg | mg |
| iodine_ug | µg |
| selenium_ug | µg |
| copper_mg | mg |

## Other

| Column | Unit |
|---|---|
| caffeine_mg | mg |

## Data interpretation

- Values describe 100 g or 100 ml of edible food, according to `nutrition_basis`.
- Values are not assumed to be complete.
- A custom meal's values (`item_type = 'meal'`) are calculated by the app from its
  ingredients in `meal_ingredients` (with `meal_ingredient_overrides` where set) and
  saved on the meal row.
- The database does not record whether a single value on a food came from the source
  or was calculated (for example kJ worked out from kcal).
- Nutritional calculations must preserve the precision of the original data.
- `user_nutrient_targets.nutrient_code` and `meal_ingredient_overrides.nutrient_code`
  must be one of the column names above (checked by the app).
- `users.extra_heart_nutrient` (the optional 8th heart on the Home page) is NULL or
  one of the column names above (checked by MySQL). Adding a nutrient column needs a
  migration that also updates `chk_users_extra_heart_nutrient`.
