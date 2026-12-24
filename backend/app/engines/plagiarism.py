"""Dedicated originality engine.

What is actually checked is always reported:
- the user's local reference library (documents they explicitly add),
- live Wikipedia articles found through the public MediaWiki API,
- optionally a configured web-search API (SerpAPI / Google Programmable Search).

We do not claim to scan the entire internet, and we never invent sources.
"""
from __future__ import annotations

import re
import time
from collections import Counter, defaultdict
from typing import Any
from urllib.parse import quote_plus

import httpx

from ..config import settings
from .text_utils import (
    CITATION_RE,
    QUOTE_RE,
    containment,
    cosine_sparse,
    jaccard,
    normalize_for_match,
    sentence_similarity,
    sentence_spans,
    shingles,
    tfidf_vectors,
    tokens_for_match,
    word_count,
    words,
)

WIKI_API = "https://{lang}.wikipedia.org/w/api.php"
WIKI_LANG = {
    "en": "en", "english": "en", "es": "es", "spanish": "es", "fr": "fr", "french": "fr",
    "de": "de", "german": "de", "it": "it", "italian": "it", "pt": "pt", "portuguese": "pt",
    "nl": "nl", "dutch": "nl", "pl": "pl", "polish": "pl", "ru": "ru", "russian": "ru",
    "ar": "ar", "arabic": "ar", "hi": "hi", "hindi": "hi", "ja": "ja", "japanese": "ja",
    "ko": "ko", "korean": "ko", "zh": "zh", "chinese": "zh",
}
WIKI_CACHE: dict[str, tuple[float, Any]] = {}
WIKI_TTL = 60 * 30

USER_AGENT = "HumanText/1.0 (self-hosted writing intelligence; originality check)"


def _cache_get(key: str) -> Any | None:
    item = WIKI_CACHE.get(key)
    if not item:
        return None
    ts, value = item
    if time.time() - ts > WIKI_TTL:
        WIKI_CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: Any) -> None:
    if len(WIKI_CACHE) > 200:
        WIKI_CACHE.clear()
    WIKI_CACHE[key] = (time.time(), value)


def _query_candidates(sentences: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    candidates = []
    for sent in sentences:
        text = sent["text"]
        n = len(words(text))
        if n < 7 or n > 45:
            continue
        if QUOTE_RE.search(text):
            continue
        toks = [t for t in tokens_for_match(text) if len(t) > 4]
        if len(toks) < 4:
            continue
        # Favor specific sentences: more long/content words and numbers/entities.
        specificity = len(set(toks)) + 2 * len(re.findall(r"\b\d[\d,.]*\b", text)) + sum(1 for w in words(text) if w[:1].isupper())
        candidates.append((specificity, sent))
    candidates.sort(key=lambda x: -x[0])
    return [c[1] for c in candidates[:limit]]


def _short_query(text: str) -> str:
    toks = [t for t in re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9'’\-]+", text) if len(t) > 3]
    if len(toks) < 4:
        toks = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ0-9'’\-]+", text)
    chunk = " ".join(toks[:12])
    return chunk[:160]


def _wiki_search(query: str, lang: str, limit: int = 2) -> list[dict[str, Any]]:
    key = f"search:{lang}:{query}:{limit}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    params = {
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": str(limit), "format": "json", "srnamespace": "0",
    }
    with httpx.Client(timeout=settings.wiki_timeout, headers={"User-Agent": USER_AGENT}) as client:
        res = client.get(WIKI_API.format(lang=lang), params=params)
        res.raise_for_status()
        data = res.json()
    results = []
    for item in data.get("query", {}).get("search", []) or []:
        title = item.get("title", "")
        if title:
            results.append({
                "title": title,
                "url": f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}",
                "snippet": re.sub(r"<[^>]+>", "", item.get("snippet", "")),
            })
    _cache_set(key, results)
    return results


def _wiki_extract(titles: list[str], lang: str) -> dict[str, str]:
    if not titles:
        return {}
    key = f"extract:{lang}:{'|'.join(sorted(titles))}"
    cached = _cache_get(key)
    if cached is not None:
        return cached
    params = {
        "action": "query", "prop": "extracts", "explaintext": "1",
        "exintro": "0", "redirects": "1", "format": "json",
        "titles": "|".join(titles[:8]),
    }
    with httpx.Client(timeout=settings.wiki_timeout, headers={"User-Agent": USER_AGENT}) as client:
        res = client.get(WIKI_API.format(lang=lang), params=params)
        res.raise_for_status()
        data = res.json()
    out = {}
    for page in (data.get("query", {}).get("pages", {}) or {}).values():
        title = page.get("title")
        text = page.get("extract")
        if title and text:
            out[title] = text
    _cache_set(key, out)
    return out


