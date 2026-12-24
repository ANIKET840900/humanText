# Phase 1 — Competitor & Technical Research

**Project:** HumanText — AI Writing Intelligence Platform
**Research date:** 13 December 2026
**Method:** Public product pages, help centres, API reference docs, open-source repositories, and published detector methodology. Pricing is indicative and changes; verify before purchase. No proprietary code, private algorithms, or protected layouts were copied.

---

## 1. Executive summary

The market splits into four product categories that are usually sold separately:

1. **AI detectors** (Turnitin, Copyleaks, GPTZero, Originality.ai, Winston AI, ZeroGPT).
2. **Humanizers / paraphrasers** (StealthWriter, Undetectable AI, Humbot, Humanize AI, QuillBot, Writesonic).
3. **Grammar & style editors** (Grammarly, LanguageTool, ProWritingAid).
4. **Plagiarism / originality checkers**, often bundled with detectors.

The strongest differentiator we can build honestly is **one workspace with separate, clearly-labelled reports**: AI-signal analysis, writing quality, grammar, originality against *actually checked sources*, and meaning-preserving revision. No single score should imply authorship, and no result should claim to have checked "the entire internet".

Key technical conclusions:

- **Turnitin has no public self-serve API.** Its detector is institutionally embedded, only reports above a 20% threshold, and cannot be reproduced. We must never simulate it.
- **Copyleaks, GPTZero, Originality.ai and Winston AI sell APIs.** They require accounts, keys, credits, and terms acceptance. Adapters can be built, but cannot be tested without paid credentials; they must report **unavailable**, never a fabricated score.
- **LanguageTool has a genuinely usable free HTTP API** (20 requests/minute, 75k chars/minute, 20k chars/request) plus a self-hostable open-source server. This is the best real grammar integration for this build, with a local rule engine as fallback.
- **A local neural AI detector is feasible.** The HC3 authors publish `Hello-SimpleAI/chatgpt-detector-roberta` (RoBERTa, HC3-trained). It is a real model, not a random number generator, but it is domain-limited (English Q&A / ChatGPT-era text). It must be presented as an estimate with limitations, combined with transparent stylometric signals.
- **Unrestricted internet plagiarism checking requires a paid search/index API.** Local corpus matching + a live Wikipedia check are honest, real source checks. A web-search adapter (SerpAPI / Google Programmable Search) can extend coverage when keys are configured.
- **Humanization without an LLM key is possible but bounded.** A rule-based, meaning-preserving editor can fix grammar, reduce filler/repetition, vary transitions, split long sentences, and adjust register. It cannot invent genuinely new phrasing the way an LLM can. The platform therefore offers a **local editorial engine** by default and an optional **LLM provider** for deeper rewriting, always followed by preservation verification.

---

## 2. Platform-by-platform findings

### 2.1 Turnitin AI Writing Detection

| Area | Finding |
|---|---|
| Core features | AI writing indicator inside Turnitin Feedback Studio / Similarity reports; sentence-level highlights; institutional licensing. |
| Workflow | Instructor submits student work through an LMS or Turnitin; report appears alongside similarity report. |
| Scoring | Percentage of qualifying prose flagged; **no score or highlights between 1% and 19%** because of false-positive risk. Sentence-level false-positive rate is discussed separately in Turnitin's methodology posts. |
| Deep scan | Full-document + sentence-level. Excludes references, quotes, and some non-prose sections. |
| Humanization | None. |
| Grammar | Not its role (some integration via partners). |
| Documents | DOCX, PDF, and LMS submissions. |
| API | No public self-serve detector API; institutional integrations only. |
| Pricing | Institutional quote; not per-seat public. |
| Privacy | Student data processing under institutional agreements; retention varies by institution. |
| Limitations | Opaque model, English/selected languages, minimum length constraints, threshold suppression, known false positives for formulaic or non-native writing. |
| Pros | Large institutional distribution, integrated workflow, published caution about low-confidence ranges. |
| Cons | Not reproducible, no open API, not usable in an independent product, and results are often treated as verdicts despite uncertainty. |

**Product implication:** Show a mandatory uncertainty band and suppress confident labels for short/low-evidence text. Never market parity with Turnitin.

### 2.2 Copyleaks AI Detector

