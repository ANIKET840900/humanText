// Pure HTML renderers shared by the analysis views and history detail.
import { icon } from "./icons.js";
import { esc, nf, pct } from "./ui.js";
import { gauge, meterBlock, timelineStrip, histogram, VARIANTS } from "./charts.js";

export function speciesTone(color) {
  return color === "yellow" ? "amber" : ["red", "amber", "green"].includes(color) ? color : "none";
}

export function classificationVariant(classification) {
  return classification === "ai-leaning"
    ? "red"
    : classification === "human-leaning"
      ? "green"
      : classification === "mixed"
        ? "amber"
        : "blue";
}

export function labelBadge(label) {
  const map = {
    ai: ["badge-red", "AI-associated"],
    human: ["badge-green", "Human-like"],
    uncertain: ["badge-amber", "Uncertain"],
    insufficient: ["badge-muted", "Too short"],
    mixed: ["badge-amber", "Mixed"],
    "ai-leaning": ["badge-red", "AI-leaning"],
    "human-leaning": ["badge-green", "Human-leaning"],
    inconclusive: ["badge-blue", "Inconclusive"],
  };
  const [cls, text] = map[label] || ["badge-muted", label || "Unknown"];
  return `<span class="badge ${cls}">${esc(text)}</span>`;
}

export function aiOverview(result) {
  const o = result.overall || {};
  const variant = classificationVariant(o.classification);
  const human = Number(o.human_percent) || 0;
  const confidence = Number(o.confidence) || 0;
  return `
    <section class="card">
      <div class="card-header">
        <div>
          <h2>Overall signal estimate</h2>
          <p class="card-sub">${esc(result.engine === "neural+stylometric" ? "Neural model blended with transparent stylometry" : "Transparent stylometric signals")}</p>
        </div>
        <div class="card-header-actions">
          ${labelBadge(o.classification)}
          <span class="badge badge-muted">${esc(o.confidence_band || "low")} confidence</span>
        </div>
      </div>
      <div class="card-body">
        <div class="analysis-score">
          ${gauge(o.ai_percent, { label: "AI likelihood", variant })}
          <div class="score-copy" style="flex:1;min-width:190px">
            <div class="score-label">Independent signal estimates</div>
            <div class="metric-list mt-1">
              <div class="metric-row">
                <span class="m-label">AI-like estimate</span>
                <span class="meter meter-${variant}"><span style="width:${Math.min(100, Number(o.ai_percent) || 0)}%"></span></span>
                <span class="m-value">${pct(o.ai_percent, 1)}</span>
              </div>
              <div class="metric-row">
                <span class="m-label">Human-like signal</span>
                <span class="meter meter-green"><span style="width:${Math.min(100, human)}%"></span></span>
                <span class="m-value">${pct(human, 1)}</span>
              </div>
            </div>
            <div class="confidence-row">
              <span class="tiny faint mono">CONFIDENCE</span>
              <span class="meter ${confidence < 0.45 ? "meter-amber" : confidence < 0.68 ? "meter-blue" : "meter-green"}"><span style="width:${Math.round(confidence * 100)}%"></span></span>
              <span class="tiny mono muted">${Math.round(confidence * 100)}%</span>
            </div>
            <p class="tiny faint mt-2" style="line-height:1.55">
              AI-like and human-like scores are measured independently and do not sum to 100%.
              They describe stylistic signals, not who wrote the text.
            </p>
          </div>
        </div>

        <div class="grid grid-4 mt-3">
          <div class="evidence-block">
            <h4>Words</h4>
            <div class="stat-value" style="font-size:24px">${nf(o.words)}</div>
          </div>
          <div class="evidence-block">
            <h4>Sentences</h4>
            <div class="stat-value" style="font-size:24px">${nf(o.sentences)}</div>
          </div>
          <div class="evidence-block">
            <h4>AI-associated</h4>
            <div class="stat-value" style="font-size:24px;color:var(--red)">${nf(o.ai_sentences)}</div>
          </div>
          <div class="evidence-block">
            <h4>Human-like</h4>
            <div class="stat-value" style="font-size:24px;color:var(--green)">${nf(o.human_sentences)}</div>
          </div>
        </div>
        ${
          o.sufficient_evidence
            ? ""
            : `<div class="alert alert-blue mt-2">${icon("info")}<div><strong>Insufficient evidence for a document-level verdict.</strong><br>
                The text is short or too uniform to separate signal from noise. Treat this report as inconclusive.</div></div>`
        }
        ${timelineStrip(result.sentences || []).replace('class="timeline-strip"', 'class="timeline-strip mt-2"')}
      </div>
    </section>`;
}

