// Meaning-preserving humanizer: modes, comparison, preservation audit, exports.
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
  copyText,
  debounce,
  formatDate,
} from "../ui.js";
import { colorForVerdict } from "../ui.js";

const FALLBACK_MODES = [
  { id: "light", label: "Light editing", description: "Fix only clear language problems; preserve voice." },
  { id: "balanced", label: "Balanced editing", description: "Improve vocabulary, rhythm, and readability." },
  { id: "advanced", label: "Advanced editing", description: "Thorough editorial rewrite that keeps every fact." },
  { id: "academic", label: "Academic editing", description: "Precise, formal academic register." },
  { id: "conversational", label: "Natural conversational", description: "Plain, direct language with natural rhythm." },
  { id: "professional", label: "Professional", description: "Concise, polished business language." },
];

const SAMPLE = `In order to utilize the system, it is important to note that users must commence the onboarding process at their earliest convenience. Moreover, the implementation of the new framework has been demonstrated to facilitate a significant enhancement in operational efficiency. Furthermore, stakeholders should be cognizant of the fact that the aforementioned changes will be rolled out across all departments by Q3 2026.`;

export async function renderHumanizer(root, ctx) {
  const modes = store.state.meta?.humanizer_modes?.length ? store.state.meta.humanizer_modes : FALLBACK_MODES;
  const defaultMode = store.state.settings?.humanizer_mode || "balanced";

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Humanizer</h1>
        <p class="lede">Editorial rewriting that protects facts, numbers, dates, citations, names, and terminology — then verifies what survived.</p>
      </div>
      <div class="page-head-actions">
        <span class="badge badge-violet">${icon("scale", 12)}Meaning checks</span>
        <button class="btn" type="button" id="hum-load-doc">${icon("database", 16)}Load saved document</button>
        <button class="btn" type="button" id="hum-sample">${icon("sparkles", 16)}Insert sample</button>
      </div>
    </div>

    <div class="workspace">
      <div class="grid" style="gap:14px">
        <section class="card">
          <div class="card-header">
            <div><h2 style="font-size:16px">Editing mode</h2><p class="card-sub">Each mode changes how conservative the rewrite is</p></div>
            <div class="card-header-actions"><span class="badge badge-muted" id="hum-mode-label">${esc(modes.find((m) => m.id === defaultMode)?.label || "Balanced editing")}</span></div>
          </div>
          <div class="card-body">
            <div class="mode-grid" id="hum-modes">
              ${modes
                .map(
                  (mode) => `<button type="button" class="mode-card" data-mode="${esc(mode.id)}" aria-pressed="${mode.id === defaultMode}">
                    <strong>${esc(mode.label)}</strong>
                    <span>${esc(mode.description)}</span>
                  </button>`,
                )
                .join("")}
            </div>
          </div>
        </section>

        <section class="card editor-card">
          <div class="editor-toolbar">
            <span class="text-2 small" style="font-weight:600">Draft</span>
            <span class="spacer"></span>
            <label class="tiny faint" for="hum-provider">Engine</label>
            <select class="select" id="hum-provider" style="width:auto;padding:6px 30px 6px 10px;font-size:12px">
              <option value="auto">Auto (recommended)</option>
              <option value="local">Local editorial engine</option>
              <option value="llm" id="hum-llm-option">AI rewrite (LLM)</option>
            </select>
            <button class="btn btn-sm" type="button" id="hum-upload">${icon("upload", 14)}Upload</button>
            <button class="btn btn-sm btn-ghost" type="button" id="hum-clear">${icon("trash", 14)}Clear</button>
          </div>
          <div class="editor-shell" id="hum-editor-host"></div>
          <div class="editor-foot">
            <span class="tiny faint" id="hum-provider-note">The built-in engine works without an API key.</span>
            <span class="spacer"></span>
            <span class="mono tiny faint" id="hum-count">0 words</span>
          </div>
          <div class="card-footer">
            <label class="toggle">
              <input type="checkbox" id="hum-save" checked />
              <span class="track"></span>
              Save report to history
            </label>
            <span class="spacer"></span>
            <button class="btn btn-primary" type="button" id="hum-run">${icon("quill", 16)}Humanize text</button>
          </div>
        </section>

        <section class="card" id="hum-inline" hidden>
          <div class="card-header">
            <div>
              <h2 style="font-size:16px">Humanized text</h2>
              <p class="card-sub" id="hum-inline-sub">Ready below the original draft</p>
            </div>
            <div class="card-header-actions">
              <button class="btn btn-sm" type="button" id="hum-inline-copy">${icon("copy", 14)}Copy</button>
              <button class="btn btn-sm btn-primary" type="button" id="hum-inline-use">${icon("check", 14)}Use this text</button>
            </div>
          </div>
          <div class="card-body">
            <div class="revised-preview" id="hum-inline-body" tabindex="0" role="textbox" aria-readonly="true" aria-label="Humanized text"></div>
            <p class="tiny faint mt-2" id="hum-inline-note">This preview follows your selections. Use “Use this text” to move it into the draft above.</p>
          </div>
        </section>
      </div>

      <div class="result-column">
        <div class="result-scroll" id="hum-results"></div>
        <div id="hum-overlay"></div>
      </div>
    </div>

    <input type="file" id="hum-file" accept=".txt,.md,.docx,.pdf" hidden />
    <div id="hum-doc-picker"></div>`;

  const resultsNode = root.querySelector("#hum-results");
  const overlay = root.querySelector("#hum-overlay");
  const countNode = root.querySelector("#hum-count");
  const runButton = root.querySelector("#hum-run");
  const providerSelect = root.querySelector("#hum-provider");
  const providerNote = root.querySelector("#hum-provider-note");
  const saveToggle = root.querySelector("#hum-save");
  const modeLabel = root.querySelector("#hum-mode-label");
  const inlineCard = root.querySelector("#hum-inline");
  const inlineSub = root.querySelector("#hum-inline-sub");
  const inlineBody = root.querySelector("#hum-inline-body");
  const inlineNote = root.querySelector("#hum-inline-note");

  let mode = defaultMode;
  let result = null;
  let accepted = new Set();
  let currentText = "";
  let undoText = "";
  let llmConfigured = false;
  let busy = false;

  const persistDraft = debounce((text) => store.draft.set("humanizer", text), 350);
  const editor = new Editor(root.querySelector("#hum-editor-host"), {
    value: store.draft.get("humanizer") || "",
    placeholder: "Paste the draft you want to improve. The engine preserves numbers, dates, citations, names, and technical terms.",
    ariaLabel: "Draft to humanize",
    minHeight: 360,
    onInput: (text) => {
      persistDraft(text);
      countNode.textContent = `${nf(editor.wordCount())} words`;
    },
  });
  countNode.textContent = `${nf(editor.wordCount())} words`;

  resultsNode.innerHTML = humanizerIntro();

  root.querySelectorAll("[data-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      mode = button.dataset.mode;
      root.querySelectorAll("[data-mode]").forEach((node) => node.setAttribute("aria-pressed", String(node.dataset.mode === mode)));
      const found = modes.find((m) => m.id === mode);
      modeLabel.textContent = found?.label || mode;
      store.patchSettings({ humanizer_mode: mode });
    });
  });

  try {
    const providers = await api.get("/api/providers");
    const llm = (providers.providers || []).find((p) => p.id === "llm_humanizer");
    llmConfigured = Boolean(llm?.configured);
    if (!llmConfigured) {
      const option = root.querySelector("#hum-llm-option");
      option.disabled = true;
      option.textContent = "LLM provider (not configured)";
      providerNote.textContent = "No AI model is available. The local editorial engine is used and makes conservative rule-based edits.";
    } else {
      const option = root.querySelector("#hum-llm-option");
      if (option) option.textContent = "AI rewrite (LLM)";
      providerNote.textContent = `${llm.detail || "An AI model is configured."} Long drafts can take a few minutes; preservation checks still gate the output.`;
    }
  } catch {
    providerNote.textContent = "Provider status unavailable; the local editorial engine still works.";
  }

  let loadingTimer = null;

  function setStage(text) {
    const node = overlay.querySelector("#hum-stage-text");
    if (node) node.textContent = text;
  }

  function setLoading(loading, stage) {
    if (loadingTimer) {
      clearInterval(loadingTimer);
      loadingTimer = null;
    }
    if (!loading) {
      overlay.innerHTML = "";
      return;
    }
    const started = Date.now();
    overlay.innerHTML = `<div class="loading-overlay">
        <div class="preservation-banner" style="border:0;background:transparent;flex-direction:column;align-items:center;gap:8px">
          <span class="spinner spinner-lg text-accent"></span>
          <div style="text-align:center">
            <div class="stage"><span id="hum-stage-text">${esc(stage || "Rewriting…")}</span> <span class="mono tiny faint" id="hum-elapsed">0s</span></div>
            <div class="stage-sub">Numbers, citations, URLs, names, and technical terms are protected before editing and verified after.</div>
          </div>
        </div>
      </div>`;
    overlay.style.position = "relative";
    loadingTimer = setInterval(() => {
      if (!document.body.contains(overlay)) {
        clearInterval(loadingTimer);
        loadingTimer = null;
        return;
      }
      const node = overlay.querySelector("#hum-elapsed");
      if (node) node.textContent = `${Math.floor((Date.now() - started) / 1000)}s`;
    }, 1000);
  }

  async function waitForJob(id, usingLLM) {
    const started = Date.now();
    while (Date.now() - started < 17 * 60 * 1000) {
      await new Promise((resolve) => setTimeout(resolve, 2000));
      let job;
      try {
        job = await api.get(`/api/humanize/jobs/${encodeURIComponent(id)}`);
      } catch (error) {
        if (error?.status === 429) continue; /* keep polling; the job continues on the server */
        if (error?.status === 404) {
          throw new Error("This rewrite job expired before it finished. Try again with a shorter draft.");
        }
        throw error;
      }
      if (job.status === "done" && job.result) return job.result;
      if (job.status === "error") throw new Error(job.error || "The rewrite failed.");
      if (usingLLM) setStage("The local AI model is rewriting your draft. Long drafts can take a few minutes.");
    }
    throw new Error("The rewrite took too long and was stopped. Try a shorter draft, or choose the local editorial engine.");
  }

  function renderInline(revision) {
    if (!result || !revision.trim()) {
      inlineCard.hidden = true;
      inlineBody.textContent = "";
      return;
    }
    const p = result.preservation || {};
    const engineLabel =
      result.engine_label || (result.engine === "llm" ? "Local AI rewrite" : "Local editorial engine");
    const verdict = p.verdict === "preserved" ? "meaning checks passed" : "review recommended";
    inlineCard.hidden = false;
    inlineBody.textContent = revision;
    inlineSub.textContent = `${engineLabel} · ${verdict} · ${pct((Number(p.similarity) || 0) * 100, 0)} similar`;
    const rejected = (result.changes || []).length - accepted.size;
    inlineNote.textContent =
      rejected > 0
        ? `${nf(rejected)} generated change(s) are currently rejected, so they are excluded from this preview. Use “Use this text” to move it into the draft above.`
        : "This is the full generated rewrite. Use “Use this text” to move it into the draft above.";
  }

  function replaceDraft() {
    if (!currentText.trim()) return;
    undoText = editor.value;
    editor.setText(currentText);
    countNode.textContent = `${nf(editor.wordCount())} words`;
    toast("Draft replaced with the current selection. Use Undo to restore the previous draft.", {
      type: "ok",
      title: "Draft updated",
      timeout: 6000,
    });
    showUndo();
  }

  function buildRevision() {
    if (!result) return "";
    const changes = result.changes || [];
    let output = result.original;
    const chosen = changes
      .filter((c) => accepted.has(c.id))
      .sort((a, b) => b.start - a.start);
    for (const change of chosen) {
      output = output.slice(0, change.start) + change.revised + output.slice(change.end);
    }
    return output;
  }

  function renderResult() {
    const p = result.preservation || {};
    const stats = result.stats || {};
    const changes = result.changes || [];
    const engineLabel = result.engine_label || (result.engine === "llm" ? "Local AI rewrite" : "Local editorial engine");
    const isFullRewrite =
      result.engine === "llm" &&
      changes.length === 1 &&
      Number(changes[0].start) === 0 &&
      Number(changes[0].end) === (result.original || "").length;
    const revision = buildRevision();
    currentText = revision;
    const unchangedCount = changes.length - accepted.size;

    resultsNode.innerHTML = `
      <section class="card">
        <div class="card-header">
          <div><h2>Humanization report</h2><p class="card-sub">${esc(result.mode_label || result.mode)} · ${esc(engineLabel)}</p></div>
          <div class="card-header-actions">
            <button class="btn btn-sm" type="button" data-hum-export="pdf">${icon("download", 14)}PDF</button>
            <button class="btn btn-sm" type="button" data-hum-export="md">${icon("download", 14)}Markdown</button>
            <button class="btn btn-sm btn-ghost" type="button" data-hum-export="json">JSON</button>
          </div>
        </div>
        <div class="card-body">
          ${preservationBanner(p)}
          ${aiCheckCard(result.ai_check)}
          <div class="grid grid-3 mt-2">
            <div class="evidence-block"><h4>Changes</h4><div class="stat-value" style="font-size:25px">${isFullRewrite ? `<span style="font-size:19px">Full rewrite</span>` : `${nf(accepted.size)}<small style="font-size:12px"> / ${nf(changes.length)}</small>`}</div><p class="tiny faint">${isFullRewrite ? (accepted.size ? "accepted" : "rejected") : "selected of generated"}</p></div>
            <div class="evidence-block"><h4>Meaning similarity</h4><div class="stat-value" style="font-size:25px">${pct((Number(p.similarity) || 0) * 100, 0)}</div><p class="tiny faint">TF-IDF + lexical${p.embedding_similarity != null ? " + embeddings" : ""}</p></div>
            <div class="evidence-block"><h4>Word change</h4><div class="stat-value" style="font-size:25px;color:${(stats.word_delta || 0) < 0 ? "var(--green)" : "var(--text)"}">${stats.word_delta > 0 ? "+" : ""}${nf(stats.word_delta)}</div><p class="tiny faint">${nf(stats.before?.words)} → ${nf(stats.after?.words)} words (full revision)</p></div>
          </div>
          <div class="grid grid-2 mt-2">
            <div class="check-grid">${preservationChecks(p)}</div>
            <div class="evidence-block">
              <h4>Readability</h4>
              <p class="small muted mt-1">Before: <strong>${esc(stats.before?.readability?.label || "—")}</strong> (Flesch ${esc(stats.before?.readability?.flesch ?? "—")})</p>
              <p class="small muted">After: <strong>${esc(stats.after?.readability?.label || "—")}</strong> (Flesch ${esc(stats.after?.readability?.flesch ?? "—")})</p>
              <p class="tiny faint mt-2">${nf(stats.before?.sentences)} → ${nf(stats.after?.sentences)} sentences · lexical diversity ${pct((Number(stats.after?.lexical_diversity) || 0) * 100, 0)}</p>
            </div>
          </div>
        </div>
        <div class="card-footer">
          <button class="btn btn-sm" type="button" id="hum-accept-all">${icon("check", 14)}Accept all</button>
          <button class="btn btn-sm btn-ghost" type="button" id="hum-reject-all">${icon("x", 14)}Reject all</button>
          <button class="btn btn-sm" type="button" id="hum-regenerate">${icon("refresh", 14)}Regenerate</button>
          <span class="spacer"></span>
          <button class="btn btn-sm btn-primary" type="button" id="hum-replace">${icon("arrowRight", 14)}Replace draft</button>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div><h2 style="font-size:16px">Original vs revised</h2><p class="card-sub">The revised text updates as you accept or reject changes</p></div>
          <div class="card-header-actions">
            <button class="btn btn-sm" type="button" id="hum-copy">${icon("copy", 14)}Copy</button>
            <button class="btn btn-sm" type="button" id="hum-download">${icon("download", 14)}Download</button>
          </div>
        </div>
        <div class="card-body">
          <div class="row-between mb-1">
            <span class="tiny mono faint">WORD-LEVEL DIFF</span>
            <span class="tiny faint">${unchangedCount} generated change(s) currently rejected</span>
          </div>
          <div class="diff-box">${diffHtml(result.diff || [])}</div>
          <div class="row mt-2" style="gap:8px;flex-wrap:wrap">
            <select class="select" id="hum-download-format" style="width:auto;padding:6px 30px 6px 10px;font-size:12px">
              <option value="txt">TXT</option>
              <option value="md">Markdown</option>
              <option value="docx">DOCX</option>
              <option value="pdf">PDF</option>
            </select>
            <span class="tiny faint">Downloads the current selection.</span>
          </div>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div><h2 style="font-size:16px">Change review</h2><p class="card-sub">${isFullRewrite ? "This is a complete AI rewrite; the comparison below shows every edit." : "Each change is reversible. “Try another” asks for a fresh rewrite of that sentence."}</p></div>
        </div>
        <div class="card-body">
          ${isFullRewrite ? `<div class="alert alert-blue">${icon("info")}<div><strong>Full rewrite generated.</strong> Use <strong>Accept all</strong> or <strong>Reject all</strong> above, then <strong>Replace draft</strong>. Read the word-level comparison before replacing your text.</div></div>` : changes.length ? `<div class="grid" style="gap:9px" id="hum-change-list">${changes.map(changeCard).join("")}</div>` : `<div class="alert alert-blue">${icon("info")}<div>No safe improvements were found for this text in the selected mode. The draft was left unchanged.</div></div>`}
        </div>
      </section>

      ${warnings(result)}
      ${p.warnings?.length || p.contradictions?.length || p.missing_information?.length ? contradictionsCard(p) : ""}
      ${methodology(result)}`;

    countNode.textContent = `${nf(editor.wordCount())} words`;
    renderInline(revision);
    bindResult();
  }

  function bindResult() {
    resultsNode.querySelectorAll("[data-hum-export]").forEach((button) => {
      button.addEventListener("click", () => exportReport(button.dataset.humExport, button));
    });
    resultsNode.querySelector("#hum-accept-all")?.addEventListener("click", () => {
      accepted = new Set((result.changes || []).map((c) => c.id));
      renderResult();
    });
    resultsNode.querySelector("#hum-reject-all")?.addEventListener("click", () => {
      accepted = new Set();
      renderResult();
      toast("All generated changes rejected. The draft is unchanged on the right.", { type: "info" });
    });
    resultsNode.querySelector("#hum-regenerate")?.addEventListener("click", () => run({ regenerate: true }));
    resultsNode.querySelector("#hum-replace")?.addEventListener("click", replaceDraft);
    resultsNode.querySelector("#hum-copy")?.addEventListener("click", async () => {
      await copyText(currentText);
      toast("Revised text copied.", { type: "ok" });
    });
    resultsNode.querySelector("#hum-download")?.addEventListener("click", () => {
      downloadDocument(resultsNode.querySelector("#hum-download-format")?.value || "txt");
    });

    resultsNode.querySelectorAll("[data-change-toggle]").forEach((node) => {
      node.addEventListener("click", () => {
        const id = node.dataset.changeToggle;
        if (accepted.has(id)) accepted.delete(id);
        else accepted.add(id);
        renderResult();
      });
    });
    resultsNode.querySelectorAll("[data-change-regenerate]").forEach((node) => {
      node.addEventListener("click", () => regenerateChange(node.dataset.changeRegenerate, node));
    });
  }

  async function regenerateChange(id, button) {
    const change = (result?.changes || []).find((c) => c.id === id);
    if (!change) return;
    setBusy(button, true, "Trying…");
    try {
      const data = await api.post("/api/humanize/sentence", {
        sentence: change.original,
        context: editor.value.slice(0, 20000),
        mode,
        seed: Math.floor(Math.random() * 1_000_000),
      });
      if (!data.changed) {
        toast(data.reasons?.[0] || "No safe alternative improved that sentence.", { type: "info" });
        return;
      }
      change.revised = data.revised;
      change.reasons = [...new Set([...(change.reasons || []), ...(data.reasons || [])])].slice(0, 6);
      accepted.add(change.id);
      renderResult();
      toast("Sentence variation updated. Review the new wording.", { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
    } finally {
      setBusy(button, false);
    }
  }

  async function exportReport(format, button) {
    if (!result) return;
    setBusy(button, true, "Exporting…");
    try {
      await downloadPost(
        "/api/export/report",
        {
          kind: "humanize",
          title: "HumanText humanization report",
          result: { ...result, revised: currentText },
          format,
        },
        `humantext-humanize-report.${format}`,
      );
      toast(`Report exported as ${format.toUpperCase()}.`, { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
    } finally {
      setBusy(button, false);
    }
  }

  async function downloadDocument(format) {
    if (!currentText.trim()) {
      toast("There is no revised text to download yet.", { type: "error" });
      return;
    }
    const button = resultsNode.querySelector("#hum-download");
    setBusy(button, true, "Exporting…");
    try {
      await downloadPost(
        "/api/export/document",
        { text: currentText, title: "Humanized draft", format },
        `humanized-draft.${format}`,
      );
      toast(`Document exported as ${format.toUpperCase()}.`, { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
    } finally {
      setBusy(button, false);
    }
  }

  function showUndo() {
    let bar = resultsNode.querySelector("#hum-undo-bar");
    if (bar) bar.remove();
    bar = document.createElement("div");
    bar.id = "hum-undo-bar";
    bar.className = "alert alert-blue mt-2";
    bar.innerHTML = `${icon("info")}<div class="row-between" style="width:100%"><span>Draft replaced.</span><button class="btn btn-sm" type="button">${icon("refresh", 14)}Undo replace</button></div>`;
    bar.querySelector("button").addEventListener("click", () => {
      const previous = editor.value;
      editor.setText(undoText);
      undoText = previous;
      countNode.textContent = `${nf(editor.wordCount())} words`;
      toast("Previous draft restored.", { type: "ok" });
      bar.remove();
    });
    resultsNode.prepend(bar);
  }

  async function run({ regenerate = false } = {}) {
    const text = editor.value;
    if (!text.trim()) {
      toast("Paste a draft first.", { type: "error", title: "Nothing to humanize" });
      editor.focus();
      return;
    }
    if (text.trim().length < 30) {
      toast("Add a little more text so the editor has room to improve it.", { type: "error" });
      return;
    }
    if (busy) return;
    busy = true;
    inlineCard.hidden = true;
    const usingLLM = llmConfigured && providerSelect.value !== "local";
    setBusy(runButton, true, regenerate ? "Regenerating…" : "Rewriting…");
    setLoading(
      true,
      usingLLM
        ? "Rewriting with the local AI model…"
        : "Rewriting conservatively…",
    );
    try {
      const started = await api.post("/api/humanize/jobs", {
        text,
        mode,
        language: store.state.settings?.language || "auto",
        provider: providerSelect.value === "llm" && !llmConfigured ? "local" : providerSelect.value,
        save: saveToggle.checked,
        seed: regenerate ? Math.floor(Math.random() * 1_000_000) : null,
      });
      const data = await waitForJob(started.id, usingLLM);
      result = data;
      accepted = new Set((data.changes || []).map((c) => c.id));
      renderResult();
      if (!inlineCard.hidden) {
        inlineCard.scrollIntoView({ block: "nearest", behavior: "smooth" });
      }
      const verdict = data.preservation?.verdict || "review";
      const engine = data.engine === "llm" ? "AI rewrite" : "local editor";
      toast(
        verdict === "preserved"
          ? `${engine} ready · meaning similarity ${Math.round((data.preservation?.similarity || 0) * 100)}%.`
          : `${engine} needs review · meaning similarity ${Math.round((data.preservation?.similarity || 0) * 100)}%.`,
        { type: verdict === "preserved" ? "ok" : "info", title: regenerate ? "New variation" : "Rewrite ready" },
      );
    } catch (error) {
      resultsNode.insertAdjacentHTML("afterbegin", errorBanner(errorMessage(error)));
      toast(errorMessage(error), { type: "error", title: "Humanizer failed" });
    } finally {
      busy = false;
      setBusy(runButton, false);
      setLoading(false);
    }
  }

  runButton.addEventListener("click", () => run());
  root.querySelector("#hum-inline-copy").addEventListener("click", async () => {
    if (!currentText.trim()) return;
    await copyText(currentText);
    toast("Humanized text copied.", { type: "ok" });
  });
  root.querySelector("#hum-inline-use").addEventListener("click", replaceDraft);
  root.querySelector("#hum-sample").addEventListener("click", () => {
    editor.setText(SAMPLE);
    countNode.textContent = `${nf(editor.wordCount())} words`;
    toast("Sample draft inserted. Choose a mode and humanize it.", { type: "info" });
  });
  root.querySelector("#hum-clear").addEventListener("click", () => {
    editor.setText("");
    result = null;
    accepted = new Set();
    currentText = "";
    inlineCard.hidden = true;
    inlineBody.textContent = "";
    resultsNode.innerHTML = humanizerIntro();
    countNode.textContent = "0 words";
    store.draft.clear("humanizer");
    store.patchSettings({ humanizer_mode: mode });
  });

  const fileInput = root.querySelector("#hum-file");
  root.querySelector("#hum-upload").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    const button = root.querySelector("#hum-upload");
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

  root.querySelector("#hum-load-doc").addEventListener("click", async () => {
    const picker = root.querySelector("#hum-doc-picker");
    picker.innerHTML = `<div class="loading-overlay" style="position:fixed;inset:0;z-index:190;background:rgba(3,6,10,.5)">
      <span class="spinner spinner-lg"></span><span class="stage">Loading your documents…</span></div>`;
    try {
      const data = await api.get("/api/documents");
      picker.innerHTML = "";
      if (!data.items?.length) {
        toast("No saved documents yet. Upload a file or save text from a report.", { type: "info" });
        return;
      }
      const { openModal } = await import("../ui.js");
      const modal = openModal({
        title: "Load a saved document",
        subtitle: "Choose a document to humanize. Its text will replace the editor draft.",
        body: `<div class="list">${data.items
          .map(
            (doc) => `<button type="button" class="list-row" data-doc="${esc(doc.id)}" style="background:none;border-left:0;border-right:0;border-top:0;width:100%;text-align:left">
              <span class="kind-icon kind-document">${icon("fileText", 16)}</span>
              <span class="list-row-main">
                <span class="list-row-title" style="display:block">${esc(doc.name)}</span>
                <span class="list-row-sub">${esc(doc.kind.toUpperCase())} · ${nf(doc.word_count)} words · ${esc(doc.updated_at?.slice(0, 10) || "")}</span>
              </span>
              <span class="faint">${icon("chevronRight", 15)}</span>
            </button>`,
          )
          .join("")}</div>`,
      });
      modal.body.querySelectorAll("[data-doc]").forEach((button) => {
        button.addEventListener("click", async () => {
          try {
            const detail = await api.get(`/api/documents/${button.dataset.doc}`);
            editor.setText(detail.item.content || "");
            countNode.textContent = `${nf(editor.wordCount())} words`;
            modal.close();
            toast(`Loaded ${detail.item.name}.`, { type: "ok" });
          } catch (error) {
            toast(errorMessage(error), { type: "error" });
          }
        });
      });
    } catch (error) {
      picker.innerHTML = "";
      toast(errorMessage(error), { type: "error" });
    }
  });

  if (providerSelect.value === "auto" && !llmConfigured) {
    /* auto resolves to local on the server */
  }
}

function humanizerIntro() {
  return `<section class="card">
    <div class="card-header"><div><h2>How this works</h2><p class="card-sub">Conservative by default, auditable always</p></div></div>
    <div class="card-body">
      <ul class="reason-list">
        <li><strong>AI rewrite first</strong> — a local model rewrites the draft for natural rhythm and wording, one section at a time. The rule-based editor is the fallback.</li>
        <li><strong>Protected spans</strong> — URLs, emails, citations, quotations, numbers, dates, and code are masked and verified before any edit is accepted.</li>
        <li><strong>Meaning verification</strong> — numbers, citations, URLs, named entities, negation, and content terms are compared after editing; the model retries when technical terms are dropped.</li>
        <li><strong>Before/after signal</strong> — the report shows this app's own AI-likelihood estimate before and after the rewrite.</li>
        <li><strong>Honest framing</strong> — rewording changes style, not authorship, and does not guarantee any third-party detector outcome.</li>
      </ul>
      <div class="alert alert-green mt-3">${icon("shield")}<div><strong>Facts stay fixed.</strong> If a change would drop a number, citation, URL, or name, the engine refuses it and keeps the original sentence.</div></div>
    </div>
  </section>`;
}

function aiCheckCard(check) {
  if (!check || !check.before || !check.after) return "";
  const before = Number(check.before.ai_likelihood);
  const after = Number(check.after.ai_likelihood);
  if (!Number.isFinite(before) || !Number.isFinite(after)) return "";
  const b = Math.round(before * 100);
  const a = Math.round(after * 100);
  const delta = a - b;
  const lower = delta <= -1;
  const tone = lower ? "green" : delta >= 4 ? "amber" : "blue";
  const verdict = lower ? `Down ${Math.abs(delta)} points` : delta >= 1 ? `Up ${delta} points` : "Unchanged";
  const weak = check.before.sufficient_evidence === false || check.after.sufficient_evidence === false;
  return `<div class="alert alert-${tone} mt-2">${icon(lower ? "checkCircle" : "info")}<div>
    <div class="row" style="gap:7px;flex-wrap:wrap"><strong>Local AI-signal estimate: ${b}% → ${a}%</strong><span class="badge badge-${tone}">${verdict}</span></div>
    <p class="tiny faint mt-1">Measured by this app's own detector before and after the rewrite. Third-party detectors use different models and may disagree.${weak ? " The sample is short, so this estimate is weak." : ""}</p>
  </div></div>`;
}

function preservationBanner(p) {
  const verdict = p.verdict || "review";
  const tone = colorForVerdict(verdict);
  const title =
    verdict === "preserved"
      ? "Meaning preserved"
      : verdict === "review"
        ? "Meaning review recommended"
        : "Material differences detected";
  const copy =
    verdict === "preserved"
      ? "Protected content and the key content terms survived the rewrite. Still read the changed sentences before replacing your draft."
      : verdict === "review"
        ? "The rewrite is close, but some checks need your attention. Compare the changed sentences before accepting."
        : "One or more hard checks failed. Treat this rewrite as unsafe until you have reviewed the differences manually.";
  return `<div class="preservation-banner">
    <span class="pb-icon pb-${tone}">${icon(verdict === "preserved" ? "checkCircle" : "alertTriangle", 18)}</span>
    <div>
      <div class="row" style="gap:7px;flex-wrap:wrap"><h4>${esc(title)}</h4><span class="badge badge-${tone}">${pct((Number(p.similarity) || 0) * 100, 0)} similar</span></div>
      <p>${esc(copy)}</p>
      ${p.similarity_note ? `<p class="tiny faint mt-1">${esc(p.similarity_note)}</p>` : ""}
      <p class="tiny faint mt-1">Checks apply to the full generated rewrite. Re-run after customizing individual changes.</p>
    </div>
  </div>`;
}

function preservationChecks(p) {
  const items = [
    ["Numbers & dates preserved", p.numbers_preserved],
    ["Citations preserved", p.citations_preserved],
    ["URLs preserved", p.urls_preserved],
    ["Named entities preserved", p.entities_preserved],
  ];
  return items
    .map(
      ([label, ok]) => `<div class="check-item ${ok ? "check-ok" : "check-bad"}">
        ${icon(ok ? "checkCircle" : "x", 14)}<span>${esc(label)}</span>
      </div>`,
    )
    .join("");
}

function changeCard(change) {
  return `<article class="change-card" data-change="${esc(change.id)}">
    <div class="change-head">
      <span class="change-type">${esc(change.type || "edit")}</span>
      <span class="badge badge-muted">${esc(change.id)}</span>
      <span class="spacer"></span>
      <button class="btn btn-sm btn-ghost" type="button" data-change-regenerate="${esc(change.id)}">${icon("refresh", 14)}Try another</button>
      <button class="btn btn-sm" type="button" data-change-toggle="${esc(change.id)}">Toggle</button>
    </div>
    <div class="change-body">
      <div class="change-before"><span class="marker">−</span><span>${esc(change.original)}</span></div>
      <div class="change-after"><span class="marker">+</span><span>${esc(change.revised)}</span></div>
      <p class="change-reasons">${(change.reasons || []).map(esc).join(" · ")}</p>
    </div>
  </article>`;
}

function diffHtml(diff) {
  return diff
    .map((part) => {
      if (part.op === "equal") return `<span class="diff-eq">${esc(part.text)}</span>`;
      if (part.op === "replace")
        return `<span class="diff-del">${esc(part.original)}</span><span class="diff-ins">${esc(part.revised)}</span>`;
      if (part.op === "delete") return `<span class="diff-del">${esc(part.original)}</span>`;
      if (part.op === "insert") return `<span class="diff-ins">${esc(part.revised)}</span>`;
      return esc(part.text || "");
    })
    .join("");
}

function warnings(result) {
  const list = result.warnings || [];
  if (!list.length) return "";
  return `<section class="card">
    <div class="card-header"><h2 style="font-size:16px">Warnings</h2></div>
    <div class="card-body"><ul class="reason-list">${list.map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>
  </section>`;
}

function contradictionsCard(p) {
  const rows = [...(p.contradictions || []), ...(p.warnings || [])];
  return `<section class="card">
    <div class="card-header"><h2 style="font-size:16px">Preservation details</h2></div>
    <div class="card-body">
      ${rows.length ? `<ul class="reason-list">${rows.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
      ${
        p.entities_missing?.length
          ? `<div class="alert alert-amber mt-2">${icon("alertTriangle")}<div><strong>Entities missing from revision:</strong> ${esc(p.entities_missing.join(", "))}</div></div>`
          : ""
      }
      ${
        p.missing_information?.length
          ? `<p class="tiny faint mt-2">Original words that no longer appear in the revision (normal for a paraphrase; check anything factual): ${esc(p.missing_information.slice(0, 16).join(", "))}</p>`
          : ""
      }
    </div>
  </section>`;
}

function methodology(result) {
  const items = result.methodology || [];
  if (!items.length) return "";
  return `<details class="card">
    <summary style="padding:13px 18px;cursor:pointer;font-size:13px;font-weight:600">Methodology</summary>
    <div class="card-body" style="border-top:1px solid var(--line-soft)">
      <ul class="reason-list">${items.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      <p class="tiny faint mt-2">Generated ${esc(formatDate(result.generated_at || new Date().toISOString()))}</p>
    </div>
  </details>`;
}

/** Read-only report used by History. */
export function humanizerReport(result) {
  const p = result.preservation || {};
  const stats = result.stats || {};
  const changes = result.changes || [];
  return `
    <section class="card">
      <div class="card-header">
        <div><h2>Humanization report</h2><p class="card-sub">${esc(result.mode_label || result.mode || "editing")} · ${esc(result.engine_label || (result.engine === "llm" ? "Local AI rewrite" : "Local editorial engine"))}</p></div>
        <div class="card-header-actions"><span class="badge badge-${colorForVerdict(p.verdict || "review")}">${esc(p.verdict || "review")}</span></div>
      </div>
      <div class="card-body">
        ${preservationBanner(p)}
        ${aiCheckCard(result.ai_check)}
        <div class="grid grid-3 mt-2">
          <div class="evidence-block"><h4>Changes</h4><div class="stat-value" style="font-size:25px">${nf(changes.length)}</div><p class="tiny faint">generated edits</p></div>
          <div class="evidence-block"><h4>Meaning similarity</h4><div class="stat-value" style="font-size:25px">${pct((Number(p.similarity) || 0) * 100, 0)}</div><p class="tiny faint">full revision</p></div>
          <div class="evidence-block"><h4>Word change</h4><div class="stat-value" style="font-size:25px">${stats.word_delta > 0 ? "+" : ""}${nf(stats.word_delta)}</div><p class="tiny faint">${nf(stats.before?.words)} → ${nf(stats.after?.words)}</p></div>
        </div>
        <div class="grid grid-2 mt-2">
          <div class="check-grid">${preservationChecks(p)}</div>
          <div class="evidence-block">
            <h4>Readability</h4>
            <p class="small muted mt-1">Before: <strong>${esc(stats.before?.readability?.label || "—")}</strong> (Flesch ${esc(stats.before?.readability?.flesch ?? "—")})</p>
            <p class="small muted">After: <strong>${esc(stats.after?.readability?.label || "—")}</strong> (Flesch ${esc(stats.after?.readability?.flesch ?? "—")})</p>
          </div>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card-header"><div><h2 style="font-size:16px">Original vs revised</h2><p class="card-sub">Word-level diff of the generated revision</p></div></div>
      <div class="card-body"><div class="diff-box">${diffHtml(result.diff || [])}</div></div>
    </section>

    ${
      changes.length
        ? `<section class="card">
            <div class="card-header"><h2 style="font-size:16px">Generated changes</h2></div>
            <div class="card-body"><div class="grid" style="gap:9px">
              ${changes
                .map(
                  (change) => `<article class="change-card">
                    <div class="change-head"><span class="change-type">${esc(change.type || "edit")}</span><span class="badge badge-muted">${esc(change.id)}</span></div>
                    <div class="change-body">
                      <div class="change-before"><span class="marker">−</span><span>${esc(change.original)}</span></div>
                      <div class="change-after"><span class="marker">+</span><span>${esc(change.revised)}</span></div>
                      <p class="change-reasons">${(change.reasons || []).map(esc).join(" · ")}</p>
                    </div>
                  </article>`,
                )
                .join("")}
            </div></div>
          </section>`
        : ""
    }
    ${warnings(result)}
    ${contradictionsCard(p)}
    ${methodology(result)}`;
}

