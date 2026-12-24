"""AI detection engine.

Pipeline:
1. Segment text and extract transparent stylometric features.
2. Score document chunks and sentences with the local neural model (if present).
3. Combine neural and stylometric evidence with explicit reliability shrinkage.
4. Produce per-sentence labels, explanations, paragraph aggregates, and caveats.

No random values, no fabricated provider scores, no forced 100% split.
"""
from __future__ import annotations

import math
import re
from typing import Any

from ..config import settings
from . import features as F
from .neural import ModelUnavailable, neural
from .text_utils import (
    paragraph_spans,
    sentence_spans,
    split_into_chunks,
    word_count,
    words,
)

MAX_NEURAL_SENTENCES = 500


def _is_probably_english(text: str) -> bool:
    sample = text[:5000]
    if not sample.strip():
        return True
    non_ascii = sum(1 for ch in sample if ord(ch) > 127)
    if non_ascii / max(1, len(sample)) > 0.12:
        return False
    common = {"the", "and", "of", "to", "in", "is", "that", "for", "with", "it", "as", "on", "this", "are", "be"}
    toks = [t.lower() for t in words(sample)[:400]]
    if not toks:
        return True
    ratio = sum(1 for t in toks if t in common) / len(toks)
    return ratio >= 0.06


def _classify(score: float, n_words: int, confidence: float, engine: str) -> tuple[str, str]:
    if n_words < 5 or confidence < 0.22:
        return "insufficient", "none"
    if engine == "stylometric":
        ai_cut, human_cut = 0.72, 0.36
    else:
        ai_cut, human_cut = 0.70, 0.30
    if score >= ai_cut:
        return "ai", "red"
    if score <= human_cut:
        return "human", "green"
    return "uncertain", "yellow"


def _sentence_confidence(
    score: float, n_words: int, neural_score: float | None, stylescore: float, evidence_count: int
) -> float:
    length = min(1.0, n_words / 24)
    margin = min(1.0, abs(score - 0.5) * 2)
    agreement = 1.0 if neural_score is None else max(0.0, 1.0 - abs(neural_score - stylescore))
    evidence = min(1.0, evidence_count / 3)
    conf = 0.16 + 0.30 * length + 0.20 * margin + 0.18 * agreement + 0.16 * evidence
    return round(max(0.05, min(0.96, conf)), 3)


def _reasons_for(
    sentence_feat: dict[str, Any],
    contribs: list[dict[str, Any]],
    doc_feat: dict[str, Any],
    label: str,
    words_n: int,
) -> list[str]:
    reasons: list[str] = []
    if words_n < 5:
        reasons.append("Too short for a reliable sentence-level estimate.")
    ai_contribs = [c for c in contribs if c["direction"] == "ai" and c["value"] >= 0.58]
    human_contribs = [c for c in contribs if c["direction"] == "human" and c["value"] >= 0.55]
    if label in {"ai", "uncertain"}:
        for c in ai_contribs[:3]:
            reasons.append(c["explanation"])
    if label in {"human", "uncertain"}:
        for c in human_contribs[:2]:
            reasons.append(c["explanation"])
    avg = doc_feat.get("avg_sentence_length", 0) or 0
    n = sentence_feat.get("words", 0)
    if avg and n:
        if n > avg * 1.7:
            reasons.append("This sentence is much longer than the document average.")
        elif n < avg * 0.5:
            reasons.append("This sentence is much shorter than the document average.")
    if sentence_feat.get("transition_hits", 0) >= 2:
        reasons.append("Multiple connective/transition phrases appear in one sentence.")
    if sentence_feat.get("ai_phrases"):
        examples = ", ".join(f"“{p}”" for p in sentence_feat["ai_phrases"][:3])
        reasons.append(f"Generic phrasing detected: {examples}.")
    if sentence_feat.get("numbers", 0) > 0 or sentence_feat.get("entities", 0) >= 2:
        reasons.append("Concrete numbers or named entities add specificity, a human-leaning signal.")
    if sentence_feat.get("question") or sentence_feat.get("exclamation"):
        reasons.append("A question or exclamation gives the sentence a more conversational rhythm.")
    if not reasons:
        reasons.append(
            "No single strong signal dominated; the estimate blends sentence-level evidence with the document context."
        )
    # De-duplicate while preserving order.
    seen = set()
    out = []
    for reason in reasons:
        if reason not in seen:
            seen.add(reason)
            out.append(reason)
    return out[:5]


