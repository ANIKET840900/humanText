// AI-signal analysis and deep scan share one workspace with two result depths.
import { api, downloadPost, errorMessage } from "../api.js";
import { Editor } from "../editor.js";
import { icon } from "../icons.js";
import { store } from "../store.js";
import {
  esc,
  nf,
  toast,
  setBusy,
  errorBanner,
  copyText,
  debounce,
  languageOptionsMarkup,
} from "../ui.js";
import {
  aiOverview,
  sentenceList,
  evidencePanel,
  featureTable,
  docMetrics,
  deepSections,
  warningsCard,
  methodologyCard,
} from "../reports.js";

const SAMPLE_AI = `Artificial intelligence has become an integral part of modern life. Moreover, it plays a crucial role in numerous industries, from healthcare to finance. Furthermore, the ever-evolving landscape of technology continues to expand at an unprecedented pace. It is important to note that these systems are multifaceted and require careful consideration. Additionally, stakeholders must navigate the complexities of adoption while ensuring that ethical frameworks remain robust. In conclusion, the transformative potential of artificial intelligence is undeniable and warrants ongoing attention.`;

const SAMPLE_HUMAN = `I tried the new coffee shop on 5th Street yesterday. The espresso was honestly pretty good, but the pastries were stale — probably yesterday's batch. I'll go back for the coffee and skip the food next time. Do you want to come with me on Saturday? I'm curious whether their outdoor seating is any quieter than the one on Main.`;