| Area | Finding |
|---|---|
| Core features | AI text detection, plagiarism, code detection, AI image/video detection, writing assistance. |
| Workflow | Web upload/paste, LMS/browser extensions, REST API. |
| Scoring | Overall AI probability and sentence-level classification. Vendor claims >99% accuracy and ~0.2% false positives; these are internal/commissioned figures, not reproducible here. Supports 30+ languages with varying accuracy. |
| Deep scan | Full document, sentences, paragraphs; reports. |
| Humanization | Not a core humanizer; adjacent writing tools. |
| Grammar | Separate products/integrations. |
| Documents | DOCX, PDF, TXT, and more; API supports file submission. |
| API | Public API with email + API key exchanged for a JWT valid ~48 hours; 600 requests/min account rate limit; asynchronous scan lifecycle + webhooks. |
| Pricing | Business/enterprise plans; API credits. Public pricing begins around $75/month for personal plans, with enterprise custom quotes. |
| Privacy | Enterprise data handling, retention controls. |
| Limitations | Paid credentials, opaque model, language variance, async integration complexity. |
| Pros | Mature API, multilingual support, combined AI + plagiarism. |
| Cons | Cost, no local/offline mode, claims cannot be independently audited. |

**Product implication:** Implement a Copyleaks adapter behind configuration, with token caching, async submission, timeout, and normalisation. Without credentials it returns `unavailable`.

### 2.3 GPTZero

| Area | Finding |
|---|---|
| Core features | AI detection, sentence-level highlights (`highlight_sentence_for_ai`), document scans, batch API, writing reports. |
| Workflow | Paste/upload → document probability + sentence highlights. |
| Scoring | Document probability, perplexity/burstiness-based signals, sentence classification. Vendor warns sentence labels should not be used alone. |
| Deep scan | Document + sentence + paragraph; file uploads. |
| Humanization | No (third-party integrations). |
| Grammar | No. |
| Documents | Text, PDF, DOCX; API file endpoints. |
| API | v2/v3 REST API, `x-api-key`, credit-based; sentence highlight field documented. API plans around $45/month for 300k credits, higher tiers scaling. |
| Privacy | Vendor policy; documents processed in cloud. |
| Limitations | Credit costs, English-centric accuracy, model version drift. |
| Pros | Clear sentence-level API, good docs, education-focused reporting. |
| Cons | Recurring cost, no transparent local model, results vary by genre. |

**Product implication:** Add a GPTZero adapter; normalise document probability, sentence highlights, and confidence. Never display its result unless the key is configured and the call succeeds.

### 2.4 Originality.ai

| Area | Finding |
|---|---|
| Core features | AI detection (multiple model versions), plagiarism, readability, grammar, fact-checking, team workflows. |
| Workflow | Paste/upload → AI + plagiarism + quality reports; browser extension. |
| Scoring | AI probability and plagiarism similarity; sentence-level highlighting. |
| Deep scan | Full document, paragraphs, sources. |
| Humanization | No. |
| Grammar | Yes, as a secondary quality feature. |
| Documents | Text, files; API supports scans. |
| API | V3 REST API, API key auth. Credits: 1 credit / 100 words for AI, 2 credits / 100 words for AI + plagiarism; around $0.01 per 100 words at entry, higher for “Max” model. |
| Privacy | Cloud processing; retention per plan. |
| Limitations | Credit burn, cost at scale, proprietary models. |
| Pros | Strong plagiarism + AI combo, transparent credit pricing. |
| Cons | Expensive for high volume, no local deployment. |

**Product implication:** Adapter with credit estimation and usage tracking. UI must show estimated cost before sending text.

### 2.5 Winston AI

| Area | Finding |
|---|---|
| Core features | AI detection, plagiarism, fact-checking, image/deepfake detection, API + SDKs. |
| Workflow | Paste/upload → report; API queues plagiarism scans and returns results. |
| Scoring | AI probability, sentence highlights, plagiarism sources. |
| Deep scan | Document and sentence level. |
| Humanization | No. |
| Grammar | Limited. |
| Documents | PDF, DOCX, TXT, images. |
| API | REST API, API key, credits; plagiarism can take 10–60 seconds (async). |
| Pricing | Free trial credits; paid plans from roughly $10–16/month; API pay-as-you-go around $0.015 per 1,000 words. |
| Privacy | Cloud. |
| Limitations | Async plagiarism latency, credit model, proprietary. |
| Pros | Combined AI + plagiarism + fact check; developer SDKs. |
| Cons | Smaller ecosystem, variable claim verification. |