export function sentenceList(sentences = [], activeIndex = -1) {
  if (!sentences.length) {
    return `<p class="small muted">No sentences were detected.</p>`;
  }
  return `<div class="sentence-list" data-sentence-list>
    ${sentences
      .map((s) => {
        const tone = speciesTone(s.color);
        return `<button type="button" class="sentence-row ${s.index === activeIndex ? "active" : ""}" data-sentence-index="${s.index}">
          <span class="s-dot ${tone}"></span>
          <span class="s-text">${esc(s.text)}</span>
          <span class="s-pct">${pct((Number(s.ai_probability) || 0) * 100, 0)}</span>
        </button>`;
      })
      .join("")}
  </div>`;
}

export function evidencePanel(sentence) {
  if (!sentence) {
    return `<div class="empty" style="padding:30px 16px">
      <div class="empty-icon">${icon("target", 22)}</div>
      <h3 style="font-size:16px">Inspect a sentence</h3>
      <p>Click any underlined sentence in the editor or the list to see the exact evidence behind its label.</p>
    </div>`;
  }
  const tone = speciesTone(sentence.color);
  const topFeatures = (sentence.features || [])
    .filter((f) => f.value >= 0.35)
    .slice(0, 5);
  return `
    <div class="evidence-block">
      <div class="row-between">
        <h4>Sentence ${sentence.index + 1} evidence</h4>
        ${labelBadge(sentence.label)}
      </div>
      <p class="evidence-quote">${esc(sentence.text)}</p>
      <div class="metric-list mb-2">
        <div class="metric-row">
          <span class="m-label">AI estimate</span>
          <span class="meter meter-${tone === "none" ? "blue" : tone}"><span style="width:${Math.round((Number(sentence.ai_probability) || 0) * 100)}%"></span></span>
          <span class="m-value">${pct((Number(sentence.ai_probability) || 0) * 100, 0)}</span>
        </div>
        <div class="metric-row">
          <span class="m-label">Human-like signal</span>
          <span class="meter meter-green"><span style="width:${Math.round((Number(sentence.human_probability) || 0) * 100)}%"></span></span>
          <span class="m-value">${pct((Number(sentence.human_probability) || 0) * 100, 0)}</span>
        </div>
        <div class="metric-row">
          <span class="m-label">Sentence confidence</span>
          <span class="meter meter-blue"><span style="width:${Math.round((Number(sentence.confidence) || 0) * 100)}%"></span></span>
          <span class="m-value">${pct((Number(sentence.confidence) || 0) * 100, 0)}</span>
        </div>
      </div>
      <h4 style="margin-top:12px">Why this label</h4>
      <ul class="reason-list mt-1">
        ${(sentence.reasons || []).map((r) => `<li>${esc(r)}</li>`).join("") || `<li>No single strong signal dominated.</li>`}
      </ul>
      ${
        topFeatures.length
          ? `<h4 style="margin-top:13px">Feature contributions</h4>
             <div class="feature-table mt-1">
               ${topFeatures
                 .map(
                   (f) => `<div class="feature-row">
                     <div class="f-label">${esc(f.label)}</div>
                     <div class="f-bar"><span style="width:${Math.round((Number(f.value) || 0) * 100)}%"></span></div>
                     <div class="f-val">${esc(f.direction)}</div>
                   </div>`,
                 )
                 .join("")}
             </div>`
          : ""
      }
      <div class="row mt-2" style="gap:6px">
        <button type="button" class="btn btn-sm" data-focus-sentence="${sentence.index}">${icon("search", 14)}Focus in editor</button>
        <button type="button" class="btn btn-sm btn-ghost" data-copy-sentence="${sentence.index}">${icon("copy", 14)}Copy sentence</button>
      </div>
    </div>`;
}

export function featureTable(table = []) {
  if (!table.length) return `<p class="small muted">No document features available.</p>`;
  return `<div class="feature-table">
    ${table
      .map((f) => {
        const value = Math.max(0, Math.min(100, Math.round((Number(f.value) || 0) * 100)));
        const tone = f.direction === "ai" ? "red" : f.direction === "human" ? "green" : "blue";
        return `<div class="feature-row">
          <div class="f-label">${esc(f.label)}<small>${esc(f.explanation || "")}</small></div>
          <div class="f-bar"><span style="width:${value}%;background:${VARIANTS[tone]}"></span></div>
          <div class="f-val">${esc(f.direction || "")} · ${value}%</div>
        </div>`;
      })
      .join("")}
  </div>`;
}

