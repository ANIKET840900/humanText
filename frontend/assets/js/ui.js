// Shared UI primitives: formatting, toasts, modals, busy states, safety helpers.
import { icon } from "./icons.js";

export function esc(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

const FALLBACK_LANGUAGES = [
  { id: "auto", label: "Auto-detect" },
  { id: "en", label: "English" },
  { id: "es", label: "Spanish" },
  { id: "fr", label: "French" },
  { id: "de", label: "German" },
  { id: "pt", label: "Portuguese" },
  { id: "it", label: "Italian" },
  { id: "nl", label: "Dutch" },
  { id: "pl", label: "Polish" },
  { id: "ru", label: "Russian" },
  { id: "ar", label: "Arabic" },
  { id: "hi", label: "Hindi" },
  { id: "ja", label: "Japanese" },
  { id: "ko", label: "Korean" },
  { id: "zh", label: "Chinese" },
];

export function languageOptionsMarkup(selected = "auto", languages = null) {
  const list = Array.isArray(languages) && languages.length ? languages : FALLBACK_LANGUAGES;
  return list
    .map(
      (language) =>
        `<option value="${esc(language.id)}" ${language.id === selected ? "selected" : ""}>${esc(language.label)}</option>`,
    )
    .join("");
}

export function nf(value, digits = 0) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return number.toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function pct(value, digits = 0) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return `${number.toFixed(digits)}%`;
}

export function clamp(number, min = 0, max = 100) {
  return Math.min(max, Math.max(min, Number(number) || 0));
}

export function truncate(text, max = 140) {
  const clean = String(text ?? "").replace(/\s+/g, " ").trim();
  return clean.length > max ? `${clean.slice(0, max - 1)}…` : clean;
}

export function initials(name = "") {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "H";
  return (parts[0][0] + (parts[1]?.[0] || "")).toUpperCase();
}

export function formatDate(iso, withTime = true) {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    ...(withTime ? { hour: "numeric", minute: "2-digit" } : {}),
  });
}

export function relativeTime(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const seconds = Math.round((date.getTime() - Date.now()) / 1000);
  const units = [
    [60, "second"],
    [60, "minute"],
    [24, "hour"],
    [7, "day"],
    [4.345, "week"],
    [12, "month"],
    [Infinity, "year"],
  ];
  let value = seconds;
  for (const [size, unit] of units) {
    if (Math.abs(value) < size) {
      return rtf.format(Math.round(value), unit);
    }
    value /= size;
  }
  return formatDate(iso);
}

const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });

export function safeUrl(url) {
  if (!url) return null;
  try {
    const parsed = new URL(url, window.location.origin);
    return ["http:", "https:"].includes(parsed.protocol) ? parsed.href : null;
  } catch {
    return null;
  }
}

export function copyText(text) {
  if (navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(text);
  }
  return new Promise((resolve, reject) => {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand("copy");
      resolve();
    } catch (error) {
      reject(error);
    } finally {
      area.remove();
    }
  });
}

