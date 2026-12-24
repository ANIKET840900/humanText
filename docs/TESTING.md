# Testing and Delivery Report

**Project:** HumanText — AI Writing Intelligence Platform  
**Version:** 1.0.0  
**Test date:** 13 December 2026  
**Environment:** Windows, Python 3.11.9, FastAPI 0.143, Chromium via `agent-browser` 0.43, SQLite (WAL)

> This report records what was actually executed. It does not claim benchmark accuracy for the detector, and no paid provider was called without credentials.

---

## 1. Automated backend suite

Command:

```powershell
python scripts/smoke_api.py
```

The suite uses FastAPI's `TestClient`, an isolated temporary SQLite database, the real application middleware, and model fallbacks disabled where noted. Result: **ALL SMOKE CHECKS PASSED**.

| Area | Checks | Result |
|---|---|---|
| Health / metadata | `/api/health`, `/api/meta`, humanizer mode list | PASS |
| CSRF | Mutating request without `X-Requested-With` returns 403 | PASS |
| Auth | Demo login, register, duplicate register (409), logout, `me` after logout (401), login, wrong password (401) | PASS |
| AI analysis | 200 response, probability present, sentence list, independent AI/human signals, warnings, saved id, engine field, valid colors | PASS |
| Deep scan | 200 response, `report` object, paragraph breakdown | PASS |
| Humanizer | 200, revised text, preservation report, sentence count preserved, real change generated, sentence regeneration endpoint | PASS |
| Grammar | Check finds issues, apply returns changed text | PASS |
| Originality | Reference add/list, local source counted, match found, similarity not fabricated | PASS |
| Documents | Upload + text extraction, list, detail, TXT/DOCX/PDF downloads | PASS |
| Dashboard / history | Counts, activity, list, detail, clear history | PASS |
| Settings / providers | Get/patch settings, provider list includes paid adapters, honest statuses | PASS |
| Usage | Usage summary returns rows | PASS |
| Exports | Report JSON/MD/PDF, PDF magic bytes, document PDF | PASS |
| Validation | Blank text rejected (422), missing document (404) | PASS |
| Account security | Password change, logout, login with new password, account deletion, deleted session rejected (401) | PASS |

Additional checks:

```powershell
python -m compileall -q backend

$env:ENABLE_NEURAL_DETECTOR="0"; $env:ENABLE_EMBEDDINGS="0"; $env:WARMUP_MODELS="0"
python -c "from backend.app.main import app; print(len(app.routes))"
```

Both completed without errors. The OpenAPI schema exposes **38 API operations across 31 paths and 8 routers**.

---

## 2. Model inference verification

Both optional models were loaded from the local Hugging Face cache and run on real text. No mock scores were used.

### Neural AI detector

`Hello-SimpleAI/chatgpt-detector-roberta`

Input: a four-sentence AI-style paragraph about artificial intelligence.

| Field | Value |
|---|---|
| Engine | `neural+stylometric` |
| Neural document P(AI) | **0.9809** |
| Stylometric document P(AI) | **0.7346** |
| Combined AI-likelihood | **0.9218 (92.2%)** |
| Independent human signal | **0.1125 (11.2%)** |
| Confidence | 0.548 (moderate) |
| Sentences | 4 (3 AI-associated, 1 uncertain) |
| Load + inference time | **15.43 s** (first load; subsequent calls are fast) |

The AI and human signals do not sum to 100%, by design.

### Sentence embeddings

`sentence-transformers/paraphrase-MiniLM-L3-v2`

| Pair | Cosine similarity |
|---|---|
| “The quarterly results exceeded expectations.” vs “The quarter results were better than expected.” | **0.603** |
| Load time | **7.54 s** (first load) |

### Fallback path

With `ENABLE_NEURAL_DETECTOR=0`, the same input produced `engine = stylometric`, `neural_document_probability = null`, AI-likelihood 73.5%, and explicit warnings that the neural model was not used. The UI labels the result accordingly.

---

## 3. Browser / UI verification

Executed in Chromium against the running app at `http://127.0.0.1:8010` using accessibility snapshots and DOM assertions.

