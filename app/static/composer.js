// Compose meal page (docs/pages/COMPOSER.md). The meal is edited here and saved
// as a whole with POST /api/meals (composer.py).

import {
    $, h, api, parseAmount, baseUnit, defaultQuantity, unitSelect, unitKey, splitUnit, sumNutrients, showMessage, suggestBrands,
    t, CONFIG,
} from "./common.js";
import { initSearch, tileItem, toggleInfo, closeInfo, SHORT_LABELS } from "./search.js";
import { renderHearts, renderMicros } from "./hearts.js";

const DRAFT_KEY = "composerDraft"; // ingredients from Home's "Create custom meal"

const state = {
    id: null, // null until a new meal is saved
    // {food: GET /api/foods/<id>, quantity: text as typed, unit: a unit select's value (unitKey),
    //  overrides: {code: value per 100 g/ml}}
    ingredients: [],
    isPublic: false,
    isFavorite: false,
    // A saved meal's values of one portion and its allergens: shown while it has no ingredients,
    // because saving without ingredients keeps them.
    portionValues: null,
    mealAllergens: [],
    wholeMeal: false, // the hearts show one portion or the whole meal
    dirty: false,
    saving: false,
};

// ---------------------------------------------------------------------------
// Values: hearts, micros, allergens
// ---------------------------------------------------------------------------

// An ingredient's amount in grams (ml counted as g); an invalid amount counts as 0.
function ingredientGrams(ingredient) {
    const amount = parseAmount(ingredient.quantity) ?? 0;
    const { piece } = splitUnit(ingredient.unit, ingredient.food);
    return piece ? amount * piece.size : amount;
}

// An ingredient's nutrients for its amount.
function ingredientNutrients(ingredient) {
    const grams = ingredientGrams(ingredient);
    const nutrients = {};
    for (const { code } of CONFIG.nutrients) {
        const value = ingredient.overrides[code] ?? ingredient.food.nutrients[code];
        nutrients[code] = value == null ? null : (value * grams) / 100;
    }
    return { nutrients };
}

const scaled = (totals, factor) =>
    Object.fromEntries(Object.entries(totals).map(([code, total]) => [code, { ...total, value: total.value * factor }]));

function renderValues() {
    const portions = parseAmount($("portions").value) ?? 1;
    const onePortion = state.ingredients.length || !state.portionValues
        ? scaled(sumNutrients(state.ingredients.map(ingredientNutrients)), 1 / portions)
        : Object.fromEntries(Object.entries(state.portionValues).map(([code, v]) => [code, { value: v ?? 0, unknown: v == null }]));
    const shown = state.wholeMeal ? scaled(onePortion, portions) : onePortion;
    renderHearts(shown, null, CONFIG.extra_heart); // only the values: no targets here
    renderMicros(shown, null);
    $("valuesToggle").textContent = t(state.wholeMeal ? "whole meal" : "1 portion");
    // The weight of what's shown; unknown for a meal without ingredients.
    const grams = state.ingredients.reduce((sum, i) => sum + ingredientGrams(i), 0) / (state.wholeMeal ? 1 : portions);
    $("mealWeight").textContent = state.ingredients.length ? `${Math.round(grams)} g` : "";
}

// The ingredients' allergens; "contains" wins over "may contain".
function renderAllergens() {
    const presence = new Map();
    const allergens = state.ingredients.length ? state.ingredients.flatMap((i) => i.food.allergens) : state.mealAllergens;
    for (const a of allergens) {
        if (presence.get(a.name) !== "contains") presence.set(a.name, a.presence);
    }
    $("allergens").textContent = [...presence]
        .map(([name, p]) => (p === "contains" ? name : t("{name} (may contain)", { name })))
        .join(", ") || "–";
}

// Any change of the meal: it's unsaved now, and the values are shown again.
function changed() {
    state.dirty = true;
    renderValues();
}

// ---------------------------------------------------------------------------
// Ingredient table
// ---------------------------------------------------------------------------

function renderIngredients() {
    $("ingredientRows").replaceChildren(...state.ingredients.map(ingredientRow));
    $("noIngredients").textContent = state.ingredients.length
        ? ""
        : state.portionValues
            ? t("No ingredients – the meal keeps its saved values")
            : t("Add ingredients with SELECT, or drag a Tile here");
    renderAllergens();
}

