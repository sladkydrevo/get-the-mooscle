// Settings page (docs/pages/SETTINGS.md). The default targets are calculated here from the profile,
// so they change while it's typed; POST /api/settings (settings_page.py) stores the whole page.

import { $, h, api, showMessage, t, NUTRIENTS, CONFIG } from "./common.js";

const KJ_PER_KCAL = 4.184;
const MAX_TARGET = 999999.999;
const PROTEIN_PER_KG = 1.6;
const ACTIVITY = { sedentary: 1.2, light: 1.375, moderate: 1.55, active: 1.725, very_active: 1.9 };
const SEX_OFFSET = { female: -161, male: 5, other: -78 }; // Mifflin–St Jeor; "other" is the average
// EU reference intakes (Regulation 1169/2011, Annex XIII): these per 2000 kcal, so they follow the energy target...
const PER_2000_KCAL = { fat_g: 70, saturated_fat_g: 20, carbohydrates_g: 260, sugar_g: 90 };
// ...and these fixed (vitamins and minerals: the EU nutrient reference values).
const FIXED = {
    fibre_g: 30, salt_g: 6,
    vitamin_a_ug: 800, vitamin_d_ug: 5, vitamin_e_mg: 12, vitamin_k_ug: 75, vitamin_c_mg: 80,
    vitamin_b1_mg: 1.1, vitamin_b2_mg: 1.4, vitamin_b3_mg: 16, vitamin_b5_mg: 6, vitamin_b6_mg: 1.4,
    vitamin_b7_ug: 50, vitamin_b9_ug: 200, vitamin_b12_ug: 2.5,
    calcium_mg: 800, phosphorus_mg: 700, magnesium_mg: 375, potassium_mg: 2000, iron_mg: 14,
    zinc_mg: 10, iodine_ug: 150, selenium_ug: 55, copper_mg: 1,
};
// A target's type until the user picks another: going over a minimum is fine, over the others isn't.
const EXACT = ["kcal", "fat_g", "carbohydrates_g"];
const MAXIMUM = ["saturated_fat_g", "sugar_g", "salt_g", "sodium_mg", "cholesterol_mg", "trans_fat_g", "caffeine_mg"];
const defaultType = (code) => (EXACT.includes(code) ? "exact" : MAXIMUM.includes(code) ? "maximum" : "minimum");
const TYPES = { minimum: "min", maximum: "max", exact: "exact" };

// The energy target is in kcal. Macronutrients: energy, everything in grams and cholesterol.
const TARGET_CODES = CONFIG.nutrients.map((n) => n.code).filter((code) => code !== "kj");
const MACROS = TARGET_CODES.filter((code) => code === "kcal" || code.endsWith("_g") || code === "cholesterol_mg");
const MICROS = TARGET_CODES.filter((code) => !MACROS.includes(code));

// Profile numbers: [label, lowest, highest] (the same ranges as settings_page.py).
const PROFILE = {
    age: ["Age", 1, 120], weight_kg: ["Weight", 1, 1000], height_cm: ["Height", 1, 300],
    body_fat_pct: ["Body fat", 0, 100], muscle_pct: ["Body muscle", 0, 100], bmr_kcal: ["BMR", 1, 10000],
};

const state = {
    energyUnit: "kcal", // the unit the energy target is typed in
    checked: false, // Save was tried: from then on, every change checks the whole page again
    dirty: false,
    saving: false,
};

const targetInput = (code) => $(`target-${code}`);
const energyFactor = () => (state.energyUnit === "kj" ? KJ_PER_KCAL : 1);
const shown = (value) => String(Math.round(value * 10) / 10);

// A number as typed (decimal comma or dot), or null when empty or not a number.
function parse(input) {
    const text = input.value.trim().replace(",", ".");
    return /^\d+(\.\d+)?$/.test(text) ? Number(text) : null;
}

