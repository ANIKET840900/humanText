# HumanText API Reference

Base URL: `http://127.0.0.1:8000/api`  
Interactive schema: `GET /api/docs` and `GET /api/openapi.json`

All responses are JSON unless a download/export endpoint returns a file. Scores are estimates; see `docs/ARCHITECTURE.md` for methodology and limits.

---

## Authentication and request rules

### Session cookie

`POST /api/auth/login`, `/register`, and `/demo` set an `ht_session` cookie:

- `HttpOnly`, `SameSite=Lax`, `Path=/`
- `Secure` when `COOKIE_SECURE=1`
- Lifetime `SESSION_DAYS` (default 7 days)

Send the cookie with every protected request (`credentials: "same-origin"` from the SPA).

### CSRF header

Every mutating request (`POST`, `PATCH`, `PUT`, `DELETE`) under `/api` must include:

```
X-Requested-With: HumanText
```

If an `Origin` header is present, its host must match the request `Host`. Otherwise the API returns `403`.

### Error shape

```json
{
  "detail": "Human-readable message.",
  "code": "VALIDATION",
  "errors": []
}
```

`errors` is present for request validation failures. Common codes:

| HTTP | Code | Meaning |
|---|---|---|
| 400 | `VALIDATION` | Business-rule validation failed. |
| 401 | `UNAUTHENTICATED` | Missing/expired session. |
| 403 | `CSRF` / `FORBIDDEN` | Missing CSRF header, cross-origin request, or permission issue. |
| 404 | `NOT_FOUND` | Record not found or not owned by the user. |
| 409 | `CONFLICT` | Duplicate email. |
| 413 | `TOO_LARGE` | Upload exceeds `MAX_UPLOAD_BYTES`. |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | Unsupported upload type. |
| 422 | `VALIDATION` | Pydantic request validation failed. |
| 429 | `RATE_LIMITED` | Sliding-window limit exceeded; includes `retry_after`. |
| 500 | `INTERNAL` | Unexpected server error. |
| 503 | `PROVIDER_UNAVAILABLE` | Configured provider failed. |

### Rate limits (per IP, per minute)

| Prefix | Limit / window |
|---|---|
| `/api/auth` | 40 / 60 s |
| `/api/analyze` | 30 / 60 s |
| `/api/humanize` | 45 / 60 s |
| `/api/grammar` | 30 / 60 s |
| `/api/plagiarism/check` | 20 / 60 s |
| `/api/export` | 60 / 60 s |
| Everything else under `/api` | 300 / 60 s |

`/api/health` is exempt. `RATE_LIMIT_ENABLED=0` disables limits.

### Common text limits

- `MAX_TEXT_CHARS` (default 200,000) for text fields.
- `MAX_UPLOAD_BYTES` (default 8 MB) and DOCX/PDF/TXT/MD uploads.
- Reference library: 100 documents per user, each ≥ 30 chars.
- `title` fields: 160 chars (200 for documents/references).

---

## Auth

### `POST /auth/register`

```json
{
  "email": "writer@example.com",
  "name": "Writer",
  "password": "at-least-8-chars"
}
```

Response `200`:

```json
{
  "user": { "id": "...", "email": "...", "name": "...", "plan": "free", "created_at": "...", "last_login_at": "..." },
  "settings": { "theme": "dark", "language": "auto", "humanizer_mode": "balanced", "save_history": true, "retention_days": 30, "use_wikipedia": true, "reduce_motion": false }
}
```

Errors: `409` duplicate email, `422` invalid email/password.

### `POST /auth/login`

```json
{ "email": "demo@humantext.local", "password": "demo1234" }
```

Same response as register. `401` for invalid credentials.

### `POST /auth/demo`

No body. Signs in the seeded demo user. `404` when `DEMO_ENABLED=0`.

### `POST /auth/logout`

Invalidates the current session and clears the cookie.

```json
{ "ok": true }
```

### `GET /auth/me`

Returns `{ "user": {...}, "settings": {...} }` or `401`.

### `PATCH /auth/profile`

```json
{ "name": "New Name", "email": "new@example.com" }
```

Both fields optional. Returns `{ "user": {...} }`. `409` if the email is already used.

### `POST /auth/password`

```json
{ "current_password": "...", "new_password": "..." }
```

Validates the current password, rejects reuse, hashes the new password, invalidates every session, and issues a fresh cookie.