| Flow | Observed result | Status |
|---|---|---|
| Fresh load | Auth screen rendered, no console errors, boot screen replaced | PASS |
| Demo login | Workspace shell, sidebar, topbar, dashboard greeting | PASS |
| Registration | New account created, empty workspace, session issued | PASS |
| Wrong password | Inline “Incorrect email or password.”, no session | PASS |
| Sign out | Returns to auth screen, session cookie cleared | PASS |
| Account deletion | Password-confirmed deletion, returns to auth screen | PASS |
| Dashboard | Stats, activity, report mix, recent reports, quick actions | PASS |
| Sidebar navigation | All 8 routes render correct title/subtitle and active state; account controls stay pinned and all links fit at 600-768 px heights | PASS |
| Topbar language | 15 languages from `/api/meta`; change persists to settings; settings-save updates the selector; 118 px wide (no wrapping); hidden below 640 px | PASS |
| Topbar usage | Activity button opens Settings and scrolls to the usage panel | PASS |
| Results panel | Cards keep natural height; report footers and change controls are clickable; panel scrolls internally | PASS |
| AI detector | Sample loads; analysis returns overall estimate, sentence map, evidence panel, document features, exports | PASS |
| Sentence map | Red/amber underlines and a soft green tint align with the editor; clicking a sentence updates evidence | PASS |
| Deep scan | Paragraph table, row selection updates detail, flagged passages and rhythm sections render | PASS |
| Humanizer | Sample, six modes, local engine, preservation banner, change cards; upload and “Load saved document” populate the draft | PASS |
| Humanizer inline result | The “Humanized text” card appears directly below the draft, shows the current selection, and updates when changes are accepted or rejected | PASS |
| Humanizer actions | Accept all (`3 / 3`), reject all, Try another (sentence variation toast), Replace draft updates the editor, Undo appears, “Use this text” and “Copy” act on the inline panel | PASS |
| Grammar | LanguageTool returns real issues, per-suggestion Apply changes text, Fix all applies non-overlapping safe fixes, offsets stay aligned | PASS |
| Originality | Reference modal create/list/delete, reference count badge, check against local source, 3 exact matches, honest “wikipedia · unavailable” status | PASS |
| Documents | Create, open, edit + save (word/char counts update), filter, export modal (TXT/DOCX/PDF), Analyze handoff | PASS |
| Document upload | Markdown file uploaded and extracted; library count and totals updated | PASS |
| Saved-document picker | “Load saved document” inserts the stored text into the editor | PASS |
| History | Kind tabs filter correctly, detail opens, full report renders by kind | PASS |
| History delete | Confirmation modal, report removed, empty state shown | PASS |
| History handoff | “Open this text in the detector” pre-fills the editor | PASS |
| Settings | Preferences save, theme buttons sync with topbar cycle, retention/purge works (“No reports were older…”) | PASS |
| Provider status | Local models, LanguageTool, Wikipedia configured; paid providers `not configured` with honest notes | PASS |
| Usage | Real call counts by provider/action | PASS |
| Theme | Dark ↔ light ↔ system; `<html data-theme>` updates; settings buttons stay in sync | PASS |
| Mobile layout | At 390 px: drawer opens, backdrop shows, `aria-expanded` updates, navigation closes drawer, no horizontal overflow | PASS |
| Desktop layout | 1440 px: no horizontal overflow; sidebar/topbar/content aligned | PASS |
| Console / page errors | None during the full pass | PASS |

Export downloads are implemented through authenticated POST requests and blob URLs. The server-side export endpoints and PDF magic bytes were verified by the smoke suite; the headless browser harness cancels blob downloads, so file landing was verified at the API layer rather than through the browser's download shelf.

---

## 4. Functional checklist

### Editor and input

- [x] Paste, type, clear
- [x] Word / character counters
- [x] Sentence count via analyzer
- [x] Upload DOCX/PDF/TXT/MD
- [x] Load saved document
- [x] Save analyzed text as a document
- [x] Sentence underlines synchronized with the text
- [x] Focus and copy actions from evidence panels

### AI analysis

- [x] Overall AI-likelihood estimate
- [x] Independent human-writing signal
- [x] Mixed-content classification
- [x] Confidence and uncertainty band
- [x] Sentence-level red/amber/green/none
- [x] Clickable evidence with per-sentence features
- [x] Paragraph analysis in Deep scan
- [x] Repetition, rhythm, readability, diversity
- [x] Warnings and methodology
- [x] JSON / Markdown / PDF exports