export async function renderAnalysis(root, ctx, { deep = false } = {}) {
  const view = deep ? "deepscan" : "detector";
  const title = deep ? "Deep scan" : "AI detector";
  const subtitle = deep
    ? "Paragraph consistency, repetition, rhythm, and the strongest flagged passages."
    : "Sentence-level signal evidence with confidence, caveats, and exportable reports.";

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>${esc(title)}</h1>
        <p class="lede">${esc(subtitle)} AI-likelihood is a model estimate, not a verdict about authorship.</p>
      </div>
      <div class="page-head-actions">
        <span class="badge badge-amber">${icon("alertTriangle", 12)}Estimates only</span>
        <button class="btn" type="button" id="ai-load-doc">${icon("database", 16)}Load saved document</button>
      </div>
    </div>

    <div class="workspace">
      <section class="card editor-card">
        <div class="editor-toolbar">
          <span class="text-2 small" style="font-weight:600">Source text</span>
          <span class="spacer"></span>
          <select class="select" id="ai-language" aria-label="Text language" style="width:auto;padding:6px 30px 6px 10px;font-size:12px">
            ${languageOptionsMarkup(store.state.settings?.language || "auto", store.state.meta?.languages)}
          </select>
          <button class="btn btn-sm btn-ghost" type="button" id="ai-sample-ai" title="Insert an AI-style sample">Sample A</button>
          <button class="btn btn-sm btn-ghost" type="button" id="ai-sample-human" title="Insert a human-style sample">Sample H</button>
          <button class="btn btn-sm" type="button" id="ai-upload">${icon("upload", 14)}Upload</button>
          <button class="btn btn-sm btn-ghost" type="button" id="ai-clear">${icon("trash", 14)}Clear</button>
        </div>
        <div class="editor-shell" id="ai-editor-host"></div>
        <div class="editor-foot">
          <span class="legend"><span class="swatch swatch-red"></span>AI-associated</span>
          <span class="legend"><span class="swatch swatch-amber"></span>Uncertain</span>
          <span class="legend"><span class="swatch swatch-green"></span>Human-like</span>
          <span class="spacer"></span>
          <span id="ai-status" class="tiny faint">Ready</span>
          <span id="ai-count" class="mono tiny faint">0 words</span>
        </div>
        <div class="card-footer" style="border-top:1px solid var(--line-soft)">
          <label class="toggle">
            <input type="checkbox" id="ai-save" checked />
            <span class="track"></span>
            Save report to history
          </label>
          <span class="spacer"></span>
          <button class="btn btn-primary" type="button" id="ai-run">${icon(deep ? "scan" : "target", 16)}${deep ? "Run deep scan" : "Analyze text"}</button>
        </div>
      </section>

      <div class="result-column">
        <div class="result-scroll" id="ai-results"></div>
        <div id="ai-overlay"></div>
      </div>
    </div>

    <input type="file" id="ai-file" accept=".txt,.md,.docx,.pdf" hidden />
    <div id="ai-doc-picker"></div>`;

  const editorHost = root.querySelector("#ai-editor-host");
  const countNode = root.querySelector("#ai-count");
  const statusNode = root.querySelector("#ai-status");
  const resultsNode = root.querySelector("#ai-results");
  const overlay = root.querySelector("#ai-overlay");
  const runButton = root.querySelector("#ai-run");
  const language = root.querySelector("#ai-language");
  const saveToggle = root.querySelector("#ai-save");

  let result = null;
  let analyzedText = "";
  let activeIndex = -1;

  const persistDraft = debounce((text) => store.draft.set(view, text), 350);

  const editor = new Editor(editorHost, {
    value: store.draft.get(view) || "",
    placeholder: "Paste a draft, upload a document, or load a saved document. Sentence underlines appear after analysis.",
    ariaLabel: "Text to analyze",
    minHeight: 420,
    onInput: (text) => {
      persistDraft(text);
      const stats = editor.readStats();
      countNode.textContent = `${nf(stats.words)} words · ${nf(stats.chars)} chars`;
      if (result && text.trim() !== analyzedText.trim()) {
        statusNode.innerHTML = `${icon("alertTriangle", 12)} Text changed — re-run`;
        statusNode.className = "tiny text-amber";
      } else if (result) {
        statusNode.textContent = "Report current";
        statusNode.className = "tiny text-green";
      } else {
        statusNode.textContent = "Ready";
        statusNode.className = "tiny faint";
      }
    },
    onSentenceClick: (sentence) => selectSentence(sentence.index, { fromEditor: true }),
  });

  if (store.state.meta?.languages?.some((l) => l.id === "en")) {
    language.value = store.state.settings?.language || "auto";
  }
  language.addEventListener("change", () => store.draft.set(`${view}.language`, language.value));

  const setStats = () => {
    const stats = editor.readStats();
    countNode.textContent = `${nf(stats.words)} words · ${nf(stats.chars)} chars`;
  };
  setStats();
  if (editor.value.trim()) {
    statusNode.textContent = "Draft restored";
  }

  if (ctx.params?.doc) {
    (async () => {
      try {
        const detail = await api.get(`/api/documents/${ctx.params.doc}`);
        editor.setText(detail.item.content || "");
        setStats();
        toast(`Loaded ${detail.item.name} from your library.`, { type: "ok" });
      } catch (error) {
        toast(errorMessage(error), { type: "error", title: "Could not load document" });
      }
    })();
  } else {
    try {
      const pending = sessionStorage.getItem("humanText.pendingText");
      if (pending) {
        sessionStorage.removeItem("humanText.pendingText");
        editor.setText(pending);
        setStats();
        statusNode.textContent = "Text loaded from history";
      }
    } catch {
      /* storage may be unavailable */
    }
  }

  resultsNode.innerHTML = introPanel(deep);

  function setLoading(loading, stage = "") {
    overlay.innerHTML = loading
      ? `<div class="loading-overlay">
          <span class="spinner spinner-lg text-accent"></span>
          <div class="stage">${esc(stage || "Analyzing signals…")}</div>
          <div class="stage-sub">${deep ? "Paragraph metrics and feature evidence are being computed." : "Sentence estimates, confidence, and evidence are being computed."}</div>
          ${deep ? '<div class="progress-track"><span style="width:70%"></span></div>' : ""}
        </div>`
      : "";
    overlay.style.position = "relative";
  }

  function selectSentence(index, { fromEditor = false } = {}) {
    if (!result) return;
    const sentence = (result.sentences || []).find((s) => s.index === index);
    if (!sentence) return;
    activeIndex = index;
    editor.markActive(index);
    const rows = resultsNode.querySelectorAll("[data-sentence-index]");
    rows.forEach((row) => row.classList.toggle("active", Number(row.dataset.sentenceIndex) === index));
    const panel = resultsNode.querySelector("#evidence-panel");
    if (panel) {
      panel.innerHTML = evidencePanel(sentence);
      bindEvidence(panel);
    }
    if (fromEditor) {
      const list = resultsNode.querySelector("[data-sentence-list]");
      list?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  function bindEvidence(scope) {
    scope.querySelectorAll("[data-focus-sentence]").forEach((button) => {
      button.addEventListener("click", () => {
        editor.revealSentence(Number(button.dataset.focusSentence));
        editor.selectSpan(
          (result.sentences.find((s) => s.index === Number(button.dataset.focusSentence)) || {}).start || 0,
          (result.sentences.find((s) => s.index === Number(button.dataset.focusSentence)) || {}).end || 0,
        );
      });
    });
    scope.querySelectorAll("[data-copy-sentence]").forEach((button) => {
      button.addEventListener("click", async () => {
        const sentence = (result.sentences || []).find((s) => s.index === Number(button.dataset.copySentence));
        if (!sentence) return;
        await copyText(sentence.text);
        toast("Sentence copied.", { type: "ok" });
      });
    });
  }

  function renderResult() {
    const sentences = result.sentences || [];
    resultsNode.innerHTML = `
      ${aiOverview(result)}
      <section class="card">
        <div class="card-header">
          <div><h2 style="font-size:17px">Sentence map</h2><p class="card-sub">Click a sentence to open its evidence</p></div>
          <div class="card-header-actions">
            <button class="btn btn-sm" type="button" data-export="md">${icon("download", 14)}Markdown</button>
            <button class="btn btn-sm" type="button" data-export="pdf">${icon("download", 14)}PDF</button>
            <button class="btn btn-sm btn-ghost" type="button" data-export="json">JSON</button>
          </div>
        </div>
        <div class="card-body">${sentenceList(sentences, activeIndex)}</div>
      </section>

      <section class="card" id="evidence-card">
        <div class="card-header"><div><h2 style="font-size:16px">Evidence panel</h2><p class="card-sub">Exact reasons behind the selected sentence</p></div></div>
        <div class="card-body" id="evidence-panel">${evidencePanel(null)}</div>
      </section>

      <section class="card">
        <div class="card-header"><div><h2 style="font-size:16px">Document features</h2><p class="card-sub">Transparent signals that fed the estimate</p></div></div>
        <div class="card-body">
          ${docMetrics(result)}
        </div>
      </section>

      <section class="card">
        <div class="card-header"><div><h2 style="font-size:16px">Feature contributions</h2><p class="card-sub">Weighted stylometric evidence</p></div></div>
        <div class="card-body">${featureTable(result.feature_table || [])}</div>
      </section>

      ${deep ? deepSections(result) : ""}
      ${warningsCard(result)}
      ${methodologyCard(result)}
      <section class="card">
        <div class="card-footer" style="border-top:0">
          <button class="btn btn-sm" type="button" id="save-as-document">${icon("fileText", 14)}Save text as document</button>
          <span class="spacer"></span>
          <span class="tiny faint">${result.saved && result.analysis_id ? "Saved to history" : "Not saved to history"}</span>
        </div>
      </section>`;

    editor.setSentences(sentences, editor.value);
    statusNode.textContent = "Report current";
    statusNode.className = "tiny text-green";

    resultsNode.querySelectorAll("[data-sentence-index]").forEach((row) => {
      row.addEventListener("click", () => selectSentence(Number(row.dataset.sentenceIndex)));
    });
    resultsNode.querySelectorAll("[data-focus-sentence]").forEach((button) => {
      button.addEventListener("click", () => {
        const index = Number(button.dataset.focusSentence);
        selectSentence(index);
        editor.revealSentence(index);
      });
    });
    resultsNode.querySelectorAll("[data-paragraph-index]").forEach((row) => {
      row.addEventListener("click", () => {
        const paragraphIndex = Number(row.dataset.paragraphIndex);
        const first = (result.sentences || []).find((s) => s.paragraph === paragraphIndex);
        if (first) {
          selectSentence(first.index);
          editor.revealSentence(first.index);
        }
      });
    });
    // Also bind focus buttons that deepSections renders.
    resultsNode.querySelectorAll("[data-copy-sentence], #evidence-panel [data-focus-sentence]").forEach((node) => {
      /* already covered above */
    });
    const evidence = resultsNode.querySelector("#evidence-panel");
    bindEvidence(evidence);

    resultsNode.querySelectorAll("[data-export]").forEach((button) => {
      button.addEventListener("click", () => exportReport(button.dataset.export, button));
    });
    const saveDoc = resultsNode.querySelector("#save-as-document");
    saveDoc?.addEventListener("click", async () => {
      setBusy(saveDoc, true, "Saving…");
      try {
        const name = firstLine(editor.value) || "Untitled analysis";
        await api.post("/api/documents", { name: `${name}.txt`, text: editor.value, kind: "txt" });
        toast("Document saved to your library.", { type: "ok", title: "Saved" });
      } catch (error) {
        toast(errorMessage(error), { type: "error", title: "Could not save document" });
      } finally {
        setBusy(saveDoc, false);
      }
    });

    // Auto-open the strongest sentence for immediate context.
    const strongest = [...sentences].sort((a, b) => (b.ai_probability || 0) - (a.ai_probability || 0))[0];
    if (strongest) selectSentence(strongest.index);
  }

  async function exportReport(format, button) {
    if (!result) return;
    setBusy(button, true, "Exporting…");
    try {
      const kind = result.kind || (deep ? "deep" : "ai");
      await downloadPost(
        "/api/export/report",
        {
          kind,
          title: deep ? "HumanText deep scan report" : "HumanText AI-signal report",
          result,
          format,
        },
        `humantext-${kind}-report.${format}`,
      );
      toast(`Report exported as ${format.toUpperCase()}.`, { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
    } finally {
      setBusy(button, false);
    }
  }

  async function run() {
    const text = editor.value;
    if (!text.trim()) {
      toast("Paste or upload some text first.", { type: "error", title: "Nothing to analyze" });
      editor.focus();
      return;
    }
    if (text.trim().length < 40) {
      toast("Add a little more text — very short excerpts cannot support a reliable estimate.", {
        type: "error",
        title: "Text is too short",
      });
      return;
    }
    setBusy(runButton, true, deep ? "Scanning…" : "Analyzing…");
    setLoading(true, deep ? "Computing paragraph metrics…" : "Scoring sentence signals…");
    activeIndex = -1;
    try {
      const data = await api.post(`/api/analyze/${deep ? "deep" : "ai"}`, {
        text,
        language: language.value,
        save: saveToggle.checked,
      });
      result = data;
      analyzedText = text;
      renderResult();
      toast(
        deep
          ? `Deep scan complete · ${data.overall?.sentences || 0} sentences, ${data.report?.summary?.flagged_count || 0} flagged.`
          : `Analysis complete · ${Math.round(data.overall?.ai_percent || 0)}% AI-like estimate.`,
        { type: "ok", title: "Report ready" },
      );
    } catch (error) {
      resultsNode.insertAdjacentHTML("afterbegin", errorBanner(errorMessage(error)));
      toast(errorMessage(error), { type: "error", title: "Analysis failed" });
      statusNode.textContent = "Analysis failed";
      statusNode.className = "tiny text-red";
    } finally {
      setBusy(runButton, false);
      setLoading(false);
    }
  }

  runButton.addEventListener("click", run);
  root.querySelector("#ai-sample-ai").addEventListener("click", () => {
    editor.setText(SAMPLE_AI);
    setStats();
    toast("AI-style sample inserted. Run the analysis to see the signals.", { type: "info" });
  });
  root.querySelector("#ai-sample-human").addEventListener("click", () => {
    editor.setText(SAMPLE_HUMAN);
    setStats();
    toast("Human-style sample inserted. Compare the sentence map.", { type: "info" });
  });
  root.querySelector("#ai-clear").addEventListener("click", () => {
    editor.setText("");
    result = null;
    analyzedText = "";
    activeIndex = -1;
    resultsNode.innerHTML = introPanel(deep);
    statusNode.textContent = "Ready";
    statusNode.className = "tiny faint";
    setStats();
    store.draft.clear(view);
  });

  const fileInput = root.querySelector("#ai-file");
  root.querySelector("#ai-upload").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    const button = root.querySelector("#ai-upload");
    setBusy(button, true, "Reading…");
    try {
      const data = await api.upload("/api/documents/upload", file, { save: false });
      editor.setText(data.text);
      setStats();
      toast(`Loaded ${data.name} · ${nf(data.words)} words.`, { type: "ok" });
    } catch (error) {
      toast(errorMessage(error), { type: "error", title: "Could not read file" });
    } finally {
      setBusy(button, false);
      fileInput.value = "";
    }
  });

  root.querySelector("#ai-load-doc").addEventListener("click", async () => {
    const picker = root.querySelector("#ai-doc-picker");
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
        subtitle: "Choose a document to analyze. Its text will replace the editor draft.",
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
            setStats();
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

  if (store.draft.get(`${view}.language`)) {
    language.value = store.draft.get(`${view}.language`);
  }
}

function introPanel(deep) {
  return `<section class="card">
    <div class="card-header"><div><h2>What you will get</h2><p class="card-sub">${deep ? "A paragraph-level deep scan" : "A sentence-level signal report"}</p></div></div>
    <div class="card-body">
      <ul class="reason-list">
        <li>An overall AI-likelihood estimate with <strong>independent</strong> human-like signal and a confidence score.</li>
        <li>${deep ? "Paragraph consistency, coherence, repetition, rhythm, and flagged passages." : "Red, amber, and green sentence underlines with clickable evidence."}</li>
        <li>Transparent feature contributions, warnings, and a methodology section.</li>
        <li>JSON, Markdown, and PDF report export.</li>
      </ul>
      <div class="alert alert-amber mt-3">${icon("alertTriangle")}<div><strong>Estimates, not verdicts.</strong> Formulaic, technical, or non-native writing can produce false positives. Read the confidence and caveats before drawing conclusions.</div></div>
      <div class="grid grid-2 mt-3">
        <div class="evidence-block"><h4>Model</h4><p class="small muted mt-1">Local neural detector blended with transparent stylometry when available.</p></div>
        <div class="evidence-block"><h4>Privacy</h4><p class="small muted mt-1">Text is analysed server-side. History is saved only when the toggle is on.</p></div>
      </div>
    </div>
  </section>`;
}

function firstLine(text) {
  return String(text || "")
    .split("\n")
    .map((line) => line.trim())
    .find(Boolean)
    ?.slice(0, 100);
}
