// Application shell: hash router, auth gate, sidebar, topbar, theme, help.
import { api, errorMessage } from "./api.js";
import { icon } from "./icons.js";
import { store } from "./store.js";
import { esc, initials, toast, errorBanner, openModal, languageOptionsMarkup } from "./ui.js";
import { renderAuth } from "./views/auth.js";
import { renderDashboard } from "./views/dashboard.js";
import { renderAnalysis } from "./views/analysis.js";
import { renderHumanizer } from "./views/humanizer.js";
import { renderGrammar } from "./views/grammar.js";
import { renderPlagiarism } from "./views/plagiarism.js";
import { renderDocuments } from "./views/documents.js";
import { renderHistory } from "./views/history.js";
import { renderSettings } from "./views/settings.js";

const app = document.getElementById("app");

const ROUTES = {
  dashboard: {
    title: "Dashboard",
    group: "Workspace",
    sub: "Reports, documents, and activity across your workspace",
    icon: "dashboard",
    render: (root, ctx) => renderDashboard(root, ctx),
  },
  detector: {
    title: "AI detection",
    group: "Analyzers",
    sub: "Sentence-level AI-likelihood estimates with the evidence behind them",
    icon: "target",
    render: (root, ctx) => renderAnalysis(root, ctx, { deep: false }),
  },
  deepscan: {
    title: "Deep scan",
    group: "Analyzers",
    sub: "Paragraph consistency, repetition, rhythm, and stylometric detail",
    icon: "scan",
    render: (root, ctx) => renderAnalysis(root, ctx, { deep: true }),
  },
  humanizer: {
    title: "Humanizer",
    group: "Analyzers",
    sub: "Meaning-preserving revision with a preservation report",
    icon: "quill",
    render: (root, ctx) => renderHumanizer(root, ctx),
  },
  grammar: {
    title: "Grammar & style",
    group: "Analyzers",
    sub: "Spelling, agreement, clarity, and readability — one correction at a time",
    icon: "checkCircle",
    render: (root, ctx) => renderGrammar(root, ctx),
  },
  plagiarism: {
    title: "Originality",
    group: "Analyzers",
    sub: "Similarity against your references and live Wikipedia, with stated coverage",
    icon: "shield",
    render: (root, ctx) => renderPlagiarism(root, ctx),
  },
  documents: {
    title: "Documents",
    group: "Workspace",
    sub: "Stored drafts, uploads, and exports",
    icon: "fileText",
    render: (root, ctx) => renderDocuments(root, ctx),
  },
  history: {
    title: "History",
    group: "Workspace",
    sub: "Saved reports with the input text and exact result",
    icon: "clock",
    render: (root, ctx) => renderHistory(root, ctx),
  },
  settings: {
    title: "Settings",
    group: "Workspace",
    sub: "Preferences, provider status, account security, and data controls",
    icon: "settings",
    render: (root, ctx) => renderSettings(root, ctx),
  },
};

const ALIASES = {
  "": "dashboard",
  home: "dashboard",
  overview: "dashboard",
  ai: "detector",
  detect: "detector",
  detection: "detector",
  deep: "deepscan",
  "deep-scan": "deepscan",
  humanize: "humanizer",
  rewrite: "humanizer",
  style: "grammar",
  originality: "plagiarism",
  docs: "documents",
  document: "documents",
  reports: "history",
  account: "settings",
  preferences: "settings",
};

const HOTKEYS = ["detector", "deepscan", "humanizer", "grammar", "plagiarism", "documents", "history", "settings"];
const THEME_ORDER = ["dark", "light", "system"];
const THEME_ICONS = { dark: "moon", light: "sun", system: "monitor" };

let shellMounted = false;
let authRendered = false;
let currentRoute = null;
let viewRoot = null;
let sidebar = null;
let backdrop = null;
let themeButton = null;
let languageSelect = null;
let usageButton = null;

/* ------------------------------------------------------------------------- */
/* Routing                                                                    */
/* ------------------------------------------------------------------------- */

