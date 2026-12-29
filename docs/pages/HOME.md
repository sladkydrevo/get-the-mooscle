# Purpose

This is the main page of the app. Left side contains dynamic results retrieved from the MySQL database based on input. Results can be sorted and/or filtered.
All results are shown as tiles that contain information about the items (attributes of the items in the database). Tile shows macros, if clicked, window with other details is shown for that item.

User is able to create daily entries of meals to track their caloric, macro, and micro nutrients intake. All entries are saved into the database under the registered user's ID. 

Some buttons also enable users to get to other functionalities/pages such as Custom meal composer.

# Design – reference
- docs/design/home.png
- docs/design/expanded-day-food.png
- docs/design/empty-heart.jpeg
- docs/design/half-filled-heart.jpeg

# Page structure
- two windows side by side, right window cut in two (top and bottom)
- made for desktop screens
- the left window and the right bottom block (Journal) scroll; the right top block doesn't scroll – it grows when the `Micros field` is expanded and shrinks back when it's collapsed

# Key elements – content and behavior
## Left side
### Search bar
- input field for ingredient or meal search in database
- has placeholder "Search..."

### Filter button
- show only own custom meals, only ingredients, only own ingredients, only public ingredients by other users, or/and only custom meals by other users (public meals) (tickboxes)
- show only some of the type/s (breakfast, main, side, drink, snack, other) (tickboxes); items without a type count as "other"

### Sort button
- sorts displayed results
- most to least, or vice versa: calories, protein, fats, carbs, fibre, saturated fats, sugar, salt, and all the micros used across the app (specified in NUTRIENTS.md)
- sorts by the values per 100 g / 100 ml stored in the database, also for Tiles that show values per portion

### Favorites button
- shows only user's favorite items in Results window

### Results window
- contains found results as `Tiles`
- results change dynamically in real time based on input in `Search` bar
- three Tiles in each row
- results are filtered or sorted based on `Filter` and `Sort` settings
- by default (if search bar is empty) shows only user's custom meals and favorite items
- order when no `Sort` is chosen: the user's own items and favorites first, then the app's basic ingredients, then Open Food Facts products; in each group, names starting with the searched text first, then alphabetically

### Tile
- contains basic info about the item (from database)
- **left side:** name, brand under it (if the item has one) and buttons
- **right side:** macros and size
- has `heart` button – adds to/removes from the user's favorite items (in database: a row in `favorites` per user and item, so every user has their own favorites)
- the user's own custom meal Tile has additional `Edit` button -> redirects to the composer page with the meal loaded (other users' public meals can't be edited)
- the user's own ingredient Tile (every ingredient Tile for an admin) has the `Edit` button too -> redirects to the Add ingredient page with the ingredient loaded
- **size:** if the macros are /100 g, /100 ml or /portion – custom meals show values per portion, all other items per 100 g / 100 ml
- **on hover:** shows `SELECT` button, on click, opens a small window
    - on top, there is an amount input field and unit dropdown – "g" ("ml" for items measured per 100 ml), the food's piece sizes (e.g. "big (60 g)", only if the food has them) and "portion" (only for custom meals); if nothing is specified, will be added as 100 g / 100 ml by default (1 portion for custom meals, 1 piece for a piece size)
    - under that is a list of selected date's daytime meals
    - each line has a select button –> food will be added to Journal with the specified amount
- **on click:** shows `Food info window` –> click again, on another Tile, or elsewhere to close the window
- **drag and drop:** move it onto a daytime meal line (or one of its foods) in the Journal (identical to `SELECT`); dropped below the last meal, it goes into a new meal ("MEAL" + the next unused number)
- selecting automatically closes `Food info window`
- adding a food to the Journal updates all nutritional values in Journal immediately

### Food info window
- opens next to the clicked Tile, on its left or right side, wherever there is space on the screen (home.png draws it under the Tiles only to show what it looks like)
- contains all info about the item (from database)
- shows whole name, brand, meal type, size (values per 100 g / 100 ml or portion), diet, allergens, macros, micros, info
- opened from a Tile: a `pencil` button next to the size turns it into an amount input field and unit dropdown (same as in `SELECT`); the macros and micros are recalculated for that amount right away
- opened from a Food line: the size is the eaten amount (e.g. "2 × big (60 g)") and all values are for exactly that amount
- monounsaturated and polyunsaturated fats are labelled "Mono fats" and "Poly fats"
- has a `heart` button – shows if it's favorite and adds to/removes from favorites
- custom meals also show their ingredients with amounts, and recipe steps
- Open Food Facts products also show their ingredients text
- no photos
- only one can be open at the time

## Right side
**Top block**
### Date and left/right buttons
- shows current date and current day's data
- date format: day name, day and month (e.g. "Tuesday 17. 11.")
- click buttons to change date forward or backwards
- journal can be edited for any date

