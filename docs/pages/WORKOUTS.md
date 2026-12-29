# Purpose

This page shows the user's progress in workouts. The workouts are imported from a CSV export of the Strong app; the page draws graphs of an exercise and of a whole workout over time, and lists every set in a table.

# Design
## Reference
- docs/design/workouts.png

# Page structure
– smaller header in uppercase above the app window – `WORKOUTS`
– one window (scrollable), from the top: the import, the filters, two graphs of the exercise, a thin divider, the graph of the workout, a thin divider, the table of all sets

# Key elements – their content and behavior
### Import
– `Import` button – opens a file picker for a Strong CSV export; the chosen file's name is shown next to it
– the workouts are saved to the database (`workout_sessions`, `workout_exercises`, `workout_sets`) and the page shows them right away
– the page always shows all saved workouts; there is no separate "Load saved workouts" button

### Filters
– `Date` → `Workout name` → `Exercise name` – dropdowns (a click opens the whole list again, to pick another value); a picked value has `✕` at the end that clears it
– each one narrows the next one's list (e.g. a picked date offers only that day's workouts)
– all are optional; empty = all
– the table follows all three

### Graphs
– `Generate graphs` (next to the filters) – draws the graphs of the picked exercise, across all dates (the date and workout only narrow the exercise list):
    – `1RM FOR <exercise>` – the estimated one-rep max: the best set of each day by Epley's formula (weight × (1 + reps / 30); one rep is the weight itself)
    – `MAX WEIGHT FOR <exercise>` – the heaviest set of each day
– `Generate graph` (under the divider) – draws `TOTAL VOLUME FOR <workout>`: weight × reps of all sets of the picked workout name, summed per day, across all dates
– line graphs over time: the x axis is the real date (gaps between workouts show), the last value is written at the end of the line, hovering shows the nearest day's value and date
– the graphs can be zoomed and moved: the mouse wheel (or pinch) zooms the dates in/out around the pointer, dragging or sideways scrolling moves them left/right, double-click shows all dates again; zooming in stops at a week

### Table of all sets
– `ALL SETS (count)`: Date, Workout, Duration, Exercise, Set, Weight (kg), Reps, 1RM (kg), Distance (km), Time (s)
– `1RM (kg)` – the set's estimated one-rep max (Epley's formula, as in the graph)
– newest first; in a workout, the exercises and sets in their order

### Assisted exercises
– an exercise with "Assisted" in its name (e.g. "Pull Up (Assisted)") has negative weight: Strong's weight is the help, so the table and the max weight graph show it with a minus sign (e.g. -20)
– the volume and 1RM count the lifted weight: the body weight minus the help; the body weight is the one logged in Settings on or before the workout's date (else the first one logged)
– help larger than the body weight counts as 0

# Strong CSV import
– one row = one set; columns used: Date, Workout Name, Duration, Exercise Name, Set Order, Weight, Reps, Distance, Seconds (RPE is not stored)
– the rows with the same Date (with time) and Workout Name are one workout; the same exercise in a row = one exercise
– Weight is kg, Distance km (stored in metres), Seconds per set, Duration of the whole workout (e.g. "1h 23m")
– Strong writes 0 for values that aren't used (e.g. weight of a plank); they're stored as empty

# Edge cases
– a workout already saved (same date and workout name) is skipped, so importing a newer export of the whole history adds only the new workouts; the message says how many were imported and how many were already saved
– a file without the Strong columns → "This isn't a Strong CSV export (missing columns: …)"
– any wrong value (date, number, negative value, Set Order that isn't a whole number, e.g. Strong's "W" for warm-up sets) → a message with the line number, and nothing is saved
– `Generate graphs` without an exercise → "Pick an exercise first"; `Generate graph` without a workout name → "Pick a workout name first"
– an exercise without weighted sets (e.g. a plank) → the graphs say "No sets with weight and reps" / "No sets with weight"
– assisted sets with no body weight logged → no 1RM and volume; the 1RM graph says "Fill in your weight in Settings: assisted sets need it"
– no workouts yet → the table says "No workouts yet: import a Strong CSV export"
