// Preferences, provider status, account security, and data controls.
import { api, errorMessage } from "../api.js";
import { icon } from "../icons.js";
import { store } from "../store.js";
import {
  esc,
  nf,
  toast,
  setBusy,
  errorBanner,
  confirmDialog,
  openModal,
  formatDate,
  initials,
} from "../ui.js";

const THEMES = [
  ["dark", "Dark", "moon"],
  ["light", "Light", "sun"],
  ["system", "System", "monitor"],
];

export async function renderSettings(root, ctx) {
  const user = store.state.user || {};
  const settings = store.state.settings || {};
  const meta = store.state.meta || {};
  const limits = meta.limits || {};
  const languages = meta.languages || [{ id: "auto", label: "Auto-detect" }];
  const modes = meta.humanizer_modes || [];

  root.innerHTML = `
    <div class="page-head">
      <div>
        <h1>Settings</h1>
        <p class="lede">Preferences, provider status, account security, and the data you control.</p>
      </div>
      <div class="page-head-actions">
        <span class="badge badge-muted">v${esc(meta.app?.version || "—")}</span>
      </div>
    </div>

    <div class="grid grid-2" style="gap:16px;align-items:start">
      <div class="grid" style="gap:16px">
        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Appearance</h2><p class="card-sub">Theme and motion preferences</p></div></div>
          <div class="card-body">
            <div class="field-label">Theme</div>
            <div class="segmented mt-1" role="group" aria-label="Theme" id="set-themes">
              ${THEMES.map(
                ([id, label, iconName]) =>
                  `<button type="button" class="btn ${settings.theme === id ? "btn-primary" : ""}" data-theme-choice="${id}">${icon(iconName, 15)}${label}</button>`,
              ).join("")}
            </div>
            <label class="toggle mt-3">
              <input type="checkbox" id="set-reduce-motion" ${settings.reduce_motion ? "checked" : ""} />
              <span class="track"></span>
              Reduce motion and transitions
            </label>
            <p class="tiny faint mt-1" style="margin-left:29px">Useful for motion sensitivity or slower devices.</p>
          </div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Writing defaults</h2><p class="card-sub">Applied to new checks</p></div></div>
          <div class="card-body">
            <div class="form-grid">
              <div class="field">
                <label class="field-label" for="set-language">Default language</label>
                <select class="select" id="set-language">
                  ${languages.map((lang) => `<option value="${esc(lang.id)}" ${settings.language === lang.id ? "selected" : ""}>${esc(lang.label)}</option>`).join("")}
                </select>
              </div>
              <div class="field">
                <label class="field-label" for="set-mode">Humanizer mode</label>
                <select class="select" id="set-mode">
                  ${modes.map((mode) => `<option value="${esc(mode.id)}" ${settings.humanizer_mode === mode.id ? "selected" : ""}>${esc(mode.label)}</option>`).join("")}
                </select>
              </div>
            </div>
            <label class="toggle mt-3">
              <input type="checkbox" id="set-save-history" ${settings.save_history !== false ? "checked" : ""} />
              <span class="track"></span>
              Save analyses to history by default
            </label>
            <p class="tiny faint mt-1" style="margin-left:29px">Individual checks can still opt out with their own toggle.</p>
            <label class="toggle mt-2">
              <input type="checkbox" id="set-wiki" ${settings.use_wikipedia !== false ? "checked" : ""} />
              <span class="track"></span>
              Use live Wikipedia comparison in originality checks
            </label>
            <div class="field mt-3">
              <label class="field-label" for="set-retention">History retention (days)</label>
              <input class="input" id="set-retention" type="number" min="0" max="365" value="${Number(settings.retention_days ?? 30)}" style="max-width:160px" />
              <span class="field-hint">0 keeps reports until you delete them. Purging removes reports older than the number of days.</span>
            </div>
            <div class="row mt-3">
              <button class="btn btn-primary" type="button" id="set-save">${icon("check", 15)}Save preferences</button>
              <span class="tiny faint" id="set-status"></span>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Data controls</h2><p class="card-sub">Retention and deletion</p></div></div>
          <div class="card-body">
            <p class="small muted">Your reports, documents, and references live in a local SQLite database. Purging is irreversible.</p>
            <div class="row mt-3" style="gap:8px;flex-wrap:wrap">
              <button class="btn" type="button" id="set-purge">${icon("clock", 15)}Purge reports older than retention</button>
              <button class="btn btn-ghost" type="button" id="set-clear-history">${icon("trash", 15)}Clear all history</button>
            </div>
            <p class="tiny faint mt-2" id="set-data-status"></p>
          </div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Usage</h2><p class="card-sub">Calls in the last 30 days</p></div></div>
          <div class="card-body" id="set-usage"><div class="skeleton skeleton-line"></div></div>
        </section>
      </div>

      <div class="grid" style="gap:16px">
        <section class="card">
          <div class="card-header">
            <div><h2 style="font-size:16px">Provider status</h2><p class="card-sub">Only configured providers are queried</p></div>
            <div class="card-header-actions"><button class="btn btn-sm btn-ghost" type="button" id="set-refresh-providers">${icon("refresh", 14)}Refresh</button></div>
          </div>
          <div class="card-body" id="set-providers"><div class="skeleton skeleton-line"></div><div class="skeleton skeleton-line" style="width:70%"></div></div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Account</h2><p class="card-sub">${esc(user.email || "")}</p></div></div>
          <div class="card-body">
            <div class="row" style="gap:11px;margin-bottom:13px">
              <span class="avatar">${esc(initials(user.name || user.email || "H"))}</span>
              <div>
                <div class="user-name">${esc(user.name || "Writer")}</div>
                <div class="tiny faint">Joined ${formatDate(user.created_at, false)}${user.last_login_at ? ` · last sign-in ${formatDate(user.last_login_at)}` : ""}</div>
              </div>
            </div>
            <div class="form-grid">
              <div class="field">
                <label class="field-label" for="acct-name">Name</label>
                <input class="input" id="acct-name" maxlength="80" value="${esc(user.name || "")}" />
              </div>
              <div class="field">
                <label class="field-label" for="acct-email">Email</label>
                <input class="input" id="acct-email" type="email" maxlength="254" value="${esc(user.email || "")}" />
              </div>
            </div>
            <div class="row mt-2" style="gap:8px">
              <button class="btn" type="button" id="acct-save">${icon("check", 14)}Save profile</button>
              <span class="tiny faint" id="acct-status"></span>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Password</h2><p class="card-sub">PBKDF2-HMAC-SHA256</p></div></div>
          <div class="card-body">
            <div class="field">
              <label class="field-label" for="pw-current">Current password</label>
              <input class="input" id="pw-current" type="password" autocomplete="current-password" maxlength="200" />
            </div>
            <div class="field mt-2">
              <label class="field-label" for="pw-new">New password</label>
              <input class="input" id="pw-new" type="password" autocomplete="new-password" minlength="8" maxlength="200" />
              <span class="field-hint">At least 8 characters. Other sessions are signed out.</span>
            </div>
            <div class="row mt-2" style="gap:8px">
              <button class="btn" type="button" id="pw-save">${icon("lock", 14)}Update password</button>
              <span class="tiny faint" id="pw-status"></span>
            </div>
          </div>
        </section>

        <section class="card">
          <div class="card-header"><div><h2 style="font-size:16px">Session</h2><p class="card-sub">Sign out of this device</p></div></div>
          <div class="card-body">
            <button class="btn" type="button" id="acct-logout">${icon("logout", 15)}Sign out</button>
          </div>
        </section>

        <section class="card" style="border-color:color-mix(in srgb, var(--red) 30%, var(--line))">
          <div class="card-header"><div><h2 style="font-size:16px;color:var(--red)">Delete account</h2><p class="card-sub">Permanently remove all your data</p></div></div>
          <div class="card-body">
            <p class="small muted">Deleting your account removes analyses, documents, references, settings, and sessions. This cannot be undone.</p>
            <button class="btn btn-danger mt-2" type="button" id="acct-delete">${icon("trash", 15)}Delete my account</button>
          </div>
        </section>

        <section class="card card-muted">
          <div class="card-body">
            <h4 style="font-size:13px">About this installation</h4>
            <ul class="reason-list mt-1">
              <li>Max text: ${nf(limits.max_text_chars)} characters</li>
              <li>Max upload: ${esc(limits.max_upload_mb ?? "—")} MB</li>
              <li>Reference limit: ${nf(limits.max_reference_docs ?? 100)} documents</li>
              <li>Session lifetime: ${nf(limits.session_days ?? 30)} days</li>
            </ul>
            <p class="tiny faint mt-2">${esc(meta.disclaimer || "")}</p>
          </div>
        </section>
      </div>
    </div>`;

  let themeChoice = store.state.settings?.theme || settings.theme || "dark";

  const syncThemeChoice = () => {
    const active = store.state.settings?.theme || themeChoice;
    themeChoice = active;
    root.querySelectorAll("[data-theme-choice]").forEach((node) => {
      node.classList.toggle("btn-primary", node.dataset.themeChoice === active);
    });
  };
  // The topbar can cycle the theme while this view is open; keep the buttons in sync.
  const unsubscribeTheme = store.subscribe(() => {
    if (!root.isConnected) {
      unsubscribeTheme();
      return;
    }
    syncThemeChoice();
  });
  syncThemeChoice();

  root.querySelectorAll("[data-theme-choice]").forEach((button) => {
    button.addEventListener("click", () => {
      themeChoice = button.dataset.themeChoice;
      // Preview immediately; persisted with Save preferences.
      store.patchSettings({ theme: themeChoice });
    });
  });

  root.querySelector("#set-save").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const status = root.querySelector("#set-status");
    const retention = Number(root.querySelector("#set-retention").value);
    if (!Number.isInteger(retention) || retention < 0 || retention > 365) {
      status.textContent = "Retention must be a whole number between 0 and 365.";
      status.className = "tiny text-red";
      return;
    }
    setBusy(button, true, "Saving…");
    status.textContent = "";
    try {
      const data = await api.patch("/api/settings", {
        theme: store.state.settings?.theme || themeChoice,
        language: root.querySelector("#set-language").value,
        humanizer_mode: root.querySelector("#set-mode").value,
        save_history: root.querySelector("#set-save-history").checked,
        use_wikipedia: root.querySelector("#set-wiki").checked,
        reduce_motion: root.querySelector("#set-reduce-motion").checked,
        retention_days: retention,
      });
      store.patchSettings(data.settings || {});
      toast("Preferences saved.", { type: "ok", title: "Settings" });
      status.textContent = "Saved";
      status.className = "tiny text-green";
    } catch (error) {
      status.textContent = errorMessage(error);
      status.className = "tiny text-red";
    } finally {
      setBusy(button, false);
    }
  });

  root.querySelector("#set-purge").addEventListener("click", async (event) => {
    const days = Number(root.querySelector("#set-retention").value);
    const ok = await confirmDialog({
      title: "Purge old reports?",
      message:
        days && days > 0
          ? `Reports older than ${days} day(s) will be permanently deleted. Documents and references are kept.`
          : "Retention is set to 0 (keep indefinitely), so nothing would be purged. Set a positive number first.",
      confirmLabel: "Purge now",
      danger: true,
      iconName: "clock",
    });
    if (!ok) return;
    const button = event.currentTarget;
    setBusy(button, true, "Purging…");
    const status = root.querySelector("#set-data-status");
    try {
      const data = await api.patch("/api/settings", { purge_now: true, retention_days: days });
      store.patchSettings(data.settings || {});
      status.textContent = data.purged ? `${nf(data.purged)} report(s) purged.` : "No reports were older than the retention window.";
      status.className = "tiny text-green";
      toast(status.textContent, { type: "ok" });
    } catch (error) {
      status.textContent = errorMessage(error);
      status.className = "tiny text-red";
    } finally {
      setBusy(button, false);
    }
  });

  root.querySelector("#set-clear-history").addEventListener("click", async (event) => {
    const ok = await confirmDialog({
      title: "Clear all history?",
      message: "Every saved analysis report will be deleted. Documents and references are kept.",
      confirmLabel: "Delete all reports",
      danger: true,
    });
    if (!ok) return;
    const button = event.currentTarget;
    setBusy(button, true, "Deleting…");
    const status = root.querySelector("#set-data-status");
    try {
      const data = await api.del("/api/history");
      status.textContent = `${nf(data.deleted)} report(s) deleted.`;
      status.className = "tiny text-green";
      toast(status.textContent, { type: "ok" });
    } catch (error) {
      status.textContent = errorMessage(error);
      status.className = "tiny text-red";
    } finally {
      setBusy(button, false);
    }
  });

  root.querySelector("#set-refresh-providers").addEventListener("click", (event) => loadProviders(event.currentTarget));
  loadProviders(root.querySelector("#set-refresh-providers"));
  loadUsage();

  root.querySelector("#acct-save").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const status = root.querySelector("#acct-status");
    const name = root.querySelector("#acct-name").value.trim();
    const email = root.querySelector("#acct-email").value.trim();
    if (!name || !email) {
      status.textContent = "Name and email are required.";
      status.className = "tiny text-red";
      return;
    }
    setBusy(button, true, "Saving…");
    try {
      const data = await api.patch("/api/auth/profile", { name, email });
      store.setSession({ user: data.user, settings: store.state.settings });
      toast("Profile updated.", { type: "ok" });
      status.textContent = "Saved";
      status.className = "tiny text-green";
    } catch (error) {
      status.textContent = errorMessage(error);
      status.className = "tiny text-red";
    } finally {
      setBusy(button, false);
    }
  });

  root.querySelector("#pw-save").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const status = root.querySelector("#pw-status");
    const current = root.querySelector("#pw-current");
    const next = root.querySelector("#pw-new");
    if (!current.value || next.value.length < 8) {
      status.textContent = "Enter your current password and a new one of at least 8 characters.";
      status.className = "tiny text-red";
      return;
    }
    setBusy(button, true, "Updating…");
    try {
      const data = await api.post("/api/auth/password", {
        current_password: current.value,
        new_password: next.value,
      });
      current.value = "";
      next.value = "";
      toast(data.message || "Password updated.", { type: "ok", title: "Security" });
      status.textContent = data.message || "Password updated.";
      status.className = "tiny text-green";
    } catch (error) {
      status.textContent = errorMessage(error);
      status.className = "tiny text-red";
    } finally {
      setBusy(button, false);
    }
  });

  root.querySelector("#acct-logout").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    setBusy(button, true, "Signing out…");
    try {
      await api.post("/api/auth/logout", {});
      store.clearSession();
      toast("Signed out.", { type: "info" });
      ctx.navigate("dashboard");
    } catch (error) {
      toast(errorMessage(error), { type: "error" });
      setBusy(button, false);
    }
  });

  root.querySelector("#acct-delete").addEventListener("click", () => openDeleteAccount(ctx));

  async function loadProviders(button) {
    const node = root.querySelector("#set-providers");
    if (button) setBusy(button, true, "Checking…");
    try {
      const data = await api.get("/api/providers");
      store.setProviders(data);
      node.innerHTML = `
        <div class="list">${(data.providers || [])
          .map(
            (provider) => `<div class="list-row" style="align-items:flex-start">
              <span class="kind-icon ${provider.status === "configured" || provider.status === "ready" || provider.status === "ok" ? "kind-ai" : "kind-document"}">${icon(
                provider.requires_key ? "key" : provider.local ? "database" : "link",
                15,
              )}</span>
              <span class="list-row-main">
                <span class="list-row-title" style="display:block">${esc(provider.name)}</span>
                <span class="list-row-sub">${esc(provider.detail)}</span>
              </span>
              <span class="list-row-side"><span class="badge ${providerBadge(provider.status)}">${esc(provider.status.replaceAll("_", " "))}</span></span>
            </div>`,
          )
          .join("")}</div>
        <p class="tiny faint mt-2">${esc(data.note || "")}</p>`;
    } catch (error) {
      node.innerHTML = errorBanner(errorMessage(error));
    } finally {
      if (button) setBusy(button, false);
    }
  }

  async function loadUsage() {
    const node = root.querySelector("#set-usage");
    try {
      const data = await api.get("/api/usage?days=30");
      const rows = data.by_provider || [];
      node.innerHTML = rows.length
        ? `<div class="metric-list">${rows
            .map(
              (row) => `<div class="metric-row">
                <span class="m-label">${esc(row.provider)} <span class="faint">· ${esc(row.action)}</span></span>
                <span class="meter meter-blue"><span style="width:${Math.min(100, (row.calls / Math.max(1, rows[0].calls)) * 100)}%"></span></span>
                <span class="m-value">${nf(row.calls)}</span>
              </div>`,
            )
            .join("")}</div>
          <p class="tiny faint mt-2">${nf(data.total_calls)} total calls · ${nf(data.window_days)}-day window</p>`
        : `<p class="small muted">No usage recorded yet. Analyses, checks, and exports appear here.</p>`;
    } catch (error) {
      node.innerHTML = `<p class="small muted">Usage unavailable: ${esc(errorMessage(error))}</p>`;
    }
  }
}