def _web_search(query: str, limit: int = 5) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    provider = settings.search_provider
    if provider == "serpapi" and settings.serpapi_key:
        try:
            with httpx.Client(timeout=15) as client:
                res = client.get(
                    "https://serpapi.com/search.json",
                    params={"engine": "google", "q": query, "num": limit, "api_key": settings.serpapi_key},
                )
                res.raise_for_status()
                data = res.json()
            results = [
                {"title": r.get("title", ""), "url": r.get("link", ""), "snippet": r.get("snippet", "")}
                for r in data.get("organic_results", [])[:limit]
            ]
            return results, {"name": "serpapi", "status": "ok"}
        except Exception as exc:
            return [], {"name": "serpapi", "status": "unavailable", "message": str(exc)[:200]}
    if provider == "google_cse" and settings.google_cse_key and settings.google_cse_id:
        try:
            with httpx.Client(timeout=15) as client:
                res = client.get(
                    "https://www.googleapis.com/customsearch/v1",
                    params={"key": settings.google_cse_key, "cx": settings.google_cse_id, "q": query, "num": limit},
                )
                res.raise_for_status()
                data = res.json()
            results = [
                {"title": r.get("title", ""), "url": r.get("link", ""), "snippet": r.get("snippet", "")}
                for r in data.get("items", [])[:limit]
            ]
            return results, {"name": "google_cse", "status": "ok"}
        except Exception as exc:
            return [], {"name": "google_cse", "status": "unavailable", "message": str(exc)[:200]}
    return [], {"name": provider or "none", "status": "not_configured"}


def _source_sentences_from_text(text: str, title: str, url: str | None, provider: str) -> list[dict[str, Any]]:
    out = []
    for sent in sentence_spans(text):
        t = sent["text"].strip()
        if len(words(t)) < 5:
            continue
        out.append({
            "text": t,
            "title": title,
            "url": url,
            "provider": provider,
        })
        if len(out) >= 250:
            break
    return out


def _is_cited(sentence: str, full_text: str, start: int, end: int) -> tuple[bool, str]:
    if QUOTE_RE.search(sentence):
        return True, "The passage contains a quotation."
    if CITATION_RE.search(sentence):
        return True, "A citation marker appears in the passage."
    window = full_text[max(0, start - 220):min(len(full_text), end + 220)]
    if CITATION_RE.search(window) or re.search(r"\b(?:source|according to|retrieved from|available at)\b", window, re.IGNORECASE):
        return True, "A citation or source reference appears near the passage."
    return False, "No citation or quotation marker was detected."