**Product implication:** Adapter with queue/poll semantics and honest “pending” state.

### 2.6 ZeroGPT

| Area | Finding |
|---|---|
| Core features | Free AI detector, sentence highlighting, file upload, humanizer, summarizer, plagiarism in some plans, API on paid tiers. |
| Workflow | Paste/upload → percentage + highlighted sentences. |
| Scoring | Percentage of AI text; sentence-level highlights. Public accuracy claims are not independently reproducible. |
| Deep scan | Document + sentence. |
| Humanization | Yes (paid tiers). |
| Grammar | Limited. |
| Documents | PDF, DOCX, TXT, CSV, HTML. |
| API | Paid developer API; pricing varies by site/plan; pay-as-you-go quotes around $0.03–0.04 per 1,000 words. |
| Privacy | Cloud; free tier data handling is a concern for sensitive text. |
| Limitations | Inconsistent branding/sites, opaque model, accuracy claims vary. |
| Pros | Low-friction free tier, sentence highlights. |
| Cons | No transparent methodology, API availability inconsistent, false-positive risk. |

**Product implication:** Do not integrate by scraping. Treat as competitor only; no unofficial API use.

### 2.7 StealthWriter

| Area | Finding |
|---|---|
| Core features | AI humanizer with multiple rewrite variants/levels, AI detector, stealth-oriented marketing. |
| Workflow | Paste text → choose mode → generate variants → copy. |
| Scoring | Detector comparison; claims about bypassing third-party detectors (unverifiable and not something we will promise). |
| Deep scan | No meaningful document analytics. |
| Humanization | Core product; multiple variants, tone/level controls. |
| Grammar | Incidental. |
| Documents | Mostly paste; some file support. |
| API | API documented on some StealthWriter domains (POST `/api/v1/humanize`), but domain/plan inconsistencies mean integration requires contract verification. |
| Pricing | Free ~10 humanizations/day; paid tiers roughly $20–$100+/month with daily caps. |
| Privacy | Cloud; text used for processing. |
| Limitations | No meaning-preservation audit, no transparent diff, detector-bypass claims are not guarantees. |
| Pros | Strong humanizer UX, variants. |
| Cons | “Undetectable” marketing is misleading; no accountability for changed facts. |

**Product implication:** Compete on **meaning preservation and transparency**, not bypass claims. Always show a diff and verification report.

### 2.8 QuillBot

| Area | Finding |
|---|---|
| Core features | Paraphraser (multiple modes), grammar checker, summarizer, citation generator, AI detector, humanizer, translator. |
| Workflow | Paste → mode/tone → paraphrase; compare modes. |
| Scoring | AI detector percentage; grammar issue list. |
| Deep scan | No deep forensic scan. |
| Humanization | Yes, with modes and word limits. |
| Grammar | Yes, solid consumer grammar checker. |
| Documents | Paste; some file upload in premium. |
| API | QuillBot offers a commercial API (paraphraser from ~$20/month per 100k input characters; summarizer separately) but no broad free API. Third-party scrapers are unofficial and not acceptable. |
| Pricing | Free 125-word paraphrase; Premium ~$8.33–19.95/month depending on billing. |
| Privacy | Cloud. |
| Limitations | Word caps on free tier, limited transparency, API pricing per characters. |
| Pros | Excellent UX, multiple paraphrase modes, bundled tools. |
| Cons | Consumer-oriented, not a full originality platform. |

**Product implication:** Provide six explicit editing modes and a side-by-side compare, which is the part users value most.

### 2.9 Undetectable AI

| Area | Finding |
|---|---|
| Core features | Humanizer, AI detector, multi-mode rewriting, readability, grammar. |
| Workflow | Paste → mode → humanize → check with detectors. |
| Scoring | Detector comparison; bypass claims. |
| Deep scan | Limited. |
| Humanization | Core product; multiple readability levels and tones. |
| Grammar | Included. |
| Documents | Paste, some file support. |
| API | Developer API (POST `/api/v1/humanize`), plan-based or pay-as-you-go; from ~$29/month on developer plans. |
| Pricing | Consumer from ~$5–10/month annual, 10k words; higher tiers. |
| Privacy | Cloud. |
| Limitations | Detector-bypass framing, meaning drift, word caps. |
| Pros | Mature humanizer, API, multiple levels. |
| Cons | No semantic audit; results not guaranteed. |

