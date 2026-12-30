// The left side of Home and the composer: search, Tiles, Food info window (templates/foods_panel.html).
// What SELECT does is up to the page: initSearch(hooks).

import {
    $, h, api, fmt, amountLabel, baseUnit, nutrientRow, nutrientsFor, parseAmount, defaultQuantity, defaultUnit,
    unitSelect, splitUnit, showMessage, toggleInSet, t, CONFIG,
} from "./common.js";

const TILE_LABELS = { kcal: "Kcal", protein_g: "Protein", fat_g: "Fats", carbohydrates_g: "Carbs", fibre_g: "Fibre" };
const DIETS = { vegan: "Vegan", vegetarian: "Vegetarian", non_vegetarian: "Non-vegetarian", unknown: "Unknown" };
// In the Food info window and the composer's override window
export const SHORT_LABELS = { monounsaturated_fat_g: "Mono fats", polyunsaturated_fat_g: "Poly fats" };

const state = {
    search: { q: "", categories: new Set(), types: new Set(), favorites: false, sort: "", dir: "desc" },
    tiles: new Map(), // id -> data of the Tiles on screen
    offset: 0,
    hasMore: false,
    loading: false,
    searchId: 0,
    info: null, // item shown in the Food info window (with infoKey)
};

// The page's part:
//   onSelect(item, tileEl)  SELECT on a Tile
//   hidePopups()            close the page's own pop-ups when the info window opens, on search, scroll and drag
//   onFavorite(id, on)      after a favorite changed
//   opensInfo(target)       a click on target outside the Tiles opens the info window too
//   foodsOnly               search only foods, not meals
let hooks = {};

export function initSearch(pageHooks) {
    hooks = pageHooks;
    search();
}

export const tileItem = (id) => state.tiles.get(id);

function hidePopups() {
    closeInfo();
    hooks.hidePopups?.();
}

async function search(more = false) {
    const searchId = ++state.searchId;
    if (!more) state.offset = 0;
    state.loading = true;
    const s = state.search;
    const params = new URLSearchParams({ q: s.q, offset: state.offset });
    if (s.categories.size) params.set("categories", [...s.categories].join(","));
    if (s.types.size) params.set("types", [...s.types].join(","));
    if (s.favorites) params.set("favorites", "1");
    if (s.sort) {
        params.set("sort", s.sort);
        params.set("dir", s.dir);
    }
    if (hooks.foodsOnly) params.set("items", "food");
    try {
        const data = await api("GET", `/api/foods?${params}`);
        if (searchId !== state.searchId) return; // a newer search has started
        const results = $("results");
        if (!more) {
            state.tiles.clear();
            results.replaceChildren();
        }
        for (const item of data.tiles) state.tiles.set(item.id, item);
        results.append(...data.tiles.map(tileElement));
        state.offset += data.tiles.length;
        state.hasMore = data.has_more;
        if (!state.tiles.size) {
            const filtered = s.q || s.favorites || s.categories.size || s.types.size;
            results.append(h("p", { className: "emptyResults" },
                t(filtered ? "No results found" : "Search for a food to get started")));
        }
    } catch (error) {
        showMessage(error.message);
    } finally {
        if (searchId === state.searchId) state.loading = false;
    }
}

function tileElement(item) {
    const sizes = { "100g": "/100 g", "100ml": "/100 ml", portion: t("/portion") };
    return h("div", { className: "tile", draggable: "true", dataset: { id: item.id } },
        h("div", { className: "tileLeft" },
            h("div", {},
                h("p", { className: "tileName" }, item.name),
                item.brand ? h("p", { className: "tileBrand" }, item.brand) : null),
            h("div", { className: "tileButtons" },
                h("button", { className: `iconButton favorite${item.is_favorite ? " on" : ""}`, title: t("Favorite") }, "♥"),
                item.edit_url ? h("a", { className: "iconButton", href: item.edit_url, title: t("Edit") }, "✎") : null)),
        h("div", { className: "tileRight" },
            Object.entries(TILE_LABELS).map(([code, label]) =>
                h("p", {}, `${t(label)}: `, h("b", {}, fmt(item.values[code], code)))),
            h("p", { className: "tileSize" }, sizes[item.size])),
        h("button", { className: "selectButton" }, t("SELECT")));
}

export async function setFavorite(id, on) {
    try {
        await api(on ? "POST" : "DELETE", `/api/favorites/${id}`);
    } catch (error) {
        showMessage(error.message);
        return;
    }
    const item = state.tiles.get(id);
    if (item) item.is_favorite = on;
    const tileEl = document.querySelector(`.tile[data-id="${id}"]`);
    if (tileEl && !on && state.search.favorites) {
        tileEl.remove();
        state.tiles.delete(id);
        state.offset -= 1; // one favorite less: the next page starts one earlier
    } else {
        tileEl?.querySelector(".favorite").classList.toggle("on", on);
    }
    if (state.info?.live_id === id) {
        state.info.is_favorite = on;
        $("infoWindow").querySelector(".favorite").classList.toggle("on", on);
    }
    await hooks.onFavorite?.(id, on);
}

