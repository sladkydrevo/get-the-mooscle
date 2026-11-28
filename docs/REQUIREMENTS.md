# Functional requirements – what users can do
- 


# Business logic – how calculations, rules and processes work
- 


## Nutritional calculations rules
- all nutritional values are calculated based on the quantity of the selected food
- database nutritional values are stored per 100 g or 100 ml; per-portion values are calculated from the item's portion size
- calories, macros, and micros are recalculated whenever a food is added, removed or its quantity is changed
- target values are defined individually by each user in `Settings`
- `Journal` totals are sums of all foods in all meals for a given day
- `Custom` meals totals are sums of all foods added to the meal, using the user's overridden values where set


# UI requirements – what the application should look like and how it behaves

## Overall design
### Theme – colors, typography, spacing
- dark neon-pink theme, synthwave vibe
- black-to-plum gradient background
- near-black panels with thin pastel-pink borders and a soft pink glow

### Text
- pink color
- all elements in `monospace` font, except for headers

### Elements
- all buttons and windows with rounded corners
- `Tile` – light up solid pink on hover
- buttons slightly gradiently shine on hover
- all windows are scrollable if they overflow the window

## Structural elements
**Header** – getTheMooscle name on top of every page  
**Navigation** – a button (three horizontal lines) on right top of every page - expand to show a navigation for all of the pages


# Technical requirements - database, authentication, APIs, integrations, etc.
- everything updates without refreshing page (macros and micros values, journal, graphs, etc.)
- MySQL
- OFF API


