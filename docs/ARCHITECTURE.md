# Phase 2–3 — Requirements, Architecture & API Contract

## 1. Product requirements

### Primary user journeys

1. **Check a draft** → paste/upload → run AI analysis → inspect overall estimate, confidence, sentence underlines, click a sentence for evidence → export report.
2. **Deep scan** → run full-document analysis → navigate paragraphs/sentences → inspect feature contributions and flagged passages.
3. **Improve a draft** → choose an editing mode → click **HUMANIZE TEXT** → review original vs revised, per-sentence changes, preservation warnings → accept, reject, regenerate, replace, undo, copy/download.
4. **Fix grammar** → check → review each correction with category/explanation → accept individually or fix all → compare side-by-side.
5. **Check originality** → run against local reference library and live Wikipedia → inspect matched passages, sources, citation status → add reference documents → re-run.
6. **Manage work** → dashboard stats, saved documents, history, settings, data export/deletion.

### Non-functional requirements

- Runs locally with `python -m uvicorn` and no Node.js build step.
- No random or fabricated scores; every score has a real computation path.
- Graceful degradation: neural model absent → stylometric; LanguageTool unavailable → local rules; Wikipedia unreachable → local corpus only; paid providers unconfigured → explicitly unavailable.
- Every mutating request authenticated (except register/login/demo), rate-limited, CSRF-header checked, and validated.
- Text limits: 200,000 characters; uploads 8 MB; DOCX/PDF/TXT/MD only.
- History is optional; documents are only saved on explicit action.
- Responsive from 360 px to 4K; light/dark themes; keyboard-accessible controls; ARIA labels.

---

## 2. System context

```mermaid
flowchart LR
  U[Browser SPA] -->|HTTPS JSON + cookie| A[FastAPI app]
  A --> DB[(SQLite / Postgres-ready)]
  A --> DET[AI Detection Engine]
  DET --> NR[RoBERTa HC3 detector]
  DET --> STY[Stylometric ensemble]
  A --> HUM[Humanizer Engine]
  HUM --> LLM[Optional LLM adapter]
  A --> SEM[Semantic Preservation]
  SEM --> EMB[TF-IDF / MiniLM]
  A --> GRA[Grammar Engine]
  GRA --> LT[LanguageTool API / self-host]
  GRA --> LR[Local rule engine]
  A --> PLG[Plagiarism Engine]
  PLG --> CORP[(Local reference corpus)]
  PLG --> WIKI[Wikipedia MediaWiki API]
  PLG --> SEARCH[Optional SerpAPI / Google CSE]
  PLG --> PAID[Optional Copyleaks / GPTZero / Originality / Winston]
  A --> DOC[Document Engine]
  DOC --> DOCX[python-docx]
  DOC --> PDF[pypdf]
  DOC --> EXP[reportlab]
```

### Module boundaries

| Module | Responsibility | Key files |
|---|---|---|
| A. AI Detection | Features, neural scoring, sentence/paragraph aggregation, explanations | `engines/features.py`, `engines/detector.py`, `engines/neural.py` |
| B. Human Writing Analysis | Human-marker score, readability, style metrics | `engines/features.py`, `engines/writing.py` |
| C. Deep Scan | Full report: document, paragraphs, sentences, feature contributions | `engines/deepscan.py` |
| D. Improvement | Local editorial humanizer + optional LLM adapter + diff | `engines/humanizer.py`, `engines/providers/llm.py` |
| E. Plagiarism | Corpus matching, Wikipedia search, provider adapters, citations | `engines/plagiarism.py`, `engines/providers/*` |
| F. Grammar | LanguageTool + local rules, apply fixes, readability | `engines/grammar.py`, `engines/providers/languagetool.py` |
| G. Semantic Preservation | Entity/number/date/citation checks, cosine, contradiction, diff | `engines/semantics.py` |
| H. Documents | Upload/extract/export | `services/documents.py`, `services/export.py` |
| I. Dashboard & History | Analytics, saved analyses/documents, retention | `routers/dashboard.py`, `routers/history.py` |
| J. Export | TXT/MD/DOCX/PDF/JSON | `services/export.py`, `routers/export.py` |

### Processing workflow — AI analysis

