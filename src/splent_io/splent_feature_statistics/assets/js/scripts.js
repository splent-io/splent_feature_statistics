// The dashboard's charts. Each <canvas data-statistics-chart="<id>"> names a
// <script type="application/json" id="<id>"> holding its spec, plain data the
// server wrote (statistics/_macros.html's chart), so this module has a single
// parse step per chart, no template interpolation inside JS, and draws the
// charts of the sections the features add as it draws statistics' own:
//
//   {"type": "bar" | "line" | "hbar",
//    "labels": [...],
//    "series": [{"label": "...", "data": [...], "color": "primary"}]}

import Chart from "chart.js/auto";

// Shared palette so the hub's charts and the features' feel like one dashboard.
const COLORS = {
    primary: ["rgba(54, 153, 255, 1)", "rgba(54, 153, 255, 0.2)"],
    danger: ["rgba(246, 78, 96, 1)", "rgba(246, 78, 96, 0.2)"],
    success: ["rgba(80, 205, 137, 1)", "rgba(80, 205, 137, 0.2)"],
    warning: ["rgba(255, 193, 7, 1)", "rgba(255, 193, 7, 0.25)"],
    info: ["rgba(0, 188, 212, 1)", "rgba(0, 188, 212, 0.25)"],
    secondary: ["rgba(108, 117, 125, 1)", "rgba(108, 117, 125, 0.25)"],
};

// Cycled per-bar palette for a horizontal bar of one series.
const SLICE_PALETTE = ["primary", "danger", "success", "warning", "info", "secondary"];

function color(name, index) {
    return COLORS[name] || COLORS[SLICE_PALETTE[index % SLICE_PALETTE.length]];
}

function readSpec(canvas) {
    const el = document.getElementById(canvas.dataset.statisticsChart);
    if (!el) return null;
    try {
        return JSON.parse(el.textContent || "{}");
    } catch (e) {
        console.error("dashboard: bad chart spec", e);
        return null;
    }
}

function barOrLine(spec) {
    const line = spec.type === "line";
    const many = spec.series.length > 1;
    return {
        type: line ? "line" : "bar",
        data: {
            labels: spec.labels,
            datasets: spec.series.map((series, i) => {
                const [strong, soft] = color(series.color, i);
                return {
                    label: series.label,
                    data: series.data || [],
                    backgroundColor: soft,
                    borderColor: strong,
                    borderWidth: 2,
                    ...(line
                        ? { tension: 0.3, fill: true, pointRadius: 4 }
                        : { borderRadius: 4 }),
                };
            }),
        },
        options: {
            responsive: true,
            plugins: { legend: { display: many, position: "top" } },
            scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
    };
}

// Horizontal bars are more perceptually accurate than doughnuts for
// magnitude comparison (Cleveland & McGill 1984) and give long category
// labels room to breathe. Sorted descending so the eye lands on the biggest
// category first, each bar with a colour of its own.
function horizontalBar(spec) {
    const series = spec.series[0];
    const ordered = spec.labels
        .map((label, i) => ({
            label,
            value: (series.data || [])[i] || 0,
            color: color(series.colors ? series.colors[i] : null, i)[0],
        }))
        .sort((a, b) => b.value - a.value);
    return {
        type: "bar",
        data: {
            labels: ordered.map((o) => o.label),
            datasets: [{
                label: series.label || "Count",
                data: ordered.map((o) => o.value),
                backgroundColor: ordered.map((o) => o.color),
                borderWidth: 0,
                borderRadius: 4,
            }],
        },
        options: {
            indexAxis: "y",
            responsive: true,
            plugins: {
                legend: { display: false },
                tooltip: { callbacks: { label: (ctx) => ` ${ctx.raw.toLocaleString()}` } },
            },
            scales: {
                x: { beginAtZero: true, ticks: { precision: 0 } },
                y: { ticks: { autoSkip: false } },
            },
        },
    };
}

function draw(canvas) {
    const spec = readSpec(canvas);
    if (!spec || !spec.series?.length) return;
    const config = spec.type === "hbar" ? horizontalBar(spec) : barOrLine(spec);
    new Chart(canvas.getContext("2d"), config);
}

function init() {
    document.querySelectorAll("canvas[data-statistics-chart]").forEach(draw);
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
} else {
    init();
}