function ingredientRow(ingredient, index) {
    const quantity = h("input", {
        className: `amountInput${parseAmount(ingredient.quantity) == null ? " invalid" : ""}`,
        inputmode: "decimal",
        value: ingredient.quantity,
        oninput: (event) => {
            ingredient.quantity = event.target.value;
            event.target.classList.toggle("invalid", parseAmount(ingredient.quantity) == null);
            changed();
        },
    });
    const unit = unitSelect(ingredient.food, ingredient.unit);
    unit.addEventListener("change", () => {
        ingredient.unit = unit.value;
        ingredient.quantity = String(defaultQuantity(unit.value)); // like in the journal: 1 piece or portion, 100 g or ml
        quantity.value = ingredient.quantity;
        quantity.classList.remove("invalid");
        changed();
    });
    return h("tr", { onclick: (event) => opensInfo(event.target) && showInfo(ingredient, index, event.currentTarget) },
        h("td", { className: "ingredientName", title: ingredient.food.name }, ingredient.food.name),
        h("td", {}, quantity),
        h("td", {}, unit),
        h("td", {}, h("div", { className: "rowButtons" },
            h("button", {
                className: `iconButton overrideButton${Object.keys(ingredient.overrides).length ? " on" : ""}`,
                title: t("Change its values for this meal"),
                onclick: (event) => toggleOverrides(ingredient, event.currentTarget),
            }, "✎"),
            h("button", {
                className: "iconButton",
                title: t("Remove"),
                onclick: () => {
                    state.ingredients.splice(index, 1);
                    closeOverrides();
                    renderIngredients();
                    changed();
                },
            }, "✕"))));
}

// A click on an ingredient row (not on its fields or buttons) opens the Food info window,
// with the values of its amount in the meal (without the overrides).
const opensInfo = (target) => target.closest("#ingredientRows tr") && !target.closest("button, input, select");

function showInfo(ingredient, index, row) {
    const quantity = parseAmount(ingredient.quantity);
    const { unit, piece } = splitUnit(ingredient.unit, ingredient.food);
    const amount = quantity == null ? null : { quantity, unit, piece }; // a wrong Qty: per 100 g/ml, like a Tile
    toggleInfo({ id: ingredient.food.id, key: `ingredient${index}`, amount }, row);
}

async function addIngredient(item) {
    closeInfo();
    try {
        const food = await api("GET", `/api/foods/${item.id}`);
        state.ingredients.push({ food, quantity: "100", unit: baseUnit(food), overrides: {} });
        renderIngredients();
        changed();
    } catch (error) {
        showMessage(error.message);
    }
}

// ---------------------------------------------------------------------------
// Overrides: an ingredient's values for this meal only, per 100 g / 100 ml of it
// ---------------------------------------------------------------------------

let overridesOf = null; // the ingredient whose overrides are open

function toggleOverrides(ingredient, button) {
    if (overridesOf === ingredient) return closeOverrides();
    overridesOf = ingredient;
    const box = $("overrideWindow");
    box.replaceChildren(
        h("div", { className: "infoHeader" },
            h("h3", {}, ingredient.food.name),
            h("button", { className: "iconButton", title: t("Close"), onclick: closeOverrides }, "✕")),
        h("p", { className: "overrideHint" },
            t("Values per 100 {unit}, for this meal only. Empty = the ingredient's own value.", { unit: baseUnit(ingredient.food) })),
        h("div", { className: "nutrientGrid" }, CONFIG.nutrients.map((n) => overrideField(ingredient, n))));
    box.hidden = false;
    box.scrollTop = 0;
    const r = button.getBoundingClientRect();
    box.style.left = `${Math.max(10, r.left - box.offsetWidth - 10)}px`;
    box.style.top = `${Math.max(10, Math.min(r.top - 20, innerHeight - box.offsetHeight - 10))}px`;
}

function closeOverrides() {
    overridesOf = null;
    $("overrideWindow").hidden = true;
}

