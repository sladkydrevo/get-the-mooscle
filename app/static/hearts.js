// The hearts and the micros list of Home and the composer (the heart shape is also used by Add ingredient).

import { $, h, fmt, totalText, totalNode, nutrientRow, NUTRIENTS, CONFIG } from "./common.js";

const HEARTS = CONFIG.heart_nutrients; // the seven fixed small hearts
const MICROS = CONFIG.nutrients.map((n) => n.code).filter((c) => c !== "kcal" && c !== "kj" && !HEARTS.includes(c));
// Starts at the top notch and goes left first, so the bar fills counter-clockwise.
export const HEART_PATH = "M50 24 L35 8 L10 15 L3 40 L50 92 L97 40 L90 15 L65 8 Z";
export const HEART_VIEWBOX = "-6 -6 112 106";

// totals from sumNutrients; targets: {code: {value, type}}, or null in the composer, where the hearts
// show only the values, each with a full violet ring; extraHeart: the 8th heart's code or null.
export function renderHearts(totals, targets, extraHeart) {
    // Drawing order: protein, fats, carbs, fibre / optional, saturated fats, sugar, salt.
    const small = [...HEARTS.slice(0, 4), extraHeart, ...HEARTS.slice(4)];
    $("hearts").replaceChildren(
        heart("kcal", totals.kcal, targets, true),
        h("div", { className: "smallHearts" }, small.map((code) =>
            code ? heart(code, totals[code], targets, false) : h("div", { className: "heartSlot" }))));
}

// The filled part of the bar as a mask: the gradient in .heartBar only shows through it.
function barMask(ratio) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${HEART_VIEWBOX}">
        <path d="${HEART_PATH}" pathLength="100" stroke-dasharray="${ratio * 100} 100"
            fill="none" stroke="white" stroke-width="9" stroke-linejoin="miter"/>
    </svg>`;
    return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
}

// One line of text centred in the heart, in viewBox units. y and maxWidth were measured on HEART_PATH:
// the inside's middle is at y≈43, but text there looks too high (the top lobes pull the eye up),
// so the lines sit lower, where the heart narrows: maxWidth is its inner width at the text's bottom edge.
// Monospace characters are about 0.6 of the font size wide; text that would touch the bar gets a smaller font.
function heartLine(text, y, maxWidth, maxSize, className) {
    const size = Math.min(maxSize, maxWidth / (0.6 * text.length));
    return `<text class="${className}" x="50" y="${y}" font-size="${size.toFixed(1)}"
        text-anchor="middle" dominant-baseline="central">${text.replace("~", '<tspan class="approx">~</tspan>')}</text>`;
}

function heart(code, total, targets, big) {
    const target = targets?.[code];
    const ratio = !targets ? 1 : target ? Math.min(target.value > 0 ? total.value / target.value : 1, 1) : 0;
    // Red only for maximum/exact targets; going over a minimum target is fine.
    const over = target && target.type !== "minimum" && total.value > target.value * 1.2;
    const value = totalText(total, code);
    const n = NUTRIENTS[code];
    const lines = big
        ? heartLine(value, 43.5, 62, 17, "heartValue")
            + (target ? heartLine(`/ ${fmt(target.value, code)}`, 55, 46, 9, "heartTarget") : "")
            + heartLine("kcal", target ? 64.5 : 55, 32, 8, "heartTarget")
        : heartLine(value, 46.5, 56, 20, "heartValue");
    const el = h("div", { className: `heart${big ? " big" : ""}${over ? " over" : ""}${targets ? "" : " full"}` });
    const shape = h("div", { className: "heartShape" });
    shape.innerHTML = `<svg viewBox="${HEART_VIEWBOX}">
        <path class="heartInside" d="${HEART_PATH}"/>
        <path class="heartTrack" d="${HEART_PATH}"/>
        ${lines}
    </svg>`;
    if (target || !targets) {
        const bar = h("div", { className: "heartBar" });
        bar.style.maskImage = barMask(ratio);
        shape.append(h("div", { className: "heartGlow" }, bar));
    }
    el.append(shape);
    el.title = `${n.label}: ${value}${target ? ` / ${fmt(target.value, code)}` : ""} ${n.unit}`;
    if (!big) el.append(h("p", { className: "heartLabel" }, n.label));
    return el;
}

// The values only (targets null in the composer). Red: more than 10 % over a maximum or exact target;
// faded pink: under a minimum target.
export function renderMicros(totals, targets) {
    $("micros").replaceChildren(...MICROS.map((code) => {
        const total = totals[code];
        const target = targets?.[code];
        const row = nutrientRow(code, null, [totalNode(total, code), ` ${NUTRIENTS[code].unit}`]);
        if (target && target.type !== "minimum" && total.value > target.value * 1.1) row.classList.add("over");
        if (target?.type === "minimum" && total.value < target.value) row.classList.add("under");
        return row;
    }));
}
