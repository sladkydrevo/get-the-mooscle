// Workouts page (docs/pages/WORKOUTS.md): a Strong CSV import, three graphs and a table of all sets.
// GET /api/workouts (workouts.py) gives every set; the filtering and the graphs happen here.

import { $, h, api, showMessage, t, decimal, LANG } from "./common.js";

const state = { sets: [], bodyWeights: [] }; // sets newest first, body weights oldest first, as the API sends them

// Date → Workout name → Exercise name: each dropdown narrows the next one's list.
const ORDER = ["date", "workout", "exercise"];
const FILTERS = { date: $("dateFilter"), workout: $("workoutFilter"), exercise: $("exerciseFilter") };

// A choice counts only while it's in its dropdown's list (an earlier dropdown can take it out).
function filtered() {
    let sets = state.sets;
    const options = {}, chosen = {};
    for (const key of ORDER) {
        options[key] = [...new Set(sets.map((s) => s[key]))].filter((v) => v != null);
        chosen[key] = options[key].includes(FILTERS[key].value) ? FILTERS[key].value : "";
        if (chosen[key]) sets = sets.filter((s) => s[key] === chosen[key]);
    }
    return { sets, options, chosen };
}

// Weights

// Assisted exercises (e.g. "Pull Up (Assisted)"): the weight is the machine's help, so it's negative,
// and what's lifted is the body weight minus the help (0 when the help is more than the body weight).
const isAssisted = (s) => /assisted/i.test(s.exercise);
const signedWeight = (s) => (s.weight != null && isAssisted(s) ? -s.weight : s.weight);

// The body weight logged on or before the date (else the first one logged); null when none is logged.
function bodyWeightOn(date) {
    const before = state.bodyWeights.filter((w) => w.date <= date);
    return (before.at(-1) ?? state.bodyWeights[0])?.kg ?? null;
}

function liftedWeight(s) {
    if (s.weight == null || !isAssisted(s)) return s.weight;
    const body = bodyWeightOn(s.date);
    return body == null ? null : Math.max(body - s.weight, 0);
}

// Epley's formula; one rep is the 1RM itself. null without weight and reps.
function oneRm(s) {
    const weight = liftedWeight(s);
    if (!weight || !s.reps) return null;
    return s.reps === 1 ? weight : weight * (1 + s.reps / 30);
}

// Table

const number = (value) => (value == null ? "" : decimal(Number(value.toFixed(3))));

function durationText(seconds) {
    if (seconds == null) return "";
    const hours = Math.floor(seconds / 3600), minutes = Math.round((seconds % 3600) / 60);
    return [hours && t("{n}h", { n: hours }), minutes && t("{n}m", { n: minutes })].filter(Boolean).join(" ");
}

function render() {
    const { sets, options, chosen } = filtered();
    for (const key of ORDER) {
        FILTERS[key].replaceChildren(h("option", { value: "" }, t("All")),
            ...options[key].map((option) => h("option", { value: option, selected: option === chosen[key] }, option)));
        document.querySelector(`.clearFilter[data-filter="${key}"]`).hidden = !chosen[key];
    }
    $("setsTitle").textContent = t("ALL SETS ({n})", { n: sets.length });
    $("setsBody").replaceChildren(...(sets.length ? sets.map((s) => {
        const rm = oneRm(s);
        return h("tr", {},
            h("td", {}, s.date), h("td", {}, s.workout ?? ""), h("td", {}, durationText(s.duration)), h("td", {}, s.exercise),
            [s.set, signedWeight(s), s.reps, rm == null ? null : Math.round(rm * 10) / 10,
                s.distance_m == null ? null : s.distance_m / 1000, s.seconds]
                .map((value) => h("td", { className: "number" }, number(value))));
    })
        : [h("tr", {}, h("td", { colspan: 10, className: "empty" },
            t(state.sets.length ? "No sets found" : "No workouts yet: import a Strong CSV export")))]));
}

// Graphs

// One point per date, oldest first: valueOf of each set (null = left out), combined per day.
function perDate(sets, valueOf, combine) {
    const days = new Map();
    for (const s of sets) {
        const value = valueOf(s);
        if (value == null) continue;
        days.set(s.date, days.has(s.date) ? combine(days.get(s.date), value) : value);
    }
    return [...days].map(([date, value]) => ({ date, value })).reverse(); // the sets are newest first
}

const SVG_NS = "http://www.w3.org/2000/svg";
const PAD = { left: 48, right: 84, top: 12, bottom: 26 }; // room for the y labels, the last value and the dates
const MIN_SPAN = 7 * 864e5; // zooming in stops at a week

function svg(tag, attributes, text) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [key, value] of Object.entries(attributes)) el.setAttribute(key, value);
    if (text != null) el.textContent = text;
    return el;
}

