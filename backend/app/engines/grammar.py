"""Grammar, spelling, punctuation, and style checking.

Primary provider: LanguageTool (public or self-hosted). Fallback: an original,
explainable English rule engine. The UI always shows which provider ran.
"""
from __future__ import annotations

import re
from typing import Any

import httpx

from ..config import settings
from . import lexicon
from .text_utils import readability, sentence_spans, split_sentences, words

SEVERITY_ORDER = {"critical": 0, "warning": 1, "style": 2}


def _case_like(source: str, target: str) -> str:
    if source.isupper() and len(source) > 1:
        return target.upper()
    if source[:1].isupper():
        return target[:1].upper() + target[1:]
    return target


def _add(
    issues: list[dict[str, Any]],
    text: str,
    start: int,
    end: int,
    replacement: str | None,
    category: str,
    severity: str,
    message: str,
    rule_id: str,
    source: str = "local",
    suggestions: list[str] | None = None,
) -> None:
    if start < 0 or end > len(text) or end <= start:
        return
    original = text[start:end]
    if replacement is not None and replacement == original:
        return
    issues.append(
        {
            "id": f"{rule_id}:{start}:{end}",
            "start": start,
            "end": end,
            "original": original,
            "replacement": replacement,
            "suggestions": suggestions if suggestions is not None else ([replacement] if replacement is not None else []),
            "category": category,
            "severity": severity,
            "message": message,
            "rule_id": rule_id,
            "source": source,
        }
    )


def _regex_rule(
    issues: list[dict[str, Any]],
    text: str,
    pattern: str,
    repl: str | callable,
    category: str,
    severity: str,
    message: str,
    rule_id: str,
    flags: int = 0,
    group: int = 0,
) -> None:
    for m in re.finditer(pattern, text, flags):
        start, end = m.start(group), m.end(group)
        original = text[start:end]
        if callable(repl):
            replacement = repl(m, original)
        else:
            replacement = m.expand(repl)
            if group:
                # For group matches, rebuild a targeted replacement only.
                replacement = re.sub(pattern, repl, original, count=1, flags=flags)
        if replacement is None:
            continue
        _add(issues, text, start, end, replacement, category, severity, message, rule_id)


