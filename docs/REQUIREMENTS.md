# Functional requirements – what users can do
- 


# Business logic – how calculations, rules and processes work
- 


## Nutritional calculations rules
- all nutritional values are calculated based on the quantity of the selected food
- database nutritional values are stored per 100 g or 100 ml; per-piece values are calculated from the food's piece sizes, per-portion values from the meal's portion size
- calories, macros, and micros are recalculated whenever a food is added, removed or its quantity is changed
- target values are defined individually by each user in `Settings`
- `Journal` totals are sums of all foods in all meals for a given day; editing a food or meal later doesn't change days it was already added to
- `Custom` meals totals are sums of all foods added to the meal, using the user's overridden values where set


# UI requirements – what the application should look like and how it behaves

## Overall design
### Theme – colors, typography, spacing
- dark glass theme (see docs/design/theme)
- dark navy background with soft blurred cyan, violet and magenta glows
- see-through frosted panels with thin light borders; pop-ups solid
- accent colors cyan, violet and magenta, often as one gradient

### Text
- near-white color, labels dimmer
- all elements in the system coding (`monospace`) font, except for headers
- app name in the cyan–violet–magenta gradient

### Elements
- all buttons and windows with rounded corners, text buttons pill-shaped
- `Tile` – lights up with the gradient on hover
- buttons slightly gradiently shine on hover
- main actions (e.g. `SELECT`, confirm) filled with the gradient
- all windows are scrollable if they overflow the window

## Structural elements
**Header** – getTheMooscle name on top of every page  
**Navigation** – a button (three horizontal lines) on right top of every page – expand to show a navigation for all of the pages


# Technical requirements – database, authentication, APIs, integrations, etc.
- everything updates without refreshing page (macros and micros values, journal, graphs, etc.)
- MySQL
- OFF API