### Hearts field
- shows one big heart with calories number calculated from items in the selected date (e.g. 1250/1600 kcal)
- shows eight small hearts with: protein, fats, carbs, fibre, saturated fats, sugar, salt, and one optional macro/micro that can be set in Settings
- hearts are rounded by a bar that is being filled based on how much it's close to the target value (set in the Settings)
- the filled part of the bar is a cyan → violet → magenta gradient, the rest dim; it fills from the top notch of the heart counter-clockwise (see half-filled-heart.jpeg)
- if the value is exceeded by more than 20 %, the bar turns red (the heart's background stays the same)
- has `expand` button at the bottom – shows `Micros field` under

### Micros field
- shows list of the micros and their values calculated from selected date's intake: every nutrient from NUTRIENTS.md except kcal, kJ and the nutrients of the seven fixed small hearts
- values are shown without their targets (e.g. "Iron 8 mg")
- a value more than 10 % over a maximum or exact target (set in Settings) is red, like the hearts; a value under a minimum target is faded pink
- has collapse button

**Bottom block**
### Journal – contains list of all created daytime meals, and lists of foods

### Top field
- columns `Name`, `kcal`
- `plus` button on right top to add new daytime meal (part of the day) –> opens text field to insert Meal name (will be Meal + number by default)
- if any line is ticked, `plus` button changes to `three dots` with options to `Copy`, `Create custom meal` (redirects to composer with empty meal name and all the ingredients from the meal in the journal), `Remove`
- if the only ticked food is the user's own custom meal, `Create custom meal` is `Edit custom meal` instead (opens that meal in the composer)

### Meal line
- uppercase meal name (e.g. "BREAKFAST", "MEAL 2")
- `expand` button in the middle – if clicked, foods for that daytime are hidden/shown under this meal; meals are expanded by default
- calories
- `pencil` icon – opens options with `Copy`, `Paste`, `Create custom meal`, `Rename`, `Remove`
- `tick` field
- `X` button – removes the meal with its foods (asks first if it has foods)
- **drag and drop:** move it above or below another meal line to reorder the meals

### Food line
- food name and the eaten amount (e.g. "50 g", "1 portion", "2 × big (60 g)"), placed so the line still looks clean
- `expand` button in the middle – if clicked, protein, fats, carbs and fibre are shown under the food (values right next to their names), with a `heart` button to add it to/remove it from favorites (see expanded-day-food.png)
- the user's own custom meal also has an `Edit custom meal` (pencil) button left of the `heart` when expanded -> opens the meal in the composer
- calories
- `pencil` icon – on click, transforms into dropdown to choose from "g" (or "ml"), the piece sizes and "portion" (same rules as in `SELECT`; picking a unit sets the amount to 100 for g / ml and 1 for a piece or portion), with number input field for the amount on the left from it (the pencil is transformed into a confirmation button); Esc or clicking elsewhere cancels the change
- `tick` field
- `X` button – removes the food from the meal
- **on click:** shows `Food info window` for the food, same as a click on a Tile
- **drag and drop:** move it above or below another food line to reorder the foods, also into another meal; dropped on the rest of a meal, it goes to the end of that meal; dropped below the last meal, it goes into a new meal ("MEAL" + the next unused number)

# Edge cases
## Search and results
- if no data are found in the database, show "No results found" in Results window
- search ignores upper/lower case and spaces around the text; a search bar with only spaces counts as empty
- search looks in names and brands and ignores accents ("mleko" finds "mléko")
- every word of the search must be in the name or the brand, in any order ("madeta tvaroh" finds Madeta's tvaroh)
- empty search bar for a new user (no custom meals, no favorites): show "Search for a food to get started" instead of an empty window
- many results: load more Tiles (30 at a time) when scrolling to the bottom, not all at once
- unknown nutrient values (NULL) are shown as "–", never as 0
- sorting by a nutrient: items with an unknown value for it are always at the end, in both directions
- removing a favorite while the `Favorites` view is on removes the Tile right away
- deleted foods and meals made private by their owner disappear from search, but stay in journals where they were already added

## Adding foods to the Journal
- amount must be a number greater than 0 (decimal comma or dot both work); otherwise the field turns red and nothing is added
- the "portion" unit is offered only for custom meals; piece sizes only for foods that have them (set on the Add ingredient page)
- if the selected date has no daytime meals yet, selecting or dropping a food creates "MEAL 1" and adds the food to it
- the same food can be added to a meal more than once; each one is its own Food line

## Journal
- a new daytime meal with an empty name gets "MEAL" + the next unused number (e.g. "MEAL 3")
- daytime meal names on one date can't repeat and have at most 80 characters
- removing a daytime meal that contains foods asks for confirmation first
- ticking a daytime meal ticks all its foods too
- `Copy` copies the ticked foods and daytime meals; `Paste` on a meal line adds all copied foods (also the foods of copied daytime meals) to that meal
- `Paste` is disabled until something has been copied; copied items stay copied when the date changes (until the browser tab is closed), so they can be pasted into another day
- `Create custom meal` with a custom meal among the foods: the composer gets that meal's ingredients instead, scaled to the eaten amount (a meal can't contain another meal); a custom meal without saved ingredients (e.g. imported from meals.csv) is left out, and the composer says so ("<name> has no saved ingredients: open it in the composer to add them")
- editing a food or custom meal doesn't change the journal days it was already added to: those entries keep its values as they were before the change
- any date can be opened, including future ones (for planning)

## Hearts
- no target set in Settings for a nutrient: the heart shows only the value (e.g. "1250 kcal"), without a bar
- the bar is full at 100 % of the target and never overflows
- the red bar (more than 20 % over the target) applies to maximum and exact targets only; going over a minimum target (e.g. protein) is fine
- no optional nutrient chosen in Settings: the 8th heart is hidden
- unknown values count as 0 in totals, but a total that includes an unknown value is marked (e.g. "~1250 kcal") so the user knows it may be higher; the "~" is smaller and faded

## Numbers
- kcal are shown as whole numbers, all other values with one decimal place

## Saving
- if a change can't be saved (e.g. lost connection), show an error message and undo the change on the page, so the page never shows data that isn't in the database
- if the user's session expired, redirect to the login page

# URL path
/home