function overrideField(ingredient, n) {
    const own = ingredient.food.nutrients[n.code];
    const input = h("input", {
        className: `amountInput${ingredient.overrides[n.code] != null ? " overridden" : ""}`,
        inputmode: "decimal",
        value: ingredient.overrides[n.code] ?? "",
        placeholder: own == null ? "–" : String(Number(own.toFixed(3))),
        oninput: (event) => {
            const text = event.target.value.trim();
            const value = Number(text.replace(",", "."));
            const valid = text === "" || (Number.isFinite(value) && value >= 0 && value < 1e6);
            event.target.classList.toggle("invalid", !valid);
            if (!valid) return;
            if (text === "") delete ingredient.overrides[n.code];
            else ingredient.overrides[n.code] = value;
            event.target.classList.toggle("overridden", text !== "");
            renderIngredients(); // the pencil shows that the ingredient has overrides
            changed();
        },
    });
    const label = SHORT_LABELS[n.code] ? t(SHORT_LABELS[n.code]) : n.label;
    return h("div", { className: "nutrientRow" }, h("span", {}, label), h("span", {}, input, h("span", { className: "overrideUnit" }, n.unit)));
}

// ---------------------------------------------------------------------------
// Recipe steps: drag a step's number to move it
// ---------------------------------------------------------------------------

let draggedStep = null;

function stepRow(text) {
    const row = h("li", { className: "step" },
        h("span", {
            className: "stepNumber",
            draggable: "true",
            title: t("Drag to move the step"),
            ondragstart: (event) => {
                draggedStep = row;
                event.dataTransfer.setData("text/plain", ""); // Firefox starts a drag only with some data
                event.dataTransfer.effectAllowed = "move";
            },
        }),
        h("input", { className: "stepInput", value: text, placeholder: t("Step...") }),
        h("button", {
            className: "iconButton",
            title: t("Remove step"),
            onclick: () => {
                row.remove();
                numberSteps();
                changed();
            },
        }, "✕"));
    return row;
}

function numberSteps() {
    [...$("steps").children].forEach((row, i) => (row.firstChild.textContent = `${i + 1}.`));
}

$("steps").addEventListener("dragover", (event) => {
    const row = event.target.closest(".step");
    if (!draggedStep || !row) return;
    event.preventDefault();
    if (row === draggedStep) return;
    const below = event.clientY > row.getBoundingClientRect().top + row.offsetHeight / 2;
    if (below) row.after(draggedStep);
    else row.before(draggedStep);
    numberSteps();
});

$("steps").addEventListener("drop", (event) => event.preventDefault());

$("addStep").addEventListener("click", () => {
    $("steps").append(stepRow(""));
    numberSteps();
    $("steps").lastChild.querySelector("input").focus();
});

// ---------------------------------------------------------------------------
// Saving
// ---------------------------------------------------------------------------

async function save() {
    if (state.saving) return;
    const name = $("mealName").value.trim();
    const portions = parseAmount($("portions").value);
    $("mealName").classList.toggle("invalid", !name);
    $("portions").classList.toggle("invalid", portions == null);
    if (!name || portions == null || state.ingredients.some((i) => parseAmount(i.quantity) == null)) {
        return showMessage(t("Fix the fields marked red"));
    }
    state.saving = true;
    try {
        const { id } = await api("POST", "/api/meals", {
            id: state.id,
            name,
            portions,
            meal_type: $("mealType").value || null,
            brand: $("brand").value,
            vegetarian_status: $("diet").value,
            is_public: state.isPublic,
            is_favorite: state.isFavorite,
            recipe_steps: [...document.querySelectorAll(".stepInput")].map((input) => input.value),
            info: $("info").value,
            ingredients: state.ingredients.map((i) => {
                const { unit, food_piece_id } = splitUnit(i.unit, i.food);
                return { food_item_id: i.food.id, quantity: parseAmount(i.quantity), unit, food_piece_id, overrides: i.overrides };
            }),
        });
        state.id = id;
        state.dirty = false;
        renderToggles();
        history.replaceState(null, "", `/compose-meal?meal=${id}`); // a reload opens the saved meal
        showMessage(t("Saved"));
    } catch (error) {
        showMessage(error.message);
    } finally {
        state.saving = false;
    }
}

// Hides the saved meal from search (journal days keep it) and goes to Home, which shows "Meal deleted".
async function deleteMeal() {
    if (!confirm(t("Delete this meal? Days where it's already in the journal keep it."))) return;
    try {
        await api("DELETE", `/api/meals/${state.id}`);
        state.dirty = false; // no "unsaved changes" question when leaving
        location.assign("/home");
    } catch (error) {
        showMessage(error.message);
    }
}

// ---------------------------------------------------------------------------
// Loading
// ---------------------------------------------------------------------------

