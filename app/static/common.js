// Helpers shared by the pages (home.js, composer.js, add_ingredient.js).

export const CONFIG = JSON.parse(document.getElementById("pageConfig").textContent);
const TEXTS = JSON.parse(document.getElementById("texts").textContent); // Czech texts, or {} in English
export const LANG = document.documentElement.lang; // "cs" or "en" (the CS/EN switch, translations.py)

// text in the page's language with its {placeholders} filled in; "context|text" keys as in translations.py.
export function t(text, values = {}) {
    const translated = (TEXTS[text] ?? text).split("|").at(-1);
    return translated.replace(/\{(\w+)\}/g, (match, key) => (key in values ? values[key] : match));
}

// A number as text, with a decimal comma in Czech.
export const decimal = (n) => (LANG === "cs" ? String(n).replace(".", ",") : String(n));
export const NUTRIENTS = Object.fromEntries(CONFIG.nutrients.map((n) => [n.code, n]));

export const $ = (id) => document.getElementById(id);

// Builds an element. Strings become text nodes, so names from the database are never read as HTML.
export function h(tag, props = {}, ...children) {
    const el = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
        if (value == null || value === false) continue;
        if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
        else if (key === "dataset") Object.assign(el.dataset, value);
        else el.setAttribute(key === "className" ? "class" : key, value === true ? "" : value);
    }
    el.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
    return el;
}

// "–" for unknown; kcal as whole numbers, everything else with one decimal place.
export function fmt(value, code) {
    if (value == null) return "–";
    return code === "kcal" ? String(Math.round(value)) : decimal(value.toFixed(1));
}

export function totalText(total, code) {
    return `${total.unknown ? "~" : ""}${fmt(total.value, code)}`;
}

// totalText as an element: the "~" is small and faded (.approx).
export function totalNode(total, code) {
    return h("span", {}, total.unknown ? h("span", { className: "approx" }, "~") : null, fmt(total.value, code));
}

// piece: {name, size, unit} when unit is "piece".
export function amountLabel(quantity, unit, piece) {
    const n = Number(quantity.toFixed(3));
    if (unit === "piece") return `${decimal(n)} × ${pieceLabel(piece)}`;
    return unit === "portion" ? `${decimal(n)} ${portionWord(n)}` : `${decimal(n)} ${unit}`;
}

// Czech: "porce" for 1–4 and decimals, "porcí" for 5 or more.
const portionWord = (n) => t(n === 1 ? "portion" : Number.isInteger(n) && n >= 5 ? "5 or more|portions" : "portions");

// An empty piece name is saved as "piece" (add_ingredient.py), shown in the page's language.
export const pieceLabel = (piece) => `${piece.name === "piece" ? t("piece") : piece.name} (${decimal(piece.size)} ${piece.unit})`;

// A number > 0 (decimal comma or dot), or null.
export function parseAmount(text) {
    const n = Number(text.trim().replace(",", "."));
    return text.trim() !== "" && Number.isFinite(n) && n > 0 ? n : null;
}

export const baseUnit = (item) => (item.basis === "100ml" ? "ml" : "g");
export const defaultQuantity = (unit) => (unit === "g" || unit === "ml" ? 100 : 1); // 1 portion or piece
export const defaultUnit = (item) => (item.item_type === "meal" && item.has_portion ? "portion" : baseUnit(item));

// A unit select's value: "g", "ml", "portion", or "piece:<id>" for one of the food's piece sizes.
export const unitKey = (unit, pieceId) => (unit === "piece" ? `piece:${pieceId}` : unit);

// {unit, food_piece_id} as the API takes them, and piece: the chosen piece size of item, or null.
export function splitUnit(key, item) {
    const [unit, id] = key.split(":");
    const piece = id ? item.pieces.find((p) => p.id === Number(id)) : null;
    return { unit, food_piece_id: piece?.id ?? null, piece };
}

export function unitSelect(item, selected) {
    // Meals stored per portion have no weight, so they're measured only in portions.
    const units = item.basis === "portion" ? ["portion"] : [baseUnit(item), ...(item.has_portion ? ["portion"] : [])];
    return h("select", { className: "unitSelect" },
        units.map((u) => h("option", { value: u, selected: u === selected }, u === "portion" ? t("portion") : u)),
        item.basis === "portion" ? [] : item.pieces.map((p) =>
            h("option", { value: unitKey("piece", p.id), selected: unitKey("piece", p.id) === selected }, pieceLabel(p))));
}

// The nutrients of an amount of an item from GET /api/foods/<id>: per_100 scaled to the amount in
// g/ml, or for a meal without a weight its values per portion (nutrients) × portions.
export function nutrientsFor(item, quantity, unit, piece) {
    if (item.basis === "portion") return scale(item.nutrients, quantity);
    const grams = unit === "piece" ? quantity * piece.size : unit === "portion" ? quantity * item.portion_size : quantity;
    return scale(item.per_100, grams / 100);
}

const scale = (values, times) => Object.fromEntries(Object.entries(values).map(([code, v]) => [code, v == null ? null : v * times]));

export function toggleInSet(set, value, on) {
    if (on) set.add(value);
    else set.delete(value);
}

// Sums nutrients; a total that includes an unknown value is marked as unknown ("~").
export function sumNutrients(entries) {
    const totals = {};
    for (const code of Object.keys(NUTRIENTS)) {
        let value = 0;
        let unknown = false;
        for (const entry of entries) {
            const v = entry.nutrients[code];
            if (v == null) unknown = true;
            else value += v;
        }
        totals[code] = { value, unknown };
    }
    return totals;
}

export function nutrientRow(code, value, text, label) {
    const n = NUTRIENTS[code];
    return h("div", { className: "nutrientRow" },
        h("span", {}, label ?? n.label),
        h("span", {}, text ?? (value == null ? "–" : `${fmt(value, code)} ${n.unit}`)));
}

// A Brand field suggests the brands in the database that contain the typed text.
export function suggestBrands(input, list) {
    let timer;
    input.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(async () => {
            try {
                const { brands } = await api("GET", `/api/brands?q=${encodeURIComponent(input.value.trim())}`);
                list.replaceChildren(...brands.map((brand) => h("option", { value: brand })));
            } catch (error) {
                showMessage(error.message);
            }
        }, 250);
    });
}

let messageTimer;
export function showMessage(text) {
    const box = $("message");
    box.textContent = text;
    box.hidden = false;
    clearTimeout(messageTimer);
    messageTimer = setTimeout(() => (box.hidden = true), 4000);
}

export async function api(method, url, body) {
    const options = { method, headers: {} };
    if (body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }
    let response;
    try {
        response = await fetch(url, options);
    } catch {
        throw new Error(t("Can't reach the server. Check your connection."));
    }
    if (response.status === 401) location.assign("/login"); // logged out (auth.py), e.g. after 30 days
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || t("Something went wrong, please try again."));
    return data;
}

// A click anywhere closes the open navigation menu (layout.html); a click on ☰ toggles it as usual.
document.addEventListener("click", (event) => {
    const navigation = $("navigation");
    if (navigation?.open && !event.target.closest("#navigation summary")) navigation.open = false;
});
