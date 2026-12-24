// Grammar & style review with individually applicable corrections.
import { api, downloadPost, errorMessage } from "../api.js";
import { Editor } from "../editor.js";
import { icon } from "../icons.js";
import { store } from "../store.js";
import {
  esc,
  nf,
  pct,
  toast,
  setBusy,
  errorBanner,
  severityBadge,
  debounce,
  languageOptionsMarkup,
} from "../ui.js";

const SAMPLE = `Their is a problem with the report. Each of the departments have submitted there numbers, but the data dont match. I think we should of reviewed it more careful before the meeting. The results was shared with the stakeholders yesterday and nobody couldnt find the missing figure.`;

function grammarLanguageOptions(selected) {
  const metaLanguages = store.state.meta?.languages?.length
    ? store.state.meta.languages
    : [{ id: "auto", label: "Auto-detect" }, { id: "en", label: "English" }];
  const expanded = metaLanguages.flatMap((language) =>
    language.id === "en"
      ? [
          { id: "en-US", label: "English (US)" },
          { id: "en-GB", label: "English (UK)" },
        ]
      : [language],
  );
  const preferred = selected === "en" ? "en-US" : selected === "de" ? "de-DE" : selected === "pt" ? "pt-PT" : selected;
  return languageOptionsMarkup(preferred, expanded);
}

const SEVERITY_TONE = { critical: "red", warning: "amber", style: "green" };

