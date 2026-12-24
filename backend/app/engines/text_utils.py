"""Language-agnostic text segmentation and similarity primitives.

The implementation avoids heavyweight NLP dependencies so the app can run in a
minimal environment. It is deliberately conservative: if a boundary is
ambiguous we keep the text together rather than inventing a split.
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Any, Iterable

WORD_RE = re.compile(r"[^\W_]+(?:['’\-][^\W_]+)*", re.UNICODE)
SENTENCE_END = {".", "!", "?", "…"}
TRAILING = set("\"')]}”’»")
ABBREVIATIONS = {
    "mr", "mrs", "ms", "dr", "prof", "sr", "jr", "st", "vs", "etc", "e.g", "i.e",
    "fig", "eq", "no", "vol", "pp", "al", "inc", "ltd", "corp", "dept", "univ",
    "approx", "ca", "cf", "esp", "jan", "feb", "mar", "apr", "jun", "jul", "aug",
    "sep", "sept", "oct", "nov", "dec", "u.s", "u.k", "a.m", "p.m",
}
BULLET_RE = re.compile(r"^\s*(?:[-*•‣▪]|\d{1,2}[.)])\s+")
WHITESPACE_RE = re.compile(r"\s+")
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+", re.IGNORECASE)
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
CITATION_RE = re.compile(
    r"\[\d{1,3}(?:[-,]\s*\d{1,3})*\]"                       # [1], [2-4]
    r"|\([A-Z][A-Za-z'’.\-&]+(?:\s+(?:et\s+al\.?|and|&|,)\s*[A-Z]?[A-Za-z'’.\-]*)*,?\s*\d{4}[a-z]?\)"  # (Smith, 2020)
    r"|\((?:\d{4}[a-z]?;\s*)+\d{4}[a-z]?\)"                  # (2020; 2021)
    r"|\bdoi:\s*10\.\d{4,9}/[^\s]+"
    r"|\bISBN[:\s]+[\d\-Xx]{10,17}",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(
    r"(?<!\w)(?:"
    r"[$€£¥]\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|billion|trillion|k|m|bn))?"
    r"|\d+(?:[.,]\d+)*\s?%"
    r"|\d{4}[-/]\d{1,2}[-/]\d{1,2}"
    r"|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}"
    r"|\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b"
    r"|\b(?:19|20)\d{2}\b"
    r"|\b\d+(?:\.\d+)?(?:\s?(?:kg|km|cm|mm|ml|GB|MB|KB|TB|Hz|GHz|mph|kph|°C|°F|USD|EUR|GBP))?\b"
    r")(?!\w)",
    re.IGNORECASE,
)
QUOTE_RE = re.compile(r"\"[^\"]{2,400}\"|“[^”]{2,400}”|‘[^’]{2,400}’", re.UNICODE)
CODE_RE = re.compile(r"```[\s\S]*?```|`[^`\n]{1,200}`")
PROTECT_RE = re.compile(
    "|".join(
        [
            CODE_RE.pattern,
            URL_RE.pattern,
            EMAIL_RE.pattern,
            CITATION_RE.pattern,
            QUOTE_RE.pattern,
            NUMBER_RE.pattern,
        ]
    ),
    re.IGNORECASE,
)
ENTITY_RE = re.compile(
    r"\b(?:[A-Z][a-z]+(?:(?:\s+(?:of|the|and|for|de|van|von|der))?\s+[A-Z][a-z]+)*|[A-Z]{2,}(?:\s+[A-Z]{2,})*)\b"
)
CAP_START_STOP = {
    "The", "This", "That", "These", "Those", "There", "Their", "They", "Then",
    "However", "Moreover", "Furthermore", "Additionally", "Therefore", "Thus",
    "In", "On", "At", "For", "From", "With", "Without", "As", "Although", "While",
    "When", "Where", "Which", "What", "Who", "Why", "How", "It", "Its", "We",
    "Our", "You", "Your", "He", "She", "His", "Her", "A", "An", "But", "And",
    "Or", "If", "Because", "Since", "Despite", "After", "Before", "During",
    "Finally", "First", "Second", "Third", "Some", "Many", "Most", "All", "Both",
    "Each", "Every", "One", "Two", "Three", "I", "My", "Me", "Overall", "Today",
    "Recently", "Currently", "Here", "Not", "No", "Yes", "So", "Yet", "Still",
    "Even", "Only", "Also", "Such", "More", "Less", "New", "Good", "Great",
}

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "than", "so", "because",
    "as", "of", "to", "in", "on", "at", "by", "for", "with", "about", "against",
    "between", "into", "through", "during", "before", "after", "above", "below",
    "from", "up", "down", "out", "off", "over", "under", "again", "further",
    "once", "here", "there", "when", "where", "why", "how", "all", "any", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor", "not",
    "only", "own", "same", "too", "very", "can", "will", "just", "should", "now",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "having", "do", "does", "did", "doing", "would", "could", "should", "may",
    "might", "must", "shall", "will", "would", "i", "me", "my", "myself", "we",
    "ours", "ourselves", "you", "your", "yours", "yourself", "yourselves", "he",
    "him", "his", "himself", "she", "her", "hers", "herself", "it", "its",
    "itself", "they", "them", "their", "theirs", "themselves", "what", "which",
    "who", "whom", "this", "that", "these", "those", "am", "is", "are", "was",
    "were", "be", "been", "being", "have", "has", "had", "having", "do", "does",
    "did", "doing", "would", "could", "should", "ought", "i'm", "you're", "he's",
    "she's", "it's", "we're", "they're", "i've", "you've", "we've", "they've",
    "isn't", "aren't", "wasn't", "weren't", "haven't", "hasn't", "hadn't",
    "don't", "doesn't", "didn't", "won't", "wouldn't", "shan't", "shouldn't",
    "can't", "cannot", "couldn't", "mustn't", "let's", "that's", "who's",
    "what's", "here's", "there's", "when's", "where's", "why's", "how's",
}


def hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def words(text: str) -> list[str]:
    return WORD_RE.findall(text)


def word_spans(text: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group(0)) for m in WORD_RE.finditer(text)]


def word_count(text: str) -> int:
    return len(words(text))


def char_count(text: str) -> int:
    return len(text)


def _is_abbreviation(prefix: str) -> bool:
    token = prefix.rsplit(None, 1)[-1].strip("([{\"'“‘").lower().rstrip(".")
    if not token:
        return False
    if token in ABBREVIATIONS:
        return True
    # Single initials such as "J." in "J. Smith".
    if len(token) == 1 and token.isalpha():
        return True
    return False


def paragraph_spans(text: str) -> list[dict[str, Any]]:
    """Return non-empty paragraph spans using blank-line boundaries."""
    spans: list[dict[str, Any]] = []
    pattern = re.compile(r"[^\n]*(?:\n(?!\s*\n)[^\n]*)*")
    # A simpler walk is more predictable: split on two-or-more newlines while
    # preserving offsets.
    boundaries = [m for m in re.finditer(r"\n\s*\n", text)]
    start = 0
    chunks: list[tuple[int, int]] = []
    for match in boundaries:
        chunks.append((start, match.start()))
        start = match.end()
    chunks.append((start, len(text)))
    for raw_start, raw_end in chunks:
        chunk = text[raw_start:raw_end]
        left = len(chunk) - len(chunk.lstrip())
        right = len(chunk.rstrip())
        if right <= left:
            continue
        s, e = raw_start + left, raw_start + right
        spans.append({"index": len(spans), "start": s, "end": e, "text": text[s:e]})
    if not spans and text.strip():
        stripped = text.strip()
        start = text.find(stripped)
        spans.append({"index": 0, "start": start, "end": start + len(stripped), "text": stripped})
    return spans


def sentence_spans(text: str) -> list[dict[str, Any]]:
    """Sentence spans with absolute character offsets.

    Handles abbreviations, initials, decimals, ellipses, bullets, and missing
    terminal punctuation.
    """
    if not text or not text.strip():
        return []
    sentences: list[dict[str, Any]] = []
    paragraph_index = -1
    paragraphs = paragraph_spans(text)
    paragraph_ranges = [(p["start"], p["end"]) for p in paragraphs]

    def para_for(pos: int) -> int:
        for p in paragraphs:
            if p["start"] <= pos <= p["end"]:
                return p["index"]
        return max(0, len(paragraphs) - 1)

    i = 0
    start = None
    n = len(text)
    while i < n:
        ch = text[i]
        if start is None and not ch.isspace():
            start = i
        if start is None:
            i += 1
            continue
        boundary_end = None
        if ch in SENTENCE_END:
            # Include a run of terminal punctuation ("?!", "...").
            j = i + 1
            while j < n and text[j] in SENTENCE_END:
                j += 1
            # Include closing quotes/brackets.
            k = j
            while k < n and text[k] in TRAILING:
                k += 1
            # Must be followed by whitespace or end of text.
            if k >= n or text[k].isspace():
                prefix = text[start:i]
                if ch == "." and _is_abbreviation(prefix):
                    i += 1
                    continue
                # Decimal number: 3.14
                if ch == "." and i > 0 and i + 1 < n and text[i - 1].isdigit() and text[i + 1].isdigit():
                    i += 1
                    continue
                # URL / domain dots: example.com
                if ch == "." and i > 0 and i + 1 < n and text[i - 1].isalnum() and text[i + 1].isalnum():
                    before = text[max(0, i - 12):i]
                    if re.search(r"(?:https?://|www\.)\S*$", before, re.IGNORECASE):
                        i += 1
                        continue
                boundary_end = k
        if boundary_end is None and ch == "\n":
            # A single newline followed by a bullet or a heading-like short line
            # ends the previous unit. Blank lines are paragraph boundaries too.
            next_pos = i + 1
            while next_pos < n and text[next_pos] in " \t":
                next_pos += 1
            if next_pos < n:
                line_end = text.find("\n", next_pos)
                line_end = n if line_end == -1 else line_end
                next_line = text[next_pos:line_end]
                if BULLET_RE.match(next_line) or re.match(r"^#{1,6}\s", next_line):
                    boundary_end = i
                elif i + 1 < n and text[i + 1] == "\n":
                    boundary_end = i
        if boundary_end is not None:
            end = boundary_end
            while end > start and text[end - 1].isspace():
                end -= 1
            if end > start:
                s = start
                # Move leading bullet markers into the sentence (keep them).
                sentence_text = text[s:end]
                sentences.append(
                    {
                        "index": len(sentences),
                        "start": s,
                        "end": end,
                        "text": sentence_text,
                        "paragraph": para_for(s),
                    }
                )
            start = None
            i = boundary_end
            while i < n and text[i].isspace():
                i += 1
            continue
        i += 1

    if start is not None:
        end = n
        while end > start and text[end - 1].isspace():
            end -= 1
        if end > start:
            sentences.append(
                {
                    "index": len(sentences),
                    "start": start,
                    "end": end,
                    "text": text[start:end],
                    "paragraph": para_for(start),
                }
            )
    # Attach paragraph spans to sentences; keep empty paragraph lists stable.
    for sent in sentences:
        pidx = sent["paragraph"]
        if 0 <= pidx < len(paragraphs):
            sent["paragraph_start"] = paragraphs[pidx]["start"]
            sent["paragraph_end"] = paragraphs[pidx]["end"]
    return sentences


def split_sentences(text: str) -> list[str]:
    return [s["text"] for s in sentence_spans(text)]


def normalize_for_match(text: str) -> str:
    text = text.lower().replace("’", "'")
    text = re.sub(r"[^\w\s']", " ", text, flags=re.UNICODE)
    return WHITESPACE_RE.sub(" ", text).strip()


def tokens_for_match(text: str) -> list[str]:
    return [t for t in WORD_RE.findall(normalize_for_match(text)) if t]


def content_words(text: str) -> list[str]:
    return [w.lower() for w in words(text) if w.lower() not in STOPWORDS and len(w) > 2]


def shingles(tokens: Iterable[str], size: int = 5) -> set[tuple[str, ...]]:
    seq = list(tokens)
    if len(seq) < size:
        return {tuple(seq)} if seq else set()
    return {tuple(seq[i:i + size]) for i in range(len(seq) - size + 1)}


def jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def containment(a: set, b: set) -> float:
    """Fraction of a that also appears in b (useful when source is longer)."""
    if not a:
        return 0.0
    return len(a & b) / len(a)


def sequence_ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def cosine_counter(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if not norm_a or not norm_b:
        return 0.0
    return dot / (norm_a * norm_b)


def cosine_sparse(a: dict[str, float], b: dict[str, float]) -> float:
    if not a or not b:
        return 0.0
    common = set(a) & set(b)
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if not norm_a or not norm_b:
        return 0.0
    return dot / (norm_a * norm_b)


def tfidf_vectors(docs: list[str]) -> list[dict[str, float]]:
    """Compute TF-IDF vectors without sklearn. IDF is smoothed."""
    tokenized = [tokens_for_match(doc) for doc in docs]
    n = len(tokenized)
    df: Counter = Counter()
    for toks in tokenized:
        df.update(set(toks))
    vectors: list[dict[str, float]] = []
    for toks in tokenized:
        counts = Counter(toks)
        total = max(1, sum(counts.values()))
        vec: dict[str, float] = {}
        for term, count in counts.items():
            tf = count / total
            idf = math.log((n + 1) / (df[term] + 1)) + 1
            vec[term] = tf * idf
        vectors.append(vec)
    return vectors


def sentence_similarity(a: str, b: str) -> float:
    """Blend lexical, shingle, and sequence similarity for robust matching."""
    a_norm, b_norm = normalize_for_match(a), normalize_for_match(b)
    if not a_norm or not b_norm:
        return 0.0
    a_toks, b_toks = tokens_for_match(a_norm), tokens_for_match(b_norm)
    if not a_toks or not b_toks:
        return 0.0
    jac = jaccard(shingles(a_toks, 4), shingles(b_toks, 4))
    contain = containment(shingles(a_toks, 4), shingles(b_toks, 4))
    seq = sequence_ratio(a_norm, b_norm)
    # Long source passages should match a shorter quote via containment.
    shingle_score = max(jac, contain * 0.95)
    return round(min(1.0, 0.45 * shingle_score + 0.40 * seq + 0.15 * jac), 4)


def syllables(word: str) -> int:
    word = word.lower()
    if not word:
        return 0
    if len(word) <= 3:
        return 1
    word = re.sub(r"[^a-z]", "", word)
    if not word:
        return 1
    vowels = "aeiouy"
    count = 0
    prev_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel
    if word.endswith("e") and not word.endswith(("le", "ee", "ye")) and count > 1:
        count -= 1
    if word.endswith("es") and not word.endswith(("aes", "ees", "oes")) and count > 1:
        pass
    if word.endswith("ed") and count > 1 and not word.endswith(("ted", "ded")):
        pass
    return max(1, count)


def readability(text: str) -> dict[str, Any]:
    sents = split_sentences(text)
    toks = words(text)
    n_words = len(toks)
    n_sents = max(1, len(sents))
    if n_words == 0:
        return {"flesch": 0.0, "grade": 0.0, "gunning_fog": 0.0, "smog": 0.0, "label": "Not enough text",
                "avg_sentence_length": 0.0, "avg_syllables": 0.0, "complex_word_ratio": 0.0}
    syll = [syllables(w) for w in toks]
    total_syll = sum(syll)
    avg_sentence = n_words / n_sents
    avg_syll = total_syll / n_words
    flesch = 206.835 - 1.015 * avg_sentence - 84.6 * avg_syll
    grade = 0.39 * avg_sentence + 11.8 * avg_syll - 15.59
    complex_words = sum(1 for s in syll if s >= 3)
    fog = 0.4 * (avg_sentence + 100 * complex_words / n_words)
    smog = 1.043 * math.sqrt(30 * complex_words / n_sents) + 3.1291 if n_sents else 0
    flesch = max(0.0, min(120.0, flesch))
    if flesch >= 90:
        label = "Very easy"
    elif flesch >= 80:
        label = "Easy"
    elif flesch >= 70:
        label = "Fairly easy"
    elif flesch >= 60:
        label = "Plain English"
    elif flesch >= 50:
        label = "Fairly difficult"
    elif flesch >= 30:
        label = "Difficult"
    else:
        label = "Very difficult"
    return {
        "flesch": round(flesch, 1),
        "grade": round(max(0.0, grade), 1),
        "gunning_fog": round(fog, 1),
        "smog": round(smog, 1),
        "label": label,
        "avg_sentence_length": round(avg_sentence, 1),
        "avg_syllables": round(avg_syll, 2),
        "complex_word_ratio": round(complex_words / n_words, 3),
    }


def diff_words(original: str, revised: str) -> list[dict[str, Any]]:
    """Word-level diff preserving whitespace for display."""
    def split(text: str) -> list[str]:
        return re.findall(r"\S+\s*|\s+", text)

    a, b = split(original), split(revised)
    matcher = SequenceMatcher(None, [x.strip() for x in a], [x.strip() for x in b], autojunk=False)
    ops: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            ops.append({"op": "equal", "text": "".join(a[i1:i2])})
        elif tag == "replace":
            ops.append({"op": "replace", "original": "".join(a[i1:i2]), "revised": "".join(b[j1:j2])})
        elif tag == "delete":
            ops.append({"op": "delete", "original": "".join(a[i1:i2])})
        elif tag == "insert":
            ops.append({"op": "insert", "revised": "".join(b[j1:j2])})
    return ops


def protected_spans(text: str) -> list[dict[str, Any]]:
    spans = []
    for m in PROTECT_RE.finditer(text):
        if m.end() > m.start():
            spans.append({"start": m.start(), "end": m.end(), "text": m.group(0), "kind": "protected"})
    # Merge overlapping matches.
    spans.sort(key=lambda s: (s["start"], s["end"]))
    merged: list[dict[str, Any]] = []
    for span in spans:
        if merged and span["start"] < merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], span["end"])
            merged[-1]["text"] = text[merged[-1]["start"]:merged[-1]["end"]]
        else:
            merged.append(span)
    return merged


def mask_protected(text: str) -> tuple[str, dict[str, str]]:
    """Replace protected spans with stable markers so rules can't alter them."""
    spans = protected_spans(text)
    if not spans:
        return text, {}
    mapping: dict[str, str] = {}
    pieces: list[str] = []
    last = 0
    for idx, span in enumerate(spans):
        marker = f"⟦P{idx}⟧"
        mapping[marker] = text[span["start"]:span["end"]]
        pieces.append(text[last:span["start"]])
        pieces.append(marker)
        last = span["end"]
    pieces.append(text[last:])
    return "".join(pieces), mapping