// item: a Tile's item, {id, entryId} for a food in Home's journal (shown for the amount eaten),
// or {id, key, amount} for a composer ingredient (shown for its amount in the meal).
export async function toggleInfo(item, tileEl) {
    hooks.hidePopups?.();
    const key = item.key ?? (item.entryId ? `entry${item.entryId}` : item.id);
    if (state.info?.key === key) return closeInfo();
    state.info = { key };
    let info;
    try {
        info = await api("GET", item.entryId ? `/api/entries/${item.entryId}/food` : `/api/foods/${item.id}`);
    } catch (error) {
        showMessage(error.message);
        return closeInfo();
    }
    if (state.info?.key !== key) return; // another Tile was clicked meanwhile
    if (item.amount) info.amount = item.amount;
    state.info = { ...info, key };
    const box = $("infoWindow");
    box.replaceChildren(...infoContent(info));
    box.hidden = false;
    box.scrollTop = 0;
    placeNextTo(box, tileEl);
    document.querySelectorAll(".active").forEach((el) => el.classList.remove("active"));
    tileEl.classList.add("active");
}

export function closeInfo() {
    state.info = null;
    $("infoWindow").hidden = true;
    document.querySelectorAll(".active").forEach((el) => el.classList.remove("active"));
}

// Puts a pop-up next to a Tile, on the side with more room, inside the element it's positioned in
// (the results window; on the composer the whole left side).
export function placeNextTo(box, tileEl) {
    const GAP = 10;
    const panel = box.offsetParent.getBoundingClientRect();
    const tile = tileEl.getBoundingClientRect();
    const goRight = panel.right - tile.right >= tile.left - panel.left;
    const left = (goRight ? tile.right + GAP : tile.left - GAP - box.offsetWidth) - panel.left;
    const top = tile.top - panel.top + tile.height / 2 - box.offsetHeight / 2;
    box.style.left = `${Math.max(GAP, Math.min(left, panel.width - box.offsetWidth - GAP))}px`;
    box.style.top = `${Math.max(GAP, Math.min(top, panel.height - box.offsetHeight - GAP))}px`;
}

// The pencil next to Values: the values for another amount, typed like in the journal (only shown, not saved).
function amountEditor(info, showValues) {
    const unit = unitSelect(info, defaultUnit(info));
    const amount = h("input", { className: "amountInput", inputmode: "decimal", value: String(defaultQuantity(unit.value)) });
    const update = () => {
        const quantity = parseAmount(amount.value);
        amount.classList.toggle("invalid", quantity == null);
        if (quantity == null) return;
        const { unit: unitName, piece } = splitUnit(unit.value, info);
        showValues(nutrientsFor(info, quantity, unitName, piece));
    };
    amount.addEventListener("input", update);
    unit.addEventListener("change", () => {
        amount.value = String(defaultQuantity(unit.value));
        update();
    });
    return [amount, unit];
}

