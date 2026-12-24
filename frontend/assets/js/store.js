// Small observable application store. The server remains the source of truth
// for saved data; this holds session state, preferences, and per-view drafts.
import { api } from "./api.js";

const DRAFT_PREFIX = "humanText.draft.";

const state = {
  user: null,
  settings: {},
  meta: null,
  providers: null,
  route: "dashboard",
  ready: false,
};

const listeners = new Set();
let systemThemeQuery = null;

function emit() {
  for (const listener of listeners) {
    try {
      listener(state);
    } catch (error) {
      console.error("store listener failed", error);
    }
  }
}

function resolvedTheme() {
  const preference = state.settings?.theme || "dark";
  if (preference === "system") {
    const dark = window.matchMedia?.("(prefers-color-scheme: dark)").matches;
    return dark ? "dark" : "light";
  }
  return preference;
}

export function applyPreferences() {
  const theme = resolvedTheme();
  document.documentElement.dataset.theme = theme;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", theme === "dark" ? "#0b0e13" : "#f3efe6");
  document.body.classList.toggle("reduce-motion", Boolean(state.settings?.reduce_motion));
}

export const store = {
  get state() {
    return state;
  },

  subscribe(listener) {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },

  emit,

  get isAuthed() {
    return Boolean(state.user);
  },

  setSession({ user, settings }) {
    state.user = user || null;
    state.settings = settings || {};
    state.ready = true;
    applyPreferences();
    emit();
  },

  clearSession() {
    state.user = null;
    state.settings = {};
    state.providers = null;
    state.ready = true;
    emit();
  },

  setMeta(meta) {
    state.meta = meta;
    emit();
  },

  setProviders(providers) {
    state.providers = providers;
    emit();
  },

  patchSettings(patch) {
    state.settings = { ...state.settings, ...patch };
    applyPreferences();
    emit();
  },

  setRoute(route) {
    state.route = route;
    emit();
  },

  async bootstrap() {
    if (!systemThemeQuery) {
      systemThemeQuery = window.matchMedia?.("(prefers-color-scheme: dark)");
      systemThemeQuery?.addEventListener?.("change", () => {
        if ((state.settings?.theme || "dark") === "system") applyPreferences();
      });
    }
    let meta = null;
    try {
      meta = await api.get("/api/meta");
      state.meta = meta;
    } catch {
      /* meta is optional for boot; views show a banner if missing */
    }
    try {
      const me = await api.get("/api/auth/me");
      state.user = me.user;
      state.settings = me.settings || {};
    } catch {
      state.user = null;
      state.settings = {};
    }
    state.ready = true;
    applyPreferences();
    emit();
  },

  draft: {
    get(view) {
      try {
        return localStorage.getItem(DRAFT_PREFIX + view) || "";
      } catch {
        return "";
      }
    },
    set(view, text) {
      try {
        if (text) localStorage.setItem(DRAFT_PREFIX + view, text);
        else localStorage.removeItem(DRAFT_PREFIX + view);
      } catch {
        /* storage may be unavailable */
      }
    },
    clear(view) {
      try {
        localStorage.removeItem(DRAFT_PREFIX + view);
      } catch {
        /* ignore */
      }
    },
  },
};