def _english_local_rules(text: str) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []

    # Whitespace and punctuation spacing.
    _regex_rule(issues, text, r"[ \t]{2,}", " ", "TYPOGRAPHY", "warning",
                "Multiple spaces found.", "LOCAL_DOUBLE_SPACE")
    _regex_rule(issues, text, r"[ \t]+([,.;:!?])", r"\1", "TYPOGRAPHY", "warning",
                "Remove the space before punctuation.", "LOCAL_SPACE_BEFORE_PUNCT")
    _regex_rule(issues, text, r"([,;:])(?=[A-Za-z])", r"\1 ", "TYPOGRAPHY", "warning",
                "Add a space after punctuation.", "LOCAL_MISSING_SPACE")
    _regex_rule(issues, text, r"\.{4,}", "...", "TYPOGRAPHY", "style",
                "Use a standard ellipsis.", "LOCAL_ELLIPSIS")
    _regex_rule(issues, text, r"\s+([)])", r"\1", "TYPOGRAPHY", "warning",
                "Remove the space before the closing parenthesis.", "LOCAL_PAREN_SPACE")

    # Repeated words.
    for m in re.finditer(r"\b([A-Za-z][A-Za-z'’\-]*)\s+\1\b", text, re.IGNORECASE):
        word = m.group(1)
        if word.lower() in {"had", "that"}:
            continue
        _add(issues, text, m.start(), m.end(), word, "GRAMMAR", "warning",
             f"Repeated word: '{word}'.", "LOCAL_REPEATED_WORD")

    # Misspellings and common confusions.
    for wrong, right in lexicon.MISSPELLINGS.items():
        for m in re.finditer(rf"\b{re.escape(wrong)}\b", text, re.IGNORECASE):
            replacement = _case_like(m.group(0), right)
            _add(issues, text, m.start(), m.end(), replacement, "SPELLING", "critical",
                 f"Possible misspelling: '{m.group(0)}' → '{replacement}'.", "LOCAL_SPELLING")
        if wrong == "thats":
            break

    phrase_rules = [
        (r"\b(could|should|would|might|must)\s+of\b", r"\1 have", "GRAMMAR", "critical",
         "Use 'have', not 'of', after a modal verb.", "LOCAL_MODAL_OF"),
        (r"\balot\b", "a lot", "SPELLING", "critical", "'A lot' is two words.", "LOCAL_ALOT"),
        (r"\birregardless\b", "regardless", "STYLE", "warning", "Use 'regardless'.", "LOCAL_IRREGARDLESS"),
        (r"\bmore\s+better\b", "better", "GRAMMAR", "critical", "Avoid double comparatives.", "LOCAL_DOUBLE_COMPARATIVE"),
        (r"\bmost\s+best\b", "best", "GRAMMAR", "critical", "Avoid double superlatives.", "LOCAL_DOUBLE_SUPERLATIVE"),
        (r"\bmore\s+easier\b", "easier", "GRAMMAR", "critical", "Avoid double comparatives.", "LOCAL_DOUBLE_COMPARATIVE"),
        (r"\bmore\s+worse\b", "worse", "GRAMMAR", "critical", "Avoid double comparatives.", "LOCAL_DOUBLE_COMPARATIVE"),
        (r"\bbetween\s+you\s+and\s+I\b", "between you and me", "GRAMMAR", "critical",
         "Use the object pronoun after 'between'.", "LOCAL_BETWEEN_YOU_AND_I"),
        (r"\bamount\s+of\s+(people|users|students|items|things)\b", r"number of \1", "GRAMMAR", "warning",
         "Use 'number of' with countable nouns.", "LOCAL_AMOUNT_COUNTABLE"),
        (r"\bless\s+(people|users|students|items|things|words|errors)\b", r"fewer \1", "GRAMMAR", "warning",
         "Use 'fewer' with countable nouns.", "LOCAL_LESS_COUNTABLE"),
        (r"\bdiscuss\s+about\b", "discuss", "GRAMMAR", "warning", "'Discuss' does not take 'about'.", "LOCAL_PREPOSITION"),
        (r"\bexplain\s+about\b", "explain", "GRAMMAR", "warning", "'Explain' does not take 'about' here.", "LOCAL_PREPOSITION"),
        (r"\bmarried\s+with\b", "married to", "GRAMMAR", "warning", "Use 'married to'.", "LOCAL_PREPOSITION"),
        (r"\bdepend\s+of\b", "depend on", "GRAMMAR", "warning", "Use 'depend on'.", "LOCAL_PREPOSITION"),
        (r"\binterested\s+about\b", "interested in", "GRAMMAR", "warning", "Use 'interested in'.", "LOCAL_PREPOSITION"),
        (r"\bcapable\s+to\b", "capable of", "GRAMMAR", "warning", "Use 'capable of'.", "LOCAL_PREPOSITION"),
        (r"\bin\s+regards\s+to\b", "regarding", "STYLE", "style", "Prefer 'regarding'.", "LOCAL_WORDINESS"),
        (r"\btry\s+and\b", "try to", "STYLE", "style", "Prefer 'try to'.", "LOCAL_TRY_AND"),
        (r"\bdifferent\s+than\b", "different from", "STYLE", "style", "Prefer 'different from'.", "LOCAL_DIFFERENT_FROM"),
        (r"\bwhether\s+or\s+not\b", "whether", "STYLE", "style", "Prefer 'whether'.", "LOCAL_WHETHER"),
        (r"\balright\b", "all right", "STYLE", "style", "Prefer 'all right' in formal prose.", "LOCAL_ALRIGHT"),
        (r"\banyways\b", "anyway", "STYLE", "style", "Use 'anyway'.", "LOCAL_ANYWAYS"),
        (r"\bmore\s+then\b", "more than", "GRAMMAR", "critical", "Use 'than' for comparison.", "LOCAL_THEN_THAN"),
        (r"\bless\s+then\b", "less than", "GRAMMAR", "critical", "Use 'than' for comparison.", "LOCAL_THEN_THAN"),
        (r"\bbetter\s+then\b", "better than", "GRAMMAR", "critical", "Use 'than' for comparison.", "LOCAL_THEN_THAN"),
        (r"\brather\s+then\b", "rather than", "GRAMMAR", "critical", "Use 'than' for comparison.", "LOCAL_THEN_THAN"),
        (r"\bother\s+then\b", "other than", "GRAMMAR", "critical", "Use 'than' for comparison.", "LOCAL_THEN_THAN"),
        (r"\b(has|have|had)\s+lead\b", r"\1 led", "GRAMMAR", "warning", "The past participle is 'led'.", "LOCAL_LEAD_LED"),
        (r"\b(to|don't|doesn't|didn't|will|would|might)\s+loose\b", r"\1 lose", "GRAMMAR", "warning",
         "Use 'lose' for the verb.", "LOCAL_LOOSE_LOSE"),
        (r"\bcould\s+care\s+less\b", "couldn't care less", "STYLE", "warning",
         "The standard idiom is 'couldn't care less'.", "LOCAL_IDIOM"),
    ]
    for pattern, repl, category, severity, message, rule_id in phrase_rules:
        _regex_rule(issues, text, pattern, repl, category, severity, message, rule_id, flags=re.IGNORECASE)

    # A / an.
    for m in re.finditer(r"\b(a|an)\s+([A-Za-z][A-Za-z'’\-]*)", text, re.IGNORECASE):
        article, word = m.group(1), m.group(2)
        lower = word.lower()
        vowel_sound = lower[0] in "aeiou"
        if lower.startswith(("uni", "use", "usu", "eu", "one", "once", "ubiq")):
            vowel_sound = False
        if lower.startswith(("hour", "honest", "honor", "heir")):
            vowel_sound = True
        expected = "an" if vowel_sound else "a"
        if article.lower() != expected:
            replacement = _case_like(article, expected)
            _add(issues, text, m.start(1), m.end(1), replacement, "GRAMMAR", "warning",
                 f"Use '{replacement}' before '{word}'.", "LOCAL_A_AN")

    # Standalone lowercase i and common contractions.
    for m in re.finditer(r"(?<![\w'])i(?![\w'])", text):
        _add(issues, text, m.start(), m.end(), "I", "GRAMMAR", "critical",
             "The pronoun 'I' is capitalized.", "LOCAL_LOWERCASE_I")
    for m in re.finditer(r"\b(im|ive|i'm|i've)\b", text):
        if m.group(0).islower():
            replacement = {"im": "I'm", "ive": "I've", "i'm": "I'm", "i've": "I've"}[m.group(0)]
            _add(issues, text, m.start(), m.end(), replacement, "GRAMMAR", "critical",
                 "Capitalize the pronoun 'I'.", "LOCAL_LOWERCASE_I")

    # Sentence-initial capitalization.
    for sent in sentence_spans(text):
        content = sent["text"]
        lead = len(content) - len(content.lstrip(" \t\"'“”‘’([-•*"))
        pos = sent["start"] + lead
        m = re.match(r"[a-z][a-z'’\-]*", text[pos:])
        if m:
            token = m.group(0)
            if token not in lexicon.PROTECTED_TERMS and not re.match(r"^(e\.g|i\.e|etc)$", token):
                _add(issues, text, pos, pos + len(token), token[:1].upper() + token[1:],
                     "GRAMMAR", "warning", "Capitalize the first word of the sentence.", "LOCAL_CAPITALIZE")

    # Subject-verb agreement for simple pronoun + base verb.
    for m in re.finditer(r"\b(he|she|it)\s+([a-z]+)\b", text, re.IGNORECASE):
        pronoun, verb = m.group(1), m.group(2)
        lower = verb.lower()
        if lower in lexicon.IRREGULAR_VERBS:
            replacement = _case_like(verb, lexicon.IRREGULAR_VERBS[lower])
            _add(issues, text, m.start(2), m.end(2), replacement, "GRAMMAR", "critical",
                 f"Subject-verb agreement: '{pronoun}' takes '{replacement}'.", "LOCAL_SVA")
    for m in re.finditer(r"\b(he|she|it)\s+(don't|doesn't|do|does)\b", text, re.IGNORECASE):
        pronoun, verb = m.group(1), m.group(2)
        if verb.lower() in {"don't", "do"}:
            _add(issues, text, m.start(2), m.end(2), "doesn't" if "'" in verb else "does",
                 "GRAMMAR", "critical", f"'{pronoun}' takes a third-person singular verb.", "LOCAL_SVA")
    for m in re.finditer(r"\b(they|we|you)\s+was\b", text, re.IGNORECASE):
        _add(issues, text, m.start(), m.end(), f"{m.group(1)} were", "GRAMMAR", "critical",
             "Use 'were' with a plural subject.", "LOCAL_SVA")
    for m in re.finditer(r"\bI\s+were\b", text):
        prefix = text[max(0, m.start() - 8):m.start()].lower()
        if not prefix.strip().endswith("if"):
            _add(issues, text, m.start(), m.end(), "I was", "GRAMMAR", "critical",
                 "Use 'I was' for the indicative.", "LOCAL_SVA")
    for m in re.finditer(r"\b(there|their|they're)\s+(is|are|was|were)\b", text, re.IGNORECASE):
        if m.group(1).lower() == "their":
            _add(issues, text, m.start(1), m.end(1), _case_like(m.group(1), "there"),
                 "GRAMMAR", "critical", "Use 'there is/are' for existence.", "LOCAL_THERE_THEIR")
    for m in re.finditer(r"\b(there|they're)\s+own\b", text, re.IGNORECASE):
        _add(issues, text, m.start(1), m.end(1), _case_like(m.group(1), "their"),
             "GRAMMAR", "critical", "Possessive 'their' is needed here.", "LOCAL_THERE_THEIR")
    for m in re.finditer(r"\byour\s+(welcome|right|wrong|going|coming|doing|the)\b", text, re.IGNORECASE):
        _add(issues, text, m.start(), m.start() + 4, _case_like("your", "you're"),
             "GRAMMAR", "warning", "Use 'you're' (you are) here.", "LOCAL_YOUR_YOURE")

    # Wordiness / style.
    for phrase, replacement in lexicon.REDUNDANT_MAP.items():
        for m in re.finditer(rf"\b{re.escape(phrase)}\b", text, re.IGNORECASE):
            rep = _case_like(m.group(0), replacement)
            _add(issues, text, m.start(), m.end(), rep, "STYLE", "style",
                 f"Consider '{rep}' for concision.", "LOCAL_WORDINESS")

    # Long sentences and readability flags (no automatic replacement).
    for sent in sentence_spans(text):
        n = len(words(sent["text"]))
        if n > 38:
            _add(issues, text, sent["start"], sent["end"], None, "STYLE", "style",
                 f"This sentence has {n} words. Consider splitting it.", "LOCAL_LONG_SENTENCE")
        if sent["text"].count(",") >= 5 and n > 25:
            _add(issues, text, sent["start"], sent["end"], None, "STYLE", "style",
                 "Heavy comma stacking can reduce clarity.", "LOCAL_COMMA_HEAVY")

    # Repeated transition openers across the document.
    transitions = re.findall(r"(?im)^\s*(however|moreover|furthermore|additionally|therefore|thus|consequently)\b", text)
    if len(transitions) >= 3:
        counts = {}
        for t in transitions:
            counts[t.lower()] = counts.get(t.lower(), 0) + 1
        for word, count in counts.items():
            if count >= 3:
                for m in re.finditer(rf"(?im)^\s*({re.escape(word)})\b", text):
                    _add(issues, text, m.start(1), m.end(1), None, "STYLE", "style",
                         f"'{word.title()}' opens {count} sentences; vary the transition.", "LOCAL_TRANSITION_REPEAT")
                break

    return issues