function infoContent(info) {
    const size = info.size === "portion"
        ? (info.portion_size ? t("per portion ({amount})", { amount: amountLabel(info.portion_size, baseUnit(info)) }) : t("per portion"))
        : t("per {amount}", { amount: info.size === "100ml" ? "100 ml" : "100 g" });
    const allergens = info.allergens
        .map((a) => (a.presence === "contains" ? a.name : t("{name} (may contain)", { name: a.name })))
        .join(", ");
    const grid = h("div", { className: "nutrientGrid" });
    const showValues = (values) => grid.replaceChildren(
        ...CONFIG.nutrients.map((n) => nutrientRow(n.code, values[n.code], null, SHORT_LABELS[n.code] && t(SHORT_LABELS[n.code]))));
    // A journal food: the values of the amount eaten. A Tile: per 100 g/ml or per portion, or another amount (✎).
    const amount = info.amount;
    const values = amount
        ? amountLabel(amount.quantity, amount.unit, amount.piece)
        : h("span", { className: "infoAmount" }, size, h("button", {
            className: "iconButton",
            title: t("Values for another amount"),
            onclick: (event) => {
                const editor = amountEditor(info, showValues);
                event.currentTarget.parentElement.replaceChildren(...editor);
                editor[0].focus();
                editor[0].select();
            },
        }, "✎"));
    showValues(amount ? nutrientsFor(info, amount.quantity, amount.unit, amount.piece) : info.nutrients);
    const facts = [
        info.brand && [t("Brand"), info.brand],
        info.meal_type && [t("Type"), t(info.meal_type[0].toUpperCase() + info.meal_type.slice(1))],
        [t("Values"), values],
        [t("Diet"), t(DIETS[info.vegetarian_status])],
        [t("Allergens"), allergens || "–"],
    ].filter(Boolean);
    const section = (title, ...content) => h("div", { className: "infoSection" }, h("h4", {}, title), content);

    return [
        h("div", { className: "infoHeader" },
            h("h3", {}, info.name),
            h("div", { className: "detailButtons" },
                // A journal food that is the user's own custom meal (home.py)
                info.edit_meal_id
                    ? h("a", { className: "iconButton", href: `/compose-meal?meal=${info.edit_meal_id}`, title: t("Edit custom meal") }, "✎")
                    : null,
                h("button", {
                    className: `iconButton favorite${info.is_favorite ? " on" : ""}`,
                    title: t("Favorite"),
                    onclick: () => setFavorite(info.live_id, !state.info.is_favorite),
                }, "♥"))),
        h("dl", { className: "infoFacts" }, facts.map(([label, value]) => [h("dt", {}, label), h("dd", {}, value)])),
        grid,
        info.ingredients.length
            ? section(t("Ingredients"), h("ul", { className: "ingredientList" }, info.ingredients.map((i) =>
                h("li", {}, h("span", {}, i.name), h("span", {}, amountLabel(i.quantity, i.unit, i.piece))))))
            : null,
        info.recipe_steps.length ? section(t("Recipe"), h("ol", {}, info.recipe_steps.map((step) => h("li", {}, step)))) : null,
        info.ingredients_text ? section(t("ingredients text|Ingredients"), h("p", {}, info.ingredients_text)) : null,
        info.info ? section(t("Info"), h("p", {}, info.info)) : null,
    ].filter(Boolean);
}

// ---------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------

let searchTimer;
$("search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
        state.search.q = $("search").value.trim();
        hidePopups();
        search();
    }, 250);
});

$("filterButton").addEventListener("click", () => {
    $("filterMenu").hidden = !$("filterMenu").hidden;
    $("sortMenu").hidden = true;
});

$("filterMenu").addEventListener("change", (event) => {
    const box = event.target;
    toggleInSet(box.name === "category" ? state.search.categories : state.search.types, box.value, box.checked);
    $("filterButton").classList.toggle("on", state.search.categories.size + state.search.types.size > 0);
    search();
});

$("sortButton").addEventListener("click", () => {
    $("sortMenu").hidden = !$("sortMenu").hidden;
    $("filterMenu").hidden = true;
});

$("sortMenu").addEventListener("change", () => {
    state.search.sort = $("sortNutrient").value;
    state.search.dir = document.querySelector("input[name=sortDirection]:checked").value;
    $("sortButton").classList.toggle("on", Boolean(state.search.sort));
    search();
});

$("favoritesButton").addEventListener("click", () => {
    state.search.favorites = !state.search.favorites;
    $("favoritesButton").classList.toggle("on", state.search.favorites);
    search();
});

$("results").addEventListener("click", (event) => {
    const tileEl = event.target.closest(".tile");
    if (!tileEl) return;
    const item = state.tiles.get(Number(tileEl.dataset.id));
    if (event.target.closest(".favorite")) return setFavorite(item.id, !item.is_favorite);
    if (event.target.closest("a")) return; // Edit -> composer
    if (event.target.closest(".selectButton")) return hooks.onSelect(item, tileEl);
    toggleInfo(item, tileEl);
});

$("results").addEventListener("scroll", () => {
    hidePopups();
    const results = $("results");
    if (state.hasMore && !state.loading && results.scrollTop + results.clientHeight > results.scrollHeight - 200) {
        search(true);
    }
});

// Tiles can be dragged to the page's drop area; it reads the Tile's id from the data.
$("results").addEventListener("dragstart", (event) => {
    const tileEl = event.target.closest(".tile");
    if (!tileEl) return;
    event.dataTransfer.setData("text/plain", tileEl.dataset.id);
    event.dataTransfer.effectAllowed = "copy";
    hidePopups();
});

// Clicking elsewhere closes the info window and the filter and sort menus.
document.addEventListener("click", (event) => {
    const target = event.target;
    if (!document.contains(target)) return; // the click re-rendered what it was on
    if (!target.closest("#infoWindow, .tile") && !hooks.opensInfo?.(target)) closeInfo();
    if (!target.closest("#filterMenu, #filterButton")) $("filterMenu").hidden = true;
    if (!target.closest("#sortMenu, #sortButton")) $("sortMenu").hidden = true;
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeInfo();
});