### Humanizer

- [x] Six editing modes
- [x] One-click **Humanize text**
- [x] Local editorial engine without keys
- [x] Local AI rewrite through Ollama (`qwen2.5:3b` default) in `auto` mode, with per-section retries and rule-based fallback
- [x] Background rewrite jobs so a proxy/tunnel timeout cannot kill a long rewrite
- [x] Before/after local AI-signal estimate in the report, labelled as this app's own estimate
- [x] Optional hosted LLM provider (honest “not configured” state)
- [x] Original vs revised word-level diff
- [x] Accept all / reject all / toggle per change
- [x] Try another sentence
- [x] Replace draft + undo
- [x] Copy and download (TXT/MD/DOCX/PDF)
- [x] Preservation audit: similarity, numbers, dates, citations, URLs, quotes, entities, contradictions, warnings
- [x] Never claims human authorship

### Originality

- [x] Local reference library CRUD
- [x] Exact, near, semantic match labels
- [x] Similarity percentage
- [x] Source title/URL/snippet
- [x] Sentence map with match status
- [x] Citation detection and recommendation
- [x] Live Wikipedia status reported honestly
- [x] Optional web-search adapter gated by configuration
- [x] Coverage statement and warnings
- [x] Separate from AI report

### Grammar

- [x] LanguageTool integration
- [x] Local rule fallback
- [x] Severity categories
- [x] Per-suggestion apply / reject
- [x] Fix all safe suggestions
- [x] Offset rebasing after edits
- [x] Readability panel
- [x] Provider notes and exports

### Workspace

- [x] Dashboard counts, activity, mix, recent reports
- [x] Documents create/edit/delete/upload/filter/export
- [x] Analyze handoff from documents
- [x] History pagination, filters, detail, delete, clear
- [x] Settings preferences, provider status, usage, profile, password
- [x] Account deletion
- [x] Retention purge
- [x] Light/dark/system themes
- [x] Reduced motion
- [x] Responsive drawer
- [x] Keyboard shortcuts (`Alt+1..8`, `?`)

---

## 5. Security checks

| Control | Verification |
|---|---|
| CSRF | Mutating request without `X-Requested-With` → 403 |
| Authentication | Protected endpoints return 401 without a session |
| Session invalidation | Logout and password change invalidate sessions |
| Account deletion | All user rows removed; old session → 401 |
| Password storage | PBKDF2-HMAC-SHA256, 310,000 iterations, per-user salt |
| Cookie flags | `HttpOnly`, `SameSite=Lax`, optional `Secure`, server-side expiry |
| Open redirect / origin | Cross-origin mutating request blocked when `Origin` differs |
| Input limits | Blank/oversized text rejected; `MAX_TEXT_CHARS` enforced by Pydantic |
| Upload validation | Extension/type allowlist, 8 MB cap, extraction limits, empty output rejected |
| Rate limiting | Sliding windows per prefix; 429 with `Retry-After` |
| Headers | CSP, `nosniff`, `DENY` framing, referrer policy, permissions policy, COOP |
| Caching | API `no-store`; assets `no-cache` with ETag |
| Secrets | No keys in source; `.env` and data ignored by git/Docker |
| Provider honesty | Paid providers remain `not_configured`; failures reported as `unavailable` |

---

## 6. AI/NLP evaluation approach

No accuracy percentage is advertised. To evaluate the detector properly on a deployment:

1. Build a held-out set with **human**, **AI-generated**, **mixed**, **AI-assisted human editing**, academic, technical, and conversational samples.
2. Keep source documents disjoint between any calibration and test split.
3. Report precision, recall, F1, calibration (Brier / reliability curve), and false-positive rate **by genre and text length**.
4. Evaluate short text separately; the app already suppresses confidence below the evidence threshold.
5. Record model version, language, and generation model used for AI samples.
6. Compare neural-only, stylometric-only, and combined scores. Report disagreement rather than hiding it.

The current UI exposes confidence, word share, and model provenance so evaluators can reproduce the analysis.

### Humanizer evaluation

For each mode, compare original and revised text and verify:

- Numbers, dates, units, names, URLs, citations, quotes, and technical terms survive.
- No unsupported facts are introduced.
- Similarity remains high (TF-IDF and embeddings).
- Readability improves or stays stable.
- Warnings appear when a preservation check fails.

The smoke suite asserts sentence preservation and preservation fields; browser tests confirmed the review UI and change actions.

LLM-path check (manual, requires Ollama):

1. Start Ollama and confirm `qwen2.5:3b` is pulled (`ollama list`).
2. `POST /api/humanize` with `{"provider": "ollama", "mode": "balanced"}` and a 250+ word technical excerpt.
3. Confirm `engine` is `llm`, the revised text is a genuine rewrite (not identical), and `preservation.numbers_preserved`, `citations_preserved`, `urls_preserved` are all `true`.
4. Confirm `ai_check.delta` is present and reported as this app's own local estimate, not a third-party score.
5. Repeat through `POST /api/humanize/jobs` and poll `GET /api/humanize/jobs/{id}` to confirm the background path.

Measured on a 267–408-word patent excerpt on a CPU-only laptop: `qwen2.5:7b` produced the strongest prose but took several minutes per section; `qwen2.5:3b` finished in roughly half the time and preserved numbers and technical terms; `qwen2.5:1.5b` was fastest but drifted from the source terms. `qwen2.5:3b` is the default; set `OLLAMA_MODEL=qwen2.5:7b` on a machine with a GPU.

### Originality evaluation

Create test pairs for exact copy, light modification, paraphrase, original writing, and correctly cited quotation. Verify:

- Exact copies produce high similarity and `exact`.
- Light edits produce `near`.
- Paraphrases produce lower similarity / `semantic`.
- Properly cited quotations are marked `cited`.
- Unchecked sources are never listed; coverage counts match the reference library and live providers actually queried.

The browser test used a controlled reference document and a paraphrase; all expected matches appeared with 100% similarity for the copied sentences and a “No match found” sentence for the inserted original sentence.

---

## 7. Performance observations

| Operation | Observation |
|---|---|
| App import with models disabled | < 2 s |
| Neural model cold load | ~15 s (one time) |
| Embedding model cold load | ~7.5 s (one time) |
| Stylometric analysis (50 words) | ~0.01 s |
| AI analysis with neural model loaded | ~2–4 s |
| Document upload/extract (small file) | < 1 s |
| LanguageTool check (public API) | ~1–3 s network-dependent |
| SQLite WAL reads/writes | Sub-millisecond locally |

Startup warms models in background threads, so the first request can use stylometric signals while the neural model is still loading. The report states which engine ran.

---

## 8. Known limitations

- Detector domain: HC3 English Q&A/ChatGPT-era prose. Not a universal authorship oracle.
- No Turnitin integration (no public API). Paid detector adapters require credentials and are not exercised here.
- Originality coverage is limited to the user's references, Wikipedia, and optionally configured search APIs. It is not a full-web or academic index.
- The AI rewrite needs a local Ollama model or a hosted key. Without one, the rule-based editor makes only conservative changes. Rewording changes style, not authorship, and no result guarantees a third-party detector score.
- LanguageTool public limits and rule quality apply.
- SQLite and the in-process rate limiter target a single node. Multi-worker deployments need PostgreSQL/Redis.
- Automated browser capture of blob downloads is limited by the test harness; server export endpoints were verified directly.

---

## 9. Delivery checklist

- [x] Research report and competitor matrix (`docs/RESEARCH.md`)
- [x] Requirements, architecture, data model, API contract (`docs/ARCHITECTURE.md`)
- [x] Zero-build responsive frontend
- [x] Authenticated FastAPI backend
- [x] AI detector with sentence evidence and fallback
- [x] Deep scan
- [x] Meaning-preserving humanizer with preservation audit
- [x] Grammar checker with LanguageTool + local rules
- [x] Originality checker with real sources and coverage reporting
- [x] Documents, dashboard, history, settings
- [x] Reports and document exports (JSON/MD/PDF, TXT/MD/DOCX/PDF)
- [x] Security headers, CSRF, validation, rate limits, retention, deletion
- [x] Automated smoke suite
- [x] Browser verification
- [x] README, API reference, environment example, Docker files
- [x] Honest provider statuses and limitations

Run the app:

```powershell
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Demo: `demo@humantext.local` / `demo1234`