function fieldOk(input) {
    if (input.value.trim() === "") return true;
    const [, lowest, highest] = PROFILE[input.id] ?? [null, 0, MAX_TARGET];
    const value = parse(input);
    return value != null && value >= lowest && value <= highest;
}

const profileValue = (id) => (fieldOk($(id)) ? parse($(id)) : null);

// A typed target in its stored unit (kcal for energy), or null.
function typedTarget(code) {
    const input = targetInput(code);
    const value = fieldOk(input) ? parse(input) : null;
    return value == null || code !== "kcal" ? value : value / energyFactor();
}

// ---------------------------------------------------------------------------
// The calculation
// ---------------------------------------------------------------------------

// Katch–McArdle when the body fat is known, else Mifflin–St Jeor.
function calculatedBmr() {
    const weight = profileValue("weight_kg");
    const fat = profileValue("body_fat_pct");
    if (weight == null) return null;
    if (fat != null) return 370 + 21.6 * weight * (1 - fat / 100);
    const age = profileValue("age");
    const height = profileValue("height_cm");
    const sex = $("sex").value;
    if (age == null || height == null || !sex) return null;
    return 10 * weight + 6.25 * height - 5 * age + SEX_OFFSET[sex];
}

// {code: value} of the targets that can be calculated from the profile.
function calculatedTargets() {
    const values = { ...FIXED };
    const bmr = profileValue("bmr_kcal") ?? calculatedBmr();
    const activity = ACTIVITY[$("activity_level").value];
    if (bmr != null && activity) values.kcal = Math.round(bmr * activity);
    const kcal = typedTarget("kcal") ?? values.kcal; // a typed energy target moves the macros too
    if (kcal != null) {
        for (const [code, amount] of Object.entries(PER_2000_KCAL)) values[code] = Math.round((amount * kcal) / 2000);
    }
    const weight = profileValue("weight_kg");
    if (weight != null) values.protein_g = Math.round(PROTEIN_PER_KG * weight);
    return values;
}

// The calculated values are the placeholders: an empty field uses them.
function renderCalculated() {
    const bmr = calculatedBmr();
    $("bmr_kcal").placeholder = bmr == null ? t("optional") : String(Math.round(bmr));
    const values = calculatedTargets();
    for (const code of TARGET_CODES) {
        const value = values[code];
        targetInput(code).placeholder = value == null ? "–" : shown(code === "kcal" ? value * energyFactor() : value);
    }
}

// ---------------------------------------------------------------------------
// Target rows
// ---------------------------------------------------------------------------

function targetRow(code) {
    const saved = CONFIG.targets[code];
    const input = h("input", {
        id: `target-${code}`,
        className: "amountInput",
        inputmode: "decimal",
        value: saved && !saved.is_calculated ? String(Number(saved.value.toFixed(3))) : "",
    });
    const type = h("select", { id: `type-${code}`, className: "unitSelect", title: t("Target type") },
        Object.entries(TYPES).map(([value, label]) =>
            h("option", { value, selected: value === (saved?.type ?? defaultType(code)) }, t(label))));
    const row = h("div", { className: "targetRow" },
        h("label", { for: input.id }, code === "kcal" ? t("Energy") : NUTRIENTS[code].label),
        input,
        h("span", { className: "unit", id: code === "kcal" ? "energyUnit" : null }, NUTRIENTS[code].unit),
        type);
    if (code !== "kcal") return row;
    // Energy has its own line, with the kcal / kJ switch next to it.
    return h("div", { className: "energyLine" }, row, h("div", { id: "energySwitch" }, ["kcal", "kj"].map((unit) =>
        h("button", { className: "iconButton", dataset: { unit }, onclick: () => switchEnergyUnit(unit) }, NUTRIENTS[unit].unit))));
}

// The typed energy is shown again in the other unit.
function switchEnergyUnit(unit) {
    const kcal = typedTarget("kcal");
    state.energyUnit = unit;
    if (kcal != null) targetInput("kcal").value = String(Math.round(kcal * energyFactor()));
    renderEnergySwitch();
    renderCalculated();
}

