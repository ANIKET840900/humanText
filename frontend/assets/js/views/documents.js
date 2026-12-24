// Document library: upload, edit, analyze, export, delete.
import { api, downloadGet, errorMessage } from "../api.js";
import { icon } from "../icons.js";
import { store } from "../store.js";
import {
  esc,
  nf,
  toast,
  setBusy,
  errorBanner,
  emptyState,
  openModal,
  confirmDialog,
  formatDate,
  debounce,
} from "../ui.js";

const ACCEPTED = ".txt,.md,.docx,.pdf";

export async function renderDocuments(root, ctx) {
  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Documents</h1>
        <p class="lede">Upload DOCX, PDF, TXT, or Markdown — or start from scratch. Documents can be analyzed, edited, and exported.</p>
      </div>
      <div class="page-head-actions">
        <button class="btn" type="button" id="doc-new">${icon("plus", 16)}New document</button>
        <button class="btn btn-primary" type="button" id="doc-upload-btn">${icon("upload", 16)}Upload file</button>
      </div>
    </div>

    <div class="grid" style="gap:16px">
      <section class="card">
        <div class="card-body" style="padding:16px">
          <div class="dropzone" id="doc-drop" tabindex="0" role="button" aria-label="Upload a document">
            <input type="file" id="doc-file" accept="${ACCEPTED}" />
            ${icon("upload", 30)}
            <strong>Drop a file here, or click to browse</strong>
            <span id="doc-limit">TXT, MD, DOCX, or PDF</span>
          </div>
        </div>
      </section>

      <section class="card">
        <div class="card-header">
          <div><h2>Your library</h2><p class="card-sub" id="doc-subtitle">Loading…</p></div>
          <div class="card-header-actions">
            <input class="input" id="doc-search" type="search" placeholder="Filter documents…" style="width:200px" aria-label="Filter documents" />
          </div>
        </div>
        <div class="card-body">
          <div id="doc-list">
            <div class="doc-grid">
              ${[0, 1, 2].map(() => `<div class="card" style="height:150px"><div class="card-body"><div class="skeleton skeleton-line" style="width:60%"></div><div class="skeleton skeleton-line" style="width:85%"></div><div class="skeleton skeleton-line" style="width:40%"></div></div></div>`).join("")}
            </div>
          </div>
        </div>
      </section>
    </div>`;

  const listNode = root.querySelector("#doc-list");
  const subtitle = root.querySelector("#doc-subtitle");
  const search = root.querySelector("#doc-search");
  const drop = root.querySelector("#doc-drop");
  const fileInput = root.querySelector("#doc-file");
  const uploadButton = root.querySelector("#doc-upload-btn");

  const meta = store.state.meta?.limits || {};
  if (meta.max_upload_mb) root.querySelector("#doc-limit").textContent = `TXT, MD, DOCX, or PDF · up to ${meta.max_upload_mb} MB`;

  let documents = [];
  let filter = "";

  async function load() {
    try {
      const data = await api.get("/api/documents");
      documents = data.items || [];
      renderList();
    } catch (error) {
      listNode.innerHTML = errorBanner(errorMessage(error));
      subtitle.textContent = "Could not load documents";
    }
  }

  function renderList() {
    const visible = documents.filter((doc) => doc.name.toLowerCase().includes(filter.toLowerCase()));
    subtitle.textContent = `${nf(documents.length)} document(s) · ${nf(documents.reduce((sum, d) => sum + (d.word_count || 0), 0))} words`;
    if (!documents.length) {
      listNode.innerHTML = emptyState({
        iconName: "fileText",
        title: "No documents yet",
        text: "Upload a file above or create a blank document to get started.",
        action: `<button class="btn btn-primary btn-sm" type="button" data-empty-upload>${icon("upload", 14)}Upload a file</button>`,
      });
      listNode.querySelector("[data-empty-upload]")?.addEventListener("click", () => fileInput.click());
      return;
    }
    if (!visible.length) {
      listNode.innerHTML = `<p class="small muted" style="padding:10px">No documents match “${esc(filter)}”.</p>`;
      return;
    }
    listNode.innerHTML = `<div class="doc-grid">${visible
      .map(
        (doc) => `<article class="doc-card" data-doc-card="${esc(doc.id)}">
          <div class="doc-card-top">
            <span class="kind-icon kind-document">${icon("fileText", 18)}</span>
            <div style="min-width:0">
              <div class="doc-name" title="${esc(doc.name)}">${esc(doc.name)}</div>
              <div class="doc-meta">${esc(String(doc.kind || "txt").toUpperCase())} · ${nf(doc.word_count)} words · ${nf(doc.char_count)} chars</div>
              <div class="doc-meta">updated ${formatDate(doc.updated_at, false)}</div>
            </div>
          </div>
          <div class="doc-card-foot">
            <button class="btn btn-sm" type="button" data-open="${esc(doc.id)}">${icon("edit", 13)}Open</button>
            <button class="btn btn-sm" type="button" data-analyze="${esc(doc.id)}">${icon("target", 13)}Analyze</button>
            <button class="btn btn-sm btn-ghost" type="button" data-export="${esc(doc.id)}">${icon("download", 13)}Export</button>
            <span class="spacer"></span>
            <button class="btn btn-sm btn-ghost" type="button" data-delete="${esc(doc.id)}" aria-label="Delete ${esc(doc.name)}">${icon("trash", 13)}</button>
          </div>
        </article>`,
      )
      .join("")}</div>`;

    listNode.querySelectorAll("[data-open]").forEach((button) => {
      button.addEventListener("click", () => openDocument(button.dataset.open));
    });
    listNode.querySelectorAll("[data-analyze]").forEach((button) => {
      button.addEventListener("click", () => ctx.navigate("detector", { doc: button.dataset.analyze }));
    });
    listNode.querySelectorAll("[data-export]").forEach((button) => {
      button.addEventListener("click", () => openExport(button.dataset.export));
    });
    listNode.querySelectorAll("[data-delete]").forEach((button) => {
      button.addEventListener("click", () => removeDocument(button.dataset.delete, button));
    });
  }

  async function upload(file) {
    if (!file) return;
    setBusy(uploadButton, true, "Uploading…");
    try {
      const data = await api.upload("/api/documents/upload", file, { save: true });
      toast(`Saved ${data.name} · ${nf(data.words)} words.`, { type: "ok", title: "Upload complete" });
      await load();
    } catch (error) {
      toast(errorMessage(error), { type: "error", title: "Upload failed" });
    } finally {
      setBusy(uploadButton, false);
      fileInput.value = "";
    }
  }

  uploadButton.addEventListener("click", () => fileInput.click());
  // The input lives inside the dropzone, so its own click must not bubble back
  // into the dropzone handler and reopen the file picker.
  fileInput.addEventListener("click", (event) => event.stopPropagation());
  drop.addEventListener("click", () => fileInput.click());
  drop.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      fileInput.click();
    }
  });
  fileInput.addEventListener("change", () => upload(fileInput.files?.[0]));
  ["dragenter", "dragover"].forEach((type) =>
    drop.addEventListener(type, (event) => {
      event.preventDefault();
      drop.classList.add("dragover");
    }),
  );
  ["dragleave", "drop"].forEach((type) =>
    drop.addEventListener(type, (event) => {
      event.preventDefault();
      drop.classList.remove("dragover");
    }),
  );
  drop.addEventListener("drop", (event) => upload(event.dataTransfer?.files?.[0]));

  search.addEventListener(
    "input",
    debounce(() => {
      filter = search.value.trim();
      renderList();
    }, 120),
  );

  root.querySelector("#doc-new").addEventListener("click", () => {
    const dialog = openModal({
      title: "New document",
      subtitle: "Give it a name and start writing",
      body: `
        <div class="field">
          <label class="field-label" for="new-doc-name">Name</label>
          <input class="input" id="new-doc-name" maxlength="160" placeholder="notes.txt" />
        </div>
        <div class="field mt-2">
          <label class="field-label" for="new-doc-text">Text</label>
          <textarea class="textarea" id="new-doc-text" rows="10" placeholder="Start writing…"></textarea>
        </div>
        <p class="tiny faint mt-1" id="new-doc-error"></p>`,
      footer: [
        { label: "Cancel", kind: "btn-ghost" },
        {
          label: "Create document",
          kind: "btn-primary",
          close: false,
          onClick: async () => {
            const name = dialog.body.querySelector("#new-doc-name").value.trim();
            const text = dialog.body.querySelector("#new-doc-text").value;
            const errorNode = dialog.body.querySelector("#new-doc-error");
            if (!name || !text.trim()) {
              errorNode.textContent = "A name and some text are required.";
              return false;
            }
            try {
              await api.post("/api/documents", { name, text, kind: name.toLowerCase().endsWith(".md") ? "md" : "txt" });
              toast("Document created.", { type: "ok" });
              dialog.close();
              await load();
            } catch (error) {
              errorNode.textContent = errorMessage(error);
            }
            return false;
          },
        },
      ],
    });
    dialog?.body.querySelector("#new-doc-name")?.focus();
  });

  async function openDocument(id) {
    let detail;
    try {
      detail = await api.get(`/api/documents/${id}`);
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
      return;
    }
    const doc = detail.item;
    const dialog = openModal({
      title: doc.name,
      subtitle: `${nf(doc.word_count)} words · ${nf(doc.char_count)} chars · updated ${formatDate(doc.updated_at)}`,
      size: "modal-lg",
      body: `
        <div class="field">
          <label class="field-label" for="edit-doc-name">Name</label>
          <input class="input" id="edit-doc-name" maxlength="160" value="${esc(doc.name)}" />
        </div>
        <div class="field mt-2">
          <label class="field-label" for="edit-doc-text">Content</label>
          <textarea class="textarea" id="edit-doc-text" rows="16" style="font-family:var(--font-mono);font-size:12.5px">${esc(doc.content || "")}</textarea>
        </div>
        <p class="tiny faint" id="edit-doc-status"></p>`,
      footer: [
        {
          label: "Analyze",
          kind: "",
          close: true,
          onClick: () => ctx.navigate("detector", { doc: doc.id }),
        },
        { label: "Cancel", kind: "btn-ghost" },
        {
          label: "Save changes",
          kind: "btn-primary",
          close: false,
          onClick: async () => {
            const name = dialog.body.querySelector("#edit-doc-name").value.trim();
            const text = dialog.body.querySelector("#edit-doc-text").value;
            const status = dialog.body.querySelector("#edit-doc-status");
            if (!name) {
              status.textContent = "Name cannot be empty.";
              return false;
            }
            try {
              await api.patch(`/api/documents/${doc.id}`, { name, text });
              toast("Document saved.", { type: "ok" });
              dialog.close();
              await load();
            } catch (error) {
              status.textContent = errorMessage(error);
            }
            return false;
          },
        },
      ],
    });
  }

  function openExport(id) {
    const doc = documents.find((d) => d.id === id);
    const formats = store.state.meta?.document_formats || ["txt", "md", "docx", "pdf"];
    const dialog = openModal({
      title: "Export document",
      subtitle: doc ? doc.name : "",
      body: `<p class="small muted">Choose a format. The file is generated on the server from the saved document.</p>
        <div class="grid grid-2 mt-2" style="gap:8px">
          ${formats
            .map(
              (format) => `<button class="btn" type="button" data-format="${esc(format)}">${icon(format === "pdf" ? "file" : "download", 15)}${format.toUpperCase()}</button>`,
            )
            .join("")}
        </div>`,
      footer: [{ label: "Close", kind: "btn-ghost" }],
    });
    dialog?.body.querySelectorAll("[data-format]").forEach((button) => {
      button.addEventListener("click", async () => {
        setBusy(button, true, "Exporting…");
        try {
          await downloadGet(`/api/documents/${id}/download?format=${encodeURIComponent(button.dataset.format)}`, `document.${button.dataset.format}`);
          toast(`Downloaded as ${button.dataset.format.toUpperCase()}.`, { type: "ok" });
          dialog.close();
        } catch (error) {
          toast(errorMessage(error), { type: "error" });
          setBusy(button, false);
        }
      });
    });
  }

  async function removeDocument(id, button) {
    const doc = documents.find((d) => d.id === id);
    const ok = await confirmDialog({
      title: `Delete ${doc?.name || "this document"}?`,
      message: "The document and its stored text will be permanently deleted. Saved analysis reports are kept separately.",
      confirmLabel: "Delete document",
      danger: true,
    });
    if (!ok) return;
    setBusy(button, true, "");
    try {
      await api.del(`/api/documents/${id}`);
      toast("Document deleted.", { type: "ok" });
      await load();
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
      setBusy(button, false);
    }
  }

  await load();
}