def _paragraph_probabilities(
    paragraphs: list[dict[str, Any]], sentences: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_para: dict[int, list[dict[str, Any]]] = {}
    for sent in sentences:
        by_para.setdefault(sent["paragraph"], []).append(sent)
    out = []
    for para in paragraphs:
        sents = by_para.get(para["index"], [])
        total = sum(max(1, s["words"]) for s in sents) or 1
        ai_p = sum(s["ai_probability"] * max(1, s["words"]) for s in sents) / total if sents else 0.5
        counts = {"ai": 0, "human": 0, "uncertain": 0, "insufficient": 0}
        for s in sents:
            counts[s["label"]] = counts.get(s["label"], 0) + 1
        if len(sents) == 0:
            label = "insufficient"
        elif counts["ai"] / len(sents) >= 0.5:
            label = "ai"
        elif counts["human"] / len(sents) >= 0.5:
            label = "human"
        else:
            label = "mixed"
        notes = []
        if counts["ai"]:
            notes.append(f"{counts['ai']} of {len(sents)} sentences lean AI-associated.")
        if counts["human"]:
            notes.append(f"{counts['human']} of {len(sents)} sentences lean human-like.")
        if counts["uncertain"]:
            notes.append(f"{counts['uncertain']} sentences have mixed/uncertain signals.")
        out.append(
            {
                "index": para["index"],
                "start": para["start"],
                "end": para["end"],
                "text": para["text"],
                "ai_probability": round(ai_p, 4),
                "label": label,
                "sentence_count": len(sents),
                "counts": counts,
                "notes": notes,
            }
        )
    return out


def _sentence_human_score(feature: dict[str, Any]) -> float:
    n = max(1, int(feature.get("words") or 1))
    parts = [
        F.clamp(float(feature.get("contractions", 0)) / 2),
        F.clamp(float(feature.get("first_person", 0)) / 2),
        F.clamp(float(feature.get("human_marker_density", 0)) / 0.04),
        F.clamp(float(feature.get("numbers", 0)) / 3),
        F.clamp(float(feature.get("entities", 0)) / 3),
        1.0 if feature.get("question") or feature.get("exclamation") else 0.0,
        F.clamp((float(feature.get("punct_variety", 0)) - 1) / 5),
    ]
    weights = [0.18, 0.16, 0.13, 0.12, 0.13, 0.12, 0.16]
    score = sum(p * w for p, w in zip(parts, weights))
    score *= F.clamp(n / 18, 0.25, 1.0)
    return round(F.clamp(score), 4)


def analyze_text(text: str, language: str = "auto", deep: bool = False) -> dict[str, Any]:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise ValueError("Text is empty.")
    if len(text) > settings.max_text_chars:
        raise ValueError(f"Text exceeds the {settings.max_text_chars:,} character limit.")
    english = _is_probably_english(text) and (language in {"auto", "en", "en-us", "en-gb", "english"})
    sentences = sentence_spans(text)
    paragraphs = paragraph_spans(text)
    doc_feat = F.document_features(text, sentences, paragraphs)
    n_words = doc_feat["words"]

    stylo_doc, doc_contribs = F.stylometric_document_score(doc_feat)
    human_doc = F.human_signal_score(doc_feat)

    neural_doc: float | None = None
    neural_sentence_probs: dict[int, float] = {}
    neural_note: str | None = None
    # Load on demand so detection does not silently fall back to stylometric-only
    # when the model is installed but warmup has not finished yet.
    if english and sentences and settings.enable_neural_detector and not neural.available and neural.status in {"unloaded", "loading"}:
        neural.load()
    if english and neural.available and sentences:
        try:
            # Score document chunks (up to 20, evenly sampled for very long text).
            chunks = split_into_chunks(text, max_chars=1500)
            if len(chunks) > 20:
                step = max(1, len(chunks) / 20)
                chunks = [chunks[int(i * step)] for i in range(20)]
            chunk_probs = neural.score_texts([c["text"] for c in chunks], batch_size=6, max_length=512)
            weights = [max(1, len(words(c["text"]))) for c in chunks]
            neural_doc = sum(p * w for p, w in zip(chunk_probs, weights)) / sum(weights)

            # Score sentences. For very long documents, score the first N and
            # clearly flag that sentence-level neural scoring was capped.
            scored = sentences[:MAX_NEURAL_SENTENCES]
            batch = [s["text"] for s in scored]
            probs = neural.score_texts(batch, batch_size=12, max_length=256)
            for sent, prob in zip(scored, probs):
                neural_sentence_probs[sent["index"]] = prob
            if len(sentences) > MAX_NEURAL_SENTENCES:
                neural_note = (
                    f"Sentence-level neural scoring was limited to the first {MAX_NEURAL_SENTENCES} "
                    "sentences for performance; later sentences use stylometric signals and the "
                    "document prior."
                )
        except ModelUnavailable as exc:
            neural_note = f"Neural detector unavailable ({exc}); stylometric analysis only."
        except Exception as exc:  # keep the product usable even if inference fails
            neural_note = f"Neural inference failed ({type(exc).__name__}); stylometric analysis only."
    elif not english:
        neural_note = "The local neural detector is English-only; this report uses stylometric signals."

    engine = "neural+stylometric" if neural_doc is not None else "stylometric"

    # Combine document estimates.
    assistant_hits = int(doc_feat.get("assistant_hits") or 0)
    assistant_density = float(doc_feat.get("assistant_pattern_density") or 0.0)
    if neural_doc is not None:
        # Neural model is the primary signal when available; stylometrics calibrate it.
        agreement = 1.0 - abs(neural_doc - stylo_doc)
        neural_weight = 0.72 + 0.10 * agreement  # 0.72..0.82
        blended = neural_weight * neural_doc + (1.0 - neural_weight) * stylo_doc
        # If stylometric evidence is strongly AI-like, don't let a softer neural
        # score hide it (common for paraphrased/template AI text).
        if stylo_doc >= 0.72 and neural_doc < stylo_doc:
            ai_doc = max(blended, 0.45 * neural_doc + 0.55 * stylo_doc)
        # If neural is strongly AI-like but stylometrics look human, be cautious
        # (can happen with formulaic human writing); keep as mixed-evidence.
        elif neural_doc >= 0.78 and stylo_doc <= 0.40:
            ai_doc = 0.58 * neural_doc + 0.42 * stylo_doc
        # Known limitation: local RoBERTa can under-score some assistant/refusal
        # or policy-shaped AI text. When assistant scaffolding is present, avoid
        # presenting a confident "human" result from a low neural score alone.
        elif neural_doc <= 0.20 and (assistant_hits >= 2 or assistant_density >= 0.25):
            ai_doc = max(blended, 0.35 * neural_doc + 0.65 * stylo_doc)
            ai_doc = max(ai_doc, 0.42 if assistant_hits >= 3 else 0.34)
        else:
            ai_doc = blended
        ai_doc = F.clamp(ai_doc, 0.02, 0.98)
    else:
        ai_doc = F.clamp(stylo_doc, 0.02, 0.97)

    sentence_results: list[dict[str, Any]] = []
    for sent in sentences:
        feat = F.sentence_feature_dict(sent["text"])
        style_score, contribs = F.stylometric_sentence_score(feat, doc_feat)
        neural_score = neural_sentence_probs.get(sent["index"])
        n = int(feat.get("words") or 0)
        if neural_score is not None:
            reliability = F.clamp(n / 18, 0.15, 1.0)
            combined = (0.62 * neural_score + 0.23 * style_score + 0.15 * ai_doc)
            score = reliability * combined + (1 - reliability) * ai_doc
        elif neural_doc is not None:
            score = 0.72 * style_score + 0.28 * ai_doc
        else:
            score = style_score
        score = F.clamp(score, 0.01, 0.98)
        strong = sum(1 for c in contribs if c["value"] >= 0.66 and c["direction"] == "ai")
        # Do not let one isolated characteristic dominate.
        if strong < 2 and score > 0.68 and n >= 8:
            score = 0.62 + (score - 0.62) * 0.55
        confidence = _sentence_confidence(score, n, neural_score, style_score, strong)
        label, color = _classify(score, n, confidence, "stylometric" if neural_score is None and neural_doc is None else engine)
        human_score = _sentence_human_score(feat)
        reasons = _reasons_for(feat, contribs, doc_feat, label, n)
        sentence_results.append(
            {
                "index": sent["index"],
                "start": sent["start"],
                "end": sent["end"],
                "text": sent["text"],
                "paragraph": sent["paragraph"],
                "words": n,
                "ai_probability": round(score, 4),
                "human_probability": round(human_score, 4),
                "neural_probability": round(neural_score, 4) if neural_score is not None else None,
                "stylometric_probability": round(style_score, 4),
                "label": label,
                "color": color,
                "confidence": confidence,
                "strong_signal_count": strong,
                "reasons": reasons,
                "features": contribs,
                "raw_features": {
                    k: feat.get(k)
                    for k in (
                        "words", "type_token_ratio", "content_word_ratio", "transition_hits",
                        "ai_word_hits", "contractions", "first_person", "human_markers",
                        "numbers", "entities", "nominalizations", "subordinators",
                        "avg_word_length", "bigram_repetition",
                    )
                },
            }
        )

    counts = {"ai": 0, "human": 0, "uncertain": 0, "insufficient": 0}
    words_by_label = {"ai": 0, "human": 0, "uncertain": 0, "insufficient": 0}
    for sent in sentence_results:
        counts[sent["label"]] += 1
        words_by_label[sent["label"]] += max(1, sent["words"])
    total_words_scored = sum(words_by_label.values()) or 1
    ai_share = words_by_label["ai"] / total_words_scored
    human_share = words_by_label["human"] / total_words_scored
    uncertain_share = words_by_label["uncertain"] / total_words_scored

    sufficient = n_words >= 40 and (counts["ai"] + counts["human"] + counts["uncertain"]) >= 2
    if not sufficient:
        classification = "inconclusive"
        label = "Insufficient evidence"
    elif ai_share >= 0.62 or (ai_doc >= 0.72 and counts["ai"] >= counts["human"]):
        classification = "ai-leaning"
        label = "AI-leaning signals"
    elif (ai_share <= 0.18 and human_share >= 0.25) or (ai_doc <= 0.34 and human_share >= ai_share):
        classification = "human-leaning"
        label = "Human-leaning signals"
    else:
        classification = "mixed"
        label = "Mixed signals"

    # Safety rule: if the local neural model is very low-confidence on a
    # response-shaped text with assistant/disclaimer scaffolding, report mixed
    # evidence instead of a confident human-leaning result.
    if neural_doc is not None and neural_doc <= 0.20 and (assistant_hits >= 2 or assistant_density >= 0.25):
        if classification == "human-leaning" or ai_doc >= 0.33:
            classification = "mixed"
            label = "Mixed signals"

    agreement = 1.0 if neural_doc is None else max(0.0, 1.0 - abs(neural_doc - stylo_doc))
    margin = min(1.0, abs(ai_doc - 0.5) * 2)
    length_factor = min(1.0, n_words / 250)
    confidence_raw = 0.18 + 0.32 * length_factor + 0.18 * agreement + 0.20 * margin
    if neural_doc is None:
        confidence_raw = 0.12 + 0.30 * length_factor + 0.16 * margin
    if not sufficient:
        confidence_raw *= 0.55
    confidence = round(F.clamp(confidence_raw, 0.05, 0.96), 3)
    band = "low" if confidence < 0.45 else ("moderate" if confidence < 0.68 else "high")

    warnings: list[str] = [
        "AI-likelihood is a model estimate, not a verified authorship percentage. It is not proof that text was or was not written by AI.",
        "False positives are possible, especially for formulaic, technical, or non-native writing. Use this report as one piece of evidence, never as a verdict.",
    ]
    if n_words < 120:
        warnings.append("Short texts are inherently less reliable; treat sentence-level labels cautiously.")
    if not english:
        warnings.append("The neural model is English-only; this report uses language-agnostic stylometric signals.")
    elif neural_doc is None:
        warnings.append("The neural model was not available, so the estimate uses transparent stylometric signals only.")
    if neural_note:
        warnings.append(neural_note)
    if neural_doc is not None and neural_doc <= 0.20 and (assistant_hits >= 2 or assistant_density >= 0.25):
        warnings.append(
            "The local neural model gave this response-shaped text a low AI score, but assistant/disclaimer phrasing was detected. The result is reported as mixed evidence because no local detector can reliably verify authorship or match Turnitin/Copyleaks/ZeroGPT."
        )
    if ai_share > 0 and human_share > 0:
        warnings.append("The document contains a mix of signals; section-level differences matter more than the overall number.")
    warnings.append("Rewording text can change these signals but does not change who authored it.")

    methodology = [
        "Sentence and paragraph segmentation with offset tracking (sentence-level evidence, not only a whole-document score).",
        "Stylometric extraction: burstiness, lexical diversity, repetition, transition density, punctuation profile, contractions/person, nominalizations, readability, and coherence.",
        f"Local neural classifier inference ({settings.detector_model}) on document chunks and sentences when available." if neural_doc is not None else "Neural classifier was unavailable in this run; stylometric evidence only (lower confidence).",
        "Calibrated ensemble: neural probability is combined with stylometric evidence using agreement-aware weighting, short-text shrinkage, and multi-signal gating (no single cue dominates).",
        "Confidence reflects text length, neural/stylometric agreement, and distance from the decision boundary; uncertain/mixed results are reported explicitly instead of forced into AI/human.",
        "Limit: this is a local AI-likelihood estimate, not authorship proof and not Turnitin/Copyleaks/GPTZero.",
    ]

    paragraphs_out = _paragraph_probabilities(paragraphs, sentence_results)
    feature_table = []
    for c in sorted(doc_contribs, key=lambda x: x["weighted"], reverse=True):
        feature_table.append(
            {
                "key": c["key"],
                "label": c["label"],
                "raw": c["raw"],
                "value": c["value"],
                "direction": c["direction"],
                "weight": c["weight"],
                "explanation": c["explanation"],
            }
        )

    result: dict[str, Any] = {
        "kind": "deep" if deep else "ai",
        "engine": engine,
        "model": neural.info() if english else {
            "name": settings.detector_model,
            "status": "not_applicable",
            "available": False,
            "local": True,
            "limitations": "Neural model is English-only.",
        },
        "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "overall": {
            "ai_likelihood": round(ai_doc, 4),
            "ai_percent": round(ai_doc * 100, 1),
            "human_signal": round(human_doc, 4),
            "human_percent": round(human_doc * 100, 1),
            "confidence": confidence,
            "confidence_band": band,
            "classification": classification,
            "label": label,
            "words": n_words,
            "sentences": len(sentences),
            "paragraphs": len(paragraphs),
            "ai_sentences": counts["ai"],
            "human_sentences": counts["human"],
            "uncertain_sentences": counts["uncertain"],
            "insufficient_sentences": counts["insufficient"],
            "ai_word_share": round(ai_share, 4),
            "human_word_share": round(human_share, 4),
            "uncertain_word_share": round(uncertain_share, 4),
            "sufficient_evidence": sufficient,
            "neural_document_probability": round(neural_doc, 4) if neural_doc is not None else None,
            "stylometric_document_probability": round(stylo_doc, 4),
        },
        "sentences": sentence_results,
        "paragraphs": paragraphs_out,
        "document_features": {
            key: doc_feat[key]
            for key in (
                "words", "sentences", "paragraphs", "avg_sentence_length",
                "sentence_length_stdev", "sentence_length_cv", "sentence_length_range",
                "long_sentence_ratio", "short_sentence_ratio", "paragraph_length_cv",
                "sentence_start_diversity", "coherence_mean", "coherence_stdev",
                "transition_density", "transition_variety", "top_transitions",
                "ai_word_density", "human_marker_density", "contraction_rate",
                "first_person_rate", "second_person_rate", "passive_rate",
                "question_rate", "exclamation_rate", "dash_rate", "semicolon_rate",
                "comma_rate", "punct_variety", "repetition_rate",
                "repeated_content_words", "repeated_trigram_rate", "repeated_trigrams",
                "list_marker_rate", "readability", "vocabulary", "number_count",
                "entity_count", "quote_count", "sentence_lengths",
            )
            if key in doc_feat
        },
        "feature_table": feature_table,
        "warnings": warnings,
        "methodology": methodology,
        "sources_checked": None,
    }

    if deep:
        result["report"] = _deep_report(result, text, sentences, paragraphs)
    return result