function renderEnergySwitch() {
    for (const button of $("energySwitch").children) button.classList.toggle("on", button.dataset.unit === state.energyUnit);
    $("energyUnit").textContent = NUTRIENTS[state.energyUnit].unit;
}

// ---------------------------------------------------------------------------
// Checking and saving
// ---------------------------------------------------------------------------

// Marks the fields that stop saving in red; returns the first problem, or null.
function check() {
    document.querySelectorAll("#settings .invalid").forEach((el) => el.classList.remove("invalid"));
    let problem = null;
    const fail = (message, input) => {
        input.classList.add("invalid");
        problem ??= message;
    };
    for (const id of ["nickname", "fullName"]) if (!$(id).value.trim()) fail(t("Fill in the username and name"), $(id));
    const password = $("password").value;
    if (password && password.length < 8) fail(t("The password must have at least {n} characters", { n: 8 }), $("password"));
    if (password !== $("passwordConfirm").value) fail(t("The passwords don't match"), $("passwordConfirm"));
    for (const [id, [label, lowest, highest]] of Object.entries(PROFILE)) {
        if (!fieldOk($(id))) fail(t("{label} must be a number from {lowest} to {highest}", { label: t(label), lowest, highest }), $(id));
    }
    for (const code of TARGET_CODES) {
        if (!fieldOk(targetInput(code))) fail(t("{label}: a target is a number of 0 or more", { label: NUTRIENTS[code].label }), targetInput(code));
    }
    return problem;
}

async function save() {
    if (state.saving) return;
    state.checked = true;
    const problem = check();
    if (problem) return showMessage(problem);
    const calculated = calculatedTargets();
    const targets = {};
    for (const code of TARGET_CODES) {
        const typed = typedTarget(code);
        const value = typed ?? calculated[code];
        if (value != null) targets[code] = { value, type: $(`type-${code}`).value, is_calculated: typed == null };
    }
    state.saving = true;
    try {
        await api("POST", "/api/settings", {
            nickname: $("nickname").value,
            name: $("fullName").value,
            password: $("password").value,
            password_confirm: $("passwordConfirm").value,
            ...Object.fromEntries(Object.keys(PROFILE).map((id) => [id, $(id).value])),
            sex: $("sex").value || null,
            activity_level: $("activity_level").value || null,
            extra_heart: $("extraHeart").value || null,
            targets,
        });
        $("password").value = "";
        $("passwordConfirm").value = "";
        Object.assign(state, { checked: false, dirty: false });
        showMessage(t("Settings saved"));
    } catch (error) {
        showMessage(error.message);
    } finally {
        state.saving = false;
    }
}

// ---------------------------------------------------------------------------
// Loading and events
// ---------------------------------------------------------------------------

function load() {
    const profile = CONFIG.profile;
    $("nickname").value = profile.nickname;
    $("fullName").value = profile.name;
    for (const id of [...Object.keys(PROFILE), "sex", "activity_level"]) $(id).value = profile[id] ?? "";
    $("macroTargets").replaceChildren(...MACROS.map(targetRow));
    $("microTargets").replaceChildren(...MICROS.map(targetRow));
    $("extraHeart").replaceChildren(h("option", { value: "" }, "–"), ...CONFIG.extra_heart_choices.map((code) =>
        h("option", { value: code, selected: code === CONFIG.extra_heart }, NUTRIENTS[code].label)));
    renderEnergySwitch();
    renderCalculated();
}

$("settings").addEventListener("input", (event) => {
    state.dirty = true;
    renderCalculated();
    // Before the first Save only the typed field is checked; after it, the whole page, so the red follows the changes.
    if (state.checked) check();
    else if (event.target.matches(".amountInput")) event.target.classList.toggle("invalid", !fieldOk(event.target));
});

$("saveSettings").addEventListener("click", save);

// Leaving the page with unsaved changes asks first.
addEventListener("beforeunload", (event) => {
    if (state.dirty) event.preventDefault();
});

load();
