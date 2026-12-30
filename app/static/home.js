// Home page (docs/pages/HOME.md). Uses the JSON API in home.py.
// The right side is always re-rendered from GET /api/day/<date> after a change,
// so the page only ever shows what's in the database.

import {
    $, h, api, fmt, totalNode, amountLabel, parseAmount, defaultQuantity, defaultUnit, unitSelect, unitKey, splitUnit,
    toggleInSet, sumNutrients, nutrientRow, showMessage, t, LANG, CONFIG,
} from "./common.js";
import { initSearch, tileItem, setFavorite, toggleInfo, closeInfo, placeNextTo } from "./search.js";
import { renderHearts, renderMicros } from "./hearts.js";

const MACROS = ["protein_g", "fat_g", "carbohydrates_g", "fibre_g"];

const COPY_KEY = "journalCopy";
const PLUS_ICON = $("journalAction").innerHTML; // the SVG plus from home.html

const state = {
    date: startOfToday(),
    day: null, // the last GET /api/day response
    collapsedMeals: new Set(), // meals are expanded unless collapsed
    expandedEntries: new Set(),
    tickedMeals: new Set(),
    tickedEntries: new Set(),
    addingMeal: false,
    renamingMeal: null,
    editingEntry: null,
};

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

function startOfToday() {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    return d;
}