export function debounce(fn, wait = 300) {
  let timer = 0;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

export function setBusy(button, busy, label) {
  if (!button) return;
  if (busy) {
    button.dataset.original = button.innerHTML;
    button.setAttribute("aria-busy", "true");
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span><span>${esc(label || "Working…")}</span>`;
  } else {
    button.removeAttribute("aria-busy");
    button.disabled = false;
    if (button.dataset.original) {
      button.innerHTML = button.dataset.original;
      delete button.dataset.original;
    }
  }
}

export function spinner(size = "") {
  return `<span class="spinner ${size}"></span>`;
}

export function errorBanner(message) {
  return `<div class="alert alert-red">${icon("alertCircle")}<div><strong>Could not complete that action.</strong><br>${esc(message)}</div></div>`;
}

export function emptyState({ iconName = "fileText", title = "Nothing here yet", text = "", action = "" }) {
  return `
    <div class="empty">
      <div class="empty-icon">${icon(iconName, 24)}</div>
      <h3>${esc(title)}</h3>
      ${text ? `<p>${esc(text)}</p>` : ""}
      ${action}
    </div>`;
}

/* ------------------------------------------------------------------------- */
/* Toasts                                                                     */
/* ------------------------------------------------------------------------- */

export function toast(message, { title = "", type = "info", timeout = 4200 } = {}) {
  const region = document.getElementById("toast-region");
  if (!region) return () => {};
  const node = document.createElement("div");
  node.className = `toast ${type}`;
  const iconName = type === "ok" ? "checkCircle" : type === "error" ? "alertCircle" : "info";
  node.innerHTML = `${icon(iconName, 17)}<div>${title ? `<strong>${esc(title)}</strong>` : ""}${esc(message)}</div>`;
  region.appendChild(node);
  const remove = () => {
    if (!node.isConnected) return;
    node.classList.add("leaving");
    setTimeout(() => node.remove(), 200);
  };
  const timer = timeout > 0 ? setTimeout(remove, timeout) : 0;
  node.addEventListener("click", () => {
    clearTimeout(timer);
    remove();
  });
  node.setAttribute("role", "status");
  return remove;
}

/* ------------------------------------------------------------------------- */
/* Modal                                                                      */
/* ------------------------------------------------------------------------- */

let modalStack = 0;

export function openModal({ title, subtitle = "", body = "", footer = [], size = "" } = {}) {
  const root = document.getElementById("modal-root");
  if (!root) return null;
  const previous = document.activeElement;
  const id = `modal-${++modalStack}`;
  const backdrop = document.createElement("div");
  backdrop.className = "modal-backdrop";
  backdrop.innerHTML = `
    <div class="modal ${size}" role="dialog" aria-modal="true" aria-labelledby="${id}-title">
      <div class="modal-head">
        <div>
          <h3 id="${id}-title">${esc(title)}</h3>
          ${subtitle ? `<p>${esc(subtitle)}</p>` : ""}
        </div>
        <button class="icon-button modal-close" type="button" aria-label="Close dialog">${icon("x")}</button>
      </div>
      <div class="modal-body"></div>
      ${footer.length ? '<div class="modal-foot"></div>' : ""}
    </div>`;
  const modal = backdrop.querySelector(".modal");
  const bodyNode = backdrop.querySelector(".modal-body");
  if (body instanceof Node) bodyNode.appendChild(body);
  else bodyNode.innerHTML = body;
  const footNode = backdrop.querySelector(".modal-foot");
  for (const item of footer) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `btn ${item.kind || ""}`;
    button.innerHTML = `${item.icon ? icon(item.icon) : ""}<span>${esc(item.label)}</span>`;
    button.addEventListener("click", async () => {
      if (item.onClick) {
        const result = await item.onClick();
        if (result === false) return;
      }
      if (item.close !== false) handle.close();
    });
    footNode.appendChild(button);
  }
  const onKey = (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      handle.close();
    }
    if (event.key === "Tab") {
      const focusables = modal.querySelectorAll(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
      );
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    }
  };
  const handle = {
    root: modal,
    body: bodyNode,
    close() {
      if (!backdrop.isConnected) return;
      backdrop.remove();
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
      if (previous instanceof HTMLElement) previous.focus();
    },
    setBody(html) {
      bodyNode.innerHTML = html;
    },
  };
  backdrop.querySelector(".modal-close").addEventListener("click", handle.close);
  backdrop.addEventListener("mousedown", (event) => {
    if (event.target === backdrop) handle.close();
  });
  document.addEventListener("keydown", onKey);
  document.body.style.overflow = "hidden";
  root.appendChild(backdrop);
  requestAnimationFrame(() => {
    const target = modal.querySelector("input, textarea, select, button.btn-primary");
    (target || modal).focus?.();
  });
  return handle;
}

export function confirmDialog({
  title = "Are you sure?",
  message = "",
  confirmLabel = "Confirm",
  danger = false,
  iconName = "alertTriangle",
} = {}) {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    const dialog = openModal({
      title,
      size: "",
      body: `<div class="row" style="align-items:flex-start;gap:13px">
        <div class="confirm-icon">${icon(iconName, 20)}</div>
        <p class="small muted" style="line-height:1.6">${message}</p>
      </div>`,
      footer: [
        {
          label: "Cancel",
          kind: "btn-ghost",
          onClick: () => finish(false),
        },
        {
          label: confirmLabel,
          kind: danger ? "btn-danger" : "btn-primary",
          onClick: () => finish(true),
        },
      ],
    });
    if (!dialog) {
      finish(window.confirm(message));
      return;
    }
    const observer = new MutationObserver(() => {
      if (!dialog.root.isConnected) {
        observer.disconnect();
        finish(false);
      }
    });
    observer.observe(document.getElementById("modal-root"), { childList: true });
  });
}

/* ------------------------------------------------------------------------- */
/* Misc                                                                       */
/* ------------------------------------------------------------------------- */

export function severityBadge(severity = "warning") {
  const map = {
    critical: ["badge-red", "Critical"],
    warning: ["badge-amber", "Warning"],
    style: ["badge-blue", "Style"],
    high: ["badge-red", "High"],
    medium: ["badge-amber", "Medium"],
    low: ["badge-green", "Low"],
  };
  const [cls, label] = map[severity] || ["badge-muted", severity];
  return `<span class="badge ${cls}">${esc(label)}</span>`;
}

export function colorForRisk(risk = "") {
  return risk === "high" ? "red" : risk === "moderate" ? "amber" : risk === "low" ? "green" : "blue";
}

export function colorForVerdict(verdict = "") {
  return verdict === "preserved" ? "green" : verdict === "review" ? "amber" : verdict === "changed" ? "red" : "blue";
}

export function downloadText(text, filename, type = "text/plain;charset=utf-8") {
  const blob = new Blob([text], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 3000);
}
