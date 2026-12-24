# HumanText — AI Writing Intelligence Platform

HumanText is a self-hosted writing workspace that combines **AI-signal detection**, **sentence-level evidence**, **deep scanning**, **meaning-preserving humanization**, **originality checking**, **grammar correction**, **documents**, and **history** in one application.

It is built to be honest about what each score means:

- AI-likelihood and human-signal scores are **independent estimates**, not verified authorship percentages, and they do not add up to 100%.
- Every similarity match comes from a source that was **actually checked** (your reference library, live Wikipedia, or a configured search provider).
- Unconfigured paid providers are labelled **not configured**; unavailable services are labelled **unavailable**. Nothing is simulated.
- The humanizer reports what it changed and verifies numbers, dates, citations, URLs, quotes, and named entities against the original.

> A score is not a verdict. Use reports as one input to a human decision.

---

## 1. What is included

### Analyzers

| Module | What it does |
|---|---|
| **AI detector** | Overall AI-signal estimate with confidence band, independent human signal, per-sentence red/amber underlines with a soft green tint for human-like sentences, clickable evidence, document features, readability, exports. |
| **Deep scan** | Full-document report with paragraph table (AI estimate, coherence, diversity, repetition, words), flagged passages, repetition, rhythm and punctuation detail, feature contributions. |
| **Humanizer** | Six editing modes, local AI rewrite (Ollama) with a rule-based fallback, the rewritten text shown directly below the draft with Copy and Use-this-text controls, upload or load a saved document, sentence-level change review, Try another / Toggle, accept/reject all, replace draft with undo, original-vs-revised diff, before/after local AI-signal estimate, preservation audit, TXT/MD/DOCX/PDF download. |
| **Originality** | Local reference corpus + live Wikipedia + optional SerpAPI/Google CSE. Exact, near, and semantic match types with source links, citation status, coverage statement. |
| **Grammar & style** | LanguageTool + local rules, severity-coded corrections, per-suggestion apply, safe fix-all with offset rebasing, readability, LanguageTool on/off. |

### Workspace

- **Dashboard** — counts, words, activity chart, report mix, recent reports, quick actions.
- **Documents** — create, edit, upload DOCX/PDF/TXT/MD, filter, export TXT/DOCX/PDF, open in detector.
- **History** — kind tabs, pagination, full saved result detail, per-report exports, delete one, clear all, open text in detector.
- **Settings** — theme, reduce motion, language, humanizer mode, history opt-in, Wikipedia toggle, retention, purge, clear history, provider status, usage, profile, password, session, account deletion.
- **Auth** — email/password registration, login, demo account, session cookies, CSRF header, rate limits.

### UI

- Zero-build ES-module SPA (no Node.js required).
- Topbar default-language selector and a usage/provider shortcut; account controls live in the sidebar.
- Dark and light themes, system preference, reduced-motion mode.
- Responsive from small phones to desktop; drawer navigation below 980 px.
- Keyboard shortcuts: `Alt+1..8` for main views, `?` for methodology.
- Transparent editor textarea over a synchronized highlight layer so sentence underlines stay aligned with the text.
- Accessible labels, focus states, skip link, ARIA live regions, modal focus handling.

---

## 2. Technology

| Layer | Choice | Why |
|---|---|---|
| API | **FastAPI + Pydantic 2** | Typed request/response contracts, async middleware, automatic OpenAPI. |
| Database | **SQLite in WAL mode** | Zero-ops local persistence; schema is standard SQL and can move to PostgreSQL. |
| AI detection | **Hello-SimpleAI/chatgpt-detector-roberta** + original stylometric ensemble | A real published HC3-trained model, with a transparent fallback when unavailable. |
| Semantics | **TF-IDF cosine** + optional **paraphrase-MiniLM-L3-v2** | Meaning-preservation similarity and paraphrase matching. |
| Grammar | **LanguageTool public/self-hosted API** + local rules | Real corrections with a fallback and explicit provider notes. |
| Originality | **Local reference corpus + Wikipedia MediaWiki API** + optional SerpAPI/Google CSE | Real sources with an honest coverage statement. |
| Documents | **python-docx**, **pypdf** | DOCX/PDF extraction and export. |
| PDF export | **reportlab** | Server-side PDF reports and documents. |
| Frontend | **Vanilla ES modules + handcrafted CSS** | No Node/build step; works offline from the Python server. |