export function docMetrics(result) {
  const f = result.document_features || {};
  const read = f.readability || {};
  return `
    <div class="grid grid-2" style="gap:12px">
      <div class="evidence-block">
        <h4>Readability</h4>
        <div class="stat-value" style="font-size:25px">${esc(read.flesch ?? "—")}</div>
        <p class="tiny faint mt-1">${esc(read.label || "Unknown")} · grade ${esc(read.grade ?? "—")}</p>
      </div>
      <div class="evidence-block">
        <h4>Sentence rhythm</h4>
        <div class="stat-value" style="font-size:25px">${esc(f.avg_sentence_length ?? "—")}</div>
        <p class="tiny faint mt-1">avg words · variation ${pct((Number(f.sentence_length_cv) || 0) * 100, 0)}</p>
      </div>
    </div>
    <div class="metric-list mt-2">
      ${meterRow("Lexical diversity", (Number(f.vocabulary?.type_token_ratio) || 0) * 100, "blue")}
      ${meterRow("Transition density", (Number(f.transition_density) || 0) * 100, "amber")}
      ${meterRow("Repetition rate", (Number(f.repetition_rate) || 0) * 100, "red")}
      ${meterRow("Coherence (adjacent sentences)", (Number(f.coherence_mean) || 0) * 100, "green")}
      ${meterRow("Contraction rate", (Number(f.contraction_rate) || 0) * 100, "violet")}
      ${meterRow("First-person rate", (Number(f.first_person_rate) || 0) * 100, "violet")}
      ${meterRow("Passive-voice rate", (Number(f.passive_rate) || 0) * 100, "blue")}
      ${meterRow("Vocabulary diversity", (Number(f.vocabulary?.root_ttr) || 0) * 10, "green")}
    </div>`;
}

function meterRow(label, value, variant) {
  const v = Math.max(0, Math.min(100, Number(value) || 0));
  return `<div class="metric-row">
    <span class="m-label">${esc(label)}</span>
    <span class="meter meter-${variant}"><span style="width:${v}%"></span></span>
    <span class="m-value">${v.toFixed(0)}%</span>
  </div>`;
}

