"""Explainable stylometric feature extraction and baseline scoring.

This module is intentionally transparent. It produces calibrated *signals*,
not authorship verdicts. The neural detector (when available) is combined with
these signals, and every contribution is returned to the UI.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from . import lexicon
from .text_utils import (
    content_words,
    cosine_sparse,
    entities,
    paragraph_spans,
    readability,
    sentence_spans,
    shingles,
    split_sentences,
    syllables,
    tfidf_vectors,
    tokens_for_match,
    word_count,
    words,
)

PUNCT_CHARS = set(".,;:!?—-–()[]\"'“”‘’…/&@#%")
PASSIVE_RE = re.compile(
    r"\b(?:am|is|are|was|were|be|been|being|get|got|gets)\s+(?:\w+ly\s+)?(?:\w+ed|done|made|given|taken|seen|known|shown|held|written|built|sent|found|left|kept|brought|thought|told|asked|used|based)\b",
    re.IGNORECASE,
)

# Common assistant/disclaimer scaffolding seen in LLM chat responses.
# This is a transparent heuristic signal (not proof of AI authorship).
ASSISTANT_PATTERNS = [
    r"\bi understand (?:your|the) (?:objective|request|question|goal|concern)\b",
    r"\byou (?:want|asked|are asking) (?:to|me to|for)\b",
    r"\bi can (?:help|assist|provide|offer|create|design|explain|outline)\b",
    r"\bi(?:'m| am) (?:here to|happy to|able to|ready to)\b",
    r"\bhere(?:'s| is) (?:a|an|how|what|why)\b",
    r"\bone important (?:distinction|thing|note|consideration)\b",
    r"\bit(?:'s| is) important to (?:note|understand|remember|consider)\b",
    r"\bthere are (?:several|a few|many|three|two) (?:ways|things|factors|options|steps)\b",
    r"\b(?:first|second|third|finally),?\b",
    r"\bin summary\b|\bin conclusion\b|\boverall\b",
    r"\bi can(?:not|'t) (?:provide|assist with|help with|guarantee|promise)\b",
    r"\bwhile preserving\b|\bwhile ensuring\b",
    r"\bcomprehensive (?:system|guide|overview|analysis|approach)\b",
]
ASSISTANT_PATTERN_RES = [re.compile(p, re.IGNORECASE) for p in ASSISTANT_PATTERNS]
SUBORDINATORS = {
    "because", "although", "though", "while", "whereas", "since", "unless",
    "if", "when", "whenever", "where", "which", "that", "who", "whom", "whose",
    "after", "before", "until", "once", "as", "so", "than",
}
HEDGES = {"may", "might", "could", "possibly", "perhaps", "generally", "typically", "often", "usually", "somewhat"}
NOMINAL_SUFFIXES = ("tion", "sion", "ment", "ness", "ity", "ance", "ence", "ism", "ization", "isation")


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def safe_div(a: float, b: float, default: float = 0.0) -> float:
    return a / b if b else default


def _squash(x: float, midpoint: float = 0.0, scale: float = 1.0) -> float:
    try:
        return 1.0 / (1.0 + math.exp(-(x - midpoint) / max(1e-6, scale)))
    except OverflowError:
        return 0.0 if x < midpoint else 1.0


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stdev(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = _mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))


def _cv(values: list[float]) -> float:
    m = _mean(values)
    return _stdev(values) / m if m else 0.0


def _punctuation_counts(text: str) -> dict[str, int]:
    return {
        "comma": text.count(","),
        "semicolon": text.count(";"),
        "colon": text.count(":"),
        "dash": text.count("—") + text.count("–") + len(re.findall(r"\s-\s", text)),
        "paren": text.count("("),
        "question": text.count("?"),
        "exclamation": text.count("!"),
        "ellipsis": text.count("…") + len(re.findall(r"\.\.\.", text)),
    }


def _ai_phrase_hits(text: str) -> tuple[int, list[str]]:
    lower = text.lower()
    hits: list[str] = []
    for phrase in lexicon.AI_TRANSITIONS:
        if " " in phrase:
            if phrase in lower:
                hits.append(phrase)
        elif re.search(rf"\b{re.escape(phrase)}\b", lower):
            hits.append(phrase)
    return len(hits), hits


def _human_marker_hits(text: str) -> int:
    lower = text.lower()
    count = 0
    for marker in lexicon.HUMAN_MARKERS:
        if " " in marker:
            count += lower.count(marker)
        else:
            count += len(re.findall(rf"\b{re.escape(marker)}\b", lower))
    return count


def assistant_pattern_hits(text: str) -> tuple[int, list[str]]:
    hits: list[str] = []
    for rx in ASSISTANT_PATTERN_RES:
        m = rx.search(text)
        if m:
            hits.append(m.group(0).lower())
    # De-duplicate while preserving order.
    seen = set()
    out = []
    for h in hits:
        if h not in seen:
            seen.add(h)
            out.append(h)
    return len(out), out


def _bigram_repetition(tokens: list[str]) -> float:
    if len(tokens) < 4:
        return 0.0
    bigrams = list(zip(tokens, tokens[1:]))
    counts = Counter(bigrams)
    repeated = sum(c for b, c in counts.items() if c > 2)
    return repeated / len(bigrams)


def vocabulary_features(tokens: list[str]) -> dict[str, float]:
    n = len(tokens)
    if not n:
        return {
            "type_token_ratio": 0.0,
            "root_ttr": 0.0,
            "hapax_ratio": 0.0,
            "avg_word_length": 0.0,
            "long_word_ratio": 0.0,
            "rare_word_ratio": 0.0,
            "stopword_ratio": 0.0,
            "content_word_ratio": 0.0,
            "nominalization_rate": 0.0,
        }
    lower = [t.lower() for t in tokens]
    counts = Counter(lower)
    stop = sum(1 for t in lower if t in {"the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "was", "were", "it", "this", "that", "for", "on", "with", "as", "by", "be", "at", "from", "we", "they", "you", "i"})
    return {
        "type_token_ratio": round(len(counts) / n, 4),
        "root_ttr": round(len(counts) / math.sqrt(n), 4),
        "hapax_ratio": round(sum(1 for c in counts.values() if c == 1) / n, 4),
        "avg_word_length": round(_mean([len(t) for t in tokens]), 3),
        "long_word_ratio": round(sum(1 for t in tokens if len(t) >= 7) / n, 4),
        "rare_word_ratio": round(
            sum(1 for t in lower if t not in lexicon.COMMON_WORDS and len(t) > 4) / n, 4
        ),
        "stopword_ratio": round(stop / n, 4),
        "content_word_ratio": round(1 - stop / n, 4),
        "nominalization_rate": round(
            sum(1 for t in lower if t.endswith(NOMINAL_SUFFIXES) and len(t) > 5) / n, 4
        ),
    }


def sentence_feature_dict(sentence: str, paragraph: str | None = None) -> dict[str, Any]:
    toks = words(sentence)
    lower = [t.lower() for t in toks]
    n = max(1, len(toks))
    punct = _punctuation_counts(sentence)
    ai_hits, ai_phrases = _ai_phrase_hits(sentence)
    human_hits = _human_marker_hits(sentence)
    assistant_hits, assistant_phrases = assistant_pattern_hits(sentence)
    content = content_words(sentence)
    feat: dict[str, Any] = {
        "words": len(toks),
        "characters": len(sentence),
        "avg_word_length": round(_mean([len(t) for t in toks]), 3),
        "type_token_ratio": round(len(set(lower)) / n, 4),
        "content_word_ratio": round(len(content) / n, 4),
        "stopword_ratio": round(1 - len(content) / n, 4),
        "long_word_ratio": round(sum(1 for t in toks if len(t) >= 7) / n, 4),
        "rare_word_ratio": round(sum(1 for t in lower if t not in lexicon.COMMON_WORDS and len(t) > 4) / n, 4),
        "punctuation_rate": round(sum(1 for c in sentence if c in PUNCT_CHARS) / n, 4),
        "comma_rate": round(punct["comma"] / n, 4),
        "punct_variety": len({c for c in sentence if c in ".,;:!?—–()[]…"}),
        "semicolon": punct["semicolon"] > 0,
        "dash": punct["dash"] > 0,
        "question": punct["question"] > 0,
        "exclamation": punct["exclamation"] > 0,
        "parentheses": punct["paren"] > 0,
        "contractions": sum(1 for t in lower if "'" in t or "’" in t),
        "first_person": sum(1 for t in lower if t in lexicon.FIRST_PERSON),
        "second_person": sum(1 for t in lower if t in lexicon.SECOND_PERSON),
        "human_markers": human_hits,
        "human_marker_density": round(human_hits / n, 4),
        "transition_hits": ai_hits,
        "transition_density": round(ai_hits / n, 4),
        "ai_word_hits": sum(1 for t in lower if t in lexicon.AI_FAVORED_WORDS),
        "ai_word_density": round(sum(1 for t in lower if t in lexicon.AI_FAVORED_WORDS) / n, 4),
        "assistant_hits": assistant_hits,
        "assistant_pattern_density": round(assistant_hits / max(1.0, n / 14.0), 4),
        "assistant_phrases": assistant_phrases[:6],
        "hedges": sum(1 for t in lower if t in HEDGES),
        "passive": len(PASSIVE_RE.findall(sentence)),
        "subordinators": sum(1 for t in lower if t in SUBORDINATORS),
        "nominalizations": sum(1 for t in lower if t.endswith(NOMINAL_SUFFIXES) and len(t) > 5),
        "numbers": len(re.findall(r"\b\d[\d,.]*\b", sentence)),
        "entities": len(entities(sentence)),
        "quoted": bool(re.search(r"[\"“”]", sentence)),
        "list_marker": bool(re.match(r"^\s*(?:[-*•]|\d+[.)])\s+", sentence)),
        "all_caps_ratio": round(sum(1 for t in toks if t.isupper() and len(t) > 1) / n, 4),
        "bigram_repetition": round(_bigram_repetition(lower), 4),
        "starts_with_transition": bool(lower and lower[0].strip(",") in lexicon.TRANSITION_SET),
        "start_word": lower[0] if lower else "",
        "ai_phrases": ai_phrases[:6],
        "readability": {},
    }
    if len(toks) <= 80:
        feat["readability"] = readability(sentence)
    return feat


def document_features(text: str, sentences: list[dict[str, Any]], paragraphs: list[dict[str, Any]]) -> dict[str, Any]:
    toks = words(text)
    n = max(1, len(toks))
    lower = [t.lower() for t in toks]
    sents = [s["text"] for s in sentences]
    sent_len = [len(words(s)) for s in sents]
    para_len = [len(words(p["text"])) for p in paragraphs]
    vocab = vocabulary_features(toks)
    punct = _punctuation_counts(text)
    ai_hits, ai_phrases = _ai_phrase_hits(text)
    phrase_counts = Counter(ai_phrases)
    assistant_hits, assistant_phrases = assistant_pattern_hits(text)
    start_words = [s[0].lower() for s in (words(x) for x in sents) if s]
    content = content_words(text)
    content_counts = Counter(content)
    repeated_content = {w: c for w, c in content_counts.items() if c >= 3}
    trigrams = shingles(tokens_for_match(text), 3)
    # Repetition rate uses raw counts, not the shingle set.
    trigram_seq = list(zip(tokens_for_match(text), tokens_for_match(text)[1:], tokens_for_match(text)[2:]))
    trigram_counts = Counter(trigram_seq)
    repeated_trigrams = sum(c for c in trigram_counts.values() if c > 2)

    # Adjacent-sentence coherence via TF-IDF cosine.
    coherence_values: list[float] = []
    sample = sents[:120]
    if len(sample) > 1:
        vecs = tfidf_vectors(sample)
        for i in range(len(vecs) - 1):
            coherence_values.append(cosine_sparse(vecs[i], vecs[i + 1]))

    transition_density = ai_hits / n
    human_hits = _human_marker_hits(text)
    contraction_count = sum(1 for t in lower if "'" in t or "’" in t)
    first_person = sum(1 for t in lower if t in lexicon.FIRST_PERSON)
    second_person = sum(1 for t in lower if t in lexicon.SECOND_PERSON)
    passive_count = len(PASSIVE_RE.findall(text))
    long_sentences = sum(1 for l in sent_len if l >= 30)
    short_sentences = sum(1 for l in sent_len if l <= 10)
    question_count = text.count("?")
    exclamation_count = text.count("!")
    dash_count = punct["dash"]
    semicolon_count = punct["semicolon"]
    comma_count = punct["comma"]
    sentence_cv = _cv(sent_len)
    para_cv = _cv(para_len)

    features: dict[str, Any] = {
        "words": len(toks),
        "chars": len(text),
        "sentences": len(sentences),
        "paragraphs": len(paragraphs),
        "avg_sentence_length": round(_mean(sent_len), 2),
        "sentence_length_stdev": round(_stdev(sent_len), 2),
        "sentence_length_cv": round(sentence_cv, 4),
        "sentence_length_range": (max(sent_len) - min(sent_len)) if sent_len else 0,
        "long_sentence_ratio": round(long_sentences / max(1, len(sent_len)), 4),
        "short_sentence_ratio": round(short_sentences / max(1, len(sent_len)), 4),
        "paragraph_length_cv": round(para_cv, 4),
        "avg_paragraph_length": round(_mean(para_len), 2),
        "sentence_start_diversity": round(len(set(start_words)) / max(1, len(start_words)), 4),
        "coherence_mean": round(_mean(coherence_values), 4),
        "coherence_stdev": round(_stdev(coherence_values), 4),
        "transition_hits": ai_hits,
        "transition_density": round(transition_density, 4),
        "transition_variety": len(phrase_counts),
        "top_transitions": phrase_counts.most_common(8),
        "ai_word_hits": sum(1 for t in lower if t in lexicon.AI_FAVORED_WORDS),
        "ai_word_density": round(sum(1 for t in lower if t in lexicon.AI_FAVORED_WORDS) / n, 4),
        "assistant_hits": assistant_hits,
        "assistant_pattern_density": round(assistant_hits / max(1.0, len(sentences)), 4),
        "assistant_phrases": assistant_phrases[:10],
        "human_marker_hits": human_hits,
        "human_marker_density": round(human_hits / n, 4),
        "contractions": contraction_count,
        "contraction_rate": round(contraction_count / n, 4),
        "first_person_rate": round(first_person / n, 4),
        "second_person_rate": round(second_person / n, 4),
        "passive_rate": round(passive_count / n, 4),
        "question_rate": round(question_count / n, 4),
        "exclamation_rate": round(exclamation_count / n, 4),
        "dash_rate": round(dash_count / n, 4),
        "semicolon_rate": round(semicolon_count / n, 4),
        "comma_rate": round(comma_count / n, 4),
        "punct_variety": sum(1 for k, v in punct.items() if v > 0),
        "repetition_rate": round((len(repeated_content) / max(1, len(content_counts))) if content_counts else 0.0, 4),
        "repeated_content_words": sorted(repeated_content.items(), key=lambda kv: (-kv[1], kv[0]))[:10],
        "repeated_trigram_rate": round(repeated_trigrams / max(1, len(trigram_seq)), 4),
        "repeated_trigrams": trigram_counts.most_common(8),
        "unique_trigrams": len(trigrams),
        "list_marker_rate": round(len(re.findall(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", text)) / max(1, len(sentences)), 4),
        "readability": readability(text),
        "vocabulary": vocab,
        "avg_word_length": vocab["avg_word_length"],
        "long_word_ratio": vocab["long_word_ratio"],
        "rare_word_ratio": vocab["rare_word_ratio"],
        "nominalization_rate": vocab["nominalization_rate"],
        "number_count": len(re.findall(r"\b\d[\d,.]*\b", text)),
        "entity_count": len(entities(text)),
        "quote_count": len(re.findall(r"[\"“”]", text)) // 2,
        "sentence_lengths": sent_len[:200],
    }
    return features


# Each signal maps a raw feature to an AI-evidence value in [0, 1].
# Weights are deliberately conservative and sum to 1.
DOC_SIGNALS = [
    {
        "key": "assistant_pattern_density", "label": "Assistant/disclaimer phrasing",
        "weight": 0.12, "direction": "direct",
        "low": 0.0, "high": 0.45, "midpoint": 0.12,
        "explain_high": "Phrases common in AI assistant responses or disclaimers appear.",
        "explain_low": "No strong assistant/disclaimer phrasing pattern detected.",
    },
    {
        "key": "sentence_length_cv", "label": "Sentence-length variation",
        "weight": 0.11, "direction": "inverse",
        "low": 0.22, "high": 0.62, "midpoint": 0.40,
        "explain_low": "Sentences have unusually uniform lengths, a common machine-like rhythm.",
        "explain_high": "Sentence lengths vary naturally, which is more typical of human drafting.",
    },
    {
        "key": "transition_density", "label": "Transition-word density",
        "weight": 0.10, "direction": "direct",
        "low": 0.0, "high": 0.022, "midpoint": 0.009,
        "explain_high": "Connective phrases such as 'moreover' and 'furthermore' are dense.",
        "explain_low": "Connective usage is restrained.",
    },
    {
        "key": "ai_word_density", "label": "Generic-AI vocabulary",
        "weight": 0.09, "direction": "direct",
        "low": 0.0, "high": 0.018, "midpoint": 0.006,
        "explain_high": "Several words statistically associated with generic AI prose appear.",
        "explain_low": "Few generic-AI vocabulary markers appear.",
    },
    {
        "key": "sentence_start_diversity", "label": "Sentence-opening diversity",
        "weight": 0.08, "direction": "inverse",
        "low": 0.45, "high": 0.82, "midpoint": 0.64,
        "explain_low": "Many sentences open the same way.",
        "explain_high": "Sentence openings are varied.",
    },
    {
        "key": "repetition_rate", "label": "Content-word repetition",
        "weight": 0.07, "direction": "direct",
        "low": 0.08, "high": 0.32, "midpoint": 0.18,
        "explain_high": "Content words repeat more than expected.",
        "explain_low": "Repetition is limited.",
    },
    {
        "key": "contraction_rate", "label": "Contractions",
        "weight": 0.08, "direction": "inverse",
        "low": 0.0, "high": 0.018, "midpoint": 0.004,
        "explain_low": "There are few or no contractions.",
        "explain_high": "Contractions appear naturally.",
    },
    {
        "key": "first_person_rate", "label": "First-person presence",
        "weight": 0.06, "direction": "inverse",
        "low": 0.0, "high": 0.022, "midpoint": 0.005,
        "explain_low": "First-person perspective is largely absent.",
        "explain_high": "First-person perspective appears naturally.",
    },
    {
        "key": "human_marker_density", "label": "Conversational markers",
        "weight": 0.07, "direction": "inverse",
        "low": 0.0, "high": 0.012, "midpoint": 0.002,
        "explain_low": "Conversational or idiosyncratic markers are scarce.",
        "explain_high": "Conversational or idiosyncratic markers appear.",
    },
    {
        "key": "punct_variety", "label": "Punctuation variety",
        "weight": 0.06, "direction": "inverse",
        "low": 2, "high": 7, "midpoint": 4.5, "absolute": True,
        "explain_low": "Punctuation is limited to a small set of marks.",
        "explain_high": "Punctuation use is varied.",
    },
    {
        "key": "short_sentence_ratio", "label": "Short-sentence frequency",
        "weight": 0.05, "direction": "inverse",
        "low": 0.0, "high": 0.25, "midpoint": 0.10,
        "explain_low": "Very few short, punchy sentences appear.",
        "explain_high": "Short sentences create natural rhythm.",
    },
    {
        "key": "coherence_mean", "label": "Sentence-to-sentence coherence",
        "weight": 0.05, "direction": "inverse",
        "low": 0.08, "high": 0.34, "midpoint": 0.20,
        "explain_low": "Adjacent sentences share little vocabulary, which can look formulaic.",
        "explain_high": "Adjacent sentences connect through shared concepts.",
    },
    {
        "key": "nominalization_rate", "label": "Nominalization density",
        "weight": 0.06, "direction": "direct",
        "low": 0.02, "high": 0.12, "midpoint": 0.06,
        "explain_high": "Abstract noun forms dominate the prose.",
        "explain_low": "Abstract noun forms are restrained.",
    },
]


def _raw_signal(feature: dict[str, Any], spec: dict[str, Any]) -> float:
    value = feature.get(spec["key"], 0.0)
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 0.0
    low, high = float(spec["low"]), float(spec["high"])
    if high == low:
        return 0.5
    normalized = clamp((value - low) / (high - low))
    if spec.get("direction") == "inverse":
        normalized = 1.0 - normalized
    return normalized


def document_signal_contributions(features: dict[str, Any]) -> list[dict[str, Any]]:
    contributions = []
    for spec in DOC_SIGNALS:
        evidence = _raw_signal(features, spec)
        contributions.append(
            {
                "key": spec["key"],
                "label": spec["label"],
                "value": round(evidence, 4),
                "raw": features.get(spec["key"]),
                "direction": "ai" if evidence >= 0.5 else "human",
                "weight": spec["weight"],
                "weighted": round(evidence * spec["weight"], 4),
                "explanation": spec["explain_high"] if evidence >= 0.5 else spec["explain_low"],
            }
        )
    return contributions


def stylometric_document_score(features: dict[str, Any]) -> tuple[float, list[dict[str, Any]]]:
    contributions = document_signal_contributions(features)
    raw = sum(c["weighted"] for c in contributions)
    # Raw weighted evidence is in [0,1]. Map it around a neutral midpoint of
    # 0.47, then damp toward 0.5 for very short texts.
    centered = raw - 0.46
    score = clamp(0.42 + centered * 1.65, 0.04, 0.93)
    words_n = int(features.get("words") or 0)
    if words_n < 80:
        score = 0.5 + (score - 0.5) * clamp(words_n / 80, 0.15, 1.0)
    return round(score, 4), contributions


def human_signal_score(features: dict[str, Any]) -> float:
    """Independent human-like writing signal (not 1 - AI score)."""
    n = max(1, int(features.get("words") or 1))
    parts = [
        clamp(float(features.get("contraction_rate", 0)) / 0.02),
        clamp(float(features.get("first_person_rate", 0)) / 0.025),
        clamp(float(features.get("human_marker_density", 0)) / 0.012),
        clamp((float(features.get("sentence_length_cv", 0)) - 0.18) / 0.4),
        clamp(float(features.get("short_sentence_ratio", 0)) / 0.22),
        clamp((float(features.get("question_rate", 0)) + float(features.get("exclamation_rate", 0))) / 0.012),
        clamp((float(features.get("punct_variety", 0)) - 2) / 5),
        clamp(float(features.get("rare_word_ratio", 0)) / 0.12),
        clamp(float(features.get("quote_count", 0)) / 3),
        clamp(float(features.get("number_count", 0)) / 8),
    ]
    weights = [0.16, 0.13, 0.10, 0.12, 0.10, 0.08, 0.07, 0.08, 0.08, 0.08]
    score = sum(p * w for p, w in zip(parts, weights))
    if n < 80:
        score *= clamp(n / 80, 0.2, 1.0)
    return round(clamp(score, 0.0, 1.0), 4)


SENTENCE_SIGNALS = [
    ("assistant_pattern_density", 0.16, "direct", 0.0, 0.40, "Contains assistant-style or disclaimer phrasing."),
    ("transition_density", 0.14, "direct", 0.0, 0.05, "Uses dense connective phrasing."),
    ("ai_word_density", 0.13, "direct", 0.0, 0.05, "Contains generic-AI vocabulary."),
    ("nominalizations", 0.09, "direct", 0.0, 4.0, "Heavy abstract-noun construction."),
    ("bigram_repetition", 0.08, "direct", 0.0, 0.25, "Repeats the same short sequences."),
    ("punctuation_rate", 0.05, "direct", 0.0, 0.16, "Dense, even punctuation."),
    ("contractions", 0.08, "inverse", 0.0, 2.0, "No contractions or informal voice."),
    ("first_person", 0.06, "inverse", 0.0, 2.0, "No first-person perspective."),
    ("human_marker_density", 0.07, "inverse", 0.0, 0.03, "No conversational markers."),
    ("numbers", 0.05, "inverse", 0.0, 3.0, "No concrete numbers or measurements."),
    ("entities", 0.05, "inverse", 0.0, 3.0, "Few specific named entities."),
    ("subordinators", 0.04, "direct", 0.0, 5.0, "Many stacked subordinate clauses."),
]


def stylometric_sentence_score(feature: dict[str, Any], doc_features: dict[str, Any]) -> tuple[float, list[dict[str, Any]]]:
    contributions: list[dict[str, Any]] = []
    total_weight = 0.0
    evidence_sum = 0.0
    for key, weight, direction, low, high, explain in SENTENCE_SIGNALS:
        raw = feature.get(key, 0)
        try:
            raw = float(raw)
        except (TypeError, ValueError):
            raw = 0.0
        norm = clamp((raw - low) / (high - low)) if high != low else 0.0
        if direction == "inverse":
            norm = 1.0 - norm
        total_weight += weight
        evidence_sum += norm * weight
        contributions.append(
            {
                "key": key,
                "label": key.replace("_", " ").title(),
                "value": round(norm, 4),
                "raw": round(raw, 4),
                "direction": "ai" if norm >= 0.5 else "human",
                "weight": weight,
                "weighted": round(norm * weight, 4),
                "explanation": explain if norm >= 0.5 else "This signal is weaker here.",
            }
        )
    evidence = evidence_sum / total_weight if total_weight else 0.5
    # Blend a small document prior so isolated sentences do not swing wildly.
    doc_score, _ = stylometric_document_score(doc_features)
    score = clamp(0.18 + evidence * 0.64 + doc_score * 0.18, 0.04, 0.93)
    if int(feature.get("words") or 0) < 7:
        score = 0.5 + (score - 0.5) * 0.5
    contributions.sort(key=lambda c: abs(c["value"] - 0.5) * c["weight"], reverse=True)
    return round(score, 4), contributions[:8]


def paragraph_metrics(
    paragraphs: list[dict[str, Any]], sentences: list[dict[str, Any]], text: str
) -> list[dict[str, Any]]:
    by_para: dict[int, list[dict[str, Any]]] = {}
    for sent in sentences:
        by_para.setdefault(sent.get("paragraph", 0), []).append(sent)
    out: list[dict[str, Any]] = []
    for para in paragraphs:
        sents = by_para.get(para["index"], [])
        plen = word_count(para["text"])
        lengths = [len(words(s["text"])) for s in sents]
        content = content_words(para["text"])
        counts = Counter(content)
        repeated = {w: c for w, c in counts.items() if c >= 2}
        starts = [words(s["text"])[0].lower() for s in sents if words(s["text"])]
        ai_hits, ai_phrases = _ai_phrase_hits(para["text"])
        coherence = 0.0
        if len(sents) > 1:
            vecs = tfidf_vectors([s["text"] for s in sents[:80]])
            vals = [cosine_sparse(vecs[i], vecs[i + 1]) for i in range(len(vecs) - 1)]
            coherence = _mean(vals)
        out.append(
            {
                "index": para["index"],
                "start": para["start"],
                "end": para["end"],
                "text": para["text"],
                "words": plen,
                "sentence_count": len(sents),
                "avg_sentence_length": round(_mean(lengths), 2),
                "sentence_length_cv": round(_cv(lengths), 4),
                "content_diversity": round(len(set(content)) / max(1, len(content)), 4),
                "repetition": round(len(repeated) / max(1, len(counts)), 4),
                "repeated_words": sorted(repeated.items(), key=lambda kv: -kv[1])[:6],
                "transition_hits": ai_hits,
                "transition_phrases": ai_phrases[:6],
                "start_diversity": round(len(set(starts)) / max(1, len(starts)), 4),
                "coherence": round(coherence, 4),
                "readability": readability(para["text"]),
            }
        )
    return out


def histogram(values: list[int], bins: int = 8) -> list[dict[str, Any]]:
    if not values:
        return []
    low, high = min(values), max(values)
    if low == high:
        return [{"label": f"{low}", "count": len(values)}]
    width = (high - low) / bins
    counts = [0] * bins
    for v in values:
        idx = min(bins - 1, int((v - low) / width))
        counts[idx] += 1
    return [
        {"label": f"{int(low + i * width)}–{int(low + (i + 1) * width)}", "count": counts[i]}
        for i in range(bins)
    ]
