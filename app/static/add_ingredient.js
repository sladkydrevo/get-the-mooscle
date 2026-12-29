// Add ingredient page (docs/pages/ADD-INGREDIENT.md). The ingredient is saved with
// POST /api/ingredients (add_ingredient.py), then the form is cleared for the next one.
// With ?ingredient=<id> the page edits that ingredient (CONFIG.ingredient) and stays on it after saving.

import { $, h, api, suggestBrands, showMessage, t, NUTRIENTS, CONFIG } from "./common.js";
import { HEART_PATH, HEART_VIEWBOX } from "./hearts.js";

const HEART_CODES = ["protein_g", "carbohydrates_g", "fat_g", "fibre_g"]; // typed into the small hearts
const MAX_VALUE = 999999.999;

const state = {
    id: CONFIG.ingredient?.id ?? null, // null for a new ingredient
    isPublic: false,
    isFavorite: false,
    energy: "kcal", // which energy field the big heart shows: kcal or kj
    checked: false, // Save was tried: from then on, every change checks the whole form again
    dirty: false,
    saving: false,
};

const field = (code) => document.querySelector(`[data-code="${code}"]`);
const number = (input) => Number(input.value.trim().replace(",", "."));

// ---------------------------------------------------------------------------
// The value fields: energy and four macros inside hearts, the rest in a grid
// ---------------------------------------------------------------------------

function valueInput(code, className, placeholder = "–") {
    return h("input", { className, dataset: { code }, inputmode: "decimal", placeholder });
}

function heart(big, label, ...inputs) {
    const shape = h("div", { className: "heartShape" }, inputs);
    shape.insertAdjacentHTML("afterbegin", `<svg viewBox="${HEART_VIEWBOX}">
        <path class="heartInside" d="${HEART_PATH}"/>
        <path class="heartTrack" d="${HEART_PATH}"/>
    </svg>`);
    return h("div", { className: `heart heartInput${big ? " big" : ""}` }, shape, label);
}

function renderValueFields() {
    const energySwitch = h("div", { id: "energySwitch" }, ["kcal", "kj"].map((code) =>
        h("button", {
            type: "button",
            className: "iconButton",
            dataset: { unit: code },
            onclick: () => {
                state.energy = code;
                renderEnergy();
                field(code).focus();
            },
        }, NUTRIENTS[code].unit)));
    $("valueHearts").replaceChildren(
        heart(true, energySwitch, valueInput("kcal", "heartField", "kcal"), valueInput("kj", "heartField", "kJ")),
        h("div", { className: "smallHearts" }, HEART_CODES.map((code) =>
            heart(false, h("p", { className: "heartLabel" }, `${NUTRIENTS[code].label} (${NUTRIENTS[code].unit})`),
                valueInput(code, "heartField")))));
    $("valueFields").replaceChildren(...CONFIG.nutrients
        .filter((n) => !["kcal", "kj", ...HEART_CODES].includes(n.code))
        .map((n) => h("label", { className: "valueField" },
            h("span", {}, n.label),
            valueInput(n.code, "amountInput"),
            h("span", { className: "unit" }, n.unit))));
}

function renderEnergy() {
    for (const code of ["kcal", "kj"]) field(code).hidden = state.energy !== code;
    for (const button of $("energySwitch").children) button.classList.toggle("on", button.dataset.unit === state.energy);
}

// ---------------------------------------------------------------------------
// Pieces: e.g. "big piece" 60 g. Values "per 1st piece" are per the first one.
// ---------------------------------------------------------------------------

function pieceRow(piece = { id: null, name: "", size: "" }) {
    const row = h("div", { className: "pieceRow", dataset: { id: piece.id ?? "" } },
        h("input", { className: "amountInput pieceName", value: piece.name, placeholder: t("piece"), maxlength: 40 }),
        h("input", { className: "amountInput pieceSize", value: piece.size, inputmode: "decimal", placeholder: t("size") }),
        h("span", { className: "unit" }),
        h("button", {
            type: "button",
            className: "iconButton",
            title: t("Remove piece"),
            onclick: () => {
                row.remove();
                state.dirty = true;
                renderPieces();
                if (state.checked) check();
            },
        }, "✕"),
        h("span", { className: "pieceHint" }));
    return row;
}

// A row counts when its name or size is filled in.
const pieceRows = () => [...$("pieceRows").children].filter((row) =>
    row.querySelector(".pieceName").value.trim() || row.querySelector(".pieceSize").value.trim());