```mermaid
sequenceDiagram
  participant UI as Browser
  participant API as FastAPI
  participant TX as Text utils
  participant DET as Detector
  participant NEU as Neural model
  participant DB as SQLite
  UI->>API: POST /api/analyze/ai {text}
  API->>TX: segment sentences/paragraphs
  API->>DET: extract document/stylometric features
  DET->>NEU: batch sentence/chunk inference (if available)
  NEU-->>DET: AI probabilities
  DET-->>API: overall + sentences + paragraphs + evidence
  API->>DB: save analysis summary/full result (if history enabled)
  API-->>UI: normalized result JSON
```

### Processing workflow — humanize

```mermaid
sequenceDiagram
  participant UI
  participant API
  participant J as Job worker
  participant H as Local editor
  participant L as Local LLM (Ollama)
  participant S as Preservation verifier
  participant D as Local detector
  UI->>API: POST /api/humanize/jobs {text, mode, provider}
  API-->>UI: 202 {id, status: queued}
  API->>J: run in background thread
  J->>L: rewrite section (max 700 words, at most one repair)
  L-->>J: revised section
  J->>S: numbers, citations, URLs, entities, content terms
  alt verification fails
    J->>H: local editorial rewrite for that section
  end
  J->>D: AI-likelihood estimate before and after
  J-->>API: result with honest warnings
  UI->>API: GET /api/humanize/jobs/{id} (poll)
  API-->>UI: revised, changes, preservation, ai_check, stats
```

The synchronous `POST /api/humanize` path runs the same pipeline without the job wrapper. Jobs live in process memory, so a multi-worker deployment would need a shared queue.

---

## 3. Database schema (SQLite, Postgres-compatible)

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE users (
  id            TEXT PRIMARY KEY,
  email         TEXT NOT NULL UNIQUE,
  name          TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  salt          TEXT NOT NULL,
  plan          TEXT NOT NULL DEFAULT 'free',
  settings_json TEXT NOT NULL DEFAULT '{}',
  created_at    TEXT NOT NULL,
  last_login_at TEXT
);

CREATE TABLE sessions (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  ip         TEXT,
  user_agent TEXT
);
CREATE INDEX idx_sessions_user ON sessions(user_id);