See [`docs/RESEARCH.md`](docs/RESEARCH.md) for the competitor research and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the system design, data model, and API contract.

---

## 3. Quick start (Windows, macOS, Linux)

### Requirements

- Python **3.11+** (tested on 3.11.9)
- ~3 GB disk for Python packages and optional models
- Internet access for LanguageTool and Wikipedia (optional; local fallbacks exist)

Node.js is **not** required.

### Install

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Optional local models

The neural detector and sentence embeddings are optional. Download them once:

```powershell
python scripts/download_models.py
```

This caches:

- `Hello-SimpleAI/chatgpt-detector-roberta` (~500 MB)
- `sentence-transformers/paraphrase-MiniLM-L3-v2` (~90 MB)

Without the models, the app reports **stylometric** detection and TF-IDF-only similarity. It never invents a neural score.

### Configure

```powershell
Copy-Item .env.example .env
```

Edit `.env` if needed. No keys are required for the default local experience. See section 5.

### Run

```powershell
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>.

Demo account (created on first start when `DEMO_ENABLED=1`):

- Email: `demo@humantext.local`
- Password: `demo1234`

You can also register a new account, or use **Explore the demo workspace**.

API docs: <http://127.0.0.1:8000/api/docs>  
Health: <http://127.0.0.1:8000/api/health>

### Faster start without model loading

```powershell
$env:WARMUP_MODELS="0"
python -m uvicorn backend.app.main:app --port 8000
```

Models load lazily on first use (or when warmed up on startup). Disable them entirely with `ENABLE_NEURAL_DETECTOR=0` and `ENABLE_EMBEDDINGS=0`.

---

## 4. Configuration

Copy `.env.example` to `.env`. Relative paths resolve against the repository root.

### Core

| Variable | Default | Purpose |
|---|---|---|
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Bind address. |
| `DEBUG` | `0` | Print tracebacks for unexpected server errors. |
| `COOKIE_SECURE` | `0` | Set `1` behind HTTPS so the session cookie is `Secure`. |
| `SESSION_DAYS` | `7` | Session lifetime. |
| `DATA_DIR` | `data` | Parent directory for the database. |
| `DATABASE_PATH` | `data/humantext.db` | SQLite file. |
| `MAX_TEXT_CHARS` | `200000` | Per-request text limit. |
| `MAX_UPLOAD_BYTES` | `8388608` | 8 MB upload limit. |
| `RATE_LIMIT_ENABLED` | `1` | Enable in-process sliding-window limits. |

### Local models

| Variable | Default | Purpose |
|---|---|---|
| `ENABLE_NEURAL_DETECTOR` | `1` | Use the local RoBERTa detector when loaded. |
| `DETECTOR_MODEL` | `Hello-SimpleAI/chatgpt-detector-roberta` | Hugging Face model id. |
| `ENABLE_EMBEDDINGS` | `1` | Use MiniLM embeddings for similarity. |
| `EMBEDDING_MODEL` | `sentence-transformers/paraphrase-MiniLM-L3-v2` | Hugging Face model id. |
| `WARMUP_MODELS` | `1` | Load models in background threads at startup. |

### Grammar

| Variable | Default | Purpose |
|---|---|---|
| `ENABLE_LANGUAGETOOL` | `1` | Query LanguageTool. |
| `LANGUAGETOOL_URL` | `https://api.languagetool.org/v2/check` | Public API or self-hosted URL. |
| `LANGUAGETOOL_API_KEY` | empty | Optional premium/self-hosted key. |
| `LANGUAGETOOL_TIMEOUT` | `12` | Request timeout in seconds. |