function renderPieces() {
    for (const unit of document.querySelectorAll(".pieceRow .unit")) unit.textContent = $("pieceUnit").value;
    const first = pieceRows()[0];
    for (const hint of document.querySelectorAll(".pieceHint")) {
        hint.textContent = $("basis").value === "piece" && hint.parentElement === first ? t("← the values are for this piece") : "";
    }
}

// ---------------------------------------------------------------------------
// The other parts of the form
// ---------------------------------------------------------------------------

// Values per 100 g or 100 ml fix the pieces' unit (the database stores them in the same unit).
function renderBasis() {
    const basis = $("basis").value;
    if (basis !== "piece") $("pieceUnit").value = basis === "100ml" ? "ml" : "g";
    $("pieceUnit").disabled = basis !== "piece";
    renderPieces();
}

const tickedAllergens = () => [...$("allergenList").querySelectorAll("input:checked")];

function renderAllergens() {
    const names = tickedAllergens().map((box) => box.parentElement.textContent.trim()).join(", ");
    $("allergenButton").textContent = names || "–";
    $("allergenButton").title = names;
}

function renderToggles() {
    $("publicButton").classList.toggle("on", state.isPublic);
    $("favoriteButton").classList.toggle("on", state.isFavorite);
}

function render() {
    renderEnergy();
    renderBasis();
    renderAllergens();
    renderToggles();
}

// ---------------------------------------------------------------------------
// Checking and saving
// ---------------------------------------------------------------------------

const decimalsOf = (input) => (input.matches(".pieceSize") || ["kcal", "kj"].includes(input.dataset.code) ? 2 : 3);

// Empty, or a number from 0 to 999999.999 with at most 3 decimals (2 for kcal, kJ and piece sizes).
// A piece size, when filled in, must be more than 0.
function fieldOk(input) {
    const text = input.value.trim().replace(",", ".");
    if (text === "") return true;
    const ok = new RegExp(`^\\d+(\\.\\d{1,${decimalsOf(input)}})?$`).test(text) && Number(text) <= MAX_VALUE;
    return ok && (!input.matches(".pieceSize") || Number(text) > 0);
}

// The macros can't weigh more than the amount the values are for: null when that isn't in grams
// (100 ml of a liquid can weigh more than 100 g).
function macroLimit() {
    if ($("basis").value === "100g") return 100;
    const size = pieceRows()[0]?.querySelector(".pieceSize");
    if ($("basis").value === "piece" && $("pieceUnit").value === "g" && size?.value.trim() && fieldOk(size)) {
        return number(size);
    }
    return null;
}

// Marks the fields that stop saving in red; returns the first problem, or null.
function check() {
    const form = $("ingredientForm");
    form.querySelectorAll(".invalid").forEach((el) => el.classList.remove("invalid"));
    let problem = null;
    const fail = (message, ...inputs) => {
        inputs.forEach((input) => input.classList.add("invalid"));
        problem ??= message;
    };
    const name = $("ingredientName");
    if (!name.value.trim()) fail(t("Fill in the name"), name);
    for (const input of form.querySelectorAll("[data-code]")) {
        const n = NUTRIENTS[input.dataset.code];
        if (!fieldOk(input)) {
            fail(t("{label} ({unit}): a number from 0 to 999999.999, at most {n} decimals", { label: n.label, unit: n.unit, n: decimalsOf(input) }), input);
        }
    }
    if (!field("kcal").value.trim() && !field("kj").value.trim()) fail(t("Fill in kcal or kJ"), field("kcal"), field("kj"));
    for (const row of pieceRows()) {
        const size = row.querySelector(".pieceSize");
        if (!size.value.trim()) fail(t("Fill in the piece's size"), size);
        else if (!fieldOk(size)) fail(t("Piece size: a number greater than 0, at most 2 decimals"), size);
    }
    if ($("basis").value === "piece" && !pieceRows().length) fail(t("Add a piece: the values are per the first piece"), $("addPiece"));
    const limit = macroLimit();
    const macros = HEART_CODES.map(field);
    if (limit != null && macros.every(fieldOk) && macros.reduce((sum, input) => sum + (number(input) || 0), 0) > limit) {
        fail(t("Protein + carbs + fats + fibre can't be more than {limit} g", { limit }), ...macros);
    }
    return problem;
}

