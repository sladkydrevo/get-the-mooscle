-- getTheMooscle / mooscle
-- MySQL 8.0.16+
--
-- REFERENCE ONLY. The real schema lives in db/models.py and is applied with
-- Alembic (`uv run alembic upgrade head`, or ./ingest.sh). This file is a
-- readable copy of the database at the latest migration, kept in sync by hand:
-- update it whenever a migration is added.
--
-- In sync with migration: 20e3e8f694e0 (admin, journal copies, food pieces)
--
-- Design choices:
--   * food_items stores both ordinary foods and user-created meals.
--   * Nutrient values are per 100 g or 100 ml, according to basis (or per portion
--     for meals without a weight).
--   * NULL nutrient values mean "unknown"; 0 means "known to be zero".
--   * Journal entries reference a catalog item and store the consumed quantity.
--   * Journal nutrition is kept: before a food/meal that is in a journal is edited,
--     its journal entries move to a hidden copy of the old version (copy_of_id),
--     so old days don't change. Editing an old journal entry's quantity/item is
--     also supported.
--   * Workout CSV: one row = one set; weight is kg, distance is metres,
--     set seconds are per-set duration, session duration is total duration.
--
-- This is a practical v1 schema. It deliberately avoids snapshots, import staging,
-- exercise catalogues, nested recipes, and other features that can be added later.

CREATE DATABASE IF NOT EXISTS mooscle
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;

USE mooscle;

-- ---------------------------------------------------------------------------
-- Users
-- ---------------------------------------------------------------------------

