# Get the Mooscle

A web app for tracking what you eat and how you train. You log foods and meals into a daily journal, see calories, macros and micronutrients against your targets as hearts, build your own meals from ingredients, and import workouts from the Strong app. The UI is in Czech and English.

What it does and why: [docs/overview/PRODUCT.md](docs/overview/PRODUCT.md). How each page behaves: [docs/pages/](docs/pages/).

**Stack:** Python 3.12+, Flask, SQLAlchemy 2, Alembic, MySQL 8, plain JavaScript (ES modules, no build step), [uv](https://docs.astral.sh/uv/).

## What's in the app

Every page is reached from the menu button (three lines) at the top right. `CS | EN` next to it switches the language.

### Home: what you ate today

![Home: food search on the left, the day's hearts and journal on the right](docs/screenshots/home.png)

The left side searches all foods: basic ingredients, products from Open Food Facts, and meals. Each tile shows the main macros. The buttons next to the search bar filter the results, sort them by any nutrient, or show only your favorites (the heart on a tile).

The right side shows one day; the arrows move to other days, past or future.

- The **hearts** show how close you are to your targets: calories in the big one; protein, fats, carbs, fibre, saturated fats, sugar, salt and one nutrient of your choice in the small ones. The ring fills up as you get closer, and turns red when you're more than 20 % over a maximum or exact target.
- The **journal** splits the day into parts you name (Breakfast, Lunch…). Add a food with the tile's `SELECT` button, or drag the tile onto a part of the day. Amounts can be in g, ml, pieces (e.g. "big (60 g)") or portions.
- Tick foods or whole parts of the day to copy them into another day, remove them, or turn them into a custom meal.

![Home with all the day's nutrients open and a food's info window](docs/screenshots/home_info.png)

Click a tile or a food in the journal to see all its nutrients, allergens and diet. The arrow under the hearts shows the rest of the day's nutrients: red is over the target, faded pink is under the minimum. A `~` before a total means some foods in it have unknown values, so the real total may be higher.

### Compose meal: your own recipes

![Compose meal: the ingredients on the right, the meal's values at the bottom left](docs/screenshots/composer.png)

Build a meal you eat often once, then log it as one item. Search ingredients on the left and add them with `SELECT` or by dragging; set their amounts on the right. The hearts show the values of one portion or of the whole meal. You can also set the portions, type, diet, recipe steps and notes, change an ingredient's values for this meal only (the pencil), and share the meal with other users (`P`). The allergens are collected from the ingredients.

Changing a meal later doesn't change the days where you already logged it.

### Add ingredient: foods that are missing

![Add ingredient: name, type, diet, a piece size and nutrient values](docs/screenshots/add_ingredient.png)

If a food isn't in the database, add it with its values per 100 g, per 100 ml or per piece. Piece sizes (e.g. "handful, 40 g") let you log it by the piece. Fields left empty are saved as unknown, not as zero. Your own ingredients can be edited later from their tile.

### Workouts: training progress

![Workouts: 1RM, max weight and total volume graphs over time](docs/screenshots/workouts.png)

Import a CSV export from the Strong app. Pick an exercise to see graphs of its estimated one-rep max and heaviest set over time, or a workout to see its total volume. Zoom the graphs with the mouse wheel and move them by dragging. The table under them lists every set and follows the filters.

### Settings: your targets

![Settings: account and profile on the left, nutrient targets on the right](docs/screenshots/settings.png)

Fill in your profile (age, sex, weight, height, activity) and the app calculates your targets: calories, protein, fats and carbs, plus the EU reference values for vitamins and minerals. The calculated values are grey; type your own to replace any of them, and choose whether each is a minimum, a maximum or an exact amount. This is also where you pick the 8th heart on Home and change your username, name or password.

## Setup

1. Install the dependencies:
   ```sh
   uv sync
   ```
2. Start MySQL 8, for example in Docker:
   ```sh
   docker run -d --name mooscle-mysql -p 3306:3306 \
     -e MYSQL_ROOT_PASSWORD=<password> -v mooscle-mysql-data:/var/lib/mysql mysql:8
   ```
3. Create `.env` from the example and fill in `MYSQL__PASSWORD` and `FLASK__SECRET_KEY`. Without a secret key, logging in fails.
   ```sh
   cp example.env .env
   uv run python -c "import secrets; print(secrets.token_hex(32))"   # a value for FLASK__SECRET_KEY
   ```
4. Create the database and its tables:
   ```sh
   ./ingest.sh
   ```
   `ingest.sh` needs the `mysql` command-line client. Without it, create the database inside the container, then run the migrations:
   ```sh
   docker exec -it mooscle-mysql mysql -uroot -p \
     -e "CREATE DATABASE mooscle CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
   uv run alembic upgrade head
   ```

## Run

```sh
uv run python main.py
```

Open http://localhost:8000 and create an account on the Register page. With `DEBUG=true` in `.env`, the server reloads when the code changes.

To make a user an admin, who can edit every ingredient, not only their own, run in MySQL:

```sql
UPDATE users SET is_admin = TRUE WHERE nickname = '<username>';
```

## Food data

The scripts can be re-run: each one updates what it imported before instead of adding duplicates.

| Command | What it imports |
|---|---|
| `uv run python -m scripts.import_ingredients` | the shared ingredients in `data/ingredients.csv` |
| `uv run python -m scripts.import_off` | Czech products from Open Food Facts; download the dump (~8 GB) first, the command is at the top of `scripts/import_off.py` |
| `uv run python -m scripts.import_meals <username>` | the meals in `data/meals.csv`, as that user's private meals |

The CSV columns are described at the top of each script. Nutrient columns are named as in `food_items`: see [docs/data-model/NUTRIENTS.md](docs/data-model/NUTRIENTS.md).

## Changing the database

1. Change the models in `db/models.py`.
2. Create a migration and check what it does:
   ```sh
   uv run alembic revision --autogenerate -m "what changed"
   ```
3. Apply it with `uv run alembic upgrade head`.
4. Update `db/schema.sql` to match. It's the readable copy of the whole schema.

## Translations

English text stays in the code; `app/translations.py` maps it to Czech. Any new text shown to users goes through `t()`, in Python, templates and JavaScript, and needs a Czech entry in `app/translations.py`. Text without an entry is shown in English. The chosen language is kept in a browser cookie; Czech is the default.

## Project layout

| Path | What's there |
|---|---|
| `main.py` | starts the app |
| `app/__init__.py` | the Flask app and the CS/EN switch |
| `app/auth.py`, `home.py`, `composer.py`, `add_ingredient.py`, `settings_page.py`, `workouts.py` | one module per page: the page and its JSON API |
| `app/translations.py` | the Czech texts |
| `app/templates/`, `app/static/` | the HTML templates, one JavaScript file per page, `styles.css` |
| `scripts/` | the food data imports (see Food data) |
| `db/` | models, Alembic migrations, `schema.sql` |
| `config/` | settings read from `.env`, logging |
| `docs/` | product overview, requirements, page specs, design pictures, the README screenshots |