function isoDate(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function dateLabel(d) {
    const weekday = d.toLocaleDateString(LANG === "cs" ? "cs-CZ" : "en-GB", { weekday: "long" });
    return `${weekday[0].toUpperCase()}${weekday.slice(1)} ${d.getDate()}. ${d.getMonth() + 1}.`;
}

// A journal change. Success or not, the day is reloaded, so the page matches the database.
async function change(method, url, body) {
    try {
        await api(method, url, body);
        return true;
    } catch (error) {
        showMessage(error.message);
        return false;
    } finally {
        await loadDay();
    }
}

// Pop-up menu for the pencil and three-dots buttons. items: [label, action, disabled].
let menu = null;
function openMenu(anchor, items) {
    const sameAnchor = menu?.anchor === anchor;
    closeMenu();
    if (sameAnchor) return;
    menu = h("div", { className: "menu" }, items.map(([label, action, disabled]) =>
        h("button", { disabled, onclick: () => { closeMenu(); action(); } }, label)));
    menu.anchor = anchor;
    document.body.append(menu);
    const r = anchor.getBoundingClientRect();
    menu.style.top = `${r.bottom + window.scrollY + 4}px`;
    menu.style.left = `${r.right + window.scrollX - menu.offsetWidth}px`;
}

function closeMenu() {
    menu?.remove();
    menu = null;
}

// ---------------------------------------------------------------------------
// Left side: SELECT window
// ---------------------------------------------------------------------------

// A click on a food line in the Journal opens the Food info window too, but not one on its buttons and fields.
const opensInfo = (target) => target.closest(".foodLine") && !target.closest("button, input, select");

function openSelectWindow(item, tileEl) {
    closeInfo();
    const unit = unitSelect(item, defaultUnit(item));
    const amount = h("input", {
        className: "amountInput",
        inputmode: "decimal",
        placeholder: String(defaultQuantity(unit.value)),
    });
    unit.addEventListener("change", () => (amount.placeholder = String(defaultQuantity(unit.value))));
    const select = (mealId) => {
        const quantity = amount.value.trim() === "" ? defaultQuantity(unit.value) : parseAmount(amount.value);
        if (quantity == null) return amount.classList.add("invalid");
        addFood(item, mealId, quantity, unit.value);
    };
    // No meals on the selected date yet: selecting creates "MEAL 1".
    const meals = state.day?.meals.length ? state.day.meals : [{ id: null, name: `${t("MEAL")} 1` }];

    const box = $("selectWindow");
    box.replaceChildren(
        h("div", { className: "amountRow" }, amount, unit),
        h("ul", { className: "selectMeals" }, meals.map((meal) =>
            h("li", {}, h("span", {}, meal.name), h("button", { className: "smallButton", onclick: () => select(meal.id) }, t("select"))))));
    box.hidden = false;
    placeNextTo(box, tileEl);
    amount.focus();
}

function closeSelectWindow() {
    $("selectWindow").hidden = true;
}

// ---------------------------------------------------------------------------
// Ingredients window: a meal's ingredients in the journal, in the amounts eaten,
// changed for this day only (composer.py; the saved meal doesn't change)
// ---------------------------------------------------------------------------

async function openIngredientsWindow(entry) {
    let ingredients;
    try {
        ({ ingredients } = await api("GET", `/api/entries/${entry.id}/ingredients`));
    } catch (error) {
        return showMessage(error.message);
    }
    const rows = ingredients.map((ingredient) => {
        const amount = h("input", { className: "amountInput", inputmode: "decimal", value: String(ingredient.quantity) });
        const unit = unitSelect(ingredient, unitKey(ingredient.unit, ingredient.food_piece_id));
        unit.addEventListener("change", () => (amount.value = String(defaultQuantity(unit.value))));
        const row = { ingredient, amount, unit };
        const remove = () => {
            row.el.remove();
            rows.splice(rows.indexOf(row), 1);
        };
        row.el = h("tr", {}, h("td", {}, ingredient.name), h("td", {}, amount), h("td", {}, unit),
            h("td", {}, h("button", { className: "iconButton", title: t("Remove"), onclick: remove }, "✕")));
        return row;
    });
    const save = async () => {
        const changed = rows.map(({ ingredient, amount, unit }) => {
            const quantity = parseAmount(amount.value);
            amount.classList.toggle("invalid", quantity == null);
            const { unit: unitName, food_piece_id } = splitUnit(unit.value, ingredient);
            return { id: ingredient.id, quantity, unit: unitName, food_piece_id };
        });
        if (changed.some((i) => i.quantity == null)) return;
        if (await change("POST", `/api/entries/${entry.id}/ingredients`, { ingredients: changed })) closeIngredientsWindow();
    };

    const box = $("ingredientsWindow");
    box.replaceChildren(
        h("div", { className: "infoHeader" },
            h("h3", {}, entry.name),
            h("button", { className: "iconButton", title: t("Close"), onclick: closeIngredientsWindow }, "✕")),
        h("table", {}, h("tbody", {}, rows.map((row) => row.el))),
        h("div", { className: "windowButtons" }, h("button", { className: "smallButton", onclick: save }, t("Save"))));
    box.onkeydown = (event) => {
        if (event.key === "Enter" && event.target.matches("input")) save(); // no return value: false would block typing
    };
    box.hidden = false;
    rows[0]?.amount.focus();
}

function closeIngredientsWindow() {
    $("ingredientsWindow").hidden = true;
}

// unit: a unit select's value (unitKey)
async function addFood(item, mealId, quantity, unit) {
    closeInfo();
    closeSelectWindow();
    const { unit: unitName, food_piece_id } = splitUnit(unit, item);
    await change("POST", "/api/entries", {
        date: isoDate(state.date), journal_meal_id: mealId, food_item_id: item.id, quantity, unit: unitName, food_piece_id,
    });
}

// ---------------------------------------------------------------------------
// Right side: date, hearts, micros
// ---------------------------------------------------------------------------

async function loadDay() {
    const requested = isoDate(state.date);
    try {
        const day = await api("GET", `/api/day/${requested}`);
        if (requested !== isoDate(state.date)) return; // the date changed meanwhile
        state.day = day;
        renderDay();
    } catch (error) {
        showMessage(error.message);
    }
}

function renderDay() {
    $("dateLabel").textContent = dateLabel(state.date);
    const totals = sumNutrients(state.day.meals.flatMap((m) => m.entries));
    renderHearts(totals, state.day.targets, state.day.extra_heart);
    renderMicros(totals, state.day.targets);
    renderJournal();
}

function moveDate(days) {
    state.date.setDate(state.date.getDate() + days);
    state.tickedMeals.clear();
    state.tickedEntries.clear();
    state.addingMeal = false;
    state.renamingMeal = null;
    state.editingEntry = null;
    closeMenu();
    closeSelectWindow();
    loadDay();
}

// ---------------------------------------------------------------------------
// Right side: journal
// ---------------------------------------------------------------------------

function renderJournal() {
    const meals = state.day.meals;
    // Forget ticks of things that are gone.
    const mealIds = new Set(meals.map((m) => m.id));
    const entryIds = new Set(meals.flatMap((m) => m.entries.map((e) => e.id)));
    state.tickedMeals.forEach((id) => mealIds.has(id) || state.tickedMeals.delete(id));
    state.tickedEntries.forEach((id) => entryIds.has(id) || state.tickedEntries.delete(id));

    const anyTicked = state.tickedMeals.size || state.tickedEntries.size;
    $("journalAction").innerHTML = anyTicked ? "⋯" : PLUS_ICON;
    $("journalAction").title = t(anyTicked ? "Selected items" : "Add meal");

    $("journalMeals").replaceChildren(...[
        ...meals.map(mealBlock),
        state.addingMeal
            ? h("div", { className: "newMeal editing" }, nameInput("", (name) => createMeal(name)))
            : null,
        !meals.length && !state.addingMeal
            ? h("p", { className: "emptyJournal" }, t("No meals yet – add one with + or drop a food here"))
            : null,
    ].filter(Boolean));
    document.querySelector("#journalMeals .editing input")?.focus();
}

function nameInput(value, onSave) {
    return h("input", {
        className: "nameInput",
        value,
        maxlength: 80,
        placeholder: t("Meal name..."),
        onkeydown: (event) => {
            if (event.key === "Enter") onSave(event.target.value);
            if (event.key === "Escape") cancelEditing();
        },
    });
}

function tickbox(checked, onChange) {
    return h("input", { type: "checkbox", className: "tick", checked, onchange: (event) => onChange(event.target.checked) });
}

function expandButton(set, id, open) {
    return h("button", {
        className: "tabButton expand",
        title: t(open ? "Hide" : "Show"),
        onclick: () => {
            toggleInSet(set, id, !set.has(id));
            renderJournal();
        },
    }, open ? "▲" : "▼");
}

function mealBlock(meal) {
    const totals = sumNutrients(meal.entries);
    const renaming = state.renamingMeal === meal.id;
    const expanded = !state.collapsedMeals.has(meal.id);
    const line = h("div", {
        className: `mealLine${renaming ? " editing" : ""}`,
        draggable: renaming ? null : "true",
        ondragstart: (event) => startLineDrag(event, "meal", meal.id),
    },
        renaming
            ? nameInput(meal.name, (name) => renameMeal(meal, name))
            : h("span", { className: "journalMealName" }, meal.name),
        h("span", { className: "kcal" }, totalNode(totals.kcal, "kcal")),
        tickbox(state.tickedMeals.has(meal.id), (on) => tickMeal(meal, on)),
        h("button", { className: "iconButton menuAnchor", title: t("Options"), onclick: (e) => mealMenu(meal, e.currentTarget) }, "✎"),
        h("button", { className: "iconButton", title: t("Remove"), onclick: () => remove([meal], []) }, "✕"),
        expandButton(state.collapsedMeals, meal.id, expanded));
    return h("div", { className: "mealBlock", dataset: { mealId: meal.id } },
        line,
        expanded ? meal.entries.map((entry) => foodLine(entry, meal)) : null);
}

function foodLine(entry, meal) {
    const editing = state.editingEntry === entry.id;
    const name = h("span", { className: "foodName" }, entry.name,
        h("span", { className: "foodAmount" }, amountLabel(entry.quantity, entry.unit, entry.piece)));
    let controls;
    if (editing) {
        const amount = h("input", { className: "amountInput", inputmode: "decimal", value: Number(entry.quantity.toFixed(3)) });
        const unit = unitSelect(entry, unitKey(entry.unit, entry.piece?.id));
        unit.addEventListener("change", () => (amount.value = String(defaultQuantity(unit.value))));
        const save = () => saveEntry(entry, amount, unit.value);
        amount.addEventListener("keydown", (event) => {
            if (event.key === "Enter") save();
            if (event.key === "Escape") cancelEditing();
        });
        controls = [amount, unit, h("button", { className: "iconButton confirm", title: t("Save"), onclick: save }, "✓")];
    } else {
        controls = [
            h("span", { className: "kcal" }, fmt(entry.nutrients.kcal, "kcal")),
            tickbox(state.tickedEntries.has(entry.id), (on) => tickEntry(entry, meal, on)),
            h("button", {
                className: "iconButton",
                title: t("Change amount"),
                onclick: () => {
                    cancelEditing(false);
                    state.editingEntry = entry.id;
                    renderJournal();
                },
            }, "✎"),
            h("button", {
                className: "iconButton",
                title: t("Remove"),
                onclick: () => change("POST", "/api/journal/remove", { meal_ids: [], entry_ids: [entry.id] }),
            }, "✕"),
        ];
    }
    const details = state.expandedEntries.has(entry.id)
        ? h("div", { className: "foodDetails" },
            h("div", {}, MACROS.map((code) => nutrientRow(code, entry.nutrients[code]))),
            h("div", { className: "detailButtons" },
                entry.has_ingredients
                    ? h("button", {
                        className: "iconButton ingredientsButton",
                        title: t("Change ingredients for this day"),
                        onclick: () => openIngredientsWindow(entry),
                    }, "✎")
                    : null,
                h("button", {
                    className: `iconButton favorite${entry.is_favorite ? " on" : ""}`,
                    title: t("Favorite"),
                    onclick: () => setFavorite(entry.live_id, !entry.is_favorite),
                }, "♥")))
        : null;
    return h("div", {
        className: `foodLine${editing ? " editing" : ""}`,
        dataset: { mealId: meal.id, entryId: entry.id },
        draggable: editing ? null : "true",
        ondragstart: (event) => startLineDrag(event, "entry", entry.id),
        onclick: (event) => opensInfo(event.target) && toggleInfo({ id: entry.food_item_id, entryId: entry.id }, event.currentTarget),
    }, name, controls, expandButton(state.expandedEntries, entry.id, state.expandedEntries.has(entry.id)), details);
}

function cancelEditing(render = true) {
    state.addingMeal = false;
    state.renamingMeal = null;
    state.editingEntry = null;
    if (render) renderJournal();
}

const isEditing = () => state.addingMeal || state.renamingMeal != null || state.editingEntry != null;

async function createMeal(name) {
    state.addingMeal = false;
    await change("POST", "/api/journal-meals", { date: isoDate(state.date), name });
}

async function renameMeal(meal, name) {
    state.renamingMeal = null;
    await change("PATCH", `/api/journal-meals/${meal.id}`, { name });
}

async function saveEntry(entry, amountInput, unit) {
    const quantity = parseAmount(amountInput.value);
    if (quantity == null) return amountInput.classList.add("invalid");
    state.editingEntry = null;
    const { unit: unitName, food_piece_id } = splitUnit(unit, entry);
    await change("PATCH", `/api/entries/${entry.id}`, { quantity, unit: unitName, food_piece_id });
}

function tickMeal(meal, on) {
    toggleInSet(state.tickedMeals, meal.id, on);
    meal.entries.forEach((entry) => toggleInSet(state.tickedEntries, entry.id, on));
    renderJournal();
}

function tickEntry(entry, meal, on) {
    toggleInSet(state.tickedEntries, entry.id, on);
    if (!on) state.tickedMeals.delete(meal.id);
    renderJournal();
}

// Ticked meals, and ticked foods that aren't part of a ticked meal.
function selection() {
    const meals = state.day.meals.filter((m) => state.tickedMeals.has(m.id));
    const entries = state.day.meals
        .filter((m) => !state.tickedMeals.has(m.id))
        .flatMap((m) => m.entries.filter((e) => state.tickedEntries.has(e.id)));
    return { meals, entries };
}

function clearTicks() {
    state.tickedMeals.clear();
    state.tickedEntries.clear();
}

// Copied foods (also the foods of copied meals) are kept in the browser tab, so they can be pasted into another day.
function copy(meals, entries) {
    const copyOf = (e) => ({ food_item_id: e.food_item_id, quantity: e.quantity, unit: e.unit, food_piece_id: e.piece?.id ?? null });
    sessionStorage.setItem(COPY_KEY, JSON.stringify([...meals.flatMap((m) => m.entries), ...entries].map(copyOf)));
    clearTicks();
    renderJournal();
    showMessage(t("Copied"));
}

async function paste(meal) {
    const entries = JSON.parse(sessionStorage.getItem(COPY_KEY));
    await change("POST", "/api/journal/paste", { journal_meal_id: meal.id, entries });
}

async function remove(meals, entries) {
    if (meals.some((m) => m.entries.length)) {
        const question = meals.length === 1
            ? t("Remove {name} and its foods?", { name: meals[0].name.toUpperCase() })
            : t("Remove the selected meals and their foods?");
        if (!confirm(question)) return;
    }
    clearTicks();
    await change("POST", "/api/journal/remove", { meal_ids: meals.map((m) => m.id), entry_ids: entries.map((e) => e.id) });
}

// The composer page reads the ingredients from sessionStorage ("composerDraft").
async function createCustomMeal(entries) {
    try {
        const draft = await api("POST", "/api/composer-draft", { entry_ids: entries.map((e) => e.id) });
        sessionStorage.setItem("composerDraft", JSON.stringify(draft));
        location.href = "/compose-meal";
    } catch (error) {
        showMessage(error.message);
    }
}

function mealMenu(meal, anchor) {
    openMenu(anchor, [
        [t("Copy"), () => copy([meal], [])],
        [t("Paste"), () => paste(meal), !sessionStorage.getItem(COPY_KEY)],
        [t("Create custom meal"), () => createCustomMeal(meal.entries)],
        [t("Rename"), () => {
            cancelEditing(false);
            state.renamingMeal = meal.id;
            renderJournal();
        }],
        [t("Remove"), () => remove([meal], [])],
    ]);
}

// ---------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------

// Drag a Tile onto a meal (or one of its foods), or below the meals (a new meal); on a day without meals, anywhere in the journal.
// Drag a meal line to reorder the meals; drag a food line to reorder the foods or move it to another meal.
let dragged = null; // the journal line being dragged: { type: "meal" | "entry", id }; null for a Tile

$("results").addEventListener("dragstart", () => (dragged = null)); // a Tile (search.js puts its id in the data)

function startLineDrag(event, type, id) {
    dragged = { type, id };
    event.dataTransfer.setData("text/plain", ""); // Firefox starts a drag only with some data
    event.dataTransfer.effectAllowed = "move";
    closeInfo();
    closeMenu();
}

// Where a Tile would be dropped: mealId null = a new meal ("MEAL" + number). null = can't drop here.
function tileDrop(event) {
    const block = event.target.closest(".mealBlock");
    if (block) return { mealId: Number(block.dataset.mealId), el: block, mark: "dropTarget" };
    if (!state.day) return null;
    const lastBlock = [...document.querySelectorAll(".mealBlock")].at(-1);
    return !lastBlock || event.clientY > lastBlock.getBoundingClientRect().bottom
        ? { mealId: null, el: $("journal"), mark: "dropTarget" }
        : null;
}

// Where a journal line would be dropped: the day's new order, [{id, entry_ids}]. null = can't drop here.
// Over a food line it goes above or below it, over the rest of a meal to the end of that meal.
// A food dropped below the last meal goes into a new meal (id null).
function lineDrop(event) {
    const block = event.target.closest(".mealBlock");
    const blockId = Number(block?.dataset.mealId);
    const below = (el) => event.clientY > el.getBoundingClientRect().top + el.offsetHeight / 2;
    let meals = state.day.meals.map((m) => ({ id: m.id, entry_ids: m.entries.map((e) => e.id) }));

    if (dragged.type === "meal") {
        if (!block || blockId === dragged.id) return null;
        const moved = meals.find((m) => m.id === dragged.id);
        meals = meals.filter((m) => m !== moved);
        meals.splice(meals.findIndex((m) => m.id === blockId) + (below(block) ? 1 : 0), 0, moved);
        return { meals, el: block, mark: below(block) ? "dropBelow" : "dropAbove" };
    }

    const line = event.target.closest(".foodLine");
    if (line && Number(line.dataset.entryId) === dragged.id) return null;
    const lastBlock = [...document.querySelectorAll(".mealBlock")].at(-1);
    if (!block && event.clientY < lastBlock.getBoundingClientRect().bottom) return null;
    meals.forEach((m) => (m.entry_ids = m.entry_ids.filter((id) => id !== dragged.id)));
    if (!block) {
        meals.push({ id: null, entry_ids: [dragged.id] });
        return { meals, el: $("journal"), mark: "dropTarget" };
    }
    const entryIds = meals.find((m) => m.id === blockId).entry_ids;
    if (!line) {
        entryIds.push(dragged.id);
        return { meals, el: block, mark: "dropTarget" };
    }
    entryIds.splice(entryIds.indexOf(Number(line.dataset.entryId)) + (below(line) ? 1 : 0), 0, dragged.id);
    return { meals, el: line, mark: below(line) ? "dropBelow" : "dropAbove" };
}

function markDrop(drop) {
    document.querySelectorAll(".dropTarget, .dropAbove, .dropBelow")
        .forEach((el) => el.classList.remove("dropTarget", "dropAbove", "dropBelow"));
    drop?.el.classList.add(drop.mark);
}

$("journal").addEventListener("dragover", (event) => {
    const drop = dragged ? lineDrop(event) : tileDrop(event);
    markDrop(drop);
    if (!drop) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = dragged ? "move" : "copy";
});

$("journal").addEventListener("dragleave", (event) => {
    if (!$("journal").contains(event.relatedTarget)) markDrop(null);
});

$("journal").addEventListener("drop", (event) => {
    const drop = dragged ? lineDrop(event) : tileDrop(event);
    markDrop(null);
    if (!drop) return;
    event.preventDefault();
    if (dragged) {
        dragged = null;
        return change("POST", "/api/journal/order", { date: isoDate(state.date), meals: drop.meals });
    }
    const item = tileItem(Number(event.dataTransfer.getData("text/plain")));
    if (!item) return;
    const unit = defaultUnit(item);
    addFood(item, drop.mealId, defaultQuantity(unit), unit);
});

document.addEventListener("dragend", () => {
    dragged = null;
    markDrop(null);
});

$("previousDay").addEventListener("click", () => moveDate(-1));
$("nextDay").addEventListener("click", () => moveDate(1));

$("microsToggle").addEventListener("click", () => {
    $("micros").hidden = !$("micros").hidden;
    $("microsToggle").textContent = $("micros").hidden ? "▼" : "▲";
});

$("journalAction").classList.add("menuAnchor");
$("journalAction").addEventListener("click", (event) => {
    if (state.tickedMeals.size || state.tickedEntries.size) {
        const ticked = state.day.meals.flatMap((m) => m.entries.filter((e) => state.tickedEntries.has(e.id)));
        // One ticked custom meal of the user's: edit it instead.
        const editId = ticked.length === 1 ? ticked[0].edit_meal_id : null;
        openMenu(event.currentTarget, [
            [t("Copy"), () => { const s = selection(); copy(s.meals, s.entries); }],
            editId
                ? [t("Edit custom meal"), () => (location.href = `/compose-meal?meal=${editId}`)]
                : [t("Create custom meal"), () => createCustomMeal(ticked)],
            [t("Remove"), () => { const s = selection(); remove(s.meals, s.entries); }],
        ]);
    } else {
        cancelEditing(false);
        state.addingMeal = true;
        renderJournal();
    }
});

// Clicking elsewhere closes pop-ups and cancels editing.
document.addEventListener("click", (event) => {
    const target = event.target;
    if (!document.contains(target)) return; // the click re-rendered what it was on
    if (menu && !menu.contains(target) && !target.closest(".menuAnchor")) closeMenu();
    if (!target.closest("#selectWindow, .selectButton")) closeSelectWindow();
    if (!target.closest("#ingredientsWindow, .ingredientsButton")) closeIngredientsWindow();
    if (isEditing() && !target.closest(".editing, #journalAction")) cancelEditing();
});

document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    closeMenu();
    closeSelectWindow();
    closeIngredientsWindow();
});

$("dateLabel").textContent = dateLabel(state.date);
if (CONFIG.message) showMessage(CONFIG.message); // e.g. "Meal not found" from the composer
loadDay();
initSearch({
    onSelect: openSelectWindow,
    hidePopups: closeSelectWindow,
    onFavorite: loadDay, // hearts on expanded journal foods
    opensInfo,
});