```json
{ "ok": true, "message": "Password updated. Other devices were signed out." }
```

### `DELETE /auth/account`

```json
{ "password": "..." }
```

Deletes the user and all related rows (sessions, settings, analyses, documents, references, usage events). Clears the cookie.

```json
{ "ok": true, "message": "Account and all stored data were deleted." }
```

---

## Analysis

### `POST /analyze/ai`

Sentence-level AI-signal report.

```json
{
  "text": "Text to analyze.",
  "language": "auto",
  "save": true,
  "title": "Optional report title",
  "document_id": "optional saved document id"
}
```

Response `200` (abridged):

```json
{
  "kind": "ai",
  "engine": "neural+stylometric",
  "overall": {
    "ai_likelihood": 0.9218,
    "ai_percent": 92.2,
    "human_signal": 0.1125,
    "human_percent": 11.2,
    "confidence": 0.548,
    "confidence_band": "moderate",
    "classification": "ai-leaning",
    "label": "AI-leaning signals",
    "words": 50,
    "sentences": 4,
    "paragraphs": 1,
    "ai_sentences": 3,
    "human_sentences": 0,
    "uncertain_sentences": 1,
    "insufficient_sentences": 0,
    "ai_word_share": 0.74,
    "human_word_share": 0.0,
    "uncertain_word_share": 0.26,
    "sufficient_evidence": true,
    "neural_document_probability": 0.9809,
    "stylometric_document_probability": 0.7346
  },
  "sentences": [
    {
      "index": 0,
      "text": "...",
      "start": 0,
      "end": 61,
      "ai_probability": 0.84,
      "human_signal": 0.12,
      "confidence": 0.54,
      "label": "AI-associated",
      "color": "red",
      "neural_probability": 0.91,
      "features": {},
      "reasons": [],
      "suggestions": []
    }
  ],
  "document": {},
  "warnings": [],
  "model": {},
  "methodology": [],
  "analysis_id": "uuid-or-null",
  "saved": true
}
```

Notes:

- `ai_likelihood` and `human_signal` are independent; they do **not** sum to 1.
- `color` is one of `red`, `amber`, `green`, or `none`.
- Offsets are relative to the submitted text exactly as sent.
- If the neural model is disabled/absent, `engine` is `stylometric` and `neural_document_probability` is `null`; warnings explain why.
- `save` is combined with the account's `save_history` setting by `should_save`.

Errors: `422` blank/oversized text; `404` unknown `document_id`; `500` engine failure.

### `POST /analyze/deep`

Same payload as `/analyze/ai`. Returns the same overall/sentence report plus:

```json
{
  "kind": "deep",
  "report": {
    "summary": { "flagged_count": 2 },
    "paragraphs": [
      {
        "index": 0,
        "start": 0,
        "end": 310,
        "text": "...",
        "words": 59,
        "ai_probability": 0.81,
        "label": "AI-associated",
        "coherence": 0.04,
        "diversity": 0.96,
        "repetition": 0.06,
        "sentences": 4,
        "flags": []
      }
    ],
    "flagged": [],
    "repetition": {},
    "rhythm": {}
  }
}
```

---

## Humanizer

### `POST /humanize`

```json
{
  "text": "Original draft.",
  "mode": "balanced",
  "language": "auto",
  "provider": "auto",
  "save": true,
  "title": "Optional",
  "seed": 123
}
```

Modes: `light`, `balanced`, `advanced`, `academic`, `conversational`, `professional`.  
Providers: `auto`, `local`, `llm`, `openai`, `ollama`. `auto` uses OpenAI when a key is set, otherwise a ready local Ollama model, otherwise the rule-based local editorial engine.

Response highlights:

```json
{
  "kind": "humanize",
  "engine": "llm",
  "engine_label": "Local AI rewrite",
  "mode": "balanced",
  "mode_label": "Balanced editing",
  "original": "...",
  "revised": "...",
  "changes": [
    {
      "id": "c1",
      "type": "clarity",
      "original": "...",
      "revised": "...",
      "start": 0,
      "end": 40,
      "reasons": ["LLM-assisted editorial rewrite; review meaning preservation."],
      "accepted": true
    }
  ],
  "diff": [
    { "type": "equal", "text": "..." },
    { "type": "replace", "original": "...", "revised": "..." }
  ],
  "preservation": {
    "similarity": 0.68,
    "tfidf_similarity": 0.55,
    "embedding_similarity": 0.83,
    "lexical_similarity": 0.52,
    "verdict": "preserved",
    "similarity_note": "A full rewrite changes the wording, so this score is lower than a rule-based edit...",
    "numbers_preserved": true,
    "dates_preserved": true,
    "citations_preserved": true,
    "urls_preserved": true,
    "entities_preserved": true,
    "entities_missing": [],
    "entities_added": [],
    "missing_information": [],
    "missing_term_ratio": 0.07,
    "warnings": [],
    "contradictions": []
  },
  "ai_check": {
    "before": { "ai_likelihood": 0.71, "human_signal": 0.28, "label": "Likely AI", "confidence": 0.62, "sufficient_evidence": true },
    "after": { "ai_likelihood": 0.54, "human_signal": 0.44, "label": "Mixed signals", "confidence": 0.51, "sufficient_evidence": true },
    "delta": -0.17,
    "note": "Local estimate from this app's detector. Third-party detectors use different models and may disagree."
  },
  "stats": {
    "before": { "words": 62, "sentences": 3, "readability": {} },
    "after": { "words": 59, "sentences": 3, "readability": {} },
    "change_count": 3,
    "word_delta": -3
  },
  "warnings": [],
  "methodology": ["..."],
  "analysis_id": "uuid-or-null",
  "saved": true
}
```

The response never claims the output is human-authored. If a number/date/entity/citation disappears, the relevant `*_preserved` flag is `false`, `contradictions` explains why, and `verdict` becomes `review` or `changed`. `ai_check` is this app's own local estimate, not a third-party detector result.

### `POST /humanize/jobs`

Starts the same rewrite in a background worker and returns `202`:

```json
{ "id": "job-token", "status": "queued", "poll": "/api/humanize/jobs/job-token" }
```

The request body is identical to `POST /humanize`. At most two jobs may run per user. Jobs expire after one hour and are held in memory, so they are not shared across workers.

### `GET /humanize/jobs/{id}`

```json
{ "id": "job-token", "status": "running", "mode": "balanced", "result": null, "error": null }
```

`status` is `queued`, `running`, `done`, or `error`. When `done`, `result` contains the same payload as `POST /humanize`. A job belonging to another user returns `404`.

### `POST /humanize/sentence`

Regenerates one sentence for the **Try another** action.

```json
{
  "sentence": "The sentence to rewrite.",
  "context": "Optional surrounding text.",
  "mode": "balanced",
  "seed": 7
}
```

```json
{ "sentence": "Rewritten sentence.", "engine": "local", "categories": ["CLARITY"] }
```

---

## Grammar

### `POST /grammar/check`

```json
{
  "text": "Their is a problem.",
  "language": "auto",
  "save": true,
  "use_languagetool": true,
  "title": "Optional"
}
```

Response:

```json
{
  "text": "Their is a problem.",
  "issues": [
    {
      "id": "lt-0",
      "category": "CONFUSED_WORDS",
      "severity": "critical",
      "message": "Did you mean “there”?",
      "short": "Their is → There is",
      "start": 0,
      "end": 5,
      "original": "Their",
      "replacement": "There",
      "suggestions": ["There"],
      "rule": "THEIR_IS",
      "provider": "languagetool"
    }
  ],
  "stats": {
    "total": 6,
    "critical": 6,
    "warnings": 0,
    "style": 0,
    "errors_per_100_words": 12.5
  },
  "readability": { "flesch": 62.4, "label": "Plain English", "grade": 8.1 },
  "provider": { "name": "languagetool", "status": "ok" },
  "notes": [],
  "analysis_id": "uuid-or-null",
  "saved": true
}
```

Severity is `critical`, `warning`, or `style`. `provider.status` can be `ok`, `unavailable`, `disabled`, or `local`.

### `POST /grammar/apply`

Applies corrections by descending offset; overlapping or invalid spans are skipped.

```json
{
  "text": "Their is a problem.",
  "corrections": [{ "start": 0, "end": 5, "replacement": "There" }]
}
```

```json
{
  "text": "There is a problem.",
  "applied": [{ "start": 0, "end": 5, "replacement": "There" }],
  "skipped": []
}
```

---

## Originality

### `POST /plagiarism/check`

```json
{
  "text": "Text to check.",
  "language": "auto",
  "use_wiki": true,
  "use_web": false,
  "save": true,
  "title": "Optional"
}
```

