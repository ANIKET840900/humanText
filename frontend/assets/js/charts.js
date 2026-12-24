// Lightweight SVG/CSS charts. No external dependencies, no inline scripts.
import { esc, nf, pct } from "./ui.js";

const VARIANTS = {
  accent: "var(--accent)",
  red: "var(--red)",
  amber: "var(--amber)",
  green: "var(--green)",
  blue: "var(--blue)",
  violet: "var(--violet)",
};

const SERIES = ["blue", "accent", "amber", "red", "violet"];

export function gauge(value, { label = "Score", variant = "accent", sub = "" } = {}) {
  const percent = Math.max(0, Math.min(100, Number(value) || 0));
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - percent / 100);
  return `
    <div class="gauge" role="img" aria-label="${esc(label)}: ${pct(percent, 0)}">
      <svg viewBox="0 0 120 120" aria-hidden="true">
        <circle class="g-track" cx="60" cy="60" r="${radius}"></circle>
        <circle class="g-val" cx="60" cy="60" r="${radius}"
          stroke-dasharray="${circumference.toFixed(2)}"
          stroke-dashoffset="${offset.toFixed(2)}"
          style="stroke:${VARIANTS[variant] || VARIANTS.accent}"></circle>
      </svg>
      <div class="gauge-center">
        <div class="g-num">${Math.round(percent)}<small>%</small></div>
        <div class="g-cap">${esc(label)}</div>
        ${sub ? `<div class="g-cap" style="color:var(--muted);letter-spacing:0">${esc(sub)}</div>` : ""}
      </div>
    </div>`;
}

export function meter(value, { variant = "accent", label = "", right = "" } = {}) {
  const percent = Math.max(0, Math.min(100, Number(value) || 0));
  return `
    <div class="metric-row">
      <span class="m-label">${esc(label)}</span>
      <span class="meter meter-${variant}" aria-hidden="true"><span style="width:${percent}%"></span></span>
      <span class="m-value">${esc(right || pct(percent, 0))}</span>
    </div>`;
}

export function meterBlock(rows = []) {
  return `<div class="metric-list">${rows
    .map((row) =>
      meter(row.value, {
        variant: row.variant || "accent",
        label: row.label,
        right: row.right,
      }),
    )
    .join("")}</div>`;
}

export function activityBars(activity = []) {
  if (!activity.length) return `<p class="small muted">No activity yet.</p>`;
  const max = Math.max(1, ...activity.map((d) => Number(d.count) || 0));
  return `
    <div class="bars" role="img" aria-label="Analyses per day for the last ${activity.length} days">
      ${activity
        .map((day) => {
          const count = Number(day.count) || 0;
          const height = Math.max(count ? 8 : 3, Math.round((count / max) * 100));
          return `<div class="bar-col" title="${esc(day.date)} · ${count} analyses">
            <div class="bar ${count ? "" : "zero"}" style="height:${height}%"></div>
            <span class="bar-count">${count || ""}</span>
            <span class="bar-label">${esc((day.label || "").split(" ")[1] || day.label || "")}</span>
          </div>`;
        })
        .join("")}
    </div>`;
}

export function donut(items = [], { centerLabel = "reports" } = {}) {
  const total = items.reduce((sum, item) => sum + (Number(item.count) || 0), 0);
  if (!total) {
    return `<div class="donut">
      <svg viewBox="0 0 42 42" aria-hidden="true">
        <circle cx="21" cy="21" r="15.9155" fill="none" stroke="var(--panel-3)" stroke-width="5"></circle>
      </svg>
      <div class="donut-legend"><span class="muted small">No reports yet.</span></div>
    </div>`;
  }
  let offset = 0;
  const segments = items
    .map((item, index) => {
      const count = Number(item.count) || 0;
      if (!count) return "";
      const length = (count / total) * 100;
      const dash = `${length.toFixed(2)} ${(100 - length).toFixed(2)}`;
      const circle = `<circle cx="21" cy="21" r="15.9155" fill="none"
        stroke="${VARIANTS[item.variant || SERIES[index % SERIES.length]]}"
        stroke-width="5" stroke-dasharray="${dash}" stroke-dashoffset="${(-offset).toFixed(2)}"></circle>`;
      offset += length;
      return circle;
    })
    .join("");
  return `
    <div class="donut">
      <svg viewBox="0 0 42 42" aria-hidden="true">
        <circle cx="21" cy="21" r="15.9155" fill="none" stroke="var(--panel-3)" stroke-width="5"></circle>
        ${segments}
        <text x="21" y="20.4" text-anchor="middle" font-size="4.4" fill="var(--text)" font-family="var(--font-display)">${nf(total)}</text>
        <text x="21" y="24.6" text-anchor="middle" font-size="2.1" fill="var(--muted)" font-family="var(--font-mono)" letter-spacing=".18">${esc(centerLabel).toUpperCase()}</text>
      </svg>
      <div class="donut-legend">
        ${items
          .map(
            (item, index) => `<div class="row">
              <span class="sw" style="background:${VARIANTS[item.variant || SERIES[index % SERIES.length]]}"></span>
              <span>${esc(item.label)}</span>
              <span class="val">${nf(item.count || 0)}</span>
            </div>`,
          )
          .join("")}
      </div>
    </div>`;
}

export function timelineStrip(sentences = []) {
  if (!sentences.length) return "";
  const tone = (s) => (s.color === "yellow" ? "amber" : ["red", "amber", "green"].includes(s.color) ? s.color : "none");
  const label = sentences
    .map((s) => `${s.label || s.color || "none"}: ${(s.text || "").slice(0, 60)}`)
    .join("\n");
  return `<div class="timeline-strip" role="img" aria-label="Sentence signal map" title="${esc(label)}">
    ${sentences
      .map((s) => `<span class="seg ${esc(tone(s))}" title="${esc((s.text || "").slice(0, 90))}"></span>`)
      .join("")}
  </div>`;
}

export function histogram(bins = [], variant = "blue") {
  if (!bins.length) return `<p class="small muted">Not enough sentences for a distribution.</p>`;
  const max = Math.max(1, ...bins.map((b) => Number(b.count) || 0));
  return `
    <div class="histogram" role="img" aria-label="Sentence length distribution">
      ${bins
        .map((bin) => {
          const height = Math.max(3, Math.round(((Number(bin.count) || 0) / max) * 100));
          return `<div class="h-col" title="${esc(bin.label)} words · ${bin.count} sentence(s)">
            <div class="h-bar" style="height:${height}%;background:${VARIANTS[variant]}"></div>
          </div>`;
        })
        .join("")}
    </div>
    <div class="row-between tiny faint" style="margin-top:6px">
      <span>${esc(bins[0]?.label || "")}</span>
      <span>words per sentence</span>
      <span>${esc(bins[bins.length - 1]?.label || "")}</span>
    </div>`;
}

export function statCard({ label, value, suffix = "", foot = "", iconHtml = "" }) {
  return `
    <article class="card stat-card">
      <div class="stat-label">${iconHtml}${esc(label)}</div>
      <div class="stat-value">${esc(value)}${suffix ? `<small>${esc(suffix)}</small>` : ""}</div>
      ${foot ? `<div class="stat-foot">${foot}</div>` : ""}
    </article>`;
}

export { VARIANTS, SERIES };