function parseHash() {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  const key = decodeURIComponent(path).toLowerCase();
  const route = ALIASES[key] || key || "dashboard";
  const params = {};
  for (const [name, value] of new URLSearchParams(query)) params[name] = value;
  return { route, params };
}

function routeHash(route, params = {}) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === "") continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return `#/${ALIASES[route] || route}${query ? `?${query}` : ""}`;
}

function navigate(route, params = {}) {
  const target = routeHash(route, params);
  if (window.location.hash === target) {
    renderRoute({ focus: true });
    return;
  }
  window.location.hash = target;
}

function renderRoute({ focus = false } = {}) {
  if (!store.isAuthed) {
    renderAuthScreen();
    return;
  }
  if (!shellMounted) {
    mountShell();
    return;
  }

  const { route, params } = parseHash();
  const meta = ROUTES[route];
  if (!meta) {
    window.location.replace("#/dashboard");
    return;
  }

  currentRoute = route;
  store.setRoute(route);
  setActiveNav(route);
  setTopbar(meta);
  syncShellMetrics();
  document.title = `${meta.title} · HumanText`;
  window.scrollTo({ top: 0, left: 0, behavior: "auto" });
  closeSidebar();

  viewRoot.setAttribute("aria-busy", "true");
  viewRoot.innerHTML = "";
  const ctx = {
    route,
    params,
    navigate,
    onAuthenticated: () => mountShell(true),
  };

  try {
    const output = meta.render(viewRoot, ctx);
    if (output && typeof output.then === "function") {
      output
        .catch((error) => {
          console.error(`View "${route}" failed`, error);
          viewRoot.innerHTML = errorBanner(errorMessage(error));
        })
        .finally(() => viewRoot.setAttribute("aria-busy", "false"));
    } else {
      viewRoot.setAttribute("aria-busy", "false");
    }
  } catch (error) {
    console.error(`View "${route}" failed`, error);
    viewRoot.innerHTML = errorBanner(errorMessage(error));
    viewRoot.setAttribute("aria-busy", "false");
  }

  if (focus) viewRoot.focus({ preventScroll: true });
  updateThemeButton();
}

/* ------------------------------------------------------------------------- */
/* Shell                                                                      */
/* ------------------------------------------------------------------------- */

function navItem(route, shortcut = "") {
  const meta = ROUTES[route];
  return `<button class="nav-item" type="button" data-route="${route}" title="${esc(meta.sub)}">
    ${icon(meta.icon, 18)}
    <span>${esc(meta.title)}</span>
    ${shortcut ? `<span class="nav-kbd" aria-hidden="true">${shortcut}</span>` : ""}
  </button>`;
}