**Product implication:** Add a “preservation report” that flags changed numbers, entities, citations, and possible contradictions. This is a genuine gap.

### 2.10 Humbot

| Area | Finding |
|---|---|
| Core features | AI humanizer, AI chat, detector, plagiarism checker, image generation; study-oriented suite. |
| Workflow | Paste/upload → humanize → copy/download. |
| Scoring | Detector percentage. |
| Deep scan | Limited. |
| Humanization | Core; multiple modes and 50+ languages claimed. |
| Grammar | Included lightly. |
| Documents | Some document support on paid plans. |
| API | Separate API from ~$30/month for 50k words, 2,000-word input limit; free 250-word test. |
| Pricing | Consumer plans plus API volume tiers up to enterprise. |
| Privacy | Cloud. |
| Limitations | Word caps, marketing claims, no transparent verification. |
| Pros | API availability at accessible entry price. |
| Cons | Opaque quality, limited document analytics. |

### 2.11 Humanize AI

| Area | Finding |
|---|---|
| Core features | Humanizer with modes (e.g., ultra), AI detector, grammar. |
| Workflow | Paste → mode → humanize. |
| Scoring | Detector percentage. |
| Deep scan | No. |
| Humanization | Core. |
| Grammar | Included. |
| Documents | Mostly paste. |
| API | Public API referenced on pricing pages; details vary by domain/brand. |
| Pricing | Free ~1,500 words/month capped at 300 words/run; paid from ~$14/month. |
| Privacy | Cloud. |
| Limitations | Short free input cap, quality variance, opaque model. |
| Pros | Low entry cost. |
| Cons | Consumer-only depth, no originality engine. |

### 2.12 Writesonic

| Area | Finding |
|---|---|
| Core features | AI article writer, SEO tools, chatbot, AI humanizer, brand voice. |
| Workflow | Prompt → generate → humanize; template-driven. |
| Scoring | Humanizer preview; detector integrations vary. |
| Deep scan | No forensic detection. |
| Humanization | Yes, bundled. |
| Grammar | Basic. |
| Documents | Editor-based, export. |
| API | Writesonic API exists for content generation; humanizer standalone API is not clearly documented as a distinct product. |
| Pricing | Platform plans ~$79–$499/month; humanizer free trial ~200 words / 3 uses. |
| Privacy | Cloud. |
| Limitations | Expensive for humanization alone, marketing-heavy. |
| Pros | End-to-end content pipeline. |
| Cons | Overkill for editing; no detector transparency. |

### 2.13 Grammarly

| Area | Finding |
|---|---|
| Core features | Grammar, spelling, punctuation, clarity, tone, fluency, plagiarism (Premium), AI detection in some tiers, generative writing. |
| Workflow | Browser/desktop/Word extension + web editor; inline suggestions. |
| Scoring | Inline issue cards, overall writing score, tone detection; plagiarism similarity. |
| Deep scan | No forensic AI report; strong continuous editing. |
| Humanization | Generative rewriting, not detector evasion. |
| Grammar | Best-in-class consumer UX. |
| Documents | Editor, uploads, desktop integrations. |
| API | Grammarly for Developers offers OAuth-based Writing Score and text-editor SDK; commercial plans purchase word volume. Not a free public grammar API. |
| Pricing | Free tier; Pro ~$12/month annual; enterprise. |
| Privacy | Cloud; enterprise controls. |
| Limitations | API access is partner/paid; not suitable as a free dependency. |
| Pros | Polished UX, low-friction suggestions, tone awareness. |
| Cons | Closed ecosystem, cost, limited forensic originality work. |

### 2.14 LanguageTool