export async function renderGrammar(root, ctx) {
  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Grammar &amp; style</h1>
        <p class="lede">Spelling, agreement, clarity, and readability — with each suggestion applied to your text only when you accept it.</p>
      </div>
      <div class="page-head-actions">
        <span class="badge badge-blue">${icon("checkCircle", 12)}LanguageTool + local rules</span>
        <button class="btn" type="button" id="gr-sample">${icon("sparkles", 16)}Insert sample</button>
      </div>
    </div>

    <div class="workspace">
      <section class="card editor-card">
        <div class="editor-toolbar">
          <span class="text-2 small" style="font-weight:600">Draft</span>
          <span class="spacer"></span>
          <select class="select" id="gr-language" aria-label="Text language" style="width:auto;padding:6px 30px 6px 10px;font-size:12px">
            ${grammarLanguageOptions(store.state.settings?.language || "auto")}
          </select>
          <button class="btn btn-sm" type="button" id="gr-upload">${icon("upload", 14)}Upload</button>
          <button class="btn btn-sm btn-ghost" type="button" id="gr-clear">${icon("trash", 14)}Clear</button>
        </div>
        <div class="editor-shell" id="gr-editor-host"></div>
        <div class="editor-foot">
          <span class="legend"><span class="swatch swatch-red"></span>Critical</span>
          <span class="legend"><span class="swatch swatch-amber"></span>Warning</span>
          <span class="legend"><span class="swatch swatch-green"></span>Style</span>
          <span class="spacer"></span>
          <span id="gr-status" class="tiny faint">Ready</span>
          <span class="mono tiny faint" id="gr-count">0 words</span>
        </div>
        <div class="card-footer">
          <label class="toggle">
            <input type="checkbox" id="gr-lt" checked />
            <span class="track"></span>
            Use LanguageTool
          </label>
          <span class="spacer"></span>
          <button class="btn btn-primary" type="button" id="gr-run">${icon("checkCircle", 16)}Check grammar</button>
        </div>
      </section>

      <div class="result-column">
        <div class="result-scroll" id="gr-results"></div>
        <div id="gr-overlay"></div>
      </div>
    </div>
    <input type="file" id="gr-file" accept=".txt,.md,.docx,.pdf" hidden />`;

  const resultsNode = root.querySelector("#gr-results");
  const overlay = root.querySelector("#gr-overlay");
  const countNode = root.querySelector("#gr-count");
  const statusNode = root.querySelector("#gr-status");
  const runButton = root.querySelector("#gr-run");
  const ltToggle = root.querySelector("#gr-lt");
  const language = root.querySelector("#gr-language");
  if (store.draft.get("grammar.language")) language.value = store.draft.get("grammar.language");
  language.addEventListener("change", () => store.draft.set("grammar.language", language.value));

  let result = null;
  let issues = [];
  let checkedText = "";

  const persistDraft = debounce((text) => store.draft.set("grammar", text), 350);
  const editor = new Editor(root.querySelector("#gr-editor-host"), {
    value: store.draft.get("grammar") || "",
    placeholder: "Paste a draft. Grammar, spelling, punctuation, and style suggestions will appear here.",
    ariaLabel: "Draft to check",
    minHeight: 400,
    onInput: (text) => {
      persistDraft(text);
      countNode.textContent = `${nf(editor.wordCount())} words`;
      if (result) {
        statusNode.textContent = "Text changed — re-check";
        statusNode.className = "tiny text-amber";
      }
    },
    onSentenceClick: (span) => highlightIssue(span.index),
  });
  countNode.textContent = `${nf(editor.wordCount())} words`;

  resultsNode.innerHTML = introPanel();

  function setLoading(loading) {
    overlay.innerHTML = loading
      ? `<div class="loading-overlay">
          <span class="spinner spinner-lg text-accent"></span>
          <div class="stage">Checking spelling, grammar, and clarity…</div>
          <div class="stage-sub">LanguageTool and local rules run together. The public API is rate-limited, so long checks may take a moment.</div>
        </div>`
      : "";
    overlay.style.position = "relative";
  }

  function paintHighlights() {
    editor.setSentences(
      issues
        .filter((i) => Number.isFinite(i.start) && i.end > i.start)
        .map((i, index) => ({
          index,
          start: i.start,
          end: i.end,
          color: SEVERITY_TONE[i.severity] || "amber",
        })),
      editor.value,
    );
  }

  function highlightIssue(index) {
    const node = resultsNode.querySelector(`[data-issue-id="${CSS.escape(String(index))}"]`);
    if (!node) return;
    node.scrollIntoView({ behavior: "smooth", block: "nearest" });
    node.style.borderColor = "var(--accent)";
    setTimeout(() => {
      node.style.borderColor = "";
    }, 1400);
  }

  function renderResult() {
    const stats = result.stats || {};
    const readability = result.readability || {};
    const provider = result.provider || {};
    const providerOk = provider.status === "ok";
    const readabilityTone = (value) => {
      const v = Number(value) || 0;
      return v >= 60 ? "green" : v >= 40 ? "amber" : "red";
    };

    resultsNode.innerHTML = `
      <section class="card">
        <div class="card-header">
          <div><h2>Grammar report</h2><p class="card-sub">${esc(providerOk ? "LanguageTool + local rules" : "Local rules only")}</p></div>
          <div class="card-header-actions">
            <button class="btn btn-sm" type="button" data-gr-export="pdf">${icon("download", 14)}PDF</button>
            <button class="btn btn-sm" type="button" data-gr-export="md">${icon("download", 14)}Markdown</button>
            <button class="btn btn-sm btn-ghost" type="button" data-gr-export="json">JSON</button>
          </div>
        </div>
        <div class="card-body">
          <div class="grid grid-3">
            <div class="evidence-block"><h4>Critical</h4><div class="stat-value" style="font-size:27px;color:var(--red)">${nf(stats.critical)}</div><p class="tiny faint">errors that change meaning</p></div>
            <div class="evidence-block"><h4>Warnings</h4><div class="stat-value" style="font-size:27px;color:var(--amber)">${nf(stats.warnings)}</div><p class="tiny faint">likely mistakes</p></div>
            <div class="evidence-block"><h4>Style</h4><div class="stat-value" style="font-size:27px;color:var(--blue)">${nf(stats.style)}</div><p class="tiny faint">clarity and concision</p></div>
          </div>
          <div class="metric-list mt-3">
            <div class="metric-row">
              <span class="m-label">Issues per 100 words</span>
              <span class="meter meter-${Number(stats.errors_per_100_words) <= 1 ? "green" : Number(stats.errors_per_100_words) <= 4 ? "amber" : "red"}"><span style="width:${Math.min(100, (Number(stats.errors_per_100_words) || 0) * 12)}%"></span></span>
              <span class="m-value">${nf(stats.errors_per_100_words, 2)}</span>
            </div>
            <div class="metric-row">
              <span class="m-label">Readability (Flesch)</span>
              <span class="meter meter-${readabilityTone(readability.flesch)}"><span style="width:${Math.min(100, Number(readability.flesch) || 0)}%"></span></span>
              <span class="m-value">${esc(readability.flesch ?? "—")}</span>
            </div>
          </div>
          <div class="row-between mt-2 tiny faint">
            <span>${esc(readability.label || "Readability unavailable")} · grade ${esc(readability.grade ?? "—")}</span>
            <span>${esc(provider.name ? `Provider: ${provider.name}` : "Provider: local rules")}</span>
          </div>
          ${
            providerOk
              ? ""
              : `<div class="alert alert-amber mt-2">${icon("alertTriangle")}<div><strong>LanguageTool was not available.</strong><br>${esc(provider.message || "Only local rules were used. Results may be less complete.")}</div></div>`
          }
        </div>
        <div class="card-footer">
          <button class="btn btn-sm" type="button" id="gr-fix-all" ${issues.length ? "" : "disabled"}>${icon("check", 14)}Fix all safe suggestions</button>
          <button class="btn btn-sm btn-ghost" type="button" id="gr-copy-corrected">${icon("copy", 14)}Copy current text</button>
          <span class="spacer"></span>
          <span class="tiny faint" id="gr-remaining">${nf(issues.length)} issue(s) shown</span>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div><h2 style="font-size:17px">Suggestions</h2><p class="card-sub">Apply one at a time — offsets are updated after each fix</p></div>
          <div class="card-header-actions"><span class="badge badge-muted">${nf(issues.length)}</span></div>
        </div>
        <div class="card-body">
          ${
            issues.length
              ? `<div class="grid" style="gap:9px">${issues.map((issue, index) => issueCard(issue, index)).join("")}</div>`
              : `<div class="alert alert-green">${icon("checkCircle")}<div><strong>No issues found.</strong><br>
                  That means the checked rules found nothing — it is not a guarantee that the text is perfect.</div></div>`
          }
        </div>
      </section>

      ${warningsCard(result)}
      ${methodologyCard(result)}`;

    paintHighlights();
    statusNode.textContent = issues.length ? `${issues.length} suggestion(s)` : "No issues found";
    statusNode.className = issues.length ? "tiny text-amber" : "tiny text-green";

    resultsNode.querySelectorAll("[data-apply]").forEach((button) => {
      button.addEventListener("click", () => applyIssue(Number(button.dataset.apply), button));
    });
    resultsNode.querySelectorAll("[data-suggestion]").forEach((button) => {
      button.addEventListener("click", () => applyReplacement(Number(button.dataset.issue), button.dataset.suggestion, button));
    });
    resultsNode.querySelectorAll("[data-issue-id]").forEach((card) => {
      card.addEventListener("click", (event) => {
        if (event.target.closest("button")) return;
        const issue = issues[Number(card.dataset.issueId)];
        if (!issue) return;
        editor.selectSpan(issue.start, issue.end);
      });
    });
    resultsNode.querySelectorAll("[data-select-issue]").forEach((button) => {
      button.addEventListener("click", () => {
        const issue = issues[Number(button.dataset.selectIssue)];
        if (!issue) return;
        editor.selectSpan(issue.start, issue.end);
        editor.focus();
      });
    });
    resultsNode.querySelector("#gr-fix-all")?.addEventListener("click", (event) => fixAll(event.currentTarget));
    resultsNode.querySelector("#gr-copy-corrected")?.addEventListener("click", async (event) => {
      try {
        await navigator.clipboard.writeText(editor.value);
        toast("Current text copied.", { type: "ok" });
      } catch {
        editor.selectSpan(0, editor.value.length);
        toast("Select the text and copy manually.", { type: "info" });
      }
    });
    resultsNode.querySelectorAll("[data-gr-export]").forEach((button) => {
      button.addEventListener("click", () => exportReport(button.dataset.grExport, button));
    });
  }

  async function applyReplacement(issueIndex, replacement, button) {
    const issue = issues[issueIndex];
    if (!issue) return;
    const original = issue;
    setBusy(button, true, "");
    try {
      const data = await api.post("/api/grammar/apply", {
        text: editor.value,
        corrections: [{ start: issue.start, end: issue.end, replacement }],
      });
      commitCorrections(data, [original]);
      toast("Suggestion applied.", { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
      setBusy(button, false);
    }
  }

  async function applyIssue(issueIndex, button) {
    const issue = issues[issueIndex];
    if (!issue) return;
    const replacement = issue.replacement ?? issue.suggestions?.[0];
    if (replacement == null) {
      toast("This suggestion has no automatic replacement. Edit it manually.", { type: "info" });
      return;
    }
    await applyReplacement(issueIndex, replacement, button);
  }

  async function fixAll(button) {
    const corrections = issues
      .filter((i) => i.replacement != null)
      .map((i) => ({ start: i.start, end: i.end, replacement: i.replacement }));
    if (!corrections.length) {
      toast("There are no automatic replacements to apply.", { type: "info" });
      return;
    }
    setBusy(button, true, "Applying…");
    try {
      const data = await api.post("/api/grammar/apply", { text: editor.value, corrections });
      commitCorrections(data, corrections);
      const skipped = (data.skipped || []).length;
      toast(
        `${(data.applied || []).length} suggestion(s) applied${skipped ? `, ${skipped} skipped due to overlap` : ""}.`,
        { type: "ok", title: "Fixes applied" },
      );
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
    } finally {
      setBusy(button, false);
    }
  }

  function commitCorrections(data, corrections) {
    const applied = data.applied || corrections;
    editor.setText(data.text);
    const words = Math.max(1, editor.wordCount());
    countNode.textContent = `${nf(editor.wordCount())} words`;
    issues = rebaseIssues(issues, applied);
    result = {
      ...result,
      corrected_text: data.text,
      stats: {
        ...(result.stats || {}),
        total: issues.length,
        critical: issues.filter((i) => i.severity === "critical").length,
        warnings: issues.filter((i) => i.severity === "warning").length,
        style: issues.filter((i) => i.severity === "style").length,
        errors_per_100_words: Math.round((issues.length / words) * 10000) / 100,
      },
    };
    renderResult();
  }

  async function run() {
    const text = editor.value;
    if (!text.trim()) {
      toast("Paste a draft first.", { type: "error", title: "Nothing to check" });
      editor.focus();
      return;
    }
    setBusy(runButton, true, "Checking…");
    setLoading(true);
    try {
      const data = await api.post("/api/grammar/check", {
        text,
        language: language.value,
        use_languagetool: ltToggle.checked,
        save: true,
      });
      result = data;
      issues = [...(data.issues || [])];
      checkedText = text;
      renderResult();
      toast(
        issues.length
          ? `Found ${issues.length} suggestion(s). Review them before applying.`
          : "No issues found by the checked rules.",
        { type: issues.length ? "info" : "ok", title: "Grammar report ready" },
      );
    } catch (error) {
      resultsNode.insertAdjacentHTML("afterbegin", errorBanner(errorMessage(error)));
      toast(errorMessage(error), { type: "error", title: "Grammar check failed" });
    } finally {
      setBusy(runButton, false);
      setLoading(false);
    }
  }

  async function exportReport(format, button) {
    if (!result) return;
    setBusy(button, true, "Exporting…");
    try {
      await downloadPost(
        "/api/export/report",
        {
          kind: "grammar",
          title: "HumanText grammar report",
          result: { ...result, issues },
          format,
        },
        `humantext-grammar-report.${format}`,
      );
      toast(`Report exported as ${format.toUpperCase()}.`, { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
    } finally {
      setBusy(button, false);
    }
  }

  runButton.addEventListener("click", run);

  root.querySelector("#gr-sample").addEventListener("click", () => {
    editor.setText(SAMPLE);
    countNode.textContent = `${nf(editor.wordCount())} words`;
    toast("Sample with several grammar problems inserted.", { type: "info" });
  });
  root.querySelector("#gr-clear").addEventListener("click", () => {
    editor.setText("");
    result = null;
    issues = [];
    checkedText = "";
    resultsNode.innerHTML = introPanel();
    countNode.textContent = "0 words";
    statusNode.textContent = "Ready";
    statusNode.className = "tiny faint";
    store.draft.clear("grammar");
  });

  const fileInput = root.querySelector("#gr-file");
  root.querySelector("#gr-upload").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    const button = root.querySelector("#gr-upload");
    setBusy(button, true, "Reading…");
    try {
      const data = await api.upload("/api/documents/upload", file, { save: false });
      editor.setText(data.text);
      countNode.textContent = `${nf(editor.wordCount())} words`;
      toast(`Loaded ${data.name} · ${nf(data.words)} words.`, { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error", title: "Could not read file" });
    } finally {
      setBusy(button, false);
      fileInput.value = "";
    }
  });
}

/* ------------------------------------------------------------------------- */
/* Rebase offsets after corrections                                           */
/* ------------------------------------------------------------------------- */

function rebaseIssues(issues, applied) {
  const sorted = [...applied].sort((a, b) => a.start - b.start);
  return issues
    .map((issue) => {
      if (sorted.some((a) => a.start === issue.start && a.end === issue.end)) return null;
      let start = issue.start;
      let end = issue.end;
      for (const a of sorted) {
        if (a.end <= issue.start) {
          const delta = a.replacement.length - (a.end - a.start);
          start += delta;
          end += delta;
        } else if (a.start < issue.end && a.end > issue.start) {
          return null;
        }
      }
      return { ...issue, start, end };
    })
    .filter(Boolean);
}

/* ------------------------------------------------------------------------- */
/* Rendering                                                                  */
/* ------------------------------------------------------------------------- */

function issueCard(issue, index) {
  const tone = SEVERITY_TONE[issue.severity] || "amber";
  const suggestions = [...new Set([issue.replacement, ...(issue.suggestions || [])].filter((s) => s != null && s !== ""))];
  return `<article class="issue-card" data-issue-id="${index}" style="cursor:pointer">
    <div class="issue-head">
      <span class="severity-dot sev-${issue.severity === "critical" ? "critical" : issue.severity === "style" ? "style" : "warning"}"></span>
      ${severityBadge(issue.severity)}
      <span class="badge badge-muted">${esc(issue.category || "grammar")}</span>
      <span class="spacer"></span>
      <span class="tiny mono faint">${esc(issue.source || "")}${issue.rule_id ? ` · ${esc(issue.rule_id)}` : ""}</span>
    </div>
    <p class="issue-msg">${esc(issue.message)}</p>
    <div class="issue-fix">
      <span class="tiny faint">Text:</span>
      <code>${esc(issue.original)}</code>
      ${
        suggestions.length
          ? `<span class="arrow">→</span>${suggestions
              .slice(0, 4)
              .map(
                (s, i) => `<button class="btn btn-sm ${i === 0 ? "btn-primary" : ""}" type="button" data-suggestion="${esc(s)}" data-issue="${index}">${esc(s)}</button>`,
              )
              .join("")}`
          : `<span class="tiny faint">No automatic replacement</span>`
      }
    </div>
    ${issue.explanation ? `<p class="tiny faint mt-1">${esc(issue.explanation)}</p>` : ""}
    <div class="issue-actions">
      ${suggestions.length ? `<button class="btn btn-sm" type="button" data-apply="${index}">${icon("check", 13)}Apply</button>` : ""}
      <button class="btn btn-sm btn-ghost" type="button" data-select-issue="${index}">${icon("search", 13)}Select in text</button>
    </div>
  </article>`;
}

export function grammarReport(result) {
  const stats = result.stats || {};
  const readability = result.readability || {};
  const issues = result.issues || [];
  return `
    <section class="card">
      <div class="card-header">
        <div><h2>Grammar report</h2><p class="card-sub">${esc(result.provider?.name || "Local rules")}</p></div>
        <div class="card-header-actions">
          <span class="badge badge-red">${nf(stats.critical)} critical</span>
          <span class="badge badge-amber">${nf(stats.warnings)} warnings</span>
          <span class="badge badge-blue">${nf(stats.style)} style</span>
        </div>
      </div>
      <div class="card-body">
        <div class="grid grid-3">
          <div class="evidence-block"><h4>Issues</h4><div class="stat-value" style="font-size:26px">${nf(stats.total)}</div></div>
          <div class="evidence-block"><h4>Per 100 words</h4><div class="stat-value" style="font-size:26px">${nf(stats.errors_per_100_words, 2)}</div></div>
          <div class="evidence-block"><h4>Flesch reading</h4><div class="stat-value" style="font-size:26px">${esc(readability.flesch ?? "—")}</div><p class="tiny faint">${esc(readability.label || "")}</p></div>
        </div>
      </div>
    </section>
    <section class="card">
      <div class="card-header"><h2 style="font-size:16px">Suggestions</h2><div class="card-header-actions"><span class="badge badge-muted">${nf(issues.length)}</span></div></div>
      <div class="card-body">
        ${
          issues.length
            ? `<div class="grid" style="gap:9px">${issues
                .map(
                  (issue) => `<article class="issue-card">
                    <div class="issue-head">
                      ${severityBadge(issue.severity)}
                      <span class="badge badge-muted">${esc(issue.category || "grammar")}</span>
                      <span class="spacer"></span>
                      <span class="tiny mono faint">${esc(issue.rule_id || issue.source || "")}</span>
                    </div>
                    <p class="issue-msg">${esc(issue.message)}</p>
                    <div class="issue-fix">
                      <code>${esc(issue.original)}</code>
                      ${issue.replacement ? `<span class="arrow">→</span><code>${esc(issue.replacement)}</code>` : ""}
                    </div>
                  </article>`,
                )
                .join("")}</div>`
            : `<div class="alert alert-green">${icon("checkCircle")}<div>No issues were found by the checked rules.</div></div>`
        }
      </div>
    </section>`;
}

function introPanel() {
  return `<section class="card">
    <div class="card-header"><div><h2>Grammar, without the guesswork</h2><p class="card-sub">Suggestions are applied only when you accept them</p></div></div>
    <div class="card-body">
      <ul class="reason-list">
        <li><strong>LanguageTool</strong> covers spelling, grammar, punctuation, and phrasing when the API is reachable.</li>
        <li><strong>Local rules</strong> catch common agreement, article, preposition, spacing, and wordiness problems offline.</li>
        <li><strong>Individual fixes</strong> keep you in control. Offsets are rebased after every correction.</li>
        <li><strong>Readability</strong> is reported separately from correctness — plain writing is not an error.</li>
      </ul>
      <div class="alert alert-blue mt-3">${icon("info")}<div><strong>Rule-based, not authoritative.</strong> Grammar suggestions can be wrong. Read each one before applying, especially for technical or creative text.</div></div>
    </div>
  </section>`;
}

function warningsCard(result) {
  const list = result.warnings || [];
  if (!list.length) return "";
  return `<section class="card">
    <div class="card-header"><h2 style="font-size:16px">Provider notes</h2></div>
    <div class="card-body"><ul class="reason-list">${list.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>
  </section>`;
}

function methodologyCard(result) {
  const items = result.methodology || [];
  if (!items.length) return "";
  return `<details class="card">
    <summary style="padding:13px 18px;cursor:pointer;font-size:13px;font-weight:600">Methodology</summary>
    <div class="card-body" style="border-top:1px solid var(--line-soft)">
      <ul class="reason-list">${items.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
    </div>
  </details>`;
}