def _find_matches(
    sentences: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    full_text: str,
) -> tuple[list[dict[str, Any]], int]:
    """Return one best match per sentence and the number of weak candidates skipped."""
    if not sources:
        return [], 0
    all_texts = [s["text"] for s in sentences] + [s["text"] for s in sources]
    vecs = tfidf_vectors(all_texts)
    input_vecs = vecs[:len(sentences)]
    source_vecs = vecs[len(sentences):]

    inverted: dict[str, set[int]] = defaultdict(set)
    for idx, source in enumerate(sources):
        for token in set(tokens_for_match(source["text"])):
            if len(token) > 2:
                inverted[token].add(idx)

    source_shingles = [shingles(tokens_for_match(s["text"]), 5) for s in sources]
    input_shingles = [shingles(tokens_for_match(s["text"]), 5) for s in sentences]
    matches: list[dict[str, Any]] = []
    skipped_weak = 0
    for i, sent in enumerate(sentences):
        if len(words(sent["text"])) < 5 or not input_shingles[i]:
            continue
        candidates: Counter[int] = Counter()
        for token in set(tokens_for_match(sent["text"])):
            for idx in inverted.get(token, ()):
                candidates[idx] += 1
        if not candidates:
            continue
        best = None
        for idx, overlap in candidates.most_common(14):
            src = sources[idx]
            if len(words(src["text"])) < 4:
                continue
            cos = cosine_sparse(input_vecs[i], source_vecs[idx])
            contain = containment(input_shingles[i], source_shingles[idx])
            seq = sentence_similarity(sent["text"], src["text"])
            jac = jaccard(input_shingles[i], source_shingles[idx])
            score = max(
                0.55 * cos + 0.25 * contain + 0.20 * seq,
                0.65 * contain + 0.20 * seq + 0.15 * jac,
            )
            # Prevent short, generic phrases from becoming matches.
            if len(input_shingles[i]) < 3:
                skipped_weak += 1
                continue
            if score < 0.42:
                skipped_weak += 1
                continue
            if best is None or score > best["score"]:
                best = {
                    "score": score,
                    "source": src,
                    "cosine": cos,
                    "containment": contain,
                    "sequence": seq,
                    "jaccard": jac,
                }
        if not best:
            continue
        if best["score"] >= 0.84 or (best["containment"] >= 0.88 and best["sequence"] >= 0.55):
            match_type = "exact"
        elif best["score"] >= 0.62:
            match_type = "near"
        else:
            match_type = "semantic"
        cited, citation_note = _is_cited(sent["text"], full_text, sent["start"], sent["end"])
        matches.append({
            "sentence_index": sent["index"],
            "start": sent["start"],
            "end": sent["end"],
            "text": sent["text"],
            "similarity": round(min(1.0, best["score"]), 4),
            "match_type": match_type,
            "source": {
                "title": best["source"]["title"],
                "url": best["source"].get("url"),
                "provider": best["source"]["provider"],
                "snippet": best["source"]["text"],
            },
            "cited": cited,
            "citation_note": citation_note,
            "citation_recommendation": (
                "Quotation/citation detected. Verify that the citation is complete and accurately represents the source."
                if cited else
                (f"Paraphrase this passage in your own words and cite {best['source']['title']}."
                 + (f" Source: {best['source']['url']}" if best["source"].get("url") else ""))
            ),
            "signals": {
                "cosine": round(best["cosine"], 4),
                "containment": round(best["containment"], 4),
                "sequence": round(best["sequence"], 4),
                "jaccard": round(best["jaccard"], 4),
            },
        })
    return matches, skipped_weak


def _internal_repetition(text: str) -> list[dict[str, Any]]:
    toks = tokens_for_match(text)
    grams = list(zip(*[toks[i:] for i in range(6)])) if len(toks) >= 6 else []
    counts = Counter(grams)
    out = []
    for gram, count in counts.most_common(10):
        if count < 2:
            continue
        phrase = " ".join(gram)
        out.append({"phrase": phrase, "count": count})
    return out