function mountShell() {
  if (shellMounted) return;
  shellMounted = true;
  authRendered = false;

  const user = store.state.user || {};
  app.innerHTML = `
    <button class="sidebar-backdrop" type="button" id="sidebar-backdrop" aria-label="Close navigation" tabindex="-1"></button>
    <aside class="sidebar" id="sidebar" aria-label="Primary navigation">
      <button class="brand" type="button" id="brand-home"
        style="background:none;width:100%;text-align:left;cursor:pointer;border:0;border-bottom:1px solid var(--line-soft);padding:4px 8px 14px">
        <span class="brand-mark">${icon("quill", 22)}</span>
        <span>
          <span class="brand-name" style="display:block">Human<span>Text</span></span>
          <span class="brand-tag" style="display:block">Writing intelligence</span>
        </span>
      </button>

      <div class="sidebar-scroll">
        <nav class="nav-group" aria-label="Analyzers">
          <div class="nav-label">Analyzers</div>
          ${navItem("detector", "1")}
          ${navItem("deepscan", "2")}
          ${navItem("humanizer", "3")}
          ${navItem("grammar", "4")}
          ${navItem("plagiarism", "5")}
        </nav>

        <nav class="nav-group" aria-label="Workspace">
          <div class="nav-label">Workspace</div>
          ${navItem("dashboard")}
          ${navItem("documents", "6")}
          ${navItem("history", "7")}
          ${navItem("settings", "8")}
        </nav>

        <div class="sidebar-spacer"></div>

        <div class="sidebar-card">
          <h4><span class="dot"></span>Honest by design</h4>
          <p>Scores are estimates, not verdicts. Unavailable providers are labelled — never simulated. Your text stays in your workspace.</p>
        </div>
      </div>

      <div class="user-card" id="user-card">
        <span class="avatar" id="user-avatar">${esc(initials(user.name || user.email || "H"))}</span>
        <span style="min-width:0;flex:1">
          <span class="user-name" id="user-name" style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(user.name || "Writer")}</span>
          <span class="tiny faint" id="user-email" style="display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(user.email || "")}">${esc(user.email || "")}</span>
        </span>
        <button class="icon-button" type="button" id="user-settings" aria-label="Open settings" title="Settings">${icon("settings", 17)}</button>
        <button class="icon-button" type="button" id="user-logout" aria-label="Sign out" title="Sign out">${icon("logout", 17)}</button>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <button class="icon-button mobile-menu" type="button" id="mobile-menu" aria-label="Open navigation" aria-expanded="false" aria-controls="sidebar">${icon("menu", 20)}</button>
        <div class="topbar-heading">
          <div class="topbar-eyebrow"><span>HumanText</span><span class="sep"></span><span id="tb-group">Workspace</span></div>
          <div class="topbar-title" id="tb-title">Dashboard</div>
          <div class="topbar-sub" id="tb-sub"></div>
        </div>
        <div class="topbar-actions">
          <label class="sr-only" for="tb-language">Default text language</label>
          <select class="select topbar-language" id="tb-language" aria-label="Default text language">${languageOptionsMarkup(store.state.settings?.language || "auto", store.state.meta?.languages)}</select>
          <button class="icon-button" type="button" id="tb-usage" aria-label="Usage and provider status" title="Usage and provider status">${icon("activity", 18)}</button>
          <button class="btn btn-sm btn-primary" type="button" id="tb-new">${icon("target", 15)}New check</button>
          <button class="icon-button" type="button" id="tb-approved" aria-label="How scoring works" title="How scoring works">${icon("help", 18)}</button>
          <button class="icon-button" type="button" id="tb-theme" aria-label="Change theme" title="Change theme">${icon("moon", 18)}</button>
        </div>
      </header>
      <main class="content" id="view-root" tabindex="-1"></main>
    </div>`;

  viewRoot = app.querySelector("#view-root");
  sidebar = app.querySelector("#sidebar");
  backdrop = app.querySelector("#sidebar-backdrop");
  themeButton = app.querySelector("#tb-theme");
  languageSelect = app.querySelector("#tb-language");
  usageButton = app.querySelector("#tb-usage");

  app.querySelector("#brand-home").addEventListener("click", () => navigate("dashboard"));
  app.querySelectorAll("[data-route]").forEach((button) => {
    button.addEventListener("click", () => navigate(button.dataset.route));
  });
  app.querySelector("#tb-new").addEventListener("click", () => navigate("detector"));
  app.querySelector("#tb-approved").addEventListener("click", openMethodology);
  themeButton.addEventListener("click", cycleTheme);
  if (languageSelect) {
    syncLanguageSelect();
    languageSelect.addEventListener("change", async () => {
      const value = languageSelect.value;
      const label = languageSelect.selectedOptions?.[0]?.textContent || value;
      store.patchSettings({ language: value });
      try {
        await api.patch("/api/settings", { language: value });
        toast(`Default language set to ${label}.`, { type: "ok" });
      } catch (error) {
        toast(`Language applied for this session. Saving failed: ${errorMessage(error)}`, { type: "error" });
      }
    });
  }
  usageButton?.addEventListener("click", () => {
    navigate("settings");
    window.setTimeout(() => document.getElementById("set-usage")?.scrollIntoView({ behavior: "smooth", block: "center" }), 450);
  });
  app.querySelector("#mobile-menu").addEventListener("click", toggleSidebar);
  backdrop.addEventListener("click", closeSidebar);
  app.querySelector("#user-settings").addEventListener("click", () => navigate("settings"));
  app.querySelector("#user-logout").addEventListener("click", () => signOut(app.querySelector("#user-logout")));

  updateUserCard();
  updateThemeButton();
  renderRoute();
}

