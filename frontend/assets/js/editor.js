// Transparent textarea over a synchronized highlight mirror.
// The mirror paints sentence underlines; the textarea keeps native editing,
// selection, undo, and keyboard behavior.
import { esc } from "./ui.js";

// Mirrors the backend tokenizer (letters/digits, with inner apostrophes or
// hyphens) so editor counters and server-reported counts agree.
const WORD_PATTERN = /[\p{L}\p{N}]+(?:['’\-][\p{L}\p{N}]+)*/gu;

export function countWords(text) {
  if (!text) return 0;
  return (text.match(WORD_PATTERN) || []).length;
}

export class Editor {
  constructor(container, {
    value = "",
    placeholder = "Paste or type your text…",
    ariaLabel = "Text editor",
    readOnly = false,
    minHeight = 360,
    onInput = null,
    onSentenceClick = null,
  } = {}) {
    this.container = container;
    this.onInput = onInput;
    this.onSentenceClick = onSentenceClick;
    this.sentences = [];
    this.activeIndex = null;
    this._inputTimer = 0;

    container.innerHTML = `
      <div class="editor-inner">
        <div class="editor-mirror" aria-hidden="true"></div>
        <textarea class="editor-input" spellcheck="true" aria-label="${esc(ariaLabel)}"
          placeholder="${esc(placeholder)}" ${readOnly ? "readonly" : ""}
          style="min-height:${Number(minHeight) || 360}px"></textarea>
      </div>`;

    this.mirror = container.querySelector(".editor-mirror");
    this.textarea = container.querySelector(".editor-input");
    this.textarea.value = value || "";
    this.textarea.addEventListener("input", () => {
      this.sentences = [];
      this.activeIndex = null;
      this.renderMirror();
      this.autosize();
      if (this.onInput) {
        clearTimeout(this._inputTimer);
        this._inputTimer = setTimeout(() => this.onInput(this.textarea.value, this), 120);
      }
    });
    this.textarea.addEventListener("click", () => this._emitSentenceAtCursor());
    this.textarea.addEventListener("keyup", (event) => {
      if (["ArrowLeft", "ArrowRight", "Home", "End", "ArrowUp", "ArrowDown"].includes(event.key)) {
        this._emitSentenceAtCursor();
      }
    });
    this.renderMirror();
    requestAnimationFrame(() => this.autosize());
  }

  get value() {
    return this.textarea.value;
  }

  get length() {
    return this.textarea.value.length;
  }

  set value(text) {
    this.textarea.value = text || "";
    this.sentences = [];
    this.activeIndex = null;
    this.renderMirror();
    this.autosize();
    if (this.onInput) this.onInput(this.textarea.value, this);
  }

  setText(text, { silent = false } = {}) {
    this.textarea.value = text || "";
    this.sentences = [];
    this.activeIndex = null;
    this.renderMirror();
    this.autosize();
    if (!silent && this.onInput) this.onInput(this.textarea.value, this);
  }

  getText() {
    return this.textarea.value;
  }

  setReadOnly(readOnly) {
    this.textarea.readOnly = Boolean(readOnly);
  }

  setPlaceholder(text) {
    this.textarea.placeholder = text;
  }

  focus() {
    this.textarea.focus();
  }

  setSentences(sentences = [], sourceText = null) {
    if (sourceText !== null && sourceText !== this.textarea.value) {
      this.sentences = [];
    } else {
      this.sentences = [...sentences]
        .filter((s) => Number.isFinite(s.start) && Number.isFinite(s.end) && s.end > s.start)
        .sort((a, b) => a.start - b.start);
    }
    this.renderMirror();
  }

  clearHighlights() {
    this.sentences = [];
    this.activeIndex = null;
    this.renderMirror();
  }

  markActive(index) {
    this.activeIndex = index;
    this.renderMirror();
    const row = this.mirror.querySelector(`[data-sentence="${index}"]`);
    if (row && this.onSentenceClick) {
      /* scrolling handled by view via revealSentence */
    }
  }

  revealSentence(index) {
    const row = this.mirror.querySelector(`[data-sentence="${index}"]`);
    if (!row) return;
    const shellRect = this.textarea.getBoundingClientRect();
    const rowRect = row.getBoundingClientRect();
    const target = window.scrollY + rowRect.top - shellRect.top - 140;
    window.scrollTo({ top: Math.max(0, target), behavior: "smooth" });
  }

  selectSpan(start, end) {
    this.textarea.focus();
    this.textarea.setSelectionRange(start, end);
  }

  wordCount() {
    return countWords(this.textarea.value);
  }

  charCount() {
    return this.textarea.value.length;
  }

  readStats() {
    const text = this.textarea.value;
    const trimmed = text.trim();
    return {
      words: countWords(text),
      chars: text.length,
      sentences: (text.match(/[^.!?…]+[.!?…]+|[^.!?…]+$/g) || []).filter((s) => s.trim()).length,
      paragraphs: trimmed ? text.split(/\n\s*\n/).filter((p) => p.trim()).length : 0,
    };
  }

  renderMirror() {
    const text = this.textarea.value;
    if (!this.sentences.length) {
      this.mirror.innerHTML = `${esc(text)}${text.endsWith("\n") ? " " : ""}`;
      return;
    }
    const parts = [];
    let cursor = 0;
    for (const sentence of this.sentences) {
      const start = Math.max(cursor, Math.min(sentence.start, text.length));
      const end = Math.max(start, Math.min(sentence.end, text.length));
      if (start > cursor) parts.push(esc(text.slice(cursor, start)));
      const active = sentence.index === this.activeIndex ? " u-active" : "";
      const raw = sentence.color === "yellow" ? "amber" : sentence.color;
      const color = ["red", "amber", "green"].includes(raw) ? raw : "none";
      parts.push(
        `<span class="u-${color}${active}" data-sentence="${sentence.index}">${esc(text.slice(start, end))}</span>`,
      );
      cursor = end;
    }
    if (cursor < text.length) parts.push(esc(text.slice(cursor)));
    if (text.endsWith("\n")) parts.push(" ");
    this.mirror.innerHTML = parts.join("");
  }

  autosize() {
    const textarea = this.textarea;
    textarea.style.height = "auto";
    const next = Math.max(Number.parseInt(textarea.style.minHeight, 10) || 360, textarea.scrollHeight + 2);
    textarea.style.height = `${next}px`;
  }

  _emitSentenceAtCursor() {
    if (!this.onSentenceClick || !this.sentences.length) return;
    const offset = this.textarea.selectionStart;
    const found = this.sentences.find(
      (s) => offset >= s.start && offset <= s.end && (s.end > s.start),
    );
    if (found) {
      this.onSentenceClick(found);
    }
  }
}

export function editorToolbar({ title = "Source text", hint = "", actions = "", wordCountId = "" } = {}) {
  return `
    <div class="editor-toolbar">
      <span class="text-2 small" style="font-weight:600">${esc(title)}</span>
      ${hint ? `<span class="tiny faint">${esc(hint)}</span>` : ""}
      <span class="spacer"></span>
      ${actions}
      <span class="word-count" id="${wordCountId}">0 words</span>
    </div>`;
}
