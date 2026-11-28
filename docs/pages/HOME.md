# Purpose

This is the main page of the app. Left side contains dynamic results retrieved from the MySQL database based on input. Results can be sorted and/or filtered.
All results are shown as tiles that contain information about the items (attributes of the items in the database). Tile shows macros, if clicked, window with other details is shown for that item.

User is able to create daily entries of meals to track their caloric, macro, and micro nutrients intake. All entries are saved into the database under the registered user's ID. 

Some buttons also enable users to get to other functionalities/pages such as Custom meal composer.

# Design
## Reference
- docs/design/home.png
- docs/design/tile.png

# Page structure
- two windows side by side, right window cut in two (top and bottom)

# Key elements – content and behavior
## Left side
### Search bar
- input field for ingredient or meal search in database
- has placeholder "Search..."

### Filter button
- show only own custom meals, only ingredients, only own ingredients, or/and only custom meals by other users (public meals) (tickboxes)
- show only some of the type/s (breakfast, main, side, drink, snack, other) (tickboxes)

### Sort button
- sorts displayed results
- most to least, or vice versa: calories, protein, fats, carbs, fibre, saturated fats, sugar, salt, and all the micros used across the app (specified in NUTRIENTS.md)

### Favorites button
- shows only user's favorite items in Results window

### Results window
- contains found results as `Tiles`
- results change dynamically in real time based on input in `Search` bar
- three Tiles in each row
- results are filtered or sorted based on `Filter` and `Sort` settings
- by default (if search bar is empty) shows only user's custom meals and favorite items

### Tile
- contains basic info about the item (from database)
- **left side:** name and buttons
- **right side:** macros and size
- has `heart` button – adds to/removes from the user's favorite items (in database: a row in `favorites` per user and item, so every user has their own favorites)
- the user's own custom meal Tile has additional `Edit` button -> redirects to the composer page with the meal loaded (other users' public meals can't be edited)
- **size:** if the macros are /100 g, /100 ml or /portion
- **on hover:** shows `SELECT` button, on click, opens a small window
    - on top, there is an amount input field and unit dropdown – "g" ("ml" for items measured per 100 ml) and "portion" (only if the item has a portion size); if nothing is specified, will be added as 100 g / 100 ml by default
    - under that is a list of today's daytime meals
    - each line has a select button –> food will be added to Journal with the specified amount
- **on click:** shows Food info window –> click again, on another Tile, or elsewhere to close the window
- **drag and drop:** move it to the desired section in the Journal (identical to `SELECT`)
- selecting automatically closes Food info window
- adding a food to the Journal updates all nutritional values in Journal immediately

### Food info window
- contains all info about the item (from database)
- shows whole name, macros, micros
- shows meal type, size, if it's favorite
- only one can be open at the time

## Right side
**Top block**
### Date and left/right buttons
- shows current date and current day's data
- click buttons to change date forward or backwards
- journal can be edited for any date

### Hearts field
- shows one big heart with calories number calculated from items in the selected date (e.g. 1250/1600 kcal)
- shows eight small hearts with: protein, fats, carbs, fibre, saturated fats, sugar, salt, and one optional macro/micro that can be set in Settings
- hearts are rounded by a bar that is being filled based on how much it's close to the target value (set in the Settings)
- if the value is exceeded by more than 20 %, the heart's background is red
- has expand button at the bottom – shows Micros field under

### Micros field
- shows list of the micros and their values calculated from selected date's intake
- has collapse button

**Bottom block**
### Journal – contains list of all created daytime meals, and lists of foods

### Top field
- columns `Name`, `kcal`
- `plus` button on right top to add new daytime meal (part of the day) –> opens text field to insert Meal name (will be Meal + number by default)
- if any line is ticked, `plus` button changes to `three dots` with options to `Copy`, `Create custom meal` (redirects to composer with empty meal name and all the ingredients from the meal in the journal), `Remove`


### Meal line
- uppercase meal name (e.g. "BREAKFAST", "MEAL 2")
- `expand` button in the middle – if clicked, foods for that daytime are shown under this meal
- calories
- `pencil` icon – opens options with "Copy", "Paste", "Create custom meal", "Remove"
- `tick` field

### Food line
- food name
- `expand` button in the middle – if clicked, all macros/micros are shown under the food
- calories
- `pencil` icon – on click, transforms into dropdown to choose from "g" (or "ml") and "portion" (same rules as in `SELECT`), with number input field for the amount on the left from it (tick field is transformed into a confirmation button)
- `tick` field

# Edge cases
## Search and results
- if no data are found in the database, show "No results found" in Results window
- search ignores upper/lower case and spaces around the text; a search bar with only spaces counts as empty
- empty search bar for a new user (no custom meals, no favorites): show "Search for a food to get started" instead of an empty window
- many results: load more Tiles when scrolling to the bottom, not all at once
- unknown nutrient values (NULL) are shown as "–", never as 0
- sorting by a nutrient: items with an unknown value for it are always at the end, in both directions
- removing a favorite while the `Favorites` view is on removes the Tile right away
- deleted foods and meals made private by their owner disappear from search, but stay in journals where they were already added

## Adding foods to the Journal
- amount must be a number greater than 0 (decimal comma or dot both work); otherwise the field turns red and nothing is added
- the "portion" unit isn't offered for items without a portion size
- if the selected date has no daytime meals yet, selecting or dropping a food creates "MEAL 1" and adds the food to it
- the same food can be added to a meal more than once; each one is its own Food line

## Journal
- a new daytime meal with an empty name gets "MEAL" + the next unused number (e.g. "MEAL 3")
- daytime meal names on one date can't repeat and have at most 80 characters
- removing a daytime meal that contains foods asks for confirmation first
- `Paste` is disabled until something has been copied; copied items stay copied when the date changes, so they can be pasted into another day
- any date can be opened, including future ones (for planning)

## Hearts
- no target set in Settings for a nutrient: the heart shows only the value (e.g. "1250 kcal"), without a bar
- the bar is full at 100 % of the target and never overflows
- the red background (more than 20 % over the target) applies to maximum and exact targets only; going over a minimum target (e.g. protein) is fine
- no optional nutrient chosen in Settings: the 8th heart is hidden
- unknown values count as 0 in totals, but a total that includes an unknown value is marked (e.g. "~1250 kcal") so the user knows it may be higher

## Saving
- if a change can't be saved (e.g. lost connection), show an error message and undo the change on the page, so the page never shows data that isn't in the database
- if the user's session expired, redirect to the login page

# URL path
/home