function loadMeal(meal) {
    state.id = meal.id;
    state.isPublic = meal.is_public;
    state.isFavorite = meal.is_favorite;
    state.portionValues = meal.portion_values;
    state.mealAllergens = meal.allergens;
    state.ingredients = meal.ingredients.map((i) => ({
        food: i.food, quantity: String(Number(i.quantity.toFixed(3))), unit: unitKey(i.unit, i.food_piece_id), overrides: i.overrides,
    }));
    $("mealName").value = meal.name;
    $("portions").value = meal.portions;
    $("mealType").value = meal.meal_type ?? "";
    $("brand").value = meal.brand ?? "";
    $("diet").value = meal.vegetarian_status;
    $("info").value = meal.info ?? "";
    $("steps").append(...meal.recipe_steps.map(stepRow));
}

// The ingredients of Home's "Create custom meal", for a new meal.
async function loadDraft() {
    const draft = JSON.parse(sessionStorage.getItem(DRAFT_KEY));
    sessionStorage.removeItem(DRAFT_KEY);
    if (!draft) return;
    try {
        const foods = await Promise.all(draft.ingredients.map((d) => api("GET", `/api/foods/${d.food_item_id}`)));
        state.ingredients = draft.ingredients.map((d, i) => ({
            food: foods[i], quantity: String(d.quantity), unit: unitKey(d.unit, d.food_piece_id), overrides: {},
        }));
        renderIngredients();
        changed();
        const skipped = draft.skipped;
        if (skipped.length === 1) showMessage(t("{name} has no saved ingredients: open it in the composer to add them", { name: skipped[0] }));
        if (skipped.length > 1) showMessage(t("{names} have no saved ingredients: open them in the composer to add them", { names: skipped.join(", ") }));
    } catch (error) {
        showMessage(error.message);
    }
}

function renderToggles() {
    $("publicButton").classList.toggle("on", state.isPublic);
    $("favoriteButton").classList.toggle("on", state.isFavorite);
    $("deleteButton").hidden = state.id == null; // only a saved meal can be deleted
}

// ---------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------

$("mealForm").addEventListener("input", changed);
$("mealForm").addEventListener("change", (event) => {
    if (event.target.matches("select")) changed();
});

suggestBrands($("brand"), $("brandList"));

$("publicButton").addEventListener("click", () => {
    state.isPublic = !state.isPublic;
    renderToggles();
    changed();
});

$("favoriteButton").addEventListener("click", () => {
    state.isFavorite = !state.isFavorite;
    renderToggles();
    changed();
});

$("saveButton").addEventListener("click", save);
$("deleteButton").addEventListener("click", deleteMeal);

$("valuesToggle").addEventListener("click", () => {
    state.wholeMeal = !state.wholeMeal;
    renderValues();
});

// A Tile dropped anywhere on the meal adds it as an ingredient.
$("mealForm").addEventListener("dragover", (event) => {
    if (draggedStep) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    $("mealForm").classList.add("dropTarget");
});

$("mealForm").addEventListener("dragleave", (event) => {
    if (!$("mealForm").contains(event.relatedTarget)) $("mealForm").classList.remove("dropTarget");
});

$("mealForm").addEventListener("drop", (event) => {
    $("mealForm").classList.remove("dropTarget");
    if (draggedStep) return;
    event.preventDefault();
    const item = tileItem(Number(event.dataTransfer.getData("text/plain")));
    if (item) addIngredient(item);
});

document.addEventListener("dragend", () => {
    if (draggedStep) changed();
    draggedStep = null;
    $("mealForm").classList.remove("dropTarget");
});

document.addEventListener("click", (event) => {
    const target = event.target;
    if (!document.contains(target)) return; // the click re-rendered what it was on
    if (!target.closest("#overrideWindow, .overrideButton")) closeOverrides();
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeOverrides();
});

// Leaving the page with unsaved changes asks first.
addEventListener("beforeunload", (event) => {
    if (state.dirty) event.preventDefault();
});

if (CONFIG.meal) loadMeal(CONFIG.meal);
if (!$("steps").children.length) $("steps").append(stepRow(""));
numberSteps();
renderToggles();
renderIngredients();
renderValues();
if (!CONFIG.meal) loadDraft();
$("composerLeft").append($("infoWindow")); // the Food info window can use the whole left side
initSearch({ onSelect: addIngredient, foodsOnly: true, opensInfo });