def _deep_report(
    result: dict[str, Any], text: str, sentences: list[dict[str, Any]], paragraphs: list[dict[str, Any]]
) -> dict[str, Any]:
    sent_by_index = {s["index"]: s for s in result["sentences"]}
    para_metrics = F.paragraph_metrics(paragraphs, sentences, text)
    para_probs = {p["index"]: p for p in result["paragraphs"]}
    for metric in para_metrics:
        prob = para_probs.get(metric["index"])
        metric["ai_probability"] = prob["ai_probability"] if prob else None
        metric["label"] = prob["label"] if prob else "insufficient"
        metric["notes"] = prob["notes"] if prob else []

    # Adjacent paragraph coherence.
    para_texts = [p["text"] for p in paragraphs[:80]]
    if len(para_texts) > 1:
        from .text_utils import cosine_sparse, tfidf_vectors

        vecs = tfidf_vectors(para_texts)
        for i in range(len(para_metrics) - 1):
            para_metrics[i]["next_paragraph_coherence"] = round(cosine_sparse(vecs[i], vecs[i + 1]), 4)
    flagged = [
        {
            "sentence_index": s["index"],
            "start": s["start"],
            "end": s["end"],
            "text": s["text"],
            "severity": "high" if s["ai_probability"] >= 0.78 else ("medium" if s["ai_probability"] >= 0.68 else "low"),
            "ai_probability": s["ai_probability"],
            "reason": s["reasons"][0] if s["reasons"] else "Elevated combined signal.",
        }
        for s in sorted(result["sentences"], key=lambda x: x["ai_probability"], reverse=True)
        if s["label"] == "ai"
    ][:25]
    lengths = [int(x) for x in result["document_features"].get("sentence_lengths", [])]
    return {
        "paragraphs": para_metrics,
        "repetition": {
            "top_content_words": result["document_features"].get("repeated_content_words", []),
            "top_trigrams": result["document_features"].get("repeated_trigrams", []),
            "rate": result["document_features"].get("repetition_rate", 0),
            "trigram_rate": result["document_features"].get("repeated_trigram_rate", 0),
        },
        "style": {
            "sentence_length_histogram": F.histogram(lengths),
            "start_word_diversity": result["document_features"].get("sentence_start_diversity", 0),
            "punctuation": {
                "comma_rate": result["document_features"].get("comma_rate", 0),
                "semicolon_rate": result["document_features"].get("semicolon_rate", 0),
                "dash_rate": result["document_features"].get("dash_rate", 0),
                "question_rate": result["document_features"].get("question_rate", 0),
                "variety": result["document_features"].get("punct_variety", 0),
            },
            "readability": result["document_features"].get("readability", {}),
        },
        "timeline": [
            {"paragraph": p["index"], "ai_probability": p["ai_probability"], "label": p["label"]}
            for p in para_metrics
        ],
        "flagged": flagged,
        "summary": {
            "flagged_count": len(flagged),
            "repeated_phrases": len(result["document_features"].get("repeated_trigrams", [])),
            "most_ai_paragraph": max(
                (p for p in para_metrics if p.get("ai_probability") is not None),
                key=lambda p: p["ai_probability"],
                default=None,
            ),
        },
    }
