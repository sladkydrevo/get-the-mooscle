# Purpose

This page provides a simple form for the users to add their own ingredients into the database. The same form edits existing ingredients.

# Design
## Reference
- docs/design/add-ingredient.png
- docs/design/empty-heart.jpeg
- docs/design/half-filled-heart.jpeg

# Page structure
– smaller header in uppercase above the app window – `ADD INGREDIENT` (`EDIT INGREDIENT` when editing)
– a scrollable app window
– a simple form in a window

# Key elements – their content and behavior
### Name
– text input field for the name of the ingredient
- has placeholder "Ingredient name..." 

### Buttons next to name
– `public` icon button will add the meal to Public meals so all users have access to it 
– `heart` icon button will add the meal to Favorites 
– `save` icon saves the created meal to the database (`food_items` as `item_type = 'food'`)

### Specs field
- `Type:` – dropdown menu with "breakfast", "main", "side", "snack", "drink", "other"
- `Brand:` – list of brands that already someone or the user added to database (tick it), or write a new one
- `Diet:` – dropdown with "vegetarian", "vegan", "non-vegetarian"
- `Allergens:` – dropdown with allergens, tick all that apply (a tick means "contains"; "may contain" isn't offered here)

### Form
– `Values per:` – dropdown with "100 g", "100 ml", "1st piece"
– `Pieces in:` – dropdown with "g" and "ml", the unit of the piece sizes; it can be chosen only when values are per 1st piece – for 100 g / 100 ml it is g / ml (the database stores the pieces in the values' unit)
– piece sizes – one row per piece: a name (e.g. "big", "medium"; empty = "piece") and a size (e.g. 60 g), with `X` to remove it; `Add piece` adds a row; optional, but at least one is required if values are per 1st piece (the first row then says "← the values are for this piece")
– the piece sizes are offered as units in the Journal and the composer (e.g. "big (60 g)"); saved in `food_pieces`
– energy and the four main macros are typed inside hearts: the big heart for energy, with a `kcal | kJ` switch under it (each unit keeps its own value), and small hearts for Protein, Carbs, Fats and Fibre
– every other macro/micronutrient has its own, small field, in a grid under the hearts
– only number values allowed
– next to each field, there is a unit (kcal, kJ, g, mg, µg) written
– if left empty, in the database will be specified as NULL
– values entered per 1st piece are converted to per 100 g / 100 ml (using the first piece's size) before saving, because the database stores them that way

### Editing
– `/add-ingredient?ingredient=<id>` – opened from the Tile's `Edit` button; the form is filled with the ingredient
– users can edit their own ingredients; admins (`users.is_admin`) can edit every ingredient in the database, including Open Food Facts products
– Open Food Facts and the app's basic ingredients are always public: the `public` button is disabled for them

### Info
– divided by a thin light line, doesn't go completely to the edges of the window
– `Info` header, under which there is an empty text field for optional notes

# Edge cases
– name is required; empty or only spaces → can't save, field turns red; at most 255 characters
– the same name as an existing ingredient is allowed (e.g. two brands of oats)
– at least kcal or kJ is required, because an ingredient without energy can't be tracked
– only kcal or only kJ filled → the other is calculated on save (1 kcal = 4.184 kJ); both filled → both are saved as entered. Same for salt and sodium (salt = sodium × 2.5)
– values must be 0 or more, at most 3 decimals (2 for kcal and kJ), and at most 999999.999; decimal comma or dot both work
– per 100 g: protein + fats + carbs + fibre can't be more than 100 g; per 1st piece: not more than the piece size (checked only in grams: 100 ml of a liquid can weigh more than 100 g)
– a wrong value turns its field (or heart) red while typing; after the first `Save`, the red marks follow every change
– "1st piece" chosen without a piece → can't save: "Add a piece: the values are per the first piece"
– a piece's size must be greater than 0 with at most 2 decimals; its name has at most 40 characters
– after saving, show a confirmation and clear the form for the next ingredient; when editing, the form stays filled ("Saved")
– removing a piece size: meal ingredients measured in it change to the same amount in g / ml
– editing an ingredient that is already in journals doesn't change those journal days (they keep the old values); meals with it are updated only after they're saved again
– editing an ingredient that doesn't exist, is deleted, or that the user can't edit → redirect to Home with the message "Ingredient not found"
– clicking `Save` several times quickly saves the ingredient only once
– leaving the page with unsaved data asks for confirmation

# URL path
/add-ingredient