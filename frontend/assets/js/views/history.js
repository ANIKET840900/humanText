// Saved analysis history with filtering, detail view, export, and deletion.
import { api, downloadPost, errorMessage } from "../api.js";
import { icon, KIND_ICONS, KIND_LABELS } from "../icons.js";
import {
  esc,
  nf,
  toast,
  setBusy,
  errorBanner,
  emptyState,
  confirmDialog,
  formatDate,
  relativeTime,
} from "../ui.js";
import { aiOverview, sentenceList, deepSections, warningsCard, methodologyCard } from "../reports.js";
import { humanizerReport } from "./humanizer.js";
import { grammarReport } from "./grammar.js";
import { plagiarismReport } from "./plagiarism.js";

const PAGE = 20;
const KINDS = [
  ["all", "All reports"],
  ["ai", "AI signals"],
  ["deep", "Deep scan"],
  ["humanize", "Humanized"],
  ["grammar", "Grammar"],
  ["plagiarism", "Originality"],
];

export async function renderHistory(root, ctx) {
  const itemId = ctx.params?.item;

  if (itemId) {
    await renderDetail(root, ctx, itemId);
    return;
  }

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>History</h1>
        <p class="lede">Every saved report, with the original text and the exact result that produced its summary.</p>
      </div>
      <div class="page-head-actions">
        <button class="btn btn-danger" type="button" id="hist-clear">${icon("trash", 16)}Clear history</button>
      </div>
    </div>

    <section class="card">
      <div class="tabs" id="hist-tabs" role="tablist" aria-label="Filter by report type">
        ${KINDS.map(
          ([id, label]) =>
            `<button class="tab" type="button" role="tab" aria-selected="${id === "all"}" data-kind="${id}">${esc(label)}</button>`,
        ).join("")}
      </div>
      <div class="card-body">
        <div id="hist-list">
          <div class="skeleton skeleton-line"></div>
          <div class="skeleton skeleton-line" style="width:80%"></div>
          <div class="skeleton skeleton-line" style="width:60%"></div>
        </div>
        <div class="row" style="justify-content:center;margin-top:14px">
          <button class="btn" type="button" id="hist-more" hidden>Load more</button>
        </div>
      </div>
    </section>`;

  const listNode = root.querySelector("#hist-list");
  const moreButton = root.querySelector("#hist-more");
  let kind = "all";
  let items = [];
  let total = 0;
  let offset = 0;
  let loading = false;

  root.querySelector("#hist-clear").addEventListener("click", async (event) => {
    const ok = await confirmDialog({
      title: "Clear your entire history?",
      message: "Every saved analysis report will be deleted. Documents and references are kept. This cannot be undone.",
      confirmLabel: "Delete all reports",
      danger: true,
    });
    if (!ok) return;
    setBusy(event.currentTarget, true, "Deleting…");
    try {
      const data = await api.del("/api/history");
      toast(`${nf(data.deleted)} report(s) deleted.`, { type: "ok", title: "History cleared" });
      await load({ reset: true });
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
    } finally {
      setBusy(event.currentTarget, false);
    }
  });

  root.querySelectorAll("[data-kind]").forEach((tab) => {
    tab.addEventListener("click", () => {
      kind = tab.dataset.kind;
      root.querySelectorAll("[data-kind]").forEach((node) => node.setAttribute("aria-selected", String(node === tab)));
      load({ reset: true });
    });
  });

  moreButton.addEventListener("click", () => load({ more: true }));

  async function load({ reset = false, more = false } = {}) {
    if (loading) return;
    loading = true;
    if (reset) {
      offset = 0;
      items = [];
      listNode.innerHTML = `<div class="skeleton skeleton-line"></div><div class="skeleton skeleton-line" style="width:70%"></div>`;
      moreButton.hidden = true;
    }
    if (more) setBusy(moreButton, true, "Loading…");
    try {
      const data = await api.get(
        `/api/history?kind=${encodeURIComponent(kind)}&limit=${PAGE}&offset=${offset}`,
      );
      total = data.total || 0;
      offset += (data.items || []).length;
      items = items.concat(data.items || []);
      renderList();
    } catch (error) {
      listNode.innerHTML = errorBanner(errorMessage(error));
    } finally {
      loading = false;
      setBusy(moreButton, false);
    }
  }

  function renderList() {
    if (!items.length) {
      listNode.innerHTML = emptyState({
        iconName: "clock",
        title: kind === "all" ? "No saved analyses yet" : "No reports of this type",
        text:
          kind === "all"
            ? "Run a detector, humanizer, grammar, or originality check to build your history."
            : "Try another filter, or create a new report.",
        action: `<button class="btn btn-primary btn-sm" type="button" data-go="detector">${icon("target", 14)}Open the detector</button>`,
      });
      listNode.querySelector("[data-go]")?.addEventListener("click", () => ctx.navigate("detector"));
      moreButton.hidden = true;
      return;
    }
    listNode.innerHTML = `<div class="list">${items
      .map(
        (item) => `<div class="list-row" style="align-items:center">
          <span class="kind-icon kind-${esc(item.kind)}">${icon(KIND_ICONS[item.kind] || "fileText", 17)}</span>
          <button type="button" class="list-row-main" style="background:none;border:0;text-align:left;padding:0;cursor:pointer;min-width:0" data-open-item="${esc(item.id)}">
            <span class="list-row-title" style="display:block">${esc(item.title)}</span>
            <span class="list-row-sub">${esc(KIND_LABELS[item.kind] || item.kind)} · ${nf(item.word_count)} words · ${relativeTime(item.created_at)}</span>
          </button>
          <span class="list-row-side">${summaryBadge(item)}</span>
          <button class="btn btn-sm btn-ghost" type="button" data-delete-item="${esc(item.id)}" aria-label="Delete report">${icon("trash", 14)}</button>
        </div>`,
      )
      .join("")}</div>
      <p class="tiny faint mt-2">Showing ${nf(items.length)} of ${nf(total)} report(s).</p>`;
    listNode.querySelectorAll("[data-open-item]").forEach((button) => {
      button.addEventListener("click", () => ctx.navigate("history", { item: button.dataset.openItem }));
    });
    listNode.querySelectorAll("[data-delete-item]").forEach((button) => {
      button.addEventListener("click", async () => {
        const ok = await confirmDialog({
          title: "Delete this report?",
          message: "The saved result and its input text will be removed from your history.",
          confirmLabel: "Delete report",
          danger: true,
        });
        if (!ok) return;
        setBusy(button, true, "");
        try {
          await api.del(`/api/history/${button.dataset.deleteItem}`);
          toast("Report deleted.", { type: "ok" });
          await load({ reset: true });
        } catch (error) {
          toast(errorMessage(error), { type: "error" });
          setBusy(button, false);
        }
      });
    });
    moreButton.hidden = items.length >= total;
  }

  await load({ reset: true });
}

/* ------------------------------------------------------------------------- */
/* Detail                                                                     */
/* ------------------------------------------------------------------------- */

async function renderDetail(root, ctx, id) {
  root.innerHTML = `
    <div class="page-head">
      <div>
        <button class="link-button tiny" type="button" id="hist-back">${icon("arrowLeft", 13)}Back to history</button>
        <h1 style="margin-top:6px" id="hist-title">Loading report…</h1>
        <p class="lede" id="hist-sub"></p>
      </div>
      <div class="page-head-actions" id="hist-actions"></div>
    </div>
    <div id="hist-detail"><div class="skeleton skeleton-line"></div><div class="skeleton skeleton-line" style="width:65%"></div></div>`;

  root.querySelector("#hist-back").addEventListener("click", () => ctx.navigate("history"));

  let data;
  try {
    data = await api.get(`/api/history/${id}`);
  } catch (error) {
    root.querySelector("#hist-detail").innerHTML = errorBanner(errorMessage(error));
    root.querySelector("#hist-title").textContent = "Report unavailable";
    return;
  }

  const result = data.result || {};
  root.querySelector("#hist-title").textContent = data.title;
  root.querySelector("#hist-sub").textContent = `${KIND_LABELS[data.kind] || data.kind} · ${nf(data.word_count)} words · ${formatDate(data.created_at)}`;
  document.title = `${data.title} · HumanText`;

  root.querySelector("#hist-actions").innerHTML = `
    <button class="btn btn-sm" type="button" data-detail-export="pdf">${icon("download", 14)}PDF</button>
    <button class="btn btn-sm" type="button" data-detail-export="md">${icon("download", 14)}Markdown</button>
    <button class="btn btn-sm btn-ghost" type="button" data-detail-export="json">JSON</button>
    <button class="btn btn-sm btn-danger" type="button" id="hist-delete">${icon("trash", 14)}Delete</button>`;

  root.querySelectorAll("[data-detail-export]").forEach((button) => {
    button.addEventListener("click", async () => {
      setBusy(button, true, "Exporting…");
      try {
        await downloadPost(
          "/api/export/report",
          {
            kind: data.kind,
            title: data.title,
            result,
            format: button.dataset.detailExport,
          },
          `humantext-${data.kind}-report.${button.dataset.detailExport}`,
        );
        toast(`Report exported as ${button.dataset.detailExport.toUpperCase()}.`, { type: "ok" });
      } catch (error) {
        toast(errorMessage(error), { type: "error" });
      } finally {
        setBusy(button, false);
      }
    });
  });

  root.querySelector("#hist-delete").addEventListener("click", async (event) => {
    const ok = await confirmDialog({
      title: "Delete this report?",
      message: "The saved result and its input text will be removed. This cannot be undone.",
      confirmLabel: "Delete report",
      danger: true,
    });
    if (!ok) return;
    setBusy(event.currentTarget, true, "Deleting…");
    try {
      await api.del(`/api/history/${id}`);
      toast("Report deleted.", { type: "ok" });
      ctx.navigate("history");
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
      setBusy(event.currentTarget, false);
    }
  });

  root.querySelector("#hist-detail").innerHTML = `
    ${detailBody(data.kind, result)}
    <details class="card">
      <summary style="padding:13px 18px;cursor:pointer;font-size:13px;font-weight:600">Input text (${nf(data.word_count)} words)</summary>
      <div class="card-body" style="border-top:1px solid var(--line-soft)">
        <pre class="mono small" style="white-space:pre-wrap;line-height:1.65;color:var(--text-2);max-height:420px;overflow:auto">${esc(data.input_text || "")}</pre>
      </div>
    </details>
    <div class="row mt-2" style="gap:8px">
      <button class="btn" type="button" id="hist-reuse">${icon("refresh", 15)}Open this text in the detector</button>
    </div>`;

  root.querySelector("#hist-reuse").addEventListener("click", () => {
    try {
      sessionStorage.setItem("humanText.pendingText", data.input_text || "");
    } catch {
      /* storage may be unavailable */
    }
    ctx.navigate("detector");
  });
}

export function detailBody(kind, result) {
  if (kind === "ai" || kind === "deep") {
    return `
      ${aiOverview(result)}
      ${
        (result.sentences || []).length
          ? `<section class="card">
              <div class="card-header"><h2 style="font-size:16px">Sentence map</h2><p class="card-sub">Saved sentence labels</p></div>
              <div class="card-body">${sentenceList(result.sentences || [], -1)}</div>
            </section>`
          : ""
      }
      ${kind === "deep" ? deepSections(result) : ""}
      ${warningsCard(result)}
      ${methodologyCard(result)}`;
  }
  if (kind === "humanize") return humanizerReport(result);
  if (kind === "grammar") return grammarReport(result);
  if (kind === "plagiarism") return plagiarismReport(result);
  if (kind === "document") {
    return `<section class="card"><div class="card-body"><p class="small muted">This entry references a stored document.</p></div></section>`;
  }
  return `<section class="card"><div class="card-body"><pre class="mono small" style="white-space:pre-wrap">${esc(JSON.stringify(result, null, 2))}</pre></div></section>`;
}

function summaryBadge(item) {
  const summary = item.summary || {};
  if (item.kind === "ai" || item.kind === "deep") {
    const classification = summary.classification;
    return `<span class="badge ${classification === "ai-leaning" ? "badge-red" : classification === "human-leaning" ? "badge-green" : "badge-amber"}">${summary.ai_percent != null ? `${Math.round(summary.ai_percent)}% AI est.` : "report"}</span>`;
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