def unmask_protected(text: str, mapping: dict[str, str]) -> str:
    for marker, value in mapping.items():
        text = text.replace(marker, value)
    return text


def numbers(text: str) -> list[str]:
    return [m.group(0).strip().lower().replace(" ", "") for m in NUMBER_RE.finditer(text)]


def citations(text: str) -> list[str]:
    return [m.group(0).strip() for m in CITATION_RE.finditer(text)]


def urls(text: str) -> list[str]:
    return [m.group(0).rstrip(".,;:") for m in URL_RE.finditer(text)]


def quoted(text: str) -> list[str]:
    return [m.group(0) for m in QUOTE_RE.finditer(text)]


def _is_sentence_start(text: str, index: int) -> bool:
    prefix = text[:index].rstrip()
    return not prefix or prefix[-1] in ".!?;:"


def entities(text: str) -> list[str]:
    matches = list(ENTITY_RE.finditer(text))
    # A single capitalized word used only at the start of a sentence is usually
    # an ordinary word ("Answering…", "Results…"), not a name. Names that also
    # appear mid-sentence are kept.
    mid_sentence = {
        m.group(0).strip().lower()
        for m in matches
        if len(m.group(0).split()) == 1 and not _is_sentence_start(text, m.start())
    }
    found: list[str] = []
    for m in matches:
        value = m.group(0).strip()
        if len(value) < 2:
            continue
        parts = value.split()
        first = parts[0]
        if value in CAP_START_STOP or first in CAP_START_STOP:
            # Keep multi-word proper nouns that merely start with a common word,
            # e.g. "The Hague" is rare; prefer precision for preservation checks.
            if len(parts) < 2:
                continue
        if value.upper() == value and len(value) <= 2:
            continue
        if len(parts) > 1 and value.isupper():
            # Multi-word all-caps spans are usually headings, not names.
            continue
        if (
            len(parts) == 1
            and _is_sentence_start(text, m.start())
            and value.lower() not in mid_sentence
        ):
            continue
        found.append(value)
    # Deduplicate while preserving order.
    seen = set()
    out = []
    for value in found:
        key = value.lower()
        if key not in seen:
            seen.add(key)
            out.append(value)
    return out