Response (abridged):

```json
{
  "kind": "plagiarism",
  "similarity": 0.42,
  "coverage": {
    "reference_docs": 1,
    "wiki_articles": 0,
    "wiki_queries": 3,
    "web_results": 0,
    "sources_checked": 1,
    "total_source_passages": 4
  },
  "provider_status": [
    { "name": "wikipedia", "status": "unavailable", "message": "..." },
    { "name": "local_reference_library", "status": "ok", "docs": 1 }
  ],
  "matches": [
    {
      "sentence_index": 0,
      "start": 0,
      "end": 68,
      "text": "...",
      "similarity": 1.0,
      "match_type": "exact",
      "source": {
        "title": "Internal style guide",
        "url": null,
        "provider": "local_reference_library",
        "snippet": "..."
      },
      "cited": false,
      "citation_note": "No citation marker was found near this sentence.",
      "citation_recommendation": "..."
    }
  ],
  "sentences": [],
  "warnings": [],
  "analysis_id": "uuid-or-null",
  "saved": true
}
```

- `match_type`: `exact`, `near`, or `semantic`.
- `similarity` is a measured score against the best matching checked passage, not an estimate of "the whole internet".
- `provider_status` is the honest coverage record. A provider marked `unavailable` or `not_configured` was not counted.
- `use_web=true` requires a configured search provider; otherwise it is skipped and reported as `not_configured`.

### `GET /plagiarism/references`

```json
{
  "items": [
    {
      "id": "...",
      "title": "Internal style guide",
      "source_url": null,
      "chars": 181,
      "words": 30,
      "preview": "Our editorial team requires...",
      "created_at": "..."
    }
  ],
  "total": 1,
  "limit": 100
}
```

### `POST /plagiarism/references`

```json
{
  "title": "Internal style guide",
  "source_url": "https://example.com/style",
  "content": "At least 30 characters of reference text."
}
```

Returns `{ "item": {...} }`. `400` when the 100-document limit is reached or the URL is not http(s).

### `DELETE /plagiarism/references/{reference_id}`

Returns `{ "ok": true }` or `404`.

---

## Documents

### `GET /documents`

```json
{ "items": [ { "id": "...", "name": "Memo", "kind": "txt", "word_count": 36, "char_count": 221, "created_at": "...", "updated_at": "..." } ] }
```

### `POST /documents`

```json
{ "name": "Quarterly memo", "text": "Body text.", "kind": "txt" }
```

Returns `{ "item": {...} }` including `content`.

### `POST /documents/upload`

`multipart/form-data`:

- `file`: DOCX, PDF, TXT, or MD
- `save`: boolean form field (default `true`)

Returns:

```json
{
  "name": "field-notes.md",
  "kind": "md",
  "text": "Extracted text...",
  "chars": 311,
  "words": 47,
  "document_id": "uuid-or-null",
  "saved": true
}
```

Errors: `413` too large, `415` unsupported type, `422` empty extraction.

### `GET /documents/{document_id}`

Returns `{ "item": { ..., "content": "..." } }`.

### `PATCH /documents/{document_id}`

```json
{ "name": "New name", "text": "New body" }
```

Both optional. Returns the updated item.

### `DELETE /documents/{document_id}`

Returns `{ "ok": true }`.

### `GET /documents/{document_id}/download?format=txt|md|docx|pdf`

Returns the file with `Content-Disposition: attachment`. Default `txt`.

---

## Dashboard, history, settings, providers

### `GET /dashboard`

```json
{
  "counts": { "analyses": 5, "documents": 2, "words": 300, "references": 1 },
  "recent": [ { "id": "...", "kind": "ai", "title": "...", "summary": {}, "created_at": "..." } ],
  "activity": [ { "date": "2026-12-13", "count": 4 } ],
  "mix": [ { "kind": "ai", "label": "AI signals", "count": 1 } ]
}
```

### `GET /history?kind=all|ai|deep|humanize|grammar|plagiarism&limit=20&offset=0`

```json
{
  "items": [
    { "id": "...", "kind": "grammar", "title": "...", "preview": "...", "summary": {}, "created_at": "..." }
  ],
  "total": 5,
  "limit": 20,
  "offset": 0,
  "kind": "all"
}
```

`limit` is clamped to 1–100.

### `GET /history/{analysis_id}`

