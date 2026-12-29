## What is the purpose?
getTheMooscle is a web app for tracking daily food intake. Users log what they eat, meal by meal, and see their calories, macronutrients and micronutrients compared with their own targets.

Users can create their own meals using ingredients from database, and write the recipes and optional info about the food. 

Users can track their progress of workouts. 

## What problems does it solve?
- Shows the full nutritional picture of a day (40 nutrients), not just calories and the main macros.
- Makes logging fast: search, favorites, drag and drop, and copy/paste of foods and meals.
- Lets users reuse their own recipes as custom meals instead of logging every ingredient each time.
- Fills gaps in the food database by letting users add their own ingredients.
- Shows progress toward personal targets live, without reloading the page.

## What are its main features?
- **Food search**: real-time search of ingredients (some imported from Open Food Facts) and custom meals, with filtering, sorting by any nutrient, and favorites.
- **Daily journal**: a log for any date, split into user-named parts of the day (Meal 1, Meal 2, …), each holding foods with quantities in g, ml, pieces (e.g. a big egg) or portions. Editing a food or meal later doesn't change past days.
- **Target tracking**: a calorie heart and eight smaller hearts (protein, fats, carbs, fibre, saturated fats, sugar, salt, plus one nutrient the user picks), each with a progress bar toward the user's target, and an expandable list of micronutrients.
- **Meal composer**: build a custom meal from database ingredients, adjust quantities, override an ingredient's nutrient values, add recipe steps, a meal type and notes. The meal's totals are calculated from its ingredients.
- **Add ingredient**: a form for entering a new ingredient, its nutrient values and its piece sizes. Fields left empty are stored as unknown, not zero. Users can edit their own ingredients; admins can edit every ingredient.
- **Public meals**: custom meals can be shared, and other users' public meals show up in search.
- **Czech and English**: the `CS | EN` switch at the top right of every page (also before logging in) shows the whole app in Czech (the default) or English, with Czech dates and decimal commas. The browser remembers the choice (a cookie, for a year). Food names and other saved data stay as they were entered.

## What are the main navigation sections?
Without logging in, only **Log in** (`/login`) and **Register** (`/register`) can be opened. After that, the sections are reached from the menu button (three lines) at the top right of every page:
- **Home** (`/home`): search on the left, the day's targets and journal on the right
- **Compose meal** (`/compose-meal`)
- **Add ingredient** (`/add-ingredient`)
- **Workouts** (`/workouts`): import of a Strong CSV export, graphs of an exercise's 1RM and max weight and of a workout's total volume over time, and a table of all sets
- **Settings** (`/settings`): account, profile, nutrient targets (calculated from the profile by default) and the choice of the 8th heart
- **Log out**: back to the login page

## What is the expected user journey?
1. The user registers and sets their nutrient targets in Settings.
2. On Home, they create the parts of their day (e.g. Breakfast, Lunch) in the journal.
3. They search for a food and add it to a meal with the Tile's `SELECT` button or by drag and drop, then set the amount.
4. The hearts and micronutrients update right away, showing how close they are to each target.
5. If a food is missing, they add it in Add ingredient. If they eat a recipe often, they build it once in Compose meal and log it as a single item from then on.
6. They favorite foods they eat often, and copy/paste foods or whole meals between days to log faster.
7. They browse other days with the date arrows to review or edit past entries.