| Area | Finding |
|---|---|
| Core features | Grammar, spelling, punctuation, style; 30+ languages; open-source core. |
| Workflow | Web editor, browser extensions, Office/LibreOffice, HTTP API, self-hosted server. |
| Scoring | Rule-based matches with offsets, replacements, categories, and messages. |
| Deep scan | No AI/plagiarism detection; it is a proofreading engine. |
| Humanization | No. |
| Grammar | Excellent, explainable rule engine. |
| Documents | Plain text via API; editor/file UI. |
| API | Public HTTP API: POST `/v2/check`, free limits **20 requests/min, 75k chars/min, 20k chars/request**; no SLA. Premium API has higher limits. Self-hosted open-source server available (premium rules differ). |
| Pricing | Free public API; Premium from ~$6.99/month; self-host free. |
| Privacy | Public API sends text to LanguageTool; self-hosting keeps it local. |
| Limitations | Public rate limits, language quality varies, not a detector. |
| Pros | Explainable, open, integrable, real offsets. |
| Cons | Public endpoint not for high-volume production. |

**Product implication:** Use LanguageTool as the primary grammar provider with graceful local fallback; surface provider status and rate-limit errors honestly.

### 2.15 ProWritingAid

| Area | Finding |
|---|---|
| Core features | Grammar, style, readability, pacing, repetition, dialogue, structure reports; manuscript-focused. |
| Workflow | Editor/Word/Google Docs; long-form reports. |
| Scoring | Category scores and issue lists; readability metrics. |
| Deep scan | Strong style/structure reports, no AI detector core. |
| Humanization | Rewrites via integrations, not core. |
| Grammar | Yes. |
| Documents | DOCX, editor, integrations. |
| API | API v2 exists for grammar/style checking with licensed access; public self-serve developer onboarding is limited. |
| Pricing | Free limited; Premium ~$30/month, Premium Pro ~$36/month; annual discounts. |
| Privacy | Cloud/desktop hybrid. |
| Limitations | Licensing friction, no public free API. |
| Pros | Deep style analytics for long-form writing. |
| Cons | Not an originality platform, API access uncertain. |

---

## 3. Competitor comparison matrix

Legend: ● strong / native, ◐ partial, ○ absent, ? unverified/plan-dependent.

| Capability | Turnitin | Copyleaks | GPTZero | Originality | Winston | ZeroGPT | StealthWriter | QuillBot | Undetectable | Humbot | HumanizeAI | Writesonic | Grammarly | LanguageTool | ProWritingAid | **HumanText (target)** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| AI text detection | ● | ● | ● | ● | ● | ● | ◐ | ◐ | ◐ | ◐ | ◐ | ○ | ◐ | ○ | ○ | **● local neural + stylometry** |
| Sentence highlights | ● | ● | ● | ● | ● | ● | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | **● red/green/yellow** |
| Confidence/uncertainty | ◐ | ◐ | ● | ◐ | ◐ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | **● explicit bands** |
| Deep scan report | ● | ● | ● | ● | ● | ◐ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ◐ | **●** |
| Humanizer | ○ | ○ | ○ | ○ | ○ | ◐ | ● | ● | ● | ● | ● | ● | ◐ | ○ | ○ | **● local + optional LLM** |
| Multiple rewrite modes | ○ | ○ | ○ | ○ | ○ | ◐ | ● | ● | ● | ● | ● | ◐ | ◐ | ○ | ○ | **● 6 modes** |
| Meaning-preservation audit | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | **● differentiator** |
| Plagiarism | ● | ● | ○ | ● | ● | ◐ | ○ | ○ | ○ | ◐ | ○ | ○ | ● | ○ | ○ | **◐ local + Wikipedia + optional provider** |
| Grammar | ◐ | ◐ | ○ | ◐ | ◐ | ◐ | ◐ | ● | ◐ | ◐ | ◐ | ◐ | ● | ● | ● | **● LanguageTool + local rules** |
| Document upload | ● | ● | ● | ● | ● | ● | ◐ | ◐ | ◐ | ● | ◐ | ◐ | ● | ◐ | ● | **● DOCX/PDF/TXT/MD** |
| Public API | ○ | ● | ● | ● | ● | ◐ | ◐ | ● | ● | ● | ? | ◐ | ◐ | ● | ◐ | **● own REST API** |
| Local/private option | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ● | ○ | **● self-hosted** |
| Transparent methodology | ○ | ◐ | ◐ | ◐ | ◐ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ● | ◐ | **●** |
| No fake/guaranteed scores | ○ | ◐ | ◐ | ◐ | ◐ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ○ | ● | ● | **●** |
| Price | institutional | $$$ | $$ | $$ | $ | freemium | $$ | $ | $ | $$ | $ | $$$ | $ | free/$ | $$ | **free/self-hosted** |

