# Delivery Report

**Project:** HumanText — AI Writing Intelligence Platform  
**Version:** 1.0.0  
**Delivery date:** 13 December 2026  
**Status:** Complete and runnable locally; optional paid integrations are adapter-ready but unconfigured.

This document maps the delivered application to the requested twelve phases and records the final state of each feature. Methodology and limitations are detailed in [`RESEARCH.md`](RESEARCH.md), [`ARCHITECTURE.md`](ARCHITECTURE.md), and [`TESTING.md`](TESTING.md).

---

## 1. Phase completion

| Phase | Deliverable | Where |
|---|---|---|
| 1. Research | Platform-by-platform findings for 15 products, comparison matrix, feature-gap analysis, feasibility, risks | `docs/RESEARCH.md` |
| 2. Requirements | Functional/non-functional requirements, honest-scoring rules, provider constraints | `docs/ARCHITECTURE.md` §1, `README.md` |
| 3. Architecture | System context, module boundaries, SQLite schema, API contract, result schemas, security model | `docs/ARCHITECTURE.md` §2–7 |
| 4. Plan | Milestones M0–M8 with acceptance criteria | `docs/ARCHITECTURE.md` §8 |
| 5. Frontend | Zero-build ES-module SPA, synchronized editor, all 9 views, responsive shell, themes | `frontend/` |
| 6. Backend | FastAPI app, auth/sessions/CSRF, rate limits, SQLite, documents, exports, history | `backend/app/` |
| 7. AI/NLP | Neural + stylometric detector, sentence evidence, deep scan, humanizer, preservation audit, grammar | `backend/app/engines/` |
| 8. Plagiarism | Local corpus, live Wikipedia, optional SerpAPI/Google CSE, honest provider status | `backend/app/engines/plagiarism.py` |
| 9. Integration | Every visible control calls a real endpoint; no demo-only buttons | `frontend/assets/js/views/`, `backend/app/routers/` |
| 10. Testing | Automated smoke suite, model inference checks, browser pass, security checks | `docs/TESTING.md`, `scripts/smoke_api.py` |
| 11. Optimization | Lazy model loading, background warmup, TF-IDF fallback, batched inference, WAL, no-store assets | `backend/app/engines/neural.py`, `backend/app/main.py` |
| 12. Delivery | README, env template, Docker, API reference, testing report, this checklist | repository root, `docs/` |

---

## 2. Feature status

| Requested feature | Status | Notes |
|---|---|---|
| AI-generated text detection | Done | Local RoBERTa (HC3) + original stylometric ensemble; falls back and says so. |
| Human-writing analysis | Done | Independent human-signal score, never forced to complement AI score. |
| Sentence-level underlines | Done | Red / amber underlines, soft green tint for human-like text, click for evidence, aligned through editing. |
| AI-assisted writing analysis | Done | Mixed-content classification, per-sentence contributions, document features. |
| Natural-language humanization | Done | Six modes, local AI rewrite through Ollama (`qwen2.5:3b` by default) with a rule-based fallback; background jobs survive proxy timeouts. |
| Plagiarism detection | Done | Exact / near / semantic matches against sources actually queried, with coverage record. |
| Grammar and spelling | Done | LanguageTool + local rules, per-fix and safe fix-all, readability. |
| Sentence restructuring | Done | Editor rewrites sentences (clarity, filler, repetition, transitions, register). |
| Deep scan / paragraph analysis | Done | Paragraph table, coherence, diversity, repetition, rhythm, flagged passages. |
| Original-vs-rewritten comparison | Done | Word-level diff, change cards, accept/reject, preservation audit. |
| Document upload and export | Done | DOCX/PDF/TXT/MD upload; TXT/MD/DOCX/PDF download; report JSON/MD/PDF export. |
| One-click comprehensive analysis | Done | Single action runs AI analysis; deep scan and humanizer are one click each. |
| Dashboard, history, documents | Done | Real counts, filters, detail views, deletion, retention purge. |
| Top navigation | Done | Brand, default-language selector, usage/provider shortcut, theme, help, account controls. |
| Secure backend | Done | PBKDF2 310k, hashed sessions, CSRF header, origin check, validation, limits, CSP. |
| Real NLP integrations | Done | Models run locally; LanguageTool and Wikipedia are live services, labelled honestly. |
| Complete testing documentation | Done | `docs/TESTING.md` with commands, results, limitations. |

---

## 3. Honesty guarantees

1. **No fabricated scores.** Every numeric result comes from a model, a measured heuristic, or a provider response. Unavailable providers return `not_configured` / `unavailable`.
2. **No forced complement.** AI-likelihood and human-signal are independent estimates.
3. **No invented sources.** Originality matches name the source that produced them; coverage lists what was actually checked.
4. **No silent rewriting.** The humanizer shows each change, keeps an undo path, and verifies numbers, dates, URLs, quotes, citations, and named entities.
5. **No authorship verdicts.** The UI and exports state that reports are evidence, not proof.
6. **No hidden data use.** History is opt-in per report; retention is configurable; users can purge or delete everything.

---

## 4. Run and verify

```powershell
pip install -r requirements.txt
python scripts/download_models.py          # optional neural + embedding models
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
python scripts/smoke_api.py                # isolated backend suite
```

Demo credentials: `demo@humantext.local` / `demo1234` (disable with `DEMO_ENABLED=0`).

Docker: `docker compose up --build`.

---

## 5. Optional integrations and costs

The application is fully functional without any paid key. The following adapters exist and report their real configuration state:

| Integration | Requirement | Behaviour without credentials |
|---|---|---|
| Copyleaks | Paid account, email + API key | `not_configured`; no score displayed |
| GPTZero | Paid API key | `not_configured`; no score displayed |
| Originality.ai | Paid API key | `not_configured`; no score displayed |
| Winston AI | Paid API key | `not_configured`; no score displayed |
| SerpAPI | Paid key | Web search source skipped and reported |
| Google Programmable Search | Key + engine id | Web search source skipped and reported |
| LanguageTool | Public API or self-hosted/premium | Public limits apply; local rules take over on failure |
| OpenAI-compatible / Ollama | Key or local server | Ollama `qwen2.5:3b` used when ready; otherwise local editorial engine |

Turnitin is not integrated because it has no public self-serve API. Pricing must be obtained from each vendor; the adapters never assume a paid service exists.

---

## 6. Known limitations (summary)

- The local detector is strongest on English, ChatGPT-era prose and is not a universal authorship oracle.
- Originality coverage is bounded by the reference library, Wikipedia, and any configured search provider — not the whole web or academic databases.
- The AI rewrite depends on a local Ollama model. Long drafts take minutes, run as background jobs, and are still gated by preservation checks. Rewording changes style, not authorship; no result guarantees a third-party detector score.
- Without a ready Ollama model or an OpenAI key, the humanizer falls back to conservative rule-based edits.
- SQLite and the in-process rate limiter target a single node; scale-out needs PostgreSQL and a shared limiter store.
- Blob downloads could not be captured by the headless browser harness; export endpoints were verified at the API layer (PDF magic bytes, content types, filenames).

Full detail: `docs/TESTING.md` §8.