function providerBadge(status = "") {
  if (["configured", "ready", "ok", "unloaded", "loading"].includes(status)) return "badge-green";
  if (status === "disabled" || status === "unavailable") return "badge-amber";
  return "badge-muted";
}

function openDeleteAccount(ctx) {
  const body = document.createElement("div");
  body.innerHTML = `
    <div class="alert alert-red">${icon("alertTriangle")}<div><strong>This is permanent.</strong><br>
      Every analysis, document, reference, and session tied to your account will be deleted.</div></div>
    <div class="field mt-3">
      <label class="field-label" for="delete-password">Confirm your password</label>
      <input class="input" id="delete-password" type="password" autocomplete="current-password" maxlength="200" />
    </div>
    <p class="tiny faint mt-1" id="delete-status"></p>`;
  const dialog = openModal({
    title: "Delete your account",
    subtitle: "This cannot be undone",
    body,
    footer: [{ label: "Cancel", kind: "btn-ghost" }],
  });
  dialog?.body.querySelector("#delete-password")?.focus();
  // Rebuild footer with an async confirmation button.
  const foot = dialog?.root.querySelector(".modal-foot");
  if (foot) {
    foot.innerHTML = "";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "btn btn-ghost";
    cancel.textContent = "Cancel";
    cancel.addEventListener("click", () => dialog.close());
    const confirm = document.createElement("button");
    confirm.type = "button";
    confirm.className = "btn btn-danger";
    confirm.innerHTML = `${icon("trash", 15)}<span>Delete account</span>`;
    confirm.addEventListener("click", async () => {
      const password = dialog.body.querySelector("#delete-password").value;
      const status = dialog.body.querySelector("#delete-status");
      if (!password) {
        status.textContent = "Enter your password to confirm.";
        status.className = "tiny text-red";
        return;
      }
      setBusy(confirm, true, "Deleting…");
      try {
        await api.del("/api/auth/account", { password });
        dialog.close();
        store.clearSession();
        toast("Account and all stored data were deleted.", { type: "ok", title: "Deleted" });
        ctx.navigate("dashboard");
      } catch (error) {
        status.textContent = errorMessage(error);
        status.className = "tiny text-red";
        setBusy(confirm, false);
      }
    });
    foot.appendChild(cancel);
    foot.appendChild(confirm);
  }
}
