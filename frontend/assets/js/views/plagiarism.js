// Originality checking: reference library, live Wikipedia comparison, citations.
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
  emptyState,
  openModal,
  confirmDialog,
  debounce,
  colorForRisk,
  safeUrl,
  languageOptionsMarkup,
} from "../ui.js";
import { gauge } from "../charts.js";

const MATCH_LABELS = { exact: "Exact overlap", near: "Near match", semantic: "Semantic overlap" };
const STATUS_LABELS = { matched: "Possible match", cited: "Quoted / cited", original: "No match found" };

export async function renderPlagiarism(root, ctx) {
  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Originality check</h1>
        <p class="lede">Compare your text against your reference library and live Wikipedia articles. Coverage is stated up front — never implied.</p>
      </div>
      <div class="page-head-actions">
        <button class="btn" type="button" id="plag-refs">${icon("book", 16)}Reference library <span class="badge badge-muted" id="plag-ref-count">—</span></button>
        <span class="badge badge-amber">${icon("alertTriangle", 12)}Not a full-web index</span>
      </div>
    </div>

    <div class="workspace">
      <div class="grid" style="gap:14px">
        <section class="card">
          <div class="card-header">
            <div><h2 style="font-size:16px">Coverage</h2><p class="card-sub">Choose what this check compares against</p></div>
            <div class="card-header-actions"><span class="badge badge-blue" id="plag-coverage">—</span></div>
          </div>
          <div class="card-body">
            <label class="toggle" style="margin-bottom:9px">
              <input type="checkbox" id="plag-wiki" ${store.state.settings?.use_wikipedia !== false ? "checked" : ""} />
              <span class="track"></span>
              Live Wikipedia comparison
            </label>
            <label class="toggle" style="margin-bottom:3px">
              <input type="checkbox" id="plag-web" />
              <span class="track"></span>
              Web search provider
            </label>
            <p class="tiny faint" id="plag-web-note" style="margin-left:29px">No web-search key configured. Wikipedia and your reference library are used.</p>
          </div>
        </section>

        <section class="card editor-card">
          <div class="editor-toolbar">
            <span class="text-2 small" style="font-weight:600">Text to check</span>
            <span class="spacer"></span>
            <select class="select" id="plag-language" aria-label="Text language" style="width:auto;padding:6px 30px 6px 10px;font-size:12px">
              ${languageOptionsMarkup(store.state.settings?.language || "auto", store.state.meta?.languages)}
            </select>
            <button class="btn btn-sm" type="button" id="plag-upload">${icon("upload", 14)}Upload</button>
            <button class="btn btn-sm btn-ghost" type="button" id="plag-clear">${icon("trash", 14)}Clear</button>
          </div>
          <div class="editor-shell" id="plag-editor-host"></div>
          <div class="editor-foot">
            <span class="legend"><span class="swatch swatch-red"></span>Matched</span>
            <span class="legend"><span class="swatch swatch-amber"></span>Cited</span>
            <span class="spacer"></span>
            <span class="mono tiny faint" id="plag-count">0 words</span>
          </div>
          <div class="card-footer">
            <label class="toggle">
              <input type="checkbox" id="plag-save" checked />
              <span class="track"></span>
              Save report to history
            </label>
            <span class="spacer"></span>
            <button class="btn btn-primary" type="button" id="plag-run">${icon("shield", 16)}Check originality</button>
          </div>
        </section>
      </div>

      <div class="result-column">
        <div class="result-scroll" id="plag-results"></div>
        <div id="plag-overlay"></div>
      </div>
    </div>
    <input type="file" id="plag-file" accept=".txt,.md,.docx,.pdf" hidden />`;

  const resultsNode = root.querySelector("#plag-results");
  const overlay = root.querySelector("#plag-overlay");
  const countNode = root.querySelector("#plag-count");
  const runButton = root.querySelector("#plag-run");
  const saveToggle = root.querySelector("#plag-save");
  const wikiToggle = root.querySelector("#plag-wiki");
  const webToggle = root.querySelector("#plag-web");
  const webNote = root.querySelector("#plag-web-note");
  const refCount = root.querySelector("#plag-ref-count");
  const coverage = root.querySelector("#plag-coverage");
  const language = root.querySelector("#plag-language");

  let result = null;
  let activeIndex = -1;

  const persistDraft = debounce((text) => store.draft.set("plagiarism", text), 350);
  const editor = new Editor(root.querySelector("#plag-editor-host"), {
    value: store.draft.get("plagiarism") || "",
    placeholder: "Paste text to compare against your references and Wikipedia. Similarity is measured against the sources actually listed.",
    ariaLabel: "Text to check for originality",
    minHeight: 380,
    onInput: (text) => {
      persistDraft(text);
      countNode.textContent = `${nf(editor.wordCount())} words`;
      if (result) coverage.textContent = "Text changed — re-check";
    },
    onSentenceClick: (sentence) => selectSentence(sentence.index),
  });
  countNode.textContent = `${nf(editor.wordCount())} words`;

  resultsNode.innerHTML = introPanel();
  refreshReferenceCount();

  try {
    const providers = await api.get("/api/providers");
    const web = (providers.providers || []).find((p) => p.id === "web_search");
    if (web?.configured) {
      webNote.textContent = `${web.name} is configured. Results from that provider are included and labelled.`;
      webToggle.disabled = false;
    } else {
      webToggle.disabled = true;
      webNote.textContent = "No web-search key configured. Web results are unavailable and are not simulated.";
    }
    const wiki = (providers.providers || []).find((p) => p.id === "wikipedia");
    if (wiki && !wiki.configured) {
      wikiToggle.checked = false;
      wikiToggle.disabled = true;
      webNote.textContent = "Wikipedia comparison is disabled in the server configuration.";
    }
  } catch {
    webToggle.disabled = true;
    webNote.textContent = "Provider status unavailable. Wikipedia use is decided by the server and labelled in the report.";
  }

  language.value = store.state.settings?.language || "auto";

  async function refreshReferenceCount() {
    try {
      const data = await api.get("/api/plagiarism/references");
      refCount.textContent = nf(data.total ?? data.items?.length ?? 0);
      return data;
    } catch {
      refCount.textContent = "—";
      return { items: [] };
    }
  }

  function setLoading(loading) {
    overlay.innerHTML = loading
      ? `<div class="loading-overlay">
          <span class="spinner spinner-lg text-accent"></span>
          <div class="stage">Comparing sentences against real sources…</div>
          <div class="stage-sub">Searching Wikipedia and your reference library, then measuring overlap. Large checks can take a few seconds.</div>
        </div>`
      : "";
    overlay.style.position = "relative";
  }

  function selectSentence(index) {
    if (!result) return;
    activeIndex = index;
    const rows = resultsNode.querySelectorAll("[data-match-index]");
    rows.forEach((row) => row.classList.toggle("active", Number(row.dataset.matchIndex) === index));
    editor.markActive(index);
    const card = resultsNode.querySelector(`[data-match-index="${index}"]`);
    card?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function renderResult() {
    const overall = result.overall || {};
    const checked = result.sources_checked || {};
    const matches = result.matches || [];
    const sentences = result.sentences || [];
    const risk = overall.risk || "inconclusive";
    const tone = colorForRisk(risk === "inconclusive" ? "blue" : risk);
    const covered = (checked.providers || []).filter((p) => p.status === "ok" || p.status === "configured");
    const unavailable = (checked.providers || []).filter((p) => p.status !== "ok" && p.status !== "configured");

    resultsNode.innerHTML = `
      <section class="card">
        <div class="card-header">
          <div><h2>Similarity report</h2><p class="card-sub">${esc(overall.checked_source_count || 0)} source passage(s) compared</p></div>
          <div class="card-header-actions">
            <button class="btn btn-sm" type="button" data-plag-export="pdf">${icon("download", 14)}PDF</button>
            <button class="btn btn-sm" type="button" data-plag-export="md">${icon("download", 14)}Markdown</button>
            <button class="btn btn-sm btn-ghost" type="button" data-plag-export="json">JSON</button>
          </div>
        </div>
        <div class="card-body">
          <div class="analysis-score">
            ${gauge(overall.similarity, { label: "Similarity", variant: tone })}
            <div class="score-copy" style="flex:1;min-width:190px">
              <div class="row" style="gap:7px;flex-wrap:wrap">
                <span class="badge badge-${tone}">${esc(risk === "inconclusive" ? "Inconclusive" : `${risk} risk`)}</span>
                <span class="badge badge-muted">${nf(overall.matched_sentences)} matched sentence(s)</span>
              </div>
              <div class="metric-list mt-2">
                <div class="metric-row">
                  <span class="m-label">Matched words</span>
                  <span class="meter meter-${tone}"><span style="width:${Math.min(100, Number(overall.matched_words_percent) || 0)}%"></span></span>
                  <span class="m-value">${pct(overall.matched_words_percent, 1)}</span>
                </div>
                <div class="metric-row">
                  <span class="m-label">Sources checked</span>
                  <span class="meter meter-blue"><span style="width:${Math.min(100, Number(overall.checked_source_count) || 0)}%"></span></span>
                  <span class="m-value">${nf(overall.checked_source_count)}</span>
                </div>
              </div>
              <p class="tiny faint mt-2" style="line-height:1.55">${esc(checked.note || "Only the sources listed below were compared.")}</p>
            </div>
          </div>

          <div class="grid grid-4 mt-3">
            <div class="evidence-block"><h4>Reference docs</h4><div class="stat-value" style="font-size:23px">${nf(checked.local)}</div></div>
            <div class="evidence-block"><h4>Wikipedia articles</h4><div class="stat-value" style="font-size:23px">${nf(checked.wikipedia_articles)}</div></div>
            <div class="evidence-block"><h4>Wiki queries</h4><div class="stat-value" style="font-size:23px">${nf(checked.wikipedia_queries)}</div></div>
            <div class="evidence-block"><h4>Web results</h4><div class="stat-value" style="font-size:23px">${nf(checked.web_results)}</div></div>
          </div>

          <h4 style="margin-top:16px">Providers used</h4>
          <div class="row wrap mt-1" style="gap:6px">
            ${(checked.providers || [])
              .map(
                (p) => `<span class="chip" title="${esc(p.name)}">${esc(p.name)} · ${esc(p.status)}${p.documents != null ? ` · ${nf(p.documents)} docs` : ""}</span>`,
              )
              .join("") || `<span class="small muted">No provider details returned.</span>`}
          </div>
          ${
            unavailable.length
              ? `<p class="tiny faint mt-2">Unavailable and therefore not queried: ${esc(unavailable.map((p) => p.name).join(", "))}.</p>`
              : ""
          }
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div><h2 style="font-size:17px">Sentence map</h2><p class="card-sub">Red = possible match, amber = quoted or cited nearby</p></div>
          <div class="card-header-actions"><span class="badge badge-muted">${nf(sentences.length)} sentences</span></div>
        </div>
        <div class="card-body"><div class="sentence-list">
          ${sentences
            .map((s) => {
              const status = s.status || "original";
              const dot = status === "matched" ? "red" : status === "cited" ? "amber" : "none";
              return `<div class="sentence-row ${s.index === activeIndex ? "active" : ""}" data-match-index="${s.index}" role="button" tabindex="0">
                <span class="s-dot ${dot}"></span>
                <span class="s-text">${esc(s.text)}</span>
                <span class="s-pct">${esc(STATUS_LABELS[status] || status)}</span>
              </div>`;
            })
            .join("") || `<p class="small muted">No sentences detected.</p>`}
        </div></div>
      </section>

      <section class="card">
        <div class="card-header">
          <div><h2 style="font-size:17px">Matched passages</h2><p class="card-sub">Each match links to the source that produced it</p></div>
          <div class="card-header-actions"><span class="badge badge-${tone}">${nf(matches.length)}</span></div>
        </div>
        <div class="card-body">
          ${
            matches.length
              ? `<div class="grid" style="gap:10px">${matches.map((m) => matchCard(m)).join("")}</div>`
              : `<div class="alert alert-green">${icon("checkCircle")}<div><strong>No passages crossed the similarity threshold.</strong><br>
                  That only means nothing matched the sources checked here. It does not prove originality.</div></div>`
          }
        </div>
      </section>

      ${
        (result.internal_repetition || []).length
          ? `<section class="card">
              <div class="card-header"><h2 style="font-size:16px">Internal repetition</h2></div>
              <div class="card-body"><div class="row wrap" style="gap:6px">
                ${result.internal_repetition
                  .map((r) => `<span class="chip">${esc(r.phrase)} <span class="mono faint">×${nf(r.count)}</span></span>`)
                  .join("")}
              </div>
              <p class="tiny faint mt-2">Repeated phrasing inside this document is not external plagiarism, but it can weaken clarity.</p></div>
            </section>`
          : ""
      }

      ${warningsCard(result)}
      ${methodologyCard(result)}`;

    editor.setSentences(
      sentences
        .filter((s) => s.status === "matched" || s.status === "cited")
        .map((s) => ({
          index: s.index,
          start: s.start,
          end: s.end,
          color: s.status === "matched" ? "red" : "amber",
        })),
      editor.value,
    );

    resultsNode.querySelectorAll("[data-match-index]").forEach((row) => {
      const handler = () => {
        selectSentence(Number(row.dataset.matchIndex));
        const sentence = sentences.find((s) => s.index === Number(row.dataset.matchIndex));
        if (sentence) editor.selectSpan(sentence.start, sentence.end);
      };
      row.addEventListener("click", handler);
      row.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          handler();
        }
      });
    });

    resultsNode.querySelectorAll("[data-source-url]").forEach((link) => {
      link.addEventListener("click", (event) => event.stopPropagation());
    });

    resultsNode.querySelectorAll("[data-focus-plag]").forEach((button) => {
      button.addEventListener("click", () => {
        const index = Number(button.dataset.focusPlag);
        selectSentence(index);
        const sentence = sentences.find((s) => s.index === index);
        if (sentence) {
          editor.revealSentence(index);
          editor.selectSpan(sentence.start, sentence.end);
        }
      });
    });

    resultsNode.querySelectorAll("[data-plag-export]").forEach((button) => {
      button.addEventListener("click", () => exportReport(button.dataset.plagExport, button));
    });
  }

  async function exportReport(format, button) {
    if (!result) return;
    setBusy(button, true, "Exporting…");
    try {
      await downloadPost(
        "/api/export/report",
        { kind: "plagiarism", title: "HumanText originality report", result, format },
        `humantext-originality-report.${format}`,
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
      toast("Paste text to compare first.", { type: "error", title: "Nothing to check" });
      editor.focus();
      return;
    }
    if (text.trim().length < 30) {
      toast("Add a little more text. Very short excerpts produce unreliable similarity scores.", { type: "error" });
      return;
    }
    setBusy(runButton, true, "Checking…");
    setLoading(true);
    try {
      const data = await api.post("/api/plagiarism/check", {
        text,
        language: language.value,
        use_wiki: wikiToggle.checked && !wikiToggle.disabled,
        use_web: webToggle.checked && !webToggle.disabled,
        save: saveToggle.checked,
      });
      result = data;
      activeIndex = -1;
      coverage.textContent = `${nf(data.sources_checked?.total_source_passages || 0)} passages compared`;
      renderResult();
      const overall = data.overall || {};
      toast(
        overall.risk === "inconclusive"
          ? "Check complete, but no sources were available to compare. The result is inconclusive."
          : `Check complete · ${Math.round(overall.similarity || 0)}% similarity · ${overall.risk} risk.`,
        { type: overall.risk === "high" ? "error" : "ok", title: "Originality report ready" },
      );
    } catch (error) {
      resultsNode.insertAdjacentHTML("afterbegin", errorBanner(errorMessage(error)));
      toast(errorMessage(error), { type: "error", title: "Check failed" });
    } finally {
      setBusy(runButton, false);
      setLoading(false);
    }
  }

  runButton.addEventListener("click", run);

  root.querySelector("#plag-clear").addEventListener("click", () => {
    editor.setText("");
    result = null;
    resultsNode.innerHTML = introPanel();
    countNode.textContent = "0 words";
    coverage.textContent = "—";
    store.draft.clear("plagiarism");
  });

  const fileInput = root.querySelector("#plag-file");
  root.querySelector("#plag-upload").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files?.[0];
    if (!file) return;
    const button = root.querySelector("#plag-upload");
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

  root.querySelector("#plag-refs").addEventListener("click", () =>
    openReferenceLibrary({ onChange: refreshReferenceCount }),
  );

  if (store.draft.get("plagiarism.language")) language.value = store.draft.get("plagiarism.language");
  language.addEventListener("change", () => store.draft.set("plagiarism.language", language.value));
  wikiToggle.addEventListener("change", () => store.patchSettings({ use_wikipedia: wikiToggle.checked }));
}

/* ------------------------------------------------------------------------- */
/* Reference library                                                          */
/* ------------------------------------------------------------------------- */

export async function openReferenceLibrary({ onChange } = {}) {
  let dialog = null;
  const body = document.createElement("div");
  body.innerHTML = `<div class="loading-overlay" style="position:relative;padding:30px 0">
    <span class="spinner"></span><span class="stage">Loading your reference library…</span></div>`;

  const load = async () => {
    const data = await api.get("/api/plagiarism/references");
    body.innerHTML = `
      <div class="row-between mb-2">
        <p class="small muted" style="max-width:52ch">References are compared locally and never shared. Add source material you own or have permission to store.</p>
        <span class="badge badge-muted">${nf(data.total)} / ${nf(data.limit)}</span>
      </div>
      <div class="list" id="ref-list">
        ${
          (data.items || [])
            .map(
              (item) => `<div class="list-row" style="align-items:flex-start">
                <span class="kind-icon kind-plagiarism">${icon("book", 16)}</span>
                <span class="list-row-main">
                  <span class="list-row-title" style="display:block">${esc(item.title)}</span>
                  <span class="list-row-sub">${nf(item.words)} words · ${nf(item.chars)} chars · added ${esc((item.created_at || "").slice(0, 10))}</span>
                  <span class="tiny faint" style="display:block;margin-top:3px">${esc(item.preview)}</span>
                  ${item.source_url ? `<a class="tiny" style="color:var(--accent)" href="${esc(safeUrl(item.source_url) || "#")}" target="_blank" rel="noopener noreferrer">${esc(item.source_url)}</a>` : ""}
                </span>
                <span class="list-row-side"><button class="btn btn-sm btn-ghost" type="button" data-delete-ref="${esc(item.id)}" aria-label="Delete ${esc(item.title)}">${icon("trash", 14)}</button></span>
              </div>`,
            )
            .join("") || `<div class="empty" style="padding:20px"><div class="empty-icon">${icon("book", 20)}</div><h3 style="font-size:15px">No references yet</h3><p>Add a source document below to compare future checks against it.</p></div>`
        }
      </div>
      <div class="divider" style="margin:16px 0"></div>
      <h4 style="font-size:14px;margin-bottom:9px">Add a reference</h4>
      <div class="form-grid">
        <div class="field">
          <label class="field-label" for="ref-title">Title</label>
          <input class="input" id="ref-title" maxlength="200" placeholder="Source title" />
        </div>
        <div class="field">
          <label class="field-label" for="ref-url">Source URL (optional)</label>
          <input class="input" id="ref-url" maxlength="1000" placeholder="https://…" inputmode="url" />
        </div>
      </div>
      <div class="field mt-2">
        <label class="field-label" for="ref-content">Content</label>
        <textarea class="textarea" id="ref-content" rows="5" maxlength="200000" placeholder="Paste the reference text (at least 30 characters)."></textarea>
      </div>
      <div class="row mt-2" style="gap:8px">
        <button class="btn btn-primary" type="button" id="ref-add">${icon("plus", 15)}Add reference</button>
        <span class="tiny faint" id="ref-status"></span>
      </div>`;
    bind();
    return data;
  };

  const bind = () => {
    body.querySelectorAll("[data-delete-ref]").forEach((button) => {
      button.addEventListener("click", async () => {
        const ok = await confirmDialog({
          title: "Delete this reference?",
          message: "Future originality checks will no longer compare against it. This cannot be undone.",
          confirmLabel: "Delete reference",
          danger: true,
        });
        if (!ok) return;
        setBusy(button, true, "");
        try {
          await api.del(`/api/plagiarism/references/${button.dataset.deleteRef}`);
          toast("Reference deleted.", { type: "ok" });
          await load();
          onChange?.();
        } catch (error) {
          toast(errorMessage(error), { type: "error" });
          setBusy(button, false);
        }
      });
    });

    body.querySelector("#ref-add")?.addEventListener("click", async () => {
      const title = body.querySelector("#ref-title").value.trim();
      const url = body.querySelector("#ref-url").value.trim();
      const content = body.querySelector("#ref-content").value.trim();
      const status = body.querySelector("#ref-status");
      if (!title || content.length < 30) {
        status.textContent = "A title and at least 30 characters of content are required.";
        status.className = "tiny text-red";
        return;
      }
      const button = body.querySelector("#ref-add");
      setBusy(button, true, "Adding…");
      status.textContent = "";
      try {
        await api.post("/api/plagiarism/references", { title, source_url: url || null, content });
        toast("Reference added.", { type: "ok", title: "Saved" });
        await load();
        onChange?.();
      } catch (error) {
        status.textContent = errorMessage(error);
        status.className = "tiny text-red";
        setBusy(button, false);
      }
    });
  };

  dialog = openModal({
    title: "Reference library",
    subtitle: "Local source material used by originality checks",
    body,
    size: "modal-lg",
    footer: [{ label: "Done", kind: "btn-primary" }],
  });

  try {
    await load();
  } catch (error) {
    body.innerHTML = errorBanner(errorMessage(error));
  }
  return dialog;
}

/* ------------------------------------------------------------------------- */
/* Pure renderers (also used by History)                                      */
/* ------------------------------------------------------------------------- */

export function matchCard(match, { interactive = true } = {}) {
  const tone = match.similarity >= 0.84 ? "red" : match.similarity >= 0.62 ? "amber" : "blue";
  const url = safeUrl(match.source?.url);
  return `<article class="match-card" data-match-card="${match.sentence_index}">
    <div class="match-head">
      <span class="severity-dot sev-${tone === "red" ? "critical" : tone === "amber" ? "warning" : "style"}"></span>
      <span class="match-title">${esc(match.source?.title || "Unknown source")}</span>
      <span class="badge badge-${tone}">${pct((Number(match.similarity) || 0) * 100, 0)}</span>
      <span class="badge badge-muted">${esc(MATCH_LABELS[match.match_type] || match.match_type)}</span>
      ${match.cited ? `<span class="badge badge-green">${icon("quote", 11)}cited</span>` : ""}
      <span class="spacer"></span>
      ${url ? `<a class="btn btn-sm btn-ghost" href="${esc(url)}" target="_blank" rel="noopener noreferrer" data-source-url>${icon("external", 13)}Source</a>` : ""}
    </div>
    <div class="match-body">
      <p>${esc(match.text)}</p>
      <div class="match-snippet">${esc((match.source?.snippet || "").slice(0, 320))}${(match.source?.snippet || "").length > 320 ? "…" : ""}</div>
      <p class="tiny faint">${esc(match.citation_note || "")} ${esc(match.citation_recommendation || "")}</p>
      <div class="match-actions">
        ${interactive ? `<button class="btn btn-sm" type="button" data-focus-plag="${match.sentence_index}">${icon("search", 13)}Show sentence</button>` : ""}
        <span class="chip">TF-IDF ${pct((match.signals?.cosine || 0) * 100, 0)}</span>
        <span class="chip">5-gram ${pct((match.signals?.containment || 0) * 100, 0)}</span>
        <span class="chip">sequence ${pct((match.signals?.sequence || 0) * 100, 0)}</span>
      </div>
    </div>
  </article>`;
}

export function plagiarismReport(result) {
  const overall = result.overall || {};
  const checked = result.sources_checked || {};
  const matches = result.matches || [];
  const sentences = result.sentences || [];
  const risk = overall.risk || "inconclusive";
  const tone = colorForRisk(risk === "inconclusive" ? "blue" : risk);
  return `
    <section class="card">
      <div class="card-header">
        <div><h2>Similarity report</h2><p class="card-sub">${nf(overall.checked_source_count)} source passages compared</p></div>
        <div class="card-header-actions"><span class="badge badge-${tone}">${esc(risk)} risk</span></div>
      </div>
      <div class="card-body">
        <div class="analysis-score">
          ${gauge(overall.similarity, { label: "Similarity", variant: tone })}
          <div class="score-copy" style="flex:1;min-width:190px">
            <div class="metric-list">
              <div class="metric-row"><span class="m-label">Matched sentences</span><span class="meter meter-${tone}"><span style="width:${Math.min(100, (Number(overall.matched_sentences) || 0) * 10)}%"></span></span><span class="m-value">${nf(overall.matched_sentences)} / ${nf(overall.total_sentences)}</span></div>
              <div class="metric-row"><span class="m-label">Wikipedia articles</span><span class="meter meter-blue"><span style="width:${Math.min(100, Number(checked.wikipedia_articles) || 0)}%"></span></span><span class="m-value">${nf(checked.wikipedia_articles)}</span></div>
              <div class="metric-row"><span class="m-label">Reference docs</span><span class="meter meter-violet"><span style="width:${Math.min(100, Number(checked.local) || 0)}%"></span></span><span class="m-value">${nf(checked.local)}</span></div>
            </div>
            <p class="tiny faint mt-2">${esc(checked.note || "")}</p>
          </div>
        </div>
        <div class="row wrap mt-2" style="gap:6px">
          ${(checked.providers || []).map((p) => `<span class="chip">${esc(p.name)} · ${esc(p.status)}</span>`).join("")}
        </div>
      </div>
    </section>
    <section class="card">
      <div class="card-header"><h2 style="font-size:16px">Matched passages</h2></div>
      <div class="card-body">
        ${
          matches.length
            ? `<div class="grid" style="gap:10px">${matches.map((m) => matchCard(m, { interactive: false })).join("")}</div>`
            : `<div class="alert alert-green">${icon("checkCircle")}<div>No passages crossed the similarity threshold against the sources checked.</div></div>`
        }
      </div>
    </section>
    ${
      sentences.length
        ? `<section class="card">
            <div class="card-header"><h2 style="font-size:16px">Sentence status</h2></div>
            <div class="card-body"><div class="sentence-list">
              ${sentences
                .map((s) => `<div class="sentence-row"><span class="s-dot ${s.status === "matched" ? "red" : s.status === "cited" ? "amber" : "none"}"></span><span class="s-text">${esc(s.text)}</span><span class="s-pct">${esc(STATUS_LABELS[s.status] || s.status)}</span></div>`)
                .join("")}
            </div></div>
          </section>`
        : ""
    }`;
}

/* ------------------------------------------------------------------------- */
/* Small pieces                                                               */
/* ------------------------------------------------------------------------- */

function introPanel() {
  return `<section class="card">
    <div class="card-header"><div><h2>How originality is measured</h2><p class="card-sub">Real sources only — coverage is stated</p></div></div>
    <div class="card-body">
      <ul class="reason-list">
        <li>Your saved reference documents are compared locally.</li>
        <li>Live Wikipedia articles are fetched through the public MediaWiki API when enabled.</li>
        <li>Each sentence gets 5-gram containment, TF-IDF cosine, and sequence similarity scores.</li>
        <li>Quotations and citations are detected separately so attribution is not mistaken for misconduct.</li>
      </ul>
      <div class="alert alert-amber mt-3">${icon("alertTriangle")}<div><strong>Limited coverage.</strong> This is not a full-web or academic-database scan. A low score means “not found in these sources”, not “original”.</div></div>
    </div>
  </section>`;
}

function warningsCard(result) {
  const list = result.warnings || [];
  if (!list.length) return "";
  return `<section class="card">
    <div class="card-header"><h2 style="font-size:16px">Coverage warnings</h2></div>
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