async function save() {
    if (state.saving) return; // a quick second click doesn't save it twice
    state.checked = true;
    const problem = check();
    if (problem) return showMessage(problem);
    state.saving = true;
    try {
        const { id } = await api("POST", "/api/ingredients", {
            id: state.id,
            name: $("ingredientName").value,
            meal_type: $("foodType").value || null,
            brand: $("brand").value,
            vegetarian_status: $("diet").value,
            basis: $("basis").value,
            piece_unit: $("pieceUnit").value,
            pieces: pieceRows().map((row) => ({
                id: row.dataset.id ? Number(row.dataset.id) : null,
                name: row.querySelector(".pieceName").value,
                size: row.querySelector(".pieceSize").value,
            })),
            values: Object.fromEntries([...document.querySelectorAll("[data-code]")].map((i) => [i.dataset.code, i.value])),
            allergen_ids: tickedAllergens().map((box) => Number(box.value)),
            is_public: state.isPublic,
            is_favorite: state.isFavorite,
            info: $("info").value,
        });
        if (state.id) {
            // Edited: shown again as saved (per 100 g / 100 ml, the pieces with their ids)
            state.dirty = false;
            location.replace(`/add-ingredient?ingredient=${id}&saved=1`);
            return;
        }
        showMessage(t("{name} saved", { name: $("ingredientName").value.trim() }));
        clearForm();
    } catch (error) {
        showMessage(error.message);
    } finally {
        state.saving = false;
    }
}

// Ready for the next ingredient.
function clearForm() {
    $("ingredientForm").reset();
    $("pieceRows").replaceChildren(pieceRow());
    Object.assign(state, { isPublic: false, isFavorite: false, energy: "kcal", checked: false, dirty: false });
    render();
    $("ingredientName").focus();
}

// The ingredient being edited, into the form.
function loadIngredient(ingredient) {
    Object.assign(state, { isPublic: ingredient.is_public, isFavorite: ingredient.is_favorite });
    $("ingredientName").value = ingredient.name;
    $("foodType").value = ingredient.meal_type ?? "";
    $("brand").value = ingredient.brand ?? "";
    $("diet").value = ingredient.vegetarian_status;
    $("basis").value = ingredient.basis;
    $("info").value = ingredient.info ?? "";
    for (const [code, value] of Object.entries(ingredient.values)) field(code).value = value;
    for (const box of $("allergenList").querySelectorAll("input")) box.checked = ingredient.allergen_ids.includes(Number(box.value));
    $("pieceRows").replaceChildren(...ingredient.pieces.map(pieceRow), pieceRow());
    // Open Food Facts and the app's own foods are always public.
    $("publicButton").disabled = ingredient.always_public;
}

// ---------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------

$("ingredientForm").addEventListener("input", (event) => {
    const input = event.target;
    state.dirty = true;
    if (input.id === "basis" || input.id === "pieceUnit") renderBasis();
    if (input.matches(".pieceName, .pieceSize")) renderPieces();
    if (input.type === "checkbox") renderAllergens();
    // Before the first Save only the typed field is checked; after it, the whole form, so the red follows the changes.
    if (state.checked) check();
    else if (input.matches("[data-code], .pieceSize")) input.classList.toggle("invalid", !fieldOk(input));
});

$("ingredientForm").addEventListener("submit", (event) => event.preventDefault()); // Enter doesn't send the form

suggestBrands($("brand"), $("brandList"));

$("addPiece").addEventListener("click", () => {
    $("pieceRows").append(pieceRow());
    renderPieces();
    $("pieceRows").lastChild.querySelector("input").focus();
});

$("publicButton").addEventListener("click", () => {
    state.isPublic = !state.isPublic;
    state.dirty = true;
    renderToggles();
});

$("favoriteButton").addEventListener("click", () => {
    state.isFavorite = !state.isFavorite;
    state.dirty = true;
    renderToggles();
});

$("saveButton").addEventListener("click", save);

$("allergenButton").addEventListener("click", () => ($("allergenList").hidden = !$("allergenList").hidden));

document.addEventListener("click", (event) => {
    if (!event.target.closest("#allergenPicker")) $("allergenList").hidden = true;
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") $("allergenList").hidden = true;
});

// Leaving the page with unsaved changes asks first.
addEventListener("beforeunload", (event) => {
    if (state.dirty) event.preventDefault();
});

renderValueFields();
$("pieceRows").append(pieceRow());
if (CONFIG.ingredient) loadIngredient(CONFIG.ingredient);
if (new URLSearchParams(location.search).has("saved")) {
    showMessage(t("Saved"));
    history.replaceState(null, "", location.href.replace("&saved=1", "")); // a reload doesn't say it again
}
render();