Public LanguageTool limits are roughly **20 requests/minute**, **75,000 chars/minute**, and **20,000 chars/request**. The app sends a provider note and falls back to local rules if the service is unavailable.

### Originality

| Variable | Default | Purpose |
|---|---|---|
| `ENABLE_WIKI_CHECK` | `1` | Query Wikipedia's public MediaWiki API. |
| `WIKI_MAX_QUERIES` | `6` | Maximum article lookups per check. |
| `WIKI_TIMEOUT` | `12` | Request timeout. |
| `SEARCH_PROVIDER` | empty | `serpapi` or `google_cse`. |
| `SERPAPI_KEY` | empty | SerpAPI key. |
| `GOOGLE_CSE_KEY` / `GOOGLE_CSE_ID` | empty | Google Programmable Search credentials. |

### Optional paid detectors / plagiarism APIs

| Variable | Adapter |
|---|---|
| `COPYLEAKS_EMAIL`, `COPYLEAKS_API_KEY` | Copyleaks |
| `GPTZERO_API_KEY` | GPTZero |
| `ORIGINALITY_API_KEY` | Originality.ai |
| `WINSTON_API_KEY` | Winston AI |

These adapters report `not_configured` without keys and `unavailable` when a real request fails. They never fabricate a score. Pricing and terms must be obtained from each vendor.

### Optional LLM humanizer

| Variable | Default | Purpose |
|---|---|---|
| `HUMANIZER_PROVIDER` | `auto` | `auto`, `local`, `openai`, or `ollama`. |
| `OPENAI_API_KEY` | empty | OpenAI-compatible provider key. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Any compatible endpoint. |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model id. |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama. |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Local model. `qwen2.5:7b` gives better prose if the machine has a GPU. |

`auto` uses OpenAI when a key is set, otherwise a reachable Ollama model, otherwise the rule-based local editorial engine. AI rewrites run one section at a time with protected-content and missing-term checks; a section that fails verification is retried, then handled by the local engine. Rewrites run as background jobs (`POST /api/humanize/jobs`, then `GET /api/humanize/jobs/{id}`) so a proxy or tunnel timeout cannot kill a long rewrite; the synchronous `POST /api/humanize` endpoint remains for scripts.

The deterministic local editorial engine works with no key. LLM output is always followed by preservation verification and is never presented as proof of human authorship.

### Demo account

| Variable | Default |
|---|---|
| `DEMO_ENABLED` | `1` |
| `DEMO_EMAIL` | `demo@humantext.local` |
| `DEMO_PASSWORD` | `demo1234` |

Set `DEMO_ENABLED=0` for a private deployment.

---

## 5. Privacy and security

- Passwords: **PBKDF2-HMAC-SHA256**, 310,000 iterations, per-user salt, constant-time comparison.
- Sessions: random 256-bit token, stored as a SHA-256 hash, `HttpOnly`, `SameSite=Lax`, optional `Secure`, server-side expiry and revocation.
- CSRF: every mutating `/api` request requires `X-Requested-With: HumanText` plus an origin check when `Origin` is present.
- Input validation: Pydantic models, character limits, upload type and size checks, filename handling, text extraction limits.
- Uploads: DOCX/PDF/TXT/MD only; 8 MB maximum; empty/oversized extracted text rejected.
- Rate limiting: per-IP sliding windows for auth, analysis, humanize, grammar, originality, and export routes.
- Headers: CSP, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, COOP.
- Data controls: history is opt-in per analysis, retention is configurable, users can purge/clear history or delete their account and all rows.
- API responses are `Cache-Control: no-store`; static assets revalidate with ETags.

For production, put the app behind HTTPS (reverse proxy), set `COOKIE_SECURE=1`, disable the demo account, and use a real secret manager for provider keys. The included rate limiter is in-process; a multi-worker deployment needs a shared store (Redis).

---

## 6. Docker

```bash
docker compose up --build
```

Open <http://127.0.0.1:8000>. The database is stored in the `humantext-data` volume.