---

## 4. Feature gap analysis

### Gaps we can close credibly

1. **Meaning-preservation verification is almost absent in humanizers.** Competitors show a rewritten paragraph, not evidence that every number, name, date, citation, and claim survived. We will show a preservation audit with a diff and warnings.
2. **Detectors hide uncertainty.** Most show a single percentage. We will show estimate, confidence, evidence quality, length caveats, and sentence-level reasons. Scores will not be forced to add to 100%.
3. **Separate reports are conflated.** AI likelihood and plagiarism are different questions. We keep them in separate panels and never combine them into a "truth score".
4. **False positives on formulaic/non-native writing.** We will explicitly warn about this and suppress strong labels for very short or low-evidence text.
5. **Plagiarism claims are opaque.** We will list exactly which sources were checked, how many, and which provider was used—or say "local corpus + Wikipedia only".
6. **Editing and analysis are split across tools.** We unify detection, grammar, originality, revision, and export in one editor.

### Gaps we cannot close without paid infrastructure

- Scanning the whole web or proprietary academic databases (Turnitin/Copyleaks-scale indexes). Requires licensed index access.
- Reproducing commercial detector models. Not possible; we integrate them only if the user supplies keys.
- Detector-bypass guarantees. We refuse to promise them.
- Full multilingual neural detection. The bundled model is English; stylometry works cross-linguistically but is weaker.
- Enterprise SSO, team billing, and SOC 2. Out of scope for this build.

---

## 5. Technical feasibility report

| Feature | Approach | Feasibility | Cost | Honest limitation |
|---|---|---|---|---|
| AI detection | Local `Hello-SimpleAI/chatgpt-detector-roberta` + stylometric ensemble | High | Free (CPU) | English, HC3-domain bias; estimate not verdict |
| Sentence highlights | Model per-sentence scores + context prior + evidence gating | High | Free | Short sentences are inherently uncertain |
| Human writing signals | Independent marker score (contractions, first person, burstiness, irregular punctuation, etc.) | High | Free | Not the inverse of AI score |
| Deep scan | Full-document feature extraction, paragraph/sentence report, top signals | High | Free | No forensic authorship proof |
| Humanization | Deterministic meaning-preserving editorial engine; optional LLM adapter | High | Free / LLM cost | Local engine is conservative; LLM requires key and verification |
| Semantic preservation | TF-IDF/embedding cosine, entity/number/date/citation checks, negation contradiction, diff | High | Free (MiniLM optional) | Cosine is a proxy, not entailment |
| Plagiarism | Local reference corpus + Wikipedia MediaWiki API; optional SerpAPI/Google CSE; optional Copyleaks/Winston | High for local/Wikipedia; medium for web | Free for core; paid for scale | Not the entire internet |
| Grammar | LanguageTool public/self-hosted API + local rules | High | Free (rate-limited) | 20 req/min public limit |
| Document upload | python-docx, pypdf, text validation | High | Free | Scanned PDFs need OCR (not included) |
| Export | TXT/MD/DOCX/PDF/JSON | High | Free | PDF font coverage for non-Latin needs a font pack |
| Auth/history | SQLite + PBKDF2 + HttpOnly sessions | High | Free | Single-node; migrate to Postgres for scale |
| External detector adapters | Copyleaks/GPTZero/Originality/Winston clients | Medium | Paid keys | Cannot test without credentials; explicit unavailable state |

**Performance targets:** 2,000 words → analysis under ~8s on CPU with the neural model loaded (model load is one-time), grammar under ~4s, humanize under ~2s, local plagiarism under ~2s, Wikipedia check under ~15s. Deep Scan may take longer.

**Model licensing:** The detector model card and HC3 repository should be reviewed before commercial deployment; HC3 is released for research. MiniLM is Apache-2.0. LanguageTool core is LGPL-2.1+; the public API has usage limits. This build is intended as a self-hosted product/reference implementation; verify model and data licences for commercial use.

---

## 6. Recommended stack (and why)