def _utf16_to_index(text: str, units: int) -> int:
    """LanguageTool uses UTF-16 offsets; convert to Python code-point offsets."""
    count = 0
    for idx, ch in enumerate(text):
        if count >= units:
            return idx
        count += 2 if ord(ch) > 0xFFFF else 1
    return len(text)


def _index_to_utf16(text: str, index: int) -> int:
    return len(text[:index].encode("utf-16-le")) // 2


def _language_code(language: str | None) -> str:
    if not language or language == "auto":
        return "auto"
    mapping = {
        "en": "en-US", "english": "en-US", "en-us": "en-US", "en-gb": "en-GB",
        "es": "es", "spanish": "es", "fr": "fr", "french": "fr", "de": "de",
        "german": "de", "pt": "pt-PT", "it": "it", "italian": "it", "nl": "nl",
        "dutch": "nl", "pl": "pl", "ru": "ru", "uk": "uk", "tr": "tr", "ar": "ar",
        "hi": "hi", "ja": "ja-JP", "ko": "ko", "zh": "zh-CN", "id": "id",
    }
    return mapping.get(language.lower(), language)


def _languagetool_check(text: str, language: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not settings.enable_languagetool:
        return [], {"name": "languagetool", "status": "disabled", "message": "Disabled by configuration."}
    headers = {}
    if settings.languagetool_api_key:
        headers["Authorization"] = f"Bearer {settings.languagetool_api_key}"
    data = {
        "text": text,
        "language": _language_code(language),
        "enabledOnly": "false",
        "level": "picky" if settings.languagetool_url.startswith("http://127.0.0.1") else "default",
    }
    try:
        with httpx.Client(timeout=settings.languagetool_timeout) as client:
            response = client.post(settings.languagetool_url, data=data, headers=headers)
        if response.status_code == 413:
            raise RuntimeError("Text is too long for the LanguageTool endpoint.")
        if response.status_code == 429:
            raise RuntimeError("LanguageTool rate limit reached.")
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        return [], {
            "name": "languagetool",
            "status": "unavailable",
            "message": f"LanguageTool request failed: {exc}. Local rules were used instead.",
        }

    issues: list[dict[str, Any]] = []
    for match in payload.get("matches", [])[:300]:
        start_u, length_u = int(match.get("offset", 0)), int(match.get("length", 0))
        start = _utf16_to_index(text, start_u)
        end = _utf16_to_index(text, start_u + length_u)
        replacements = [r.get("value", "") for r in (match.get("replacements") or [])][:4]
        issue_type = (match.get("rule", {}).get("issueType") or "").lower()
        category_id = (match.get("rule", {}).get("category", {}).get("id") or "").upper()
        if issue_type in {"misspelling", "grammar", "typographical", "duplication"}:
            severity = "critical"
        elif issue_type in {"style", "register", "locale-violation", "inconsistency"}:
            severity = "style"
        else:
            severity = "warning"
        issues.append(
            {
                "id": f"LT:{match.get('rule', {}).get('id', 'rule')}:{start}:{end}",
                "start": start,
                "end": end,
                "original": text[start:end],
                "replacement": replacements[0] if replacements else None,
                "suggestions": replacements,
                "category": category_id or "GRAMMAR",
                "severity": severity,
                "message": match.get("message", "LanguageTool suggestion."),
                "rule_id": match.get("rule", {}).get("id", "LT"),
                "source": "languagetool",
            }
        )
    return issues, {
        "name": "languagetool",
        "status": "ok",
        "message": payload.get("language", {}).get("detectedLanguage", {}).get("name") if payload.get("language") else None,
        "matches": len(issues),
    }


def _dedupe_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # Prefer critical and LanguageTool; drop exact/overlapping duplicates.
    issues = sorted(issues, key=lambda i: (SEVERITY_ORDER.get(i["severity"], 1), i["source"] != "languagetool", i["start"]))
    kept: list[dict[str, Any]] = []
    occupied: list[tuple[int, int]] = []
    for issue in issues:
        overlap = any(not (issue["end"] <= a or issue["start"] >= b) for a, b in occupied)
        if overlap:
            continue
        kept.append(issue)
        occupied.append((issue["start"], issue["end"]))
    # Sort for display by position.
    kept.sort(key=lambda i: (i["start"], i["end"]))
    return kept


def check_grammar(text: str, language: str | None = "auto", use_languagetool: bool = True) -> dict[str, Any]:
    if not text or not text.strip():
        raise ValueError("Text is empty.")
    if len(text) > settings.max_text_chars:
        raise ValueError(f"Text exceeds the {settings.max_text_chars:,} character limit.")
    code = (language or "auto").lower()
    local_issues: list[dict[str, Any]] = []
    if code in {"auto", "en", "en-us", "en-gb", "english"}:
        local_issues = _english_local_rules(text)
    else:
        # Language-agnostic typography checks still help.
        _regex_rule(local_issues, text, r"[ \t]{2,}", " ", "TYPOGRAPHY", "warning",
                    "Multiple spaces found.", "LOCAL_DOUBLE_SPACE")
        _regex_rule(local_issues, text, r"[ \t]+([,.;:!?])", r"\1", "TYPOGRAPHY", "warning",
                    "Remove the space before punctuation.", "LOCAL_SPACE_BEFORE_PUNCT")

    lt_issues: list[dict[str, Any]] = []
    provider: dict[str, Any]
    if use_languagetool:
        lt_issues, provider = _languagetool_check(text, language or "auto")
    else:
        provider = {"name": "languagetool", "status": "skipped", "message": "Skipped at user request."}

    all_issues = _dedupe_issues(local_issues + lt_issues)
    counts = {"critical": 0, "warning": 0, "style": 0}
    for issue in all_issues:
        counts[issue["severity"]] = counts.get(issue["severity"], 0) + 1
    n_words = max(1, len(words(text)))
    corrected = apply_corrections(text, [i for i in all_issues if i.get("replacement") is not None])["text"]
    warnings = []
    if provider.get("status") == "unavailable":
        warnings.append(provider.get("message") or "LanguageTool unavailable; local rules used.")
    if provider.get("status") == "ok":
        warnings.append(
            "LanguageTool checked this text through its public/self-hosted API. Grammar rules are suggestions, not absolute truth."
        )
    if use_languagetool and provider.get("status") == "ok" and len(text) > 18_000:
        warnings.append("Long texts are checked in one request; LanguageTool's public limit is about 20,000 characters.")
    return {
        "kind": "grammar",
        "engine": "languagetool+local" if provider.get("status") == "ok" else "local",
        "provider": provider,
        "issues": all_issues,
        "corrected_text": corrected,
        "stats": {
            "total": len(all_issues),
            "critical": counts["critical"],
            "warnings": counts["warning"],
            "style": counts["style"],
            "errors_per_100_words": round(len(all_issues) / n_words * 100, 2),
            "words": n_words,
        },
        "readability": readability(text),
        "warnings": warnings,
        "methodology": [
            "LanguageTool rule matches normalized to character offsets (UTF-16 → Unicode).",
            "Original local rules for spelling, agreement, articles, prepositions, spacing, and wordiness.",
            "Corrections can be accepted individually; 'Fix all' applies non-overlapping replacements.",
        ],
    }


def apply_corrections(text: str, corrections: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply replacements by descending offset; skip overlapping/invalid spans."""
    valid = []
    for c in corrections:
        try:
            start, end = int(c.get("start")), int(c.get("end"))
            replacement = c.get("replacement")
        except (TypeError, ValueError):
            continue
        if replacement is None or start < 0 or end > len(text) or end <= start:
            continue
        valid.append((start, end, str(replacement)))
    valid.sort(key=lambda x: (x[0], x[1]), reverse=True)
    applied = []
    skipped = []
    last_start = len(text) + 1
    out = text
    for start, end, replacement in valid:
        if end > last_start:
            skipped.append({"start": start, "end": end, "reason": "overlaps another correction"})
            continue
        out = out[:start] + replacement + out[end:]
        applied.append({"start": start, "end": end, "replacement": replacement})
        last_start = start
    return {"text": out, "applied": applied, "skipped": skipped}