def count_syllables_text(text: str) -> int:
    return sum(syllables(w) for w in words(text))


def safe_truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip() + "…"


def paragraph_of(sentence: dict[str, Any], text: str) -> str:
    if "paragraph_start" in sentence and "paragraph_end" in sentence:
        return text[sentence["paragraph_start"]:sentence["paragraph_end"]]
    return sentence["text"]


def split_into_chunks(text: str, max_chars: int = 1200, overlap: int = 150) -> list[dict[str, Any]]:
    """Chunk long text on sentence boundaries for transformer inference."""
    sents = sentence_spans(text)
    if not sents:
        return [{"start": 0, "end": len(text), "text": text}]
    chunks: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    current_len = 0
    for sent in sents:
        length = len(sent["text"])
        if current and current_len + length > max_chars:
            chunks.append(
                {
                    "start": current[0]["start"],
                    "end": current[-1]["end"],
                    "text": text[current[0]["start"]:current[-1]["end"]],
                }
            )
            # Keep one sentence of overlap for context, but avoid loops.
            current = current[-1:] if overlap > 0 else []
            current_len = len(current[0]["text"]) if current else 0
        current.append(sent)
        current_len += length
    if current:
        chunks.append(
            {
                "start": current[0]["start"],
                "end": current[-1]["end"],
                "text": text[current[0]["start"]:current[-1]["end"]],
            }
        )
    return chunks