| Layer | Choice | Why |
|---|---|---|
| Frontend | **Vanilla ES modules + hand-built CSS design system** | Node.js is not installed in the target environment. A zero-build SPA keeps the app runnable with one command, avoids a toolchain supply chain, and still supports a premium responsive UI. React/Next can be added later without changing the API. |
| Backend | **Python 3.11 + FastAPI + Uvicorn** | Already available, async, typed request validation, automatic OpenAPI docs, easy static hosting. |
| Detection | **PyTorch + Transformers RoBERTa (optional) + original stylometry** | Real local inference, no per-call cost, CPU-capable; graceful fallback when models are absent. |
| Semantics | **TF-IDF cosine + optional MiniLM embeddings** | Works offline; embeddings improve paraphrase detection when the model is cached. |
| Grammar | **LanguageTool HTTP API + original local rule engine** | Real, explainable offsets; offline fallback; no fabricated corrections. |
| Database | **SQLite (WAL)** | Zero-ops, transactional, sufficient for a single-node product; schema is Postgres-compatible. |
| Documents | **python-docx, pypdf, reportlab** | Mature, pure-Python-friendly extraction and export. |
| Plagiarism | **Local corpus + MediaWiki API + optional search/detector providers** | Real source checks with verifiable provenance; paid scale is optional. |
| Auth | **PBKDF2-HMAC-SHA256 + HttpOnly session cookies + CSRF header** | No external identity dependency; secure defaults. |
| Deployment | **Docker + docker-compose, env vars** | Reproducible; secrets never in code. |

**Why not other choices?**
- Next.js would be attractive for a hosted SaaS, but the environment has no Node runtime. Shipping a broken build pipeline would violate the “working application” requirement.
- PostgreSQL/Redis are unnecessary for single-node persistence and synchronous workloads; the schema and service layer are written so they can be swapped in. Redis can be added for queued plagiarism scans.
- spaCy/NLTK are not required: the sentence/paragraph tokenizer, readability, and features are implemented explicitly and tested. Adding them would increase install weight without changing the core results.
- A local LLM would be the ideal humanizer, but CPU inference would be too slow/heavy for this environment; an OpenAI-compatible adapter is provided for users who have one.

---

## 7. Risk & limitation assessment

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| False positives on human text | Medium | High (academic/HR harm) | Confidence bands, evidence gating, explicit disclaimers, never call a result a verdict, allow human review |
| False negatives on modern LLM text | High | Medium | Report uncertainty; optional external providers; do not claim comprehensive detection |
| Detector model domain bias (HC3) | High | Medium | Combine with stylometry; label model; do not advertise accuracy; allow provider override |
| Short text instability | High | Medium | Require minimum length for strong labels; show insufficient evidence |
| Humanizer changes meaning | Medium | High | Protected spans, safe rule set, preservation audit, diff, per-sentence review, optional LLM verification |
| Plagiarism false confidence | Medium | High | List checked sources, separate report, local corpus transparency, optional paid index adapter |
| Public LanguageTool rate limits | Medium | Low | Cache, timeout, local fallback, clear status; self-host docs |
| Model download failure | Medium | Low | Stylometric fallback; app starts without models |
| API key leakage | Low | High | Server-side env only, never expose keys; no keys in frontend/DB |
| Prompt injection via user text to LLM | Medium | Medium | Treat text as data; fixed system prompt; output validation; no tool access |
| Large file DoS | Medium | Medium | Size/chars limits, MIME checks, timeouts, rate limits |
| SQLite write contention | Low | Low | WAL, short transactions; Postgres path documented |
| Licensing of models/data | Medium | High | Document licences; require review before commercial launch |
| Privacy of uploaded documents | Medium | High | User-controlled deletion, retention settings, no training on user data, self-host option |

---

## 8. Product principles derived from the research

1. **Estimate, don't verdict.** Every AI score is an estimate with evidence and uncertainty.
2. **Separate questions, separate reports.** AI likelihood ≠ plagiarism ≠ writing quality ≠ authorship.
3. **Show the receipts.** Sources checked, provider used, model used, signals that fired.
4. **Preserve meaning above fluency.** Revision must not invent, delete, or alter facts.
5. **Fail visibly.** Unavailable providers say “unavailable”, not “0%” or “clean”.
6. **Keep the user in control.** Nothing overwrites the original without explicit consent; every change is reviewable and reversible.
7. **Privacy by default.** Documents are not stored unless saved; no training on user text; deletion is real.
8. **No bypass promises.** We improve writing; we do not guarantee detector outcomes.