function setTopbar(meta) {
  const group = app.querySelector("#tb-group");
  const title = app.querySelector("#tb-title");
  const sub = app.querySelector("#tb-sub");
  if (group) group.textContent = meta.group;
  if (title) title.textContent = meta.title;
  if (sub) sub.textContent = meta.sub;
}

function setActiveNav(route) {
  app.querySelectorAll("[data-route]").forEach((button) => {
    const active = button.dataset.route === route;
    button.classList.toggle("active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
}

function updateUserCard() {
  const user = store.state.user || {};
  const name = app.querySelector("#user-name");
  const email = app.querySelector("#user-email");
  const avatar = app.querySelector("#user-avatar");
  if (name) name.textContent = user.name || "Writer";
  if (email) {
    email.textContent = user.email || "";
    email.title = user.email || "";
  }
  if (avatar) avatar.textContent = initials(user.name || user.email || "H");
}

function updateThemeButton() {
  if (!themeButton) return;
  const theme = store.state.settings?.theme || "dark";
  themeButton.innerHTML = icon(THEME_ICONS[theme] || "moon", 18);
  themeButton.setAttribute("aria-label", `Theme: ${theme}. Change theme.`);
  themeButton.title = `Theme: ${theme} · click to change`;
}

function syncLanguageSelect() {
  if (!languageSelect) return;
  const current = store.state.settings?.language || "auto";
  if ([...languageSelect.options].some((option) => option.value === current)) {
    languageSelect.value = current;
  }
}

function toggleSidebar() {
  if (!sidebar) return;
  const open = !sidebar.classList.contains("open");
  sidebar.classList.toggle("open", open);
  backdrop.classList.toggle("show", open);
  app.querySelector("#mobile-menu")?.setAttribute("aria-expanded", String(open));
}

function closeSidebar() {
  if (!sidebar) return;
  sidebar.classList.remove("open");
  backdrop.classList.remove("show");
  app.querySelector("#mobile-menu")?.setAttribute("aria-expanded", "false");
}

// The topbar height depends on the title length and wrapped actions. Report
// panels stick below the real height so their first controls never slide
// under the sticky header.
function syncShellMetrics() {
  const topbar = app.querySelector(".topbar");
  if (!topbar) return;
  const height = Math.round(topbar.getBoundingClientRect().height);
  if (height > 0) document.documentElement.style.setProperty("--topbar-real-h", `${height}px`);
}

let metricsFrame = 0;
window.addEventListener("resize", () => {
  cancelAnimationFrame(metricsFrame);
  metricsFrame = requestAnimationFrame(syncShellMetrics);
});

async function signOut(button) {
  button.disabled = true;
  try {
    await api.post("/api/auth/logout", {});
    store.clearSession();
    toast("Signed out.", { type: "info" });
  } catch (error) {
    toast(errorMessage(error), { type: "error" });
    button.disabled = false;
  }
}

/* ------------------------------------------------------------------------- */
/* Theme and help                                                             */
/* ------------------------------------------------------------------------- */

async function cycleTheme() {
  const current = store.state.settings?.theme || "dark";
  const next = THEME_ORDER[(THEME_ORDER.indexOf(current) + 1) % THEME_ORDER.length];
  store.patchSettings({ theme: next });
  window.dispatchEvent(new CustomEvent("ht:themechange", { detail: { theme: next } }));
  updateThemeButton();
  try {
    const data = await api.patch("/api/settings", { theme: next });
    if (data?.settings) store.patchSettings(data.settings);
    toast(`Theme set to ${next}.`, { type: "ok" });
  } catch (error) {
    toast(`Theme applied for this session. Saving it failed: ${errorMessage(error)}`, { type: "error" });
  }
}

function openMethodology() {
  openModal({
    title: "How HumanText scores work",
    subtitle: "Estimates with evidence — never a verdict",
    size: "modal-lg",
    body: `
      <div class="grid" style="gap:12px">
        <div class="evidence-block">
          <h4>AI-likelihood signals</h4>
          <p class="small muted mt-1" style="line-height:1.65">A local neural classifier trained on HC3 English human/chatbot pairs is combined with stylometric features: sentence-length variance, vocabulary diversity, repetition, punctuation, and function-word patterns. AI-likelihood and human-signal scores are independent and do not sum to 100. Confidence reflects text length and model agreement.</p>
        </div>
        <div class="evidence-block">
          <h4>Meaning preservation</h4>
          <p class="small muted mt-1" style="line-height:1.65">After a rewrite, numbers, dates, citations, URLs, quotes, and named entities in the original are checked against the revision. Similarity is measured with TF-IDF cosine and, when loaded, sentence embeddings.</p>
        </div>
        <div class="evidence-block">
          <h4>Originality coverage</h4>
          <p class="small muted mt-1" style="line-height:1.65">Only your saved reference documents and, when enabled, live Wikipedia articles are compared. This is not a full-web or academic-database index. A low similarity score means “not found in these sources”.</p>
        </div>
        <div class="evidence-block">
          <h4>Grammar</h4>
          <p class="small muted mt-1" style="line-height:1.65">LanguageTool suggestions are merged with local rules and can be wrong. Each correction is applied only when you accept it, and readability is reported separately from correctness.</p>
        </div>
        <div class="alert alert-amber">${icon("alertTriangle")}<div><strong>Use reports as one input to a human decision.</strong> No score here is proof of AI authorship, plagiarism, or misconduct.</div></div>
      </div>`,
    footer: [{ label: "Close", kind: "btn-primary" }],
  });
}

/* ------------------------------------------------------------------------- */
/* Auth                                                                       */
/* ------------------------------------------------------------------------- */

function renderAuthScreen() {
  if (authRendered && app.querySelector(".auth-screen")) return;
  shellMounted = false;
  authRendered = true;
  document.title = "Sign in · HumanText";
  renderAuth(app, {
    onAuthenticated: () => {
      authRendered = false;
      mountShell();
    },
  });
}

/* ------------------------------------------------------------------------- */
/* Global listeners and boot                                                  */
/* ------------------------------------------------------------------------- */

window.addEventListener("hashchange", () => renderRoute());

window.addEventListener("ht:unauthorized", () => {
  if (!store.isAuthed) return;
  store.clearSession();
  toast("Your session expired. Sign in again to continue.", { type: "info" });
});

document.addEventListener("keydown", (event) => {
  if (!store.isAuthed) return;
  if (event.defaultPrevented) return;
  if (event.altKey && !event.ctrlKey && !event.metaKey) {
    const index = Number(event.key);
    if (Number.isInteger(index) && index >= 1 && index <= HOTKEYS.length) {
      event.preventDefault();
      navigate(HOTKEYS[index - 1]);
      return;
    }
  }
  if (event.key === "?" && !event.ctrlKey && !event.metaKey && !event.altKey) {
    const target = event.target;
    const typing = target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
    if (!typing) {
      event.preventDefault();
      openMethodology();
    }
  }
});

store.subscribe(() => {
  if (!store.isAuthed) {
    if (shellMounted) {
      shellMounted = false;
      renderAuthScreen();
    }
    return;
  }
  if (!shellMounted) {
    mountShell();
    return;
  }
  updateUserCard();
  updateThemeButton();
  syncLanguageSelect();
});

async function boot() {
  try {
    await store.bootstrap();
  } catch (error) {
    console.error("Bootstrap failed", error);
  }
  if (!window.location.hash) {
    try {
      window.history.replaceState(null, "", "#/dashboard");
    } catch {
      /* history available in normal browsing contexts */
    }
  }
  if (store.isAuthed) mountShell();
  else renderAuthScreen();
}

boot();
