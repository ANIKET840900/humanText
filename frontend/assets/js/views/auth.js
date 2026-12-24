// Sign in, create account, and demo access.
import { api, errorMessage } from "../api.js";
import { icon } from "../icons.js";
import { store } from "../store.js";
import { esc, toast, setBusy } from "../ui.js";

export function renderAuth(root, ctx) {
  const meta = store.state.meta || {};
  const demoEnabled = meta.demo?.enabled !== false;
  const demoEmail = meta.demo?.email || "demo@humantext.local";

  root.innerHTML = `
    <div class="auth-screen">
      <aside class="auth-aside">
        <div>
          <div class="brand" style="border:0;padding:0">
            <div class="brand-mark">${icon("quill", 22)}</div>
            <div>
              <div class="brand-name">Human<span>Text</span></div>
              <div class="brand-tag">Writing intelligence</div>
            </div>
          </div>
          <h1 class="auth-headline" style="margin-top:38px">See the signals.<br><em>Keep the meaning.</em></h1>
          <p class="auth-sub">Sentence-level AI-signal evidence, meaning-preserving editing, originality checks against real sources, and grammar review — with the caveats made visible.</p>
          <div class="auth-points">
            <div class="auth-point">
              <span class="ap-icon">${icon("target", 15)}</span>
              <div><strong>Evidence, not a verdict.</strong> Every label links back to the sentence features that produced it.</div>
            </div>
            <div class="auth-point">
              <span class="ap-icon">${icon("scale", 15)}</span>
              <div><strong>Meaning checks.</strong> Numbers, dates, citations, URLs, and named entities are verified after every rewrite.</div>
            </div>
            <div class="auth-point">
              <span class="ap-icon">${icon("shield", 15)}</span>
              <div><strong>Honest coverage.</strong> Unavailable providers say so. Nothing is fabricated or simulated.</div>
            </div>
          </div>
        </div>
        <blockquote class="auth-quote">
          “A detector score is one piece of evidence. The sentence, the source, and the confidence interval are what make it useful.”
          <footer>HumanText product principle</footer>
        </blockquote>
      </aside>

      <main class="auth-main">
        <div class="auth-card">
          <div class="brand">
            <div class="brand-mark">${icon("quill", 22)}</div>
            <div>
              <div class="brand-name">Human<span>Text</span></div>
              <div class="brand-tag">Writing intelligence</div>
            </div>
          </div>
          <h2 class="auth-title">Welcome back</h2>
          <p class="auth-copy">Sign in to your writing workspace.</p>

          <div class="auth-tabs" role="tablist" aria-label="Authentication mode">
            <button type="button" role="tab" aria-selected="true" data-auth-tab="login">Sign in</button>
            <button type="button" role="tab" aria-selected="false" data-auth-tab="register">Create account</button>
          </div>

          <div class="auth-error alert alert-red" id="auth-error" role="alert"></div>

          <form class="auth-form" id="auth-form" novalidate>
            <div class="field" data-register-only hidden>
              <label class="field-label" for="auth-name">Name</label>
              <input class="input" id="auth-name" name="name" type="text" autocomplete="name" maxlength="80" placeholder="Ada Lovelace" />
            </div>
            <div class="field">
              <label class="field-label" for="auth-email">Email</label>
              <input class="input" id="auth-email" name="email" type="email" autocomplete="email" required maxlength="254" placeholder="you@example.com" />
            </div>
            <div class="field">
              <label class="field-label" for="auth-password">Password</label>
              <div class="password-wrap">
                <input class="input" id="auth-password" name="password" type="password" autocomplete="current-password" required minlength="8" maxlength="200" placeholder="At least 8 characters" />
                <button class="password-toggle" type="button" id="password-toggle" aria-label="Show password">${icon("eye", 17)}</button>
              </div>
              <span class="field-hint">At least 8 characters. Stored with PBKDF2-HMAC-SHA256.</span>
            </div>
            <button class="btn btn-primary btn-block btn-lg" type="submit" id="auth-submit">Sign in</button>
          </form>

          ${
            demoEnabled
              ? `<div class="auth-divider">or</div>
                 <button class="btn btn-block" type="button" id="demo-button">${icon("play", 16)}Explore the demo workspace</button>
                 <p class="auth-foot">Demo account: <span class="mono">${esc(demoEmail)}</span> · password <span class="mono">demo1234</span></p>`
              : ""
          }
          <p class="auth-foot">By using HumanText you agree that reports are estimates and must be reviewed by a human. Your text is never used to train models.</p>
        </div>
      </main>
    </div>`;

  const form = root.querySelector("#auth-form");
  const errorBox = root.querySelector("#auth-error");
  const submit = root.querySelector("#auth-submit");
  const password = root.querySelector("#auth-password");
  const nameField = root.querySelector("[data-register-only]");
  const tabs = root.querySelectorAll("[data-auth-tab]");
  let mode = "login";

  const showError = (message) => {
    errorBox.innerHTML = `${icon("alertCircle")}<div>${esc(message)}</div>`;
    errorBox.classList.add("show");
  };
  const clearError = () => {
    errorBox.classList.remove("show");
    errorBox.innerHTML = "";
  };

  const setMode = (next) => {
    mode = next;
    tabs.forEach((tab) => tab.setAttribute("aria-selected", String(tab.dataset.authTab === next)));
    nameField.hidden = next !== "register";
    submit.textContent = next === "login" ? "Sign in" : "Create account";
    root.querySelector(".auth-title").textContent = next === "login" ? "Welcome back" : "Create your workspace";
    root.querySelector(".auth-copy").textContent =
      next === "login" ? "Sign in to your writing workspace." : "One account for detection, editing, originality, and grammar.";
    password.autocomplete = next === "login" ? "current-password" : "new-password";
    clearError();
  };

  tabs.forEach((tab) => tab.addEventListener("click", () => setMode(tab.dataset.authTab)));

  root.querySelector("#password-toggle").addEventListener("click", () => {
    const showing = password.type === "text";
    password.type = showing ? "password" : "text";
    root.querySelector("#password-toggle").innerHTML = icon(showing ? "eye" : "eyeOff", 17);
    root.querySelector("#password-toggle").setAttribute("aria-label", showing ? "Show password" : "Hide password");
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearError();
    const email = form.elements.namedItem("email").value.trim();
    const pass = form.elements.namedItem("password").value;
    if (!email || !pass) {
      showError("Enter your email and password.");
      return;
    }
    if (mode === "register" && pass.length < 8) {
      showError("Choose a password with at least 8 characters.");
      return;
    }
    setBusy(submit, true, mode === "login" ? "Signing in…" : "Creating account…");
    try {
      const payload =
        mode === "login"
          ? { email, password: pass }
          : { email, password: pass, name: form.elements.namedItem("name")?.value.trim() || "" };
      const data = await api.post(`/api/auth/${mode === "login" ? "login" : "register"}`, payload);
      store.setSession(data);
      toast(mode === "login" ? "Signed in." : "Account created.", { type: "ok", title: "Welcome" });
      ctx.onAuthenticated?.();
    } catch (error) {
      showError(errorMessage(error));
    } finally {
      setBusy(submit, false);
      if (mode === "login") submit.textContent = "Sign in";
      else submit.textContent = "Create account";
    }
  });

  const demoButton = root.querySelector("#demo-button");
  demoButton?.addEventListener("click", async () => {
    clearError();
    setBusy(demoButton, true, "Opening demo…");
    try {
      const data = await api.post("/api/auth/demo", {});
      store.setSession(data);
      toast("Demo workspace ready. Changes are saved to the demo account.", { type: "ok", title: "Signed in" });
      ctx.onAuthenticated?.();
    } catch (error) {
      showError(errorMessage(error));
      setBusy(demoButton, false);
    }
  });

  requestAnimationFrame(() => {
    (mode === "login" ? root.querySelector("#auth-email") : root.querySelector("#auth-name"))?.focus();
  });
}