export function deepSections(result) {
  const report = result.report || {};
  const paragraphs = report.paragraphs || [];
  const flagged = report.flagged || [];
  const repetition = report.repetition || {};
  const style = report.style || {};
  const timeline = report.timeline || [];

  const paragraphRows = paragraphs.length
    ? `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Paragraph</th><th>AI estimate</th><th>Label</th><th>Coherence</th><th>Diversity</th><th>Repetition</th><th>Words</th></tr></thead>
        <tbody>
          ${paragraphs
            .map(
              (p) => `<tr data-paragraph-index="${p.index}" style="cursor:pointer">
                <td class="mono">#${p.index + 1}</td>
                <td>${p.ai_probability == null ? "—" : pct((Number(p.ai_probability) || 0) * 100, 0)}</td>
                <td>${labelBadge(p.label)}</td>
                <td>${pct((Number(p.coherence) || 0) * 100, 0)}</td>
                <td>${pct((Number(p.content_diversity ?? p.diversity) || 0) * 100, 0)}</td>
                <td>${pct((Number(p.repetition) || 0) * 100, 0)}</td>
                <td>${nf(p.words)}</td>
              </tr>`,
            )
            .join("")}
        </tbody>
      </table></div>`
    : `<p class="small muted">No paragraph metrics are available.</p>`;

  return `
    <section class="card">
      <div class="card-header">
        <div><h2>Deep scan report</h2><p class="card-sub">Paragraph consistency, repetition, rhythm, and flagged passages</p></div>
        <div class="card-header-actions">
          <span class="badge badge-red">${nf(flagged.length)} flagged</span>
          <span class="badge badge-muted">${nf(paragraphs.length)} paragraphs</span>
        </div>
      </div>
      <div class="card-body">
        <div class="metric-list">
          ${timeline
            .map(
              (p) => `<div class="metric-row">
                <span class="m-label">Paragraph ${p.paragraph + 1}</span>
                <span class="meter ${p.ai_probability == null ? "meter-blue" : "meter-red"}"><span style="width:${Math.round((Number(p.ai_probability) || 0) * 100)}%"></span></span>
                <span class="m-value">${p.ai_probability == null ? "—" : pct((Number(p.ai_probability) || 0) * 100, 0)}</span>
              </div>`,
            )
            .join("")}
        </div>
      </div>
      <div class="card-footer" style="display:block">
        <h3 class="mt-1" style="font-size:15px">Paragraph breakdown</h3>
        <div class="mt-1">${paragraphRows}</div>
      </div>
    </section>

    <section class="card">
      <div class="card-header"><div><h2>Flagged passages</h2><p class="card-sub">The strongest AI-associated sentences in this document</p></div></div>
      <div class="card-body">
        ${
          flagged.length
            ? `<div class="sentence-list">
                ${flagged
                  .map(
                    (f) => `<div class="evidence-block">
                      <div class="row-between">
                        <span class="mono tiny faint">Sentence ${f.sentence_index + 1} · ${pct((Number(f.ai_probability) || 0) * 100, 0)} AI estimate</span>
                        <span class="badge ${f.severity === "high" ? "badge-red" : f.severity === "medium" ? "badge-amber" : "badge-blue"}">${esc(f.severity)}</span>
                      </div>
                      <p class="evidence-quote">${esc(f.text)}</p>
                      <p class="small muted">${esc(f.reason || "")}</p>
                      <button type="button" class="btn btn-sm mt-2" data-focus-sentence="${f.sentence_index}">${icon("search", 14)}Focus in editor</button>
                    </div>`,
                  )
                  .join("")}
              </div>`
            : `<div class="alert alert-green">${icon("checkCircle")}<div>No sentences crossed the high-signal threshold. That does not prove human authorship — it means no strong stylometric flags were found.</div></div>`
        }
      </div>
    </section>

    <div class="grid grid-2">
      <section class="card">
        <div class="card-header"><h2 style="font-size:16px">Repetition</h2></div>
        <div class="card-body">
          <p class="tiny faint mb-2">Repeated content words (count)</p>
          <div class="row wrap" style="gap:6px">
            ${
              (repetition.top_content_words || [])
                .map(([word, count]) => `<span class="chip">${esc(word)} <span class="mono faint">×${nf(count)}</span></span>`)
                .join("") || `<span class="small muted">No repeated content words.</span>`
            }
          </div>
          <p class="tiny faint mt-3 mb-2">Repeated trigrams (count)</p>
          <div class="row wrap" style="gap:6px">
            ${
              (repetition.top_trigrams || [])
                .map(([phrase, count]) => `<span class="chip">${esc(Array.isArray(phrase) ? phrase.join(" ") : phrase)} <span class="mono faint">×${nf(count)}</span></span>`)
                .join("") || `<span class="small muted">No repeated trigrams.</span>`
            }
          </div>
        </div>
      </section>
      <section class="card">
        <div class="card-header"><h2 style="font-size:16px">Rhythm &amp; punctuation</h2></div>
        <div class="card-body">
          ${histogram(style.sentence_length_histogram || [], "blue")}
          <div class="metric-list mt-2">
            ${meterRow("Start-word diversity", (Number(style.start_word_diversity) || 0) * 100, "green")}
            ${meterRow("Comma density", (Number(style.punctuation?.comma_rate) || 0) * 100, "blue")}
            ${meterRow("Punctuation variety", (Number(style.punctuation?.variety) || 0) * 20, "violet")}
          </div>
        </div>
      </section>
    </div>`;
}

export function warningsCard(result, title = "Read this before acting on the report") {
  const warnings = result.warnings || [];
  if (!warnings.length) return "";
  return `
    <section class="card">
      <div class="card-header"><div><h2 style="font-size:16px">${esc(title)}</h2></div></div>
      <div class="card-body">
        <div class="alert alert-amber" style="margin-bottom:10px">${icon("alertTriangle")}<div><strong>Scores are estimates, not verdicts.</strong> Verify important findings with a human review.</div></div>
        <ul class="reason-list">
          ${warnings.map((w) => `<li>${esc(w)}</li>`).join("")}
        </ul>
      </div>
    </section>`;
}

export function methodologyCard(result) {
  const items = result.methodology || [];
  if (!items.length) return "";
  return `
    <details class="card">
      <summary style="padding:13px 18px;cursor:pointer;font-size:13px;font-weight:600">Methodology</summary>
      <div class="card-body" style="border-top:1px solid var(--line-soft)">
        <ul class="reason-list">${items.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      </div>
    </details>`;
}