To download the optional models into the model volume:

```bash
docker compose run --rm humantext python scripts/download_models.py
```

The compose file sets `HF_HOME=/models`. The app works without models (stylometric fallback).

See `Dockerfile`, `docker-compose.yml`, and `.dockerignore`.

---

## 7. Testing

```powershell
# Backend integration/smoke suite (isolated temporary database)
python scripts/smoke_api.py

# Import check with models disabled (fast)
$env:ENABLE_NEURAL_DETECTOR="0"; $env:ENABLE_EMBEDDINGS="0"; $env:WARMUP_MODELS="0"
python -c "from backend.app.main import app; print(len(app.routes))"

# Python syntax check
python -m compileall -q backend
```

The smoke suite covers auth/CSRF/session flows, AI and deep analysis, humanization and preservation, grammar check/apply, reference CRUD, plagiarism against a local source, document upload/detail/download, dashboard, history, settings, providers, usage, JSON/MD/PDF exports, validation errors, password change, and account deletion.

Browser verification and the full checklist are in [`docs/TESTING.md`](docs/TESTING.md).

---

## 8. Project layout

```
backend/
  app/
    engines/      # features, detector, neural, grammar, humanizer, plagiarism, text utils
    routers/      # auth, analyze, humanize, grammar, plagiarism, documents, system, export
    services/     # documents, export, history
    config.py     # environment configuration
    db.py         # schema, migrations, connection helpers
    security.py   # auth, sessions, validation, rate limiting
    main.py       # app factory, middleware, static SPA
frontend/
  index.html
  assets/css/styles.css
  assets/js/
    app.js        # hash router, shell, auth gate, theme
    api.js        # fetch wrapper, CSRF, blob downloads
    store.js      # bootstrap, session, settings, drafts
    editor.js     # synchronized textarea + highlight layer
    views/        # dashboard, analysis, humanizer, grammar, plagiarism, documents, history, settings, auth
docs/
  RESEARCH.md     # competitor and feasibility research
  ARCHITECTURE.md # requirements, architecture, schema, API contract
  API.md          # endpoint reference
  TESTING.md      # test plan, results, checklist
scripts/
  download_models.py
  smoke_api.py
data/             # SQLite database (created at runtime)
```

---

## 9. Honest limitations

- The local detector is trained on **HC3 English** human/chatbot pairs. It is strongest on ChatGPT-era Q&A prose and is **not** a general authorship oracle. Short text, non-English text, newer models, and edited AI text reduce reliability.
- The detector reports confidence bands and explicit warnings; it does not claim a fixed accuracy.
- LanguageTool rules can be wrong. Every correction is opt-in; "fix all" applies only non-overlapping safe suggestions.
- Originality checking only covers sources that were actually queried: your reference library, live Wikipedia, and any configured search provider. It is **not** a full-web or academic-database index.
- The local humanizer is deliberately conservative. It fixes filler, repetition, transitions, long sentences, and register, but it does not invent new arguments. Use the optional LLM engine for deeper rewrites; preservation checks remain mandatory.
- Turnitin has no public self-serve API and is not integrated. Copyleaks, GPTZero, Originality.ai, and Winston AI require paid credentials; the adapters are present but report unavailable until configured.
- The in-process rate limiter and SQLite database target a single-node deployment. Scale-out requires a shared limiter and PostgreSQL.

---

## 10. Documentation

- [`docs/RESEARCH.md`](docs/RESEARCH.md) — platform-by-platform research, comparison matrix, feasibility.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — requirements, architecture, modules, schema, API contract, roadmap, risks.
- [`docs/API.md`](docs/API.md) — endpoint reference with request/response examples.
- [`docs/TESTING.md`](docs/TESTING.md) — automated and browser test results, NLP/humanizer/originality evaluation approach, delivery checklist.
- [`docs/DELIVERY.md`](docs/DELIVERY.md) — twelve-phase completion map, feature status, honesty guarantees.

---

Built for transparent writing analysis: **see the signals, keep the meaning.**
