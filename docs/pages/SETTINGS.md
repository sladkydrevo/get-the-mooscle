# Purpose

This page holds the user's account, their profile and their nutrient targets. The targets are calculated from the profile by default, and each one can be typed instead.

# Design
## Reference
- docs/design/settings.png

# Page structure
– smaller header in uppercase above the app windows – `SETTINGS`
– left window: the account, a thin divider, the profile and the `Save` button
– right window (scrollable): `MACRONUTRIENT TARGETS`, the 8th heart, a thin divider, `MICRONUTRIENT TARGETS`
– one `Save` stores the whole page

# Key elements – their content and behavior
### Account
– `Username:` – required, at most 40 characters, unique among users
– `Name:` – required, at most 100 characters
– `Change password:` and `Confirm password:` – empty = the password stays; otherwise at least 8 characters, both the same; stored only as a hash

### Profile
All optional. The default targets are calculated from it.
– `Age:` (years, 1–120), `Weight:` (kg), `Height:` (cm)
– `Sex:` – dropdown with "Female", "Male", "Other", as short as the number fields
– `Body fat:` (%), `Body muscle:` (%) – optional
– `Activity:` – dropdown: Sedentary ×1.2, Light ×1.375, Moderate ×1.55, Active ×1.725, Very active ×1.9
– `BMR:` (kcal) – optional; empty shows the calculated BMR in grey
– weight, body fat and muscle are stored as today's body log when they change, so their history is kept

### Targets
– every nutrient has a row: name, value field, unit, and a type dropdown (`min` / `max` / `exact`)
– an empty field uses the value calculated from the profile, shown in grey; a typed value is used instead; clearing it goes back to the calculated one
– calculated values change live while the profile is typed
– `Energy` has a `kcal | kJ` switch: the typed value is shown in the chosen unit; the target is stored in kcal
– `8th heart on Home:` – dropdown with "–" (no 8th heart) and every nutrient except energy and the seven fixed hearts
– macronutrient targets: energy, everything measured in grams, and cholesterol; micronutrient targets: the rest

### How the default targets are calculated
– BMR: the typed BMR; else Katch–McArdle when body fat is known (370 + 21.6 × lean body mass in kg); else Mifflin–St Jeor (10 × kg + 6.25 × cm − 5 × age, + 5 for male, − 161 for female, − 78 for other = the average)
– energy = BMR × activity
– protein = 1.6 g per kg of weight
– fats 70 g, saturated fats 20 g, carbs 260 g, sugar 90 g per 2000 kcal (EU reference intakes), scaled to the energy target – typed or calculated
– fibre 30 g, salt 6 g
– vitamins and minerals: the EU nutrient reference values (e.g. iron 14 mg, vitamin C 80 mg)
– no default for the other fats, omega-3/6/9, cholesterol, sodium and caffeine
– default type: exact for energy, fats and carbs; maximum for saturated fats, sugar, salt, sodium, cholesterol, trans fats and caffeine; minimum for the rest

# Edge cases
– what can't be calculated yet (e.g. energy without activity) shows "–" and has no target until typed; Home then shows that heart without a bar
– a wrong value turns its field red while typing; after the first `Save`, the red marks follow every change; the first problem is shown in a message
– clicking `Save` several times quickly saves only once
– after saving, show "Settings saved" and clear the password fields
– leaving the page with unsaved changes asks for confirmation

# URL path
/settings
