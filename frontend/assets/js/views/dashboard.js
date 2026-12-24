// Workspace overview: totals, activity, distribution, recent analyses, tips.
import { api, errorMessage } from "../api.js";
import { icon, KIND_ICONS, KIND_LABELS } from "../icons.js";
import { store } from "../store.js";
import { esc, nf, relativeTime, errorBanner, toast } from "../ui.js";
import { activityBars, donut, statCard } from "../charts.js";

const KIND_VARIANTS = {
  ai: "red",
  deep: "blue",
  humanize: "violet",
  grammar: "amber",
  plagiarism: "green",
};

export async function renderDashboard(root, ctx) {
  const user = store.state.user;
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>${greeting}, ${esc((user?.name || "writer").split(" ")[0])}.</h1>
        <p class="lede">Your writing workspace: AI-signal evidence, meaning-preserving edits, originality checks, and grammar review.</p>
      </div>
      <div class="page-head-actions">
        <button class="btn" type="button" data-quick="humanizer">${icon("quill", 16)}Humanize a draft</button>
        <button class="btn btn-primary" type="button" data-quick="detector">${icon("target", 16)}New AI check</button>
      </div>
    </div>

    <div class="grid grid-4 mb-3" id="dash-stats">
      ${[0, 1, 2, 3].map(() => `<div class="card stat-card"><div class="skeleton skeleton-line" style="width:50%"></div><div class="skeleton skeleton-line" style="width:35%;height:28px"></div></div>`).join("")}
    </div>

    <div class="workspace" style="grid-template-columns:minmax(0,1.6fr) minmax(300px,.9fr)">
      <div class="grid" style="gap:16px">
        <section class="card">
          <div class="card-header">
            <div><h2>Writing activity</h2><p class="card-sub">Analyses created over the last 14 days</p></div>
            <div class="card-header-actions"><span class="badge badge-muted" id="dash-report-count">—</span></div>
          </div>
          <div class="card-body" id="dash-activity">
            <div class="skeleton skeleton-line" style="height:100px"></div>
          </div>
        </section>

        <section class="card">
          <div class="card-header">
            <div><h2>Recent reports</h2><p class="card-sub">Saved analyses, newest first</p></div>
            <div class="card-header-actions"><button class="btn btn-sm btn-ghost" type="button" data-quick="history">View all ${icon("arrowRight", 14)}</button></div>
          </div>
          <div class="card-body" id="dash-recent">
            <div class="skeleton skeleton-line"></div><div class="skeleton skeleton-line" style="width:80%"></div>
          </div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2>Suggested next steps</h2></div></div>
          <div class="card-body" id="dash-tips"><div class="skeleton skeleton-line"></div></div>
        </section>
      </div>

      <div class="grid" style="gap:16px;align-content:start">
        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Report mix</h2></div></div>
          <div class="card-body" id="dash-mix"><div class="skeleton skeleton-line" style="height:80px"></div></div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Quick actions</h2></div></div>
          <div class="card-body" style="display:flex;flex-direction:column;gap:7px">
            ${quickAction("detector", "target", "Check AI signals", "Sentence-level evidence and confidence")}
            ${quickAction("deepscan", "scan", "Run a deep scan", "Paragraph consistency, repetition, rhythm")}
            ${quickAction("humanizer", "quill", "Improve a draft", "Compare original vs revised with meaning checks")}
            ${quickAction("grammar", "checkCircle", "Review grammar", "Accept fixes one at a time or all at once")}
            ${quickAction("plagiarism", "shield", "Check originality", "Local references and live Wikipedia sources")}
            ${quickAction("documents", "fileText", "Manage documents", "Upload DOCX, PDF, TXT, or Markdown")}
          </div>
        </section>

        <section class="card card-muted">
          <div class="card-body">
            <div class="row" style="gap:9px;align-items:flex-start">
              <span class="kind-icon kind-ai">${icon("info", 17)}</span>
              <div>
                <h3 style="font-size:14px">A score is not a verdict</h3>
                <p class="small muted mt-1" style="line-height:1.6">HumanText shows confidence, evidence, and caveats. Use reports as one input to a human decision — never as proof of misconduct.</p>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>`;

  root.querySelectorAll("[data-quick]").forEach((button) => {
    button.addEventListener("click", () => ctx.navigate(button.dataset.quick));
  });

  try {
    const data = await api.get("/api/dashboard");
    const totals = data.totals || {};
    const byKind = data.by_kind || {};

    root.querySelector("#dash-stats").innerHTML = [
      statCard({
        label: "Saved analyses",
        value: nf(totals.analyses),
        foot: `<span class="text-accent">${icon("activity", 14)}</span> all report types`,
        iconHtml: icon("layers", 13),
      }),
      statCard({
        label: "Documents",
        value: nf(totals.documents),
        foot: "uploaded and saved",
        iconHtml: icon("fileText", 13),
      }),
      statCard({
        label: "Words analysed",
        value: nf(totals.words),
        foot: "across saved reports",
        iconHtml: icon("quill", 13),
      }),
      statCard({
        label: "Reference sources",
        value: nf(totals.references),
        foot: "in your originality library",
        iconHtml: icon("book", 13),
      }),
    ].join("");

    root.querySelector("#dash-report-count").textContent = `${nf(totals.analyses)} reports`;
    root.querySelector("#dash-activity").innerHTML = `
      ${activityBars(data.activity || [])}
      <div class="row-between mt-2 tiny faint">
        <span>${nf(totals.ai_reports_recent)} recent AI reports</span>
        <span>${nf(totals.ai_leaning_recent)} AI-leaning · ${nf(totals.human_leaning_recent)} human-leaning</span>
      </div>`;

    const mixItems = Object.entries(KIND_LABELS)
      .filter(([kind]) => kind !== "document")
      .map(([kind, label]) => ({
        label,
        count: byKind[kind] || 0,
        variant: KIND_VARIANTS[kind],
      }))
      .filter((item) => item.count > 0);
    root.querySelector("#dash-mix").innerHTML = mixItems.length
      ? donut(mixItems, { centerLabel: "reports" })
      : `<div class="empty" style="padding:18px"><p class="small muted">No reports yet. Run your first check to see the mix.</p></div>`;

    const recent = data.recent || [];
    root.querySelector("#dash-recent").innerHTML = recent.length
      ? `<div class="list">${recent
          .map(
            (item) => `<button type="button" class="list-row" style="background:none;border-left:0;border-right:0;border-top:0;width:100%;text-align:left" data-recent="${esc(item.id)}">
              <span class="kind-icon kind-${esc(item.kind)}">${icon(KIND_ICONS[item.kind] || "fileText", 17)}</span>
              <span class="list-row-main">
                <span class="list-row-title" style="display:block">${esc(item.title)}</span>
                <span class="list-row-sub">${esc(KIND_LABELS[item.kind] || item.kind)} · ${nf(item.word_count)} words · ${relativeTime(item.created_at)}</span>
              </span>
              <span class="list-row-side">${summaryBadge(item)}</span>
            </button>`,
          )
          .join("")}</div>`
      : `<div class="empty" style="padding:24px">
          <div class="empty-icon">${icon("target", 22)}</div>
          <h3 style="font-size:16px">No saved analyses yet</h3>
          <p>Paste a draft into the detector to create your first report.</p>
          <button class="btn btn-primary btn-sm" type="button" data-quick="detector">Open the detector</button>
        </div>`;
    root.querySelectorAll("[data-recent]").forEach((button) => {
      button.addEventListener("click", () => ctx.navigate("history", { item: button.dataset.recent }));
    });

    root.querySelector("#dash-tips").innerHTML = (data.tips || []).length
      ? `<ul class="reason-list">${data.tips.map((tip) => `<li>${esc(tip)}</li>`).join("")}</ul>`
      : `<p class="small muted">You are all caught up.</p>`;
  } catch (error) {
    root.querySelector("#dash-stats").innerHTML = errorBanner(errorMessage(error));
    root.querySelector("#dash-activity").innerHTML = "";
    root.querySelector("#dash-recent").innerHTML = "";
    root.querySelector("#dash-mix").innerHTML = "";
    root.querySelector("#dash-tips").innerHTML = "";
    toast(errorMessage(error), { type: "error", title: "Dashboard unavailable" });
  }
}

function summaryBadge(item) {
  const summary = item.summary || {};
  if (item.kind === "ai" || item.kind === "deep") {
    return `<span class="badge ${summary.classification === "ai-leaning" ? "badge-red" : summary.classification === "human-leaning" ? "badge-green" : "badge-amber"}">${esc(summary.ai_percent != null ? `${Math.round(summary.ai_percent)}% AI est.` : "report")}</span>`;
  }
  if (item.kind === "humanize") {
    return `<span class="badge badge-violet">${esc(summary.verdict || "edited")}</span>`;
  }
  if (item.kind === "grammar") {
    return `<span class="badge badge-amber">${nf(summary.total)} suggestions</span>`;
  }
  if (item.kind === "plagiarism") {
    return `<span class="badge ${summary.risk === "high" ? "badge-red" : summary.risk === "moderate" ? "badge-amber" : "badge-green"}">${esc(summary.risk || "checked")}</span>`;
  }
  return "";
}

function quickAction(route, iconName, title, subtitle) {
  return `<button type="button" class="list-row" data-quick="${route}" style="background:none;border-left:0;border-right:0;border-top:0;width:100%;text-align:left;padding:9px 2px">
    <span class="kind-icon kind-${route === "deepscan" ? "deep" : route === "detector" ? "ai" : route === "humanizer" ? "humanize" : route === "grammar" ? "grammar" : route === "plagiarism" ? "plagiarism" : "document"}">${icon(iconName, 16)}</span>
    <span class="list-row-main">
      <span class="list-row-title" style="display:block">${esc(title)}</span>
      <span class="list-row-sub">${esc(subtitle)}</span>
    </span>
    <span class="faint">${icon("chevronRight", 15)}</span>
  </button>`;
}
