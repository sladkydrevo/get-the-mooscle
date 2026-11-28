# Purpose

This page provides a form for the users to create their own meals from existing ingredients in the database.

# Design
## Reference


# Page structure
– smaller header in uppercase above the app windows – `COMPOSE MEAL`
– two windows side by side, left window cut in two (top and bottom)

# Key elements – their content and behavior
## Left side
**Top block**
– same as `Left side` in Home, only half shorter
– Tile's `SELECT` adds the ingredient to the meal
– meal can't contain another meal (no option to filter/show meals in filter)

**Bottom block**
– same as `Top block` of `Right side` in Home, but all micronutrients are shown without the option to expand, there are no dates and arrows, and the hearts are the nutritional values of the composed meal

## Right side
### Name
– text input field for the name of the custom meal
- has placeholder "Meal name..." 

### Buttons next to name
– `public` icon button will add the meal to Public meals so all users have access to it 
– `heart` icon button will add the meal to Favorites 
– `save` icon saves the created meal to the database (`food_items` as `item_type = 'meal'`, its ingredients in `meal_ingredients`)

### Specs field
- `Portions:` – input field for a number 
- `Type:` – dropdown menu with "breakfast", "main", "side", "snack", "drink", "other"
- `Brand:` – list of brands that already someone or the user added to database (tick it), or write a new one
- `Diet:` – dropdown with "vegetarian", "vegan", "non-vegetarian"

### Ingredient table
– `Ingredient` column – added from the foods database, just like when adding food to the journal (`Tile` functions); if the name is too long, shorten it to the edge of the column (on hover, whole name will be shown on mouse)
– `Qty` column – input field for a number, quantity of the metrics that is specified in `Metrics` column
– `Metrics` column – dropdown to choose from "g" ("ml" for ingredients measured per 100 ml) and "portion" (only if the ingredient has a portion size)
– column without a name header – for each row, has two buttons with icons
    – `pencil` – override the macros/micros of the ingredient for this meal only; the value is per 100 g / 100 ml of the ingredient, so it changes with `Qty`; overridden values are highlighted; if overridden value is removed, return to the default calculated one; saved in `meal_ingredient_overrides`
    – `X` – remove the ingredient from the table

### Info and recipe
– divided by a pink line, doesn't go completely to the edges of the window
- Header: uppercase `RECIPE STEPS` on the left, 
– `1.` and a one line text field to add a step
– button under the step to `Add step` - adds a `2.` row and so on
– drag the number -> enables to reorder steps (change the number accordingly)
– steps are saved in order as a list (`food_items.recipe_steps`)
– under the steps, there is an uppercase `INFO` header, under which there is an empty text field for optional notes

# Edge cases
– if no data are found in the database, show "No results found" in Results window
– name is required; empty or only spaces → can't save, field turns red; at most 255 characters
– can be saved empty, with no ingredient
– a new ingredient row gets `Qty` 100 and `Metrics` "g" (or "ml") by default
– `Qty` must be a number greater than 0; otherwise the field turns red and the meal can't be saved
– the same ingredient can be added more than once; each one is its own row
– `Portions` must be a number greater than 0, 1 by default; one portion = total weight of all ingredients / `Portions` (ml counted as g)
– override values must be 0 or more; an emptied override field removes the override
– empty recipe steps are skipped on save
– only the user's own meals can be edited; opening the composer with someone else's meal or a meal that doesn't exist → redirect to Home with the message "Meal not found"
– saving changes to a meal that is already in journals asks for confirmation, because the journal totals of those days change too
– the meal's nutritional values are calculated when it's saved; if an ingredient's values change later, the meal is updated only after it's saved again
– making a meal public shows its ingredient names to other users, even if the ingredients are private; private ingredients still can't be found in search
– leaving the page with unsaved changes asks for confirmation

# URL path
/compose-meal