CREATE TABLE documents (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name       TEXT NOT NULL,
  kind       TEXT NOT NULL,           -- txt, md, docx, pdf
  content    TEXT NOT NULL,
  word_count INTEGER NOT NULL,
  char_count INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX idx_documents_user ON documents(user_id, created_at DESC);

CREATE TABLE analyses (
  id           TEXT PRIMARY KEY,
  user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  document_id  TEXT REFERENCES documents(id) ON DELETE SET NULL,
  kind         TEXT NOT NULL,         -- ai, deep, humanize, grammar, plagiarism
  title        TEXT NOT NULL,
  input_text   TEXT NOT NULL,
  result_json  TEXT NOT NULL,
  summary_json TEXT NOT NULL DEFAULT '{}',
  word_count   INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL
);
CREATE INDEX idx_analyses_user ON analyses(user_id, created_at DESC);

CREATE TABLE reference_docs (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title      TEXT NOT NULL,
  source_url TEXT,
  content    TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX idx_reference_user ON reference_docs(user_id);

CREATE TABLE usage_events (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  provider   TEXT NOT NULL,
  action     TEXT NOT NULL,
  units      INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE INDEX idx_usage_user ON usage_events(user_id, created_at DESC);
```

### Retention

`settings.retention_days` (default 30, 0 = keep until deleted). A purge runs on startup and on each dashboard/history request, deleting analyses/documents older than the cutoff when enabled. Users can delete all history, all documents, or the account. Uploaded source text is never used for model training.

---

## 4. API contract

All endpoints are under `/api`. Authenticated routes require the `ht_session` HttpOnly cookie. Mutating requests must send `X-Requested-With: HumanText`.

### Auth

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/auth/register` | `{email,name,password}` | `{user}` + session cookie |
| POST | `/auth/login` | `{email,password}` | `{user}` + session cookie |
| POST | `/auth/demo` | — | demo user + cookie |
| POST | `/auth/logout` | — | `{ok}` |
| GET | `/auth/me` | — | `{user, settings}` |
| PATCH | `/auth/profile` | `{name?, email?}` | `{user}` |
| POST | `/auth/password` | `{current_password,new_password}` | `{ok}` |
| DELETE | `/auth/account` | `{password}` | `{ok}` |

### Analysis

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/analyze/ai` | `{text, language?, save?}` | AI analysis result |
| POST | `/analyze/deep` | `{text, language?, save?}` | Deep scan result |
| POST | `/humanize` | `{text, mode, language?, provider?, save?}` | Humanization result |
| POST | `/humanize/jobs` | same as `/humanize` | `202 {id, status, poll}` |
| GET | `/humanize/jobs/{id}` | — | `{id, status, result?, error?}` |
| POST | `/humanize/sentence` | `{sentence, context?, mode, seed?}` | `{revised, reasons}` |
| POST | `/grammar/check` | `{text, language?, save?}` | Grammar result |
| POST | `/grammar/apply` | `{text, corrections:[{start,end,replacement}]}` | `{text, applied, skipped}` |
| POST | `/plagiarism/check` | `{text, use_wiki?, use_web?, save?}` | Plagiarism result |
| GET | `/plagiarism/references` | — | `{items}` |
| POST | `/plagiarism/references` | `{title,source_url?,content}` | `{item}` |
| DELETE | `/plagiarism/references/{id}` | — | `{ok}` |

### Documents & export

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/documents` | — | `{items}` |
| POST | `/documents/upload` | multipart `file`, `save?` | `{text, name, kind, words, chars, document_id?}` |
| POST | `/documents` | `{name,text,kind?}` | `{item}` |
| GET | `/documents/{id}` | — | `{item}` |
| PATCH | `/documents/{id}` | `{name?,text?}` | `{item}` |
| DELETE | `/documents/{id}` | — | `{ok}` |
| GET | `/documents/{id}/download?format=txt\|md\|docx\|pdf` | — | file |
| POST | `/export/document` | `{text,title?,format}` | file |
| POST | `/export/report` | `{kind,title?,result,format}` | file |

### Dashboard, history, settings, providers

| Method | Path | Returns |
|---|---|---|
| GET | `/dashboard` | stats + recent analyses + activity |
| GET | `/history?kind=&limit=&offset=` | paginated summaries |
| GET | `/history/{id}` | full saved result |
| DELETE | `/history/{id}` | `{ok}` |
| DELETE | `/history` | `{ok, deleted}` |
| GET | `/settings` | user settings |
| PATCH | `/settings` | updated settings |
| GET | `/providers` | provider status matrix |
| GET | `/usage` | usage summary |
| GET | `/meta` | limits, modes, languages |
| GET | `/health` | service health (public) |

### Error format

```json
{"detail": "Human-readable message", "code": "RATE_LIMITED|VALIDATION|PROVIDER_UNAVAILABLE|...", "provider": "languagetool"}
```

Provider failures return **HTTP 503** with `code: "PROVIDER_UNAVAILABLE"` when the user explicitly requested an unavailable provider, or include a `warnings[]` entry when a fallback succeeded.

---

## 5. Result schemas (normalized)

### AI analysis

```json
{
  "kind": "ai",
  "engine": "neural+stylometric | stylometric",
  "model": {"name": "...", "available": true, "limitations": "..."},
  "overall": {
    "ai_likelihood": 0.62,
    "human_signal": 0.41,
    "confidence": 0.74,
    "confidence_band": "moderate",
    "classification": "mixed",
    "label": "Mixed signals",
    "words": 412, "sentences": 18, "paragraphs": 3,
    "ai_sentences": 5, "human_sentences": 9, "uncertain_sentences": 4,
    "sufficient_evidence": true
  },
  "summary": {"ai_percent": 62, "human_percent": 41, "mixed_percent": 28, "notes": ["..."]},
  "sentences": [{
    "index": 0, "start": 0, "end": 84, "text": "...",
    "ai_probability": 0.81, "human_probability": 0.52,
    "label": "ai|human|uncertain|insufficient",
    "color": "red|green|yellow|none",
    "confidence": 0.78,
    "features": [{"key":"uniform_length","label":"Uniform sentence length","value":0.83,"direction":"ai","weight":0.18}],
    "reasons": ["Low sentence-length variation ...", "..."],
    "paragraph": 0, "words": 24
  }],
  "paragraphs": [{"index":0,"start":0,"end":500,"text":"...","ai_probability":0.6,"label":"mixed","sentence_count":6,"notes":["..."]}],
  "document_features": {
    "burstiness": 0.31, "lexical_diversity": 0.48, "repetition_rate": 0.07,
    "transition_density": 0.024, "avg_sentence_length": 21.4,
    "sentence_length_cv": 0.38, "readability": {"flesch": 48.2, "grade": 11.1},
    "feature_table": [{"key":"...","label":"...","value":0.4,"percentile":70,"direction":"ai"}]
  },
  "warnings": ["AI-likelihood is a model estimate, not a verified authorship percentage."],
  "methodology": ["..."],
  "sources_checked": null
}
```

### Humanization

```json
{
  "kind": "humanize", "engine": "local|llm", "mode": "balanced",
  "original": "...", "revised": "...",
  "changes": [{"id":"c1","start":10,"end":52,"original":"...","revised":"...","reasons":["Removed filler","Varied transition"],"type":"clarity","accepted":true}],
  "diff": [{"op":"equal|replace|insert|delete","text":"...","original":"...","revised":"..."}],
  "stats": {"before": {...readability/diversity...}, "after": {...}, "word_delta": -3},
  "preservation": {
    "similarity": 0.94, "verdict": "preserved|review|changed",
    "numbers_preserved": true, "dates_preserved": true, "citations_preserved": true,
    "urls_preserved": true, "entities_preserved": true, "entities_missing": [], "entities_added": [],
    "contradictions": [], "missing_information": [], "warnings": []
  },
  "grammar": {"applied": 3},
  "warnings": ["Rewording does not change authorship and does not guarantee detector outcomes."]
}
```

### Grammar

```json
{
  "kind": "grammar", "engine": "languagetool+local|local",
  "provider": {"name":"languagetool","status":"ok|unavailable","message":"..."},
  "issues": [{"id":"...","start":5,"end":9,"original":"teh","replacement":"the","suggestions":["the"],"category":"SPELLING","severity":"critical|warning|style","message":"...","rule_id":"LOCAL_TEH","source":"local"}],
  "corrected_text": "...",
  "stats": {"total": 7, "critical": 2, "warnings": 3, "style": 2, "errors_per_100_words": 1.7},
  "readability": {"flesch": 55.2,"grade": 9.8,"gunning_fog": 11.2,"smog": 10.1,"label":"Fairly difficult"},
  "warnings": []
}
```

### Plagiarism

```json
{
  "kind": "plagiarism",
  "sources_checked": {"local": 3, "wikipedia": 5, "web": 0, "providers": [], "note": "Not a scan of the entire internet."},
  "overall": {"similarity": 18.4, "matched_sentences": 3, "total_sentences": 20, "matched_words_percent": 22.1, "risk":"low|moderate|high|inconclusive"},
  "matches": [{"sentence_index":2,"start":80,"end":180,"text":"...","similarity":0.91,"match_type":"exact|near|semantic","source":{"title":"...","url":"...","provider":"wikipedia|local","snippet":"..."},"cited":false,"citation_recommendation":"..."}],
  "sentences": [{"index":0,"start":0,"end":100,"similarity":0.0,"status":"original|cited|matched","match_id":null}],
  "warnings": ["Only the listed sources were checked."],
  "methodology": ["5-gram shingle Jaccard, token LCS, TF-IDF cosine"]
}
```

### Deep scan

Extends AI analysis with:

```json
{
  "kind": "deep",
  "report": {
    "paragraphs": [{"index":0,"consistency":0.71,"diversity":0.44,"repetition":0.09,"transitions":["however"],"coherence":0.62,"label":"mixed","notes":[]}],
    "repetition": {"top_phrases":[{"phrase":"in conclusion","count":3}],"rate":0.06},
    "style": {"sentence_length_histogram":[...],"start_word_diversity":0.72,"punctuation_profile":{}},
    "flagged": [{"sentence_index":4,"severity":"high","reason":"..."}],
    "timeline": [{"paragraph":0,"ai_probability":0.7}]
  }
}
```

---

## 6. Security architecture

- **Authentication:** PBKDF2-HMAC-SHA256, 310,000 iterations, 16-byte salt, constant-time comparison. Session tokens 32 bytes, hashed at rest, 7-day expiry, rotate on login.
- **Cookies:** `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` when HTTPS or forced. No tokens in localStorage.
- **CSRF:** same-origin cookie + required `X-Requested-With` header + Origin check on mutating requests.
- **Authorization:** every repository query is scoped by `user_id`; object IDs are UUIDv4; no IDOR.
- **Validation:** Pydantic models, max text length 200k, upload max 8 MB, extension + magic-byte checks, PDF encryption rejection.
- **Rate limits:** per-IP sliding window; stricter for auth, uploads, and expensive analysis. Returns 429 with `Retry-After`.
- **Headers:** CSP (`default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'`), `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `X-Frame-Options`.
- **Secrets:** environment variables only, never serialized to the client. `GET /providers` returns boolean configured flags, never values.
- **Logging:** request method/path/status/duration/request-id; no document content or passwords in logs.
- **Privacy:** documents saved only on explicit save; analysis history can be disabled; retention purge; account deletion cascades; no training on user content.
- **LLM safety:** user text is delimited and treated as data; fixed system prompt; no tools; output length bounds; verification before acceptance.

---

## 7. Local model loading

- Transformer weights load from the local Hugging Face cache first (`local_files_only=True`), then from the network only if the model is missing. This keeps startup fast and deterministic on an offline machine.
- Detector and embedding models warm up in one background thread at startup. Until they are ready, analysis uses the stylometric path and says so.
- The optional Ollama rewrite is CPU/RAM heavy: a 7B model needs roughly 5–6 GB resident. On a 16 GB laptop, rewriting while both transformer models are loaded leaves little headroom. Use `HUMANIZER_PROVIDER=local` or a smaller Ollama model on memory-constrained hosts.
- Long rewrites are chunked at about 700 words, capped at one repair call per chunk, and bounded by a 13-minute total budget. Per-call timeouts shrink to the remaining budget, so the server always finishes inside the 17-minute client poll window. Remaining chunks fall back to the local editorial engine and the report lists it.
- Short chunks whose sentence lengths are too uniform get one extra rhythm-focused pass. The pass is accepted only when numbers, citations, and URLs survive, fewer than 35% of content terms are missing, and sentence-length variance increases. It is skipped when the time budget is tight, so long documents never lose their local fallback.

---

## 8. Frontend architecture

- Zero-build ES modules, hash router, shared API client.
- Pages: Auth, Dashboard, AI Detector, Humanizer, Plagiarism, Grammar, Deep Scan, Documents, History, Settings.
- Shared components: `Editor` (transparent textarea over highlight mirror), `Gauge`, `Bar`, `SentenceList`, `DiffView`, `Modal`, `Toast`, `Drawer`, `FilePicker`.
- State: small `store` object + per-view draft persistence in `localStorage` (`humanText.draft.<view>`), server as source of truth for saved items.
- Accessibility: semantic landmarks, visible focus rings, ARIA labels, keyboard-operable modals, reduced-motion support, color not the only signal (labels + icons).
- Responsive: sidebar collapses to icon rail at <1100 px and a bottom/top menu at <760 px; editor/results stack; tables become cards.

---

## 9. Milestones

| Milestone | Deliverable | Acceptance |
|---|---|---|
| M1 | Research + architecture + docs | Documents complete; no code assumptions unverified |
| M2 | Backend foundation | Health, auth, DB, security headers, static hosting |
| M3 | Text/NLP core | Tokenizer, features, readability, stylometry tests green |
| M4 | AI detection | Neural + fallback, sentence/paragraph results, evidence |
| M5 | Humanizer | Six modes, changes, preservation audit, diff |
| M6 | Grammar | LanguageTool + local rules, apply/accept flow |
| M7 | Plagiarism | Local corpus + Wikipedia + citations; unavailable providers honest |
| M8 | Documents/export/history | Upload DOCX/PDF/TXT, save, download, reports |
| M9 | Frontend shell/editor | Responsive premium UI, synchronized highlights |
| M10 | All views wired | Every visible control performs a real action |
| M11 | Testing | API, engine, security, browser smoke tests |
| M12 | Hardening/delivery | Performance, docs, Docker, final checklist |