const valueText = (value) => `${value.toLocaleString(LANG, { maximumFractionDigits: 1 })} kg`;
const dateText = (time) => new Date(time).toLocaleDateString(LANG === "cs" ? "cs-CZ" : "en-GB", { day: "numeric", month: "short", year: "2-digit" });

// About four steps of 1, 2, 2.5 or 5 × a power of ten, around min..max.
function yTicks(min, max) {
    const rough = (max - min || Math.abs(max) || 1) / 4;
    const power = 10 ** Math.floor(Math.log10(rough));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= rough);
    const low = Math.floor(min / step), high = Math.max(Math.ceil(max / step), low + 1);
    return Array.from({ length: high - low + 1 }, (_, i) => (low + i) * step);
}

// A line over time (x is the real date, so gaps between workouts show); hover shows the nearest point.
// The wheel zooms the dates around the pointer (sideways scrolling moves them), dragging moves them,
// a double-click shows all dates again. The y axis fits the points in view.
function lineChart(box, points, emptyText) {
    box.onwheel = box.onpointerdown = box.ondblclick = null; // an earlier graph's
    box.classList.remove("zoomable");
    if (!points.length) return box.replaceChildren(h("p", { className: "chartEmpty" }, emptyText));
    const times = points.map((p) => Date.parse(`${p.date}T00:00`));
    const [first, last] = [times[0], times.at(-1)];
    let view = [first, last];
    drawChart(box, points, times, view);
    if (first === last) return; // one date: nothing to zoom or move

    // Keeps the view inside the dates.
    const setView = (start, span) => {
        start = Math.min(Math.max(start, first), last - span);
        view = [start, start + span];
        drawChart(box, points, times, view);
    };
    const minSpan = Math.min(MIN_SPAN, last - first);
    const plotWidth = () => box.clientWidth - PAD.left - PAD.right;
    box.classList.add("zoomable");
    box.onwheel = (event) => {
        event.preventDefault(); // the page doesn't scroll
        const span = view[1] - view[0];
        if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) return setView(view[0] + (event.deltaX / plotWidth()) * span, span);
        const at = Math.min(Math.max((event.clientX - box.getBoundingClientRect().left - PAD.left) / plotWidth(), 0), 1);
        const newSpan = Math.min(Math.max(span * Math.exp(event.deltaY * 0.002), minSpan), last - first);
        setView(view[0] + at * (span - newSpan), newSpan); // the date under the pointer stays put
    };
    box.onpointerdown = (event) => {
        const [startX, startView] = [event.clientX, view];
        const span = startView[1] - startView[0];
        box.setPointerCapture(event.pointerId);
        box.classList.add("dragging");
        box.onpointermove = (move) => setView(startView[0] + ((startX - move.clientX) / plotWidth()) * span, span);
        box.onpointerup = box.onpointercancel = () => {
            box.onpointermove = box.onpointerup = box.onpointercancel = null;
            box.classList.remove("dragging");
        };
    };
    box.ondblclick = () => setView(first, last - first);
}