```json
{
  "id": "...",
  "kind": "humanize",
  "title": "...",
  "text": "Original input...",
  "summary": {},
  "result": {},
  "document_id": null,
  "created_at": "..."
}
```

### `DELETE /history/{analysis_id}`

Deletes one saved report. Returns `{ "ok": true }`.

### `DELETE /history`

Clears all history for the user. Returns `{ "ok": true, "deleted": 5 }`.

### `GET /settings`

```json
{
  "settings": {
    "theme": "dark",
    "language": "auto",
    "humanizer_mode": "balanced",
    "save_history": true,
    "retention_days": 30,
    "use_wikipedia": true,
    "reduce_motion": false
  },
  "options": {
    "themes": ["dark", "light", "system"],
    "retention_days": { "min": 0, "max": 365, "note": "0 keeps history indefinitely until you delete it." },
    "humanizer_modes": [ { "id": "balanced", "label": "Balanced editing", "description": "..." } ]
  }
}
```

### `PATCH /settings`

Any subset of:

```json
{
  "theme": "light",
  "language": "en",
  "humanizer_mode": "academic",
  "save_history": false,
  "retention_days": 14,
  "use_wikipedia": false,
  "reduce_motion": true,
  "purge_now": true
}
```

Returns `{ "settings": {...}, "purged": 0 }`. `purge_now` deletes reports older than `retention_days` (0 = no purge).

### `GET /providers`

Returns the honest provider list:

```json
{
  "providers": [
    {
      "id": "neural_detector",
      "name": "Local neural AI detector",
      "status": "unloaded",
      "configured": true,
      "detail": "Hello-SimpleAI/chatgpt-detector-roberta...",
      "requires_key": false,
      "local": true
    },
    {
      "id": "gptzero",
      "name": "GPTZero",
      "status": "not_configured",
      "configured": false,
      "detail": "Requires GPTZERO_API_KEY. No score is shown until a real response is returned.",
      "requires_key": true,
      "local": false
    }
  ],
  "generated_at": "...",
  "note": "A provider shown as not_configured was not queried. Unavailable providers are never simulated."
}
```

Statuses observed: `unloaded`, `loading`, `ready`, `unavailable`, `disabled`, `configured`, `not_configured`.

### `GET /usage?days=30`

```json
{
  "window_days": 30,
  "total_calls": 8,
  "by_provider": [
    { "provider": "humanizer:local", "action": "balanced", "calls": 2, "units": 124 },
    { "provider": "stylometric", "action": "deep", "calls": 2, "units": 118 }
  ]
}
```

Units are words for analysis/humanization and characters for grammar/plagiarism where recorded.

### `GET /meta`

Public. Returns app name/version, limits, humanizer modes, languages, document/report formats, history kinds, demo status, and the disclaimer.

### `GET /health`

Public. **Not rate-limited.**

```json
{
  "status": "ok",
  "version": "1.0.0",
  "time": "2026-12-13T00:04:27+00:00",
  "database": "ok",
  "demo_enabled": true,
  "models": { "detector": "unloaded", "embeddings": "unloaded" }
}
```

`status` becomes `degraded` if the database check fails.

---

## Exports

### `POST /export/report`

```json
{
  "kind": "ai",
  "title": "HumanText AI-signal report",
  "result": { "...": "the exact result object to render" },
  "format": "pdf"
}
```

- `kind`: `ai`, `deep`, `humanize`, `grammar`, or `plagiarism`.
- `format`: `json` (`application/json`), `md` (`text/markdown`), `pdf` (`application/pdf`).
- `result` must be the real report object; the server renders it, it does not synthesize data.

Returns the file with `Content-Disposition: attachment`.

### `POST /export/document`

```json
{
  "text": "Body text.",
  "title": "Document name",
  "format": "docx"
}
```

`format`: `txt`, `md`, `docx`, `pdf`. Returns the file.

---

## Notes for integrators

1. Always send the exact text whose offsets you want back. The engines do not trim the submitted string; offsets refer to the full input.
2. Treat `provider_status`, `provider`, `engine`, `model`, and `warnings` as part of the result. They explain what was actually computed.
3. Never parse or present a low similarity/AI score as proof of innocence or authorship.
4. Reports saved to history include the original input text and the exact result object. Respect user deletion and retention controls.
5. Use `GET /api/docs` for the machine-readable schema; this document is the human companion.