def check_plagiarism(
    text: str,
    references: list[dict[str, Any]] | None = None,
    use_wiki: bool = True,
    use_web: bool = False,
    language: str = "auto",
) -> dict[str, Any]:
    if not text or not text.strip():
        raise ValueError("Text is empty.")
    if len(text) > settings.max_text_chars:
        raise ValueError(f"Text exceeds the {settings.max_text_chars:,} character limit.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    sentences = sentence_spans(text)
    sources: list[dict[str, Any]] = []
    warnings: list[str] = []
    checked = {"local": 0, "wikipedia_articles": 0, "wikipedia_queries": 0, "web_results": 0}
    provider_status: list[dict[str, Any]] = []

    for ref in references or []:
        sources.extend(_source_sentences_from_text(ref.get("content", ""), ref.get("title", "Untitled reference"), ref.get("source_url"), "local"))
        checked["local"] += 1

    lang = WIKI_LANG.get((language or "auto").lower(), "en") if language not in {"auto", None, ""} else "en"
    if use_wiki and settings.enable_wiki_check:
        queries = _query_candidates(sentences, settings.wiki_max_queries)
        checked["wikipedia_queries"] = len(queries)
        titles: list[str] = []
        try:
            for sent in queries:
                for result in _wiki_search(_short_query(sent["text"]), lang, limit=2):
                    if result["title"] not in titles:
                        titles.append(result["title"])
            extracts = _wiki_extract(titles[:8], lang)
            for title, content in extracts.items():
                sources.extend(_source_sentences_from_text(content, title, f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}", "wikipedia"))
                checked["wikipedia_articles"] += 1
            provider_status.append({"name": "wikipedia", "status": "ok", "articles": len(extracts), "queries": len(queries)})
            if not queries:
                warnings.append("No suitable sentence was available for a Wikipedia query; the Wikipedia check was limited.")
        except Exception as exc:
            provider_status.append({"name": "wikipedia", "status": "unavailable", "message": str(exc)[:200]})
            warnings.append("Wikipedia could not be reached; only the local reference library was checked.")
    elif use_wiki:
        warnings.append("Wikipedia checking is disabled by configuration.")

    if use_web:
        provider = settings.search_provider
        if provider:
            queries = _query_candidates(sentences, min(3, settings.wiki_max_queries))
            try:
                for sent in queries:
                    results, status = _web_search(_short_query(sent["text"]), limit=5)
                    provider_status.append(status)
                    for r in results:
                        snippet = r.get("snippet") or ""
                        if snippet:
                            sources.append({
                                "text": snippet,
                                "title": r.get("title") or "Web result",
                                "url": r.get("url"),
                                "provider": provider,
                            })
                            checked["web_results"] += 1
            except Exception as exc:
                warnings.append(f"Web search failed: {exc}")
        else:
            warnings.append("No web-search provider is configured (SerpAPI or Google CSE). Enable one to check beyond the local library and Wikipedia.")
            provider_status.append({"name": "web_search", "status": "not_configured"})

    if not sources:
        warnings.append("No comparison sources are available. Add reference documents or enable Wikipedia to run a meaningful originality check.")

    # Deduplicate sources by exact text/provider/url.
    seen = set()
    unique_sources = []
    for src in sources:
        key = (normalize_for_match(src["text"]), src.get("url"), src["title"])
        if key in seen:
            continue
        seen.add(key)
        unique_sources.append(src)
    sources = unique_sources[:2500]

    matches, skipped_weak = _find_matches(sentences, sources, text)
    match_by_index = {m["sentence_index"]: m for m in matches}
    total_words = max(1, word_count(text))
    matched_words = sum(max(1, len(words(m["text"]))) for m in matches if m["similarity"] >= 0.45)
    matched_sentences = len([m for m in matches if m["similarity"] >= 0.45])
    similarity_pct = round(min(100.0, matched_words / total_words * 100), 1)
    if not sources:
        risk = "inconclusive"
    elif similarity_pct >= 35:
        risk = "high"
    elif similarity_pct >= 15:
        risk = "moderate"
    else:
        risk = "low"

    sentence_rows = []
    for sent in sentences:
        match = match_by_index.get(sent["index"])
        cited, _ = _is_cited(sent["text"], text, sent["start"], sent["end"])
        if match:
            status = "cited" if cited else "matched"
            similarity = match["similarity"]
        else:
            status = "cited" if cited else "original"
            similarity = 0.0
        sentence_rows.append({
            "index": sent["index"],
            "start": sent["start"],
            "end": sent["end"],
            "text": sent["text"],
            "similarity": round(similarity, 4),
            "status": status,
            "match_id": sent["index"] if match else None,
        })

    warnings.extend([
        "Only the sources listed under 'Sources checked' were compared. This is not a scan of the entire internet or proprietary academic databases.",
        "Similarity and AI-likelihood are separate reports. A low similarity score does not prove originality, and a high score is not proof of misconduct.",
    ])
    if skipped_weak:
        warnings.append(f"{skipped_weak} weak or generic candidate overlaps were ignored to reduce false positives.")
    if matches:
        uncited = [m for m in matches if not m["cited"] and m["similarity"] >= 0.6]
        if uncited:
            warnings.append(f"{len(uncited)} matched passage(s) have no nearby citation or quotation marker. Review attribution.")

    provider_status.append({"name": "local_reference_library", "status": "ok", "documents": checked["local"]})

    return {
        "kind": "plagiarism",
        "engine": "local+wiki" if checked["wikipedia_articles"] else "local",
        "sources_checked": {
            "local": checked["local"],
            "wikipedia_articles": checked["wikipedia_articles"],
            "wikipedia_queries": checked["wikipedia_queries"],
            "web_results": checked["web_results"],
            "total_source_passages": len(sources),
            "providers": provider_status,
            "note": "Not a scan of the entire internet. Commercial index access is required for that coverage.",
        },
        "overall": {
            "similarity": similarity_pct,
            "matched_sentences": matched_sentences,
            "total_sentences": len(sentences),
            "matched_words_percent": similarity_pct,
            "risk": risk,
            "checked_source_count": len(sources),
            "matched_passage_count": len(matches),
        },
        "matches": sorted(matches, key=lambda m: -m["similarity"]),
        "sentences": sentence_rows,
        "internal_repetition": _internal_repetition(text),
        "warnings": warnings,
        "methodology": [
            "Sentence segmentation with exact character offsets.",
            "5-gram shingle Jaccard/containment, TF-IDF cosine, and sequence similarity.",
            "Live Wikipedia search + article extracts through the public MediaWiki API (when enabled).",
            "Local reference-library comparison against documents you explicitly add.",
            "Quotation and citation detection reduces false misconduct flags.",
        ],
    }
