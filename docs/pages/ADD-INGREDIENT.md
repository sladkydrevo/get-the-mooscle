# Purpose

This page provides a simple form for the users to add their own ingredients into the database.

# Design
## Reference


# Page structure
– smaller header in uppercase above the app window – `ADD INGREDIENT`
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
- `Allergens:` – dropdown with allergens, tick all that apply

### Form
– `Values per:` – dropdown with "100 g", "100 ml", "portion"
– `Portion size:` – input field for a number and a dropdown with "g" and "ml"; optional, but required if values are per portion
– every macro/micronutrient has its own, small field
– only number values allowed
– next to each field, there is a unit (kcal, kJ, g, mg, µg) written
– if left empty, in the database will be specified as NULL
– values entered per portion are converted to per 100 g / 100 ml (using the portion size) before saving, because the database stores them that way

### Info
– divided by a pink line, doesn't go completely to the edges of the window
– `Info` header, under which there is an empty text field for optional notes

# Edge cases
– name is required; empty or only spaces → can't save, field turns red; at most 255 characters
– the same name as an existing ingredient is allowed (e.g. two brands of oats)
– at least kcal or kJ is required, because an ingredient without energy can't be tracked
– only kcal or only kJ filled → the other is calculated on save (1 kcal = 4.184 kJ); both filled → both are saved as entered. Same for salt and sodium (salt = sodium × 2.5)
– values must be 0 or more, at most 3 decimals (2 for kcal and kJ), and at most 999999.999; decimal comma or dot both work
– per 100 g: protein + fats + carbs + fibre can't be more than 100 g; per portion: not more than the portion size
– "portion" chosen without a portion size → can't save, `Portion size` field turns red
– after saving, show a confirmation and clear the form for the next ingredient
– clicking `Save` several times quickly saves the ingredient only once
– leaving the page with unsaved data asks for confirmation

# URL path
/add-ingredient