function drawChart(box, points, times, [start, end]) {
    const width = box.clientWidth, height = box.clientHeight;
    const all = points.map((_, i) => i);
    const inView = all.filter((i) => times[i] >= start && times[i] <= end);
    const values = (inView.length ? inView : all).map((i) => points[i].value);
    const ticks = yTicks(Math.min(...values), Math.max(...values));
    const x = (t) => PAD.left + (end === start ? 0.5 : (t - start) / (end - start)) * (width - PAD.left - PAD.right);
    const y = (v) => height - PAD.bottom - ((v - ticks[0]) / (ticks.at(-1) - ticks[0])) * (height - PAD.top - PAD.bottom);

    const chart = svg("svg", { width, height });
    // One style per axis: in full, or compact (2K, 4K…) on an axis that reaches 10,000.
    const tickText = (tick) => (ticks.at(-1) >= 10000 && tick ? `${tick / 1000}K` : tick.toLocaleString(LANG));
    for (const tick of ticks) {
        chart.append(svg("line", { class: "chartGrid", x1: PAD.left, x2: width - PAD.right, y1: y(tick), y2: y(tick) }),
            svg("text", { class: "chartLabel", x: PAD.left - 8, y: y(tick), "text-anchor": "end" }, tickText(tick)));
    }
    const dates = end === start ? [start] : [0, 1, 2, 3].map((i) => start + ((end - start) * i) / 3);
    dates.forEach((t, i) => chart.append(svg("text", {
        class: "chartLabel", x: x(t), y: height - 8,
        "text-anchor": dates.length === 1 ? "middle" : i === 0 ? "start" : i === dates.length - 1 ? "end" : "middle",
    }, dateText(t))));
    // The line and dots are cut at the plot's edges (a dot's width further, so the edge dots stay whole).
    const clip = svg("clipPath", { id: `${box.id}Clip` });
    clip.append(svg("rect", { x: PAD.left - 6, y: 0, width: width - PAD.left - PAD.right + 12, height }));
    const plot = svg("g", { "clip-path": `url(#${box.id}Clip)` });
    plot.append(svg("polyline", { class: "chartLine", points: points.map((p, i) => `${x(times[i])},${y(p.value)}`).join(" ") }));
    inView.forEach((i) => plot.append(svg("circle", { class: "chartDot", cx: x(times[i]), cy: y(points[i].value), r: 4 })));
    const crosshair = svg("line", { class: "chartCrosshair", y1: PAD.top, y2: height - PAD.bottom, visibility: "hidden" });
    chart.append(clip, crosshair, plot);
    const lastShown = inView.at(-1);
    if (lastShown != null) {
        chart.append(svg("text", { class: "chartLabel chartEndLabel", x: x(times[lastShown]) + 10, y: y(points[lastShown].value) },
            valueText(points[lastShown].value)));
    }
    const focus = svg("circle", { class: "chartDot", r: 6, visibility: "hidden" });
    chart.append(focus);

    const tooltip = h("div", { className: "chartTooltip", hidden: true });
    chart.addEventListener("pointermove", (event) => {
        if (!inView.length) return;
        const pointer = event.clientX - chart.getBoundingClientRect().left;
        const i = inView.reduce((best, j) => (Math.abs(x(times[j]) - pointer) < Math.abs(x(times[best]) - pointer) ? j : best));
        const [cx, cy] = [x(times[i]), y(points[i].value)];
        crosshair.setAttribute("x1", cx);
        crosshair.setAttribute("x2", cx);
        focus.setAttribute("cx", cx);
        focus.setAttribute("cy", cy);
        crosshair.setAttribute("visibility", "visible");
        focus.setAttribute("visibility", "visible");
        tooltip.replaceChildren(h("strong", {}, valueText(points[i].value)), h("span", {}, dateText(times[i])));
        tooltip.style.left = `${cx}px`;
        tooltip.style.top = `${cy}px`;
        tooltip.hidden = false;
    });
    chart.addEventListener("pointerleave", () => {
        crosshair.setAttribute("visibility", "hidden");
        focus.setAttribute("visibility", "hidden");
        tooltip.hidden = true;
    });
    box.replaceChildren(chart, tooltip);
}

// Assisted sets need a body weight; without one the graphs say so.
const noSetsText = (sets) =>
    t(sets.some(isAssisted) && !state.bodyWeights.length ? "Fill in your weight in Settings: assisted sets need it" : "No sets with weight and reps");

$("exerciseGraphsButton").addEventListener("click", () => {
    const { exercise } = filtered().chosen;
    if (!exercise) return showMessage(t("Pick an exercise first"));
    const sets = state.sets.filter((s) => s.exercise === exercise);
    $("oneRmTitle").textContent = t("1RM FOR {name}", { name: exercise.toUpperCase() });
    $("maxWeightTitle").textContent = t("MAX WEIGHT FOR {name}", { name: exercise.toUpperCase() });
    lineChart($("oneRmChart"), perDate(sets, oneRm, Math.max), noSetsText(sets));
    lineChart($("maxWeightChart"), perDate(sets, signedWeight, Math.max), t("No sets with weight"));
});

$("volumeGraphButton").addEventListener("click", () => {
    const { workout } = filtered().chosen;
    if (!workout) return showMessage(t("Pick a workout name first"));
    const sets = state.sets.filter((s) => s.workout === workout);
    $("volumeTitle").textContent = t("TOTAL VOLUME FOR {name}", { name: workout.toUpperCase() });
    lineChart($("volumeChart"), perDate(sets, (s) => {
        const weight = liftedWeight(s);
        return weight && s.reps ? weight * s.reps : null;
    }, (a, b) => a + b), noSetsText(sets));
});

// Import and filters

async function load() {
    try {
        ({ sets: state.sets, body_weights: state.bodyWeights } = await api("GET", "/api/workouts"));
    } catch (error) {
        showMessage(error.message);
    }
    render();
}

$("importButton").addEventListener("click", () => $("importFile").click());
$("importFile").addEventListener("change", async () => {
    const file = $("importFile").files[0];
    $("importFile").value = ""; // the same file can be picked again
    if (!file) return;
    $("fileName").textContent = file.name;
    try {
        const { imported, skipped } = await api("POST", "/api/workouts/import", { csv: await file.text() });
        showMessage(t(imported === 1 ? "Imported 1 workout" : "Imported {n} workouts", { n: imported })
            + (skipped ? t(", {n} already saved", { n: skipped }) : ""));
        await load();
    } catch (error) {
        showMessage(error.message);
    }
});

for (const key of ORDER) FILTERS[key].addEventListener("change", render);

document.querySelectorAll(".clearFilter").forEach((button) => button.addEventListener("click", () => {
    FILTERS[button.dataset.filter].value = "";
    render();
}));

load();