CREATE TABLE users (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    nickname        VARCHAR(40) NOT NULL,
    email           VARCHAR(255) NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
    -- Home page: the optional 8th small heart. NULL = not picked, heart hidden.
    extra_heart_nutrient VARCHAR(40) NULL,
    -- Settings page: the profile the default nutrient targets are calculated
    -- from (all optional). Weight, body fat and muscle are in body_logs.
    age             TINYINT UNSIGNED NULL,
    sex             ENUM('female', 'male', 'other') NULL,
    height_cm       DECIMAL(4,1) NULL,
    activity_level  ENUM('sedentary', 'light', 'moderate', 'active', 'very_active') NULL,
    bmr_kcal        SMALLINT UNSIGNED NULL,  -- the user's measured BMR; NULL = calculated
    -- Admins can edit every ingredient in the database.
    is_admin        BOOLEAN NOT NULL DEFAULT FALSE,

    UNIQUE KEY uq_users_email (email),
    UNIQUE KEY uq_users_nickname (nickname),

    -- Must be one of the 40 nutrient columns on food_items (NUTRIENT_CODES in
    -- db/models.py). Adding a nutrient column means updating this list too.
    CONSTRAINT chk_users_extra_heart_nutrient
        CHECK (
            extra_heart_nutrient IS NULL OR extra_heart_nutrient IN (
                'kcal', 'kj', 'protein_g', 'carbohydrates_g', 'sugar_g', 'fibre_g',
                'fat_g', 'saturated_fat_g', 'monounsaturated_fat_g', 'polyunsaturated_fat_g',
                'trans_fat_g', 'omega3_g', 'omega6_g', 'omega9_g', 'cholesterol_mg',
                'salt_g', 'sodium_mg',
                'vitamin_a_ug', 'vitamin_d_ug', 'vitamin_e_mg', 'vitamin_k_ug', 'vitamin_c_mg',
                'vitamin_b1_mg', 'vitamin_b2_mg', 'vitamin_b3_mg', 'vitamin_b5_mg',
                'vitamin_b6_mg', 'vitamin_b7_ug', 'vitamin_b9_ug', 'vitamin_b12_ug',
                'calcium_mg', 'phosphorus_mg', 'magnesium_mg', 'potassium_mg',
                'iron_mg', 'zinc_mg', 'iodine_ug', 'selenium_ug', 'copper_mg',
                'caffeine_mg'
            )
        ),
    CONSTRAINT chk_users_age CHECK (age IS NULL OR age > 0),
    CONSTRAINT chk_users_height CHECK (height_cm IS NULL OR height_cm > 0),
    CONSTRAINT chk_users_bmr CHECK (bmr_kcal IS NULL OR bmr_kcal > 0)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Food catalogue
-- A row is either a regular food or a custom meal. This keeps search,
-- favourites, and journal references simple.
-- ---------------------------------------------------------------------------

CREATE TABLE food_items (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    item_type       ENUM('food', 'meal') NOT NULL DEFAULT 'food',
    name            VARCHAR(255) NOT NULL,
    brand           VARCHAR(255) NULL,

    source          ENUM('open_food_facts', 'user', 'system') NOT NULL DEFAULT 'user',
    owner_user_id   BIGINT UNSIGNED NULL,
    visibility      ENUM('private', 'public') NOT NULL DEFAULT 'private',

    barcode         VARCHAR(32) NULL,
    off_synced_at   DATETIME NULL,
    -- Copy of barcode for OFF rows only, so the unique key below applies just to OFF.
    off_barcode     VARCHAR(32) AS (IF(source = 'open_food_facts', barcode, NULL)) STORED,

    -- Nutrition is expressed per 100 g or 100 ml, or per 1 portion for meals without a weight.
    nutrition_basis ENUM('100g', '100ml', 'portion') NOT NULL DEFAULT '100g',
    -- A meal's portion, e.g. 350 g. Per-portion values are calculated from it.
    -- (Foods have piece sizes instead: food_pieces.)
    portion_size    DECIMAL(9,2) NULL,
    portion_unit    ENUM('g', 'ml') NULL,
    portion_label   VARCHAR(60) NULL,

    -- Meals and ingredients can have a type; without one, they count as 'other'.
    meal_type       ENUM('breakfast', 'main', 'snack', 'side', 'drink', 'other') NULL,
    -- Used for custom meals/recipes.
    -- Ordered list of step texts, e.g. ["Boil water.", "Add pasta."].
    recipe_steps    JSON NULL,
    ingredients_text TEXT NULL,
    info            TEXT NULL,
    image_url       VARCHAR(1000) NULL,

    -- For a meal, these can be calculated from its ingredients by the app.
    vegetarian_status ENUM('vegan', 'vegetarian', 'non_vegetarian', 'unknown')
                      NOT NULL DEFAULT 'unknown',

    -- Energy and macros (per 100 g/ml, or per portion; see nutrition_basis).
    kcal                DECIMAL(9,2) NULL,
    kj                  DECIMAL(9,2) NULL,
    protein_g           DECIMAL(9,3) NULL,
    carbohydrates_g     DECIMAL(9,3) NULL,
    sugar_g             DECIMAL(9,3) NULL,
    fibre_g             DECIMAL(9,3) NULL,
    fat_g               DECIMAL(9,3) NULL,
    saturated_fat_g     DECIMAL(9,3) NULL,
    monounsaturated_fat_g DECIMAL(9,3) NULL,
    polyunsaturated_fat_g DECIMAL(9,3) NULL,
    trans_fat_g         DECIMAL(9,3) NULL,
    omega3_g            DECIMAL(9,3) NULL,
    omega6_g            DECIMAL(9,3) NULL,
    omega9_g            DECIMAL(9,3) NULL,
    cholesterol_mg      DECIMAL(9,3) NULL,
    salt_g              DECIMAL(9,3) NULL,
    sodium_mg           DECIMAL(9,3) NULL,

    -- Vitamins.
    vitamin_a_ug        DECIMAL(9,3) NULL,
    vitamin_d_ug        DECIMAL(9,3) NULL,
    vitamin_e_mg        DECIMAL(9,3) NULL,
    vitamin_k_ug        DECIMAL(9,3) NULL,
    vitamin_c_mg        DECIMAL(9,3) NULL,
    vitamin_b1_mg       DECIMAL(9,3) NULL,
    vitamin_b2_mg       DECIMAL(9,3) NULL,
    vitamin_b3_mg       DECIMAL(9,3) NULL,
    vitamin_b5_mg       DECIMAL(9,3) NULL,
    vitamin_b6_mg       DECIMAL(9,3) NULL,
    vitamin_b7_ug       DECIMAL(9,3) NULL,
    vitamin_b9_ug       DECIMAL(9,3) NULL,
    vitamin_b12_ug      DECIMAL(9,3) NULL,

    -- Minerals.
    calcium_mg          DECIMAL(9,3) NULL,
    phosphorus_mg       DECIMAL(9,3) NULL,
    magnesium_mg        DECIMAL(9,3) NULL,
    potassium_mg        DECIMAL(9,3) NULL,
    iron_mg             DECIMAL(9,3) NULL,
    zinc_mg             DECIMAL(9,3) NULL,
    iodine_ug           DECIMAL(9,3) NULL,
    selenium_ug         DECIMAL(9,3) NULL,
    copper_mg           DECIMAL(9,3) NULL,

    caffeine_mg         DECIMAL(9,3) NULL,

    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
    deleted_at      DATETIME NULL,
    -- Set on a hidden copy of an item as it was before an edit (deleted_at is set
    -- too): the old journal entries point to the copy, and through this to the
    -- item they came from.
    copy_of_id      BIGINT UNSIGNED NULL,

    -- An OFF product is imported only once. User foods may share barcodes
    -- (each user can make their own version of a product).
    UNIQUE KEY uq_food_items_off_barcode (off_barcode),
    KEY ix_food_items_barcode (barcode),
    KEY ix_food_items_name (name),
    KEY ix_food_items_owner (owner_user_id),
    KEY ix_food_items_type_visibility (item_type, visibility),
    FULLTEXT KEY ft_food_items_search (name, brand),

    -- No cascade on purpose: a user's foods are referenced by journal entries
    -- and meals (possibly other users'), so account deletion is an app
    -- procedure (see implementation note 7).
    CONSTRAINT fk_food_items_owner
        FOREIGN KEY (owner_user_id) REFERENCES users(id),
    CONSTRAINT fk_food_items_copy_of
        FOREIGN KEY (copy_of_id) REFERENCES food_items(id),

    CONSTRAINT chk_food_items_owner
        CHECK (
            (source = 'user' AND owner_user_id IS NOT NULL)
            OR
            (source IN ('open_food_facts', 'system')
             AND owner_user_id IS NULL AND visibility = 'public')
        ),
    CONSTRAINT chk_food_items_portion
        CHECK (portion_size IS NULL OR portion_size > 0),
    CONSTRAINT chk_food_items_nutrition_basis
        CHECK (
            (portion_size IS NULL AND portion_unit IS NULL)
            OR
            (portion_size IS NOT NULL AND
             ((nutrition_basis = '100g' AND portion_unit = 'g')
              OR (nutrition_basis = '100ml' AND portion_unit = 'ml')))
        ),
    CONSTRAINT chk_food_items_recipe_steps
        CHECK (recipe_steps IS NULL OR JSON_TYPE(recipe_steps) = 'ARRAY')
) ENGINE=InnoDB;

-- A food's piece size, e.g. "big piece" 60 g or "slice" 25 g; size is in the
-- food's unit (g for 100g foods, ml for 100ml foods). Journal entries and meal
-- ingredients can be measured in them.
CREATE TABLE food_pieces (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    food_item_id    BIGINT UNSIGNED NOT NULL,
    name            VARCHAR(40) NOT NULL,
    size            DECIMAL(9,2) NOT NULL,
    position        SMALLINT UNSIGNED NOT NULL DEFAULT 1,

    KEY ix_food_pieces_food_item (food_item_id, position),

    CONSTRAINT fk_food_pieces_food_item
        FOREIGN KEY (food_item_id) REFERENCES food_items(id) ON DELETE CASCADE,
    CONSTRAINT chk_food_pieces_size CHECK (size > 0)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Ingredients for custom meals.
-- V1 intentionally allows a meal to contain regular foods, not other meals.
-- The application must enforce item_type='meal' for meal_id and 'food'
-- for food_id; MySQL foreign keys cannot enforce that cross-row condition.
-- ---------------------------------------------------------------------------

CREATE TABLE meal_ingredients (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    meal_id         BIGINT UNSIGNED NOT NULL,
    food_id         BIGINT UNSIGNED NOT NULL,
    position        SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    quantity        DECIMAL(10,3) NOT NULL,
    unit            ENUM('g', 'ml', 'portion', 'piece') NOT NULL DEFAULT 'g',
    note            VARCHAR(255) NULL,
    food_piece_id   BIGINT UNSIGNED NULL,  -- set exactly when unit = 'piece'

    KEY ix_meal_ingredients_food (food_id),
    KEY ix_meal_ingredients_meal (meal_id, position),

    CONSTRAINT fk_meal_ingredients_meal
        FOREIGN KEY (meal_id) REFERENCES food_items(id) ON DELETE CASCADE,
    CONSTRAINT fk_meal_ingredients_food
        FOREIGN KEY (food_id) REFERENCES food_items(id),
    CONSTRAINT fk_meal_ingredients_food_piece
        FOREIGN KEY (food_piece_id) REFERENCES food_pieces(id),
    CONSTRAINT chk_meal_ingredients_quantity CHECK (quantity > 0),
    CONSTRAINT chk_meal_ingredients_not_self CHECK (meal_id <> food_id),
    CONSTRAINT chk_meal_ingredients_piece
        CHECK ((unit = 'piece') = (food_piece_id IS NOT NULL))
) ENGINE=InnoDB;

-- A user's correction of one nutrient of an ingredient, for this meal only.
-- value is per 100 g / 100 ml of the ingredient (its nutrition_basis), so it
-- scales with quantity. No row = use the ingredient's own value.
-- nutrient_code must be one of NUTRIENT_CODES in db/models.py (checked by the app).
CREATE TABLE meal_ingredient_overrides (
    meal_ingredient_id BIGINT UNSIGNED NOT NULL,
    nutrient_code   VARCHAR(40) NOT NULL,
    value           DECIMAL(9,3) NOT NULL,

    PRIMARY KEY (meal_ingredient_id, nutrient_code),

    CONSTRAINT fk_meal_ingredient_overrides_ingredient
        FOREIGN KEY (meal_ingredient_id) REFERENCES meal_ingredients(id) ON DELETE CASCADE,
    CONSTRAINT chk_meal_ingredient_overrides_value CHECK (value >= 0)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Allergens
-- Store allergen declarations on regular foods. Meal allergens are derived
-- from the ingredients in the application (or a view).
-- ---------------------------------------------------------------------------

CREATE TABLE allergens (
    id          TINYINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code        VARCHAR(40) NOT NULL,
    name        VARCHAR(100) NOT NULL,
    UNIQUE KEY uq_allergens_code (code)
) ENGINE=InnoDB;

CREATE TABLE food_allergens (
    food_id     BIGINT UNSIGNED NOT NULL,
    allergen_id TINYINT UNSIGNED NOT NULL,
    presence    ENUM('contains', 'may_contain') NOT NULL DEFAULT 'contains',

    PRIMARY KEY (food_id, allergen_id),
    CONSTRAINT fk_food_allergens_food
        FOREIGN KEY (food_id) REFERENCES food_items(id) ON DELETE CASCADE,
    CONSTRAINT fk_food_allergens_allergen
        FOREIGN KEY (allergen_id) REFERENCES allergens(id)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Favourites
-- ---------------------------------------------------------------------------

CREATE TABLE favorites (
    user_id     BIGINT UNSIGNED NOT NULL,
    food_item_id BIGINT UNSIGNED NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    PRIMARY KEY (user_id, food_item_id),
    CONSTRAINT fk_favorites_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT fk_favorites_item
        FOREIGN KEY (food_item_id) REFERENCES food_items(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Food journal
-- A user can create any number of named groups for a date (e.g. Breakfast,
-- Lunch, Snack). Entries can be edited or deleted for past dates as well.
-- ---------------------------------------------------------------------------

CREATE TABLE journal_meals (
    id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id     BIGINT UNSIGNED NOT NULL,
    journal_date DATE NOT NULL,
    name        VARCHAR(80) NOT NULL,
    position    SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,

    KEY ix_journal_meals_user_date (user_id, journal_date),
    CONSTRAINT fk_journal_meals_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE daily_entries (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    journal_meal_id BIGINT UNSIGNED NOT NULL,
    food_item_id    BIGINT UNSIGNED NOT NULL,
    position        SMALLINT UNSIGNED NOT NULL DEFAULT 1,
    quantity        DECIMAL(10,3) NOT NULL,
    unit            ENUM('g', 'ml', 'portion', 'piece') NOT NULL DEFAULT 'g',
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
    food_piece_id   BIGINT UNSIGNED NULL,  -- set exactly when unit = 'piece'

    KEY ix_daily_entries_food_item (food_item_id),
    KEY ix_daily_entries_journal_meal (journal_meal_id),

    CONSTRAINT fk_daily_entries_journal_meal
        FOREIGN KEY (journal_meal_id) REFERENCES journal_meals(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_daily_entries_food_item
        FOREIGN KEY (food_item_id) REFERENCES food_items(id),
    CONSTRAINT fk_daily_entries_food_piece
        FOREIGN KEY (food_piece_id) REFERENCES food_pieces(id),
    CONSTRAINT chk_daily_entries_quantity CHECK (quantity > 0),
    CONSTRAINT chk_daily_entries_piece
        CHECK ((unit = 'piece') = (food_piece_id IS NOT NULL))
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Nutrient targets.
-- Keep this table small and user-configurable. The app defines which
-- nutrient codes are valid and maps them to food_items columns.
-- ---------------------------------------------------------------------------

CREATE TABLE user_nutrient_targets (
    user_id         BIGINT UNSIGNED NOT NULL,
    nutrient_code   VARCHAR(40) NOT NULL,
    target_value    DECIMAL(12,3) NOT NULL,
    target_type     ENUM('minimum', 'maximum', 'exact') NOT NULL DEFAULT 'minimum',
    -- Calculated by Settings from the profile (recalculated on every save);
    -- FALSE = typed by the user.
    is_calculated   BOOLEAN NOT NULL DEFAULT FALSE,

    PRIMARY KEY (user_id, nutrient_code),
    CONSTRAINT fk_user_nutrient_targets_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Optional body measurements. No requirement to log bodyweight.
-- ---------------------------------------------------------------------------

CREATE TABLE body_logs (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id         BIGINT UNSIGNED NOT NULL,
    log_date        DATE NOT NULL,
    weight_kg       DECIMAL(6,2) NULL,
    body_fat_pct    DECIMAL(5,2) NULL,
    note            VARCHAR(500) NULL,
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    muscle_pct      DECIMAL(5,2) NULL,

    KEY ix_body_logs_user_date (user_id, log_date),
    CONSTRAINT fk_body_logs_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT chk_body_logs_weight CHECK (weight_kg IS NULL OR weight_kg > 0),
    CONSTRAINT chk_body_logs_body_fat
        CHECK (body_fat_pct IS NULL OR body_fat_pct BETWEEN 0 AND 100),
    CONSTRAINT chk_body_logs_muscle
        CHECK (muscle_pct IS NULL OR muscle_pct BETWEEN 0 AND 100)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Training journal
-- One workout session contains ordered exercises; each exercise contains
-- ordered sets. A set can have reps, weight, distance and/or duration.
-- CSV import: one row becomes one workout_sets row.
-- ---------------------------------------------------------------------------

CREATE TABLE workout_sessions (
    id              BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id         BIGINT UNSIGNED NOT NULL,
    workout_date    DATE NOT NULL,
    workout_name    VARCHAR(150) NULL,
    duration_seconds INT UNSIGNED NULL,
    source          ENUM('csv_import', 'manual') NOT NULL DEFAULT 'manual',
    notes           TEXT NULL,
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,

    KEY ix_workout_sessions_user_date (user_id, workout_date),
    CONSTRAINT fk_workout_sessions_user
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE workout_exercises (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    workout_session_id  BIGINT UNSIGNED NOT NULL,
    exercise_name       VARCHAR(150) NOT NULL,
    exercise_order      SMALLINT UNSIGNED NOT NULL DEFAULT 1,

    KEY ix_workout_exercises_session (workout_session_id, exercise_order),
    CONSTRAINT fk_workout_exercises_session
        FOREIGN KEY (workout_session_id) REFERENCES workout_sessions(id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE workout_sets (
    id                  BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    workout_exercise_id BIGINT UNSIGNED NOT NULL,
    set_order           SMALLINT UNSIGNED NOT NULL,
    weight_kg           DECIMAL(9,3) NULL,
    reps                SMALLINT UNSIGNED NULL,
    distance_m          DECIMAL(12,3) NULL,
    seconds             INT UNSIGNED NULL,
    is_warmup           BOOLEAN NOT NULL DEFAULT FALSE,
    notes               VARCHAR(500) NULL,

    KEY ix_workout_sets_exercise (workout_exercise_id, set_order),
    CONSTRAINT fk_workout_sets_exercise
        FOREIGN KEY (workout_exercise_id) REFERENCES workout_exercises(id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------------
-- Seed: EU's 14 regulated allergen groups.
-- ---------------------------------------------------------------------------

INSERT INTO allergens (code, name) VALUES
    ('gluten_cereals', 'Cereals containing gluten'),
    ('crustaceans', 'Crustaceans'),
    ('eggs', 'Eggs'),
    ('fish', 'Fish'),
    ('peanuts', 'Peanuts'),
    ('soybeans', 'Soybeans'),
    ('milk', 'Milk'),
    ('nuts', 'Tree nuts'),
    ('celery', 'Celery'),
    ('mustard', 'Mustard'),
    ('sesame', 'Sesame'),
    ('sulphites', 'Sulphur dioxide and sulphites'),
    ('lupin', 'Lupin'),
    ('molluscs', 'Molluscs')
ON DUPLICATE KEY UPDATE name = VALUES(name);

-- Notes for implementation:
-- 1. Validate that meal_ingredients.meal_id points to item_type='meal' and
--    food_id points to item_type='food'; also prevent ingredients cycles.
-- 2. Validate that a unit is compatible with nutrition_basis:
--    g for 100g items, ml for 100ml items; 'portion' uses portion_size (meals),
--    'piece' one of the item's food_pieces; items with nutrition_basis
--    'portion' only in 'portion'.
-- 3. Calculate meal nutrition from meal_ingredients (using
--    meal_ingredient_overrides where set) when a meal is saved.
--    Save the resulting totals into the meal's nutrient columns.
-- 4. Journal totals use the food_items row an entry points to. Before an item
--    that is in a journal is edited, those entries move to a hidden copy of the
--    item as it was (deleted_at and copy_of_id set; its pieces, ingredients and
--    allergens copied too), so old journal days don't change.
-- 5. For CSV import, group rows into sessions and exercises, then insert each
--    row as a set. Preserve exercise order from the CSV row order if the CSV
--    does not contain an explicit exercise_order column.
-- 6. Hash passwords in the application; never store plaintext passwords.
-- 7. Account deletion: food_items.owner_user_id does not cascade. Before
--    deleting a user, the app must handle their foods: hard-delete private
--    ones nobody else uses, and soft-delete (deleted_at) or reassign the rest.
-- 8. Ordering columns (position, exercise_order, set_order) are not unique,
--    so items can be inserted and reordered freely; the app sorts by them.
