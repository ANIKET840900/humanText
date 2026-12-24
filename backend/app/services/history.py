"""Analysis history, dashboard aggregation, and usage logging."""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from ..db import execute, fetch_all, fetch_one, load_json, now_iso
from ..engines.text_utils import safe_truncate, word_count
from ..security import new_id


def derive_title(text: str, fallback: str = "Untitled analysis") -> str:
    for line in (text or "").splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return safe_truncate(line, 80)
    return fallback


def summarize_result(kind: str, result: dict[str, Any], text: str) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "kind": kind,
        "words": word_count(text),
        "chars": len(text),
    }
    if kind in {"ai", "deep"}:
        overall = result.get("overall") or {}
        summary.update(
            {
                "ai_percent": overall.get("ai_percent"),
                "human_percent": overall.get("human_percent"),
                "confidence": overall.get("confidence"),
                "confidence_band": overall.get("confidence_band"),
                "classification": overall.get("classification"),
                "label": overall.get("label"),
                "ai_sentences": overall.get("ai_sentences"),
                "human_sentences": overall.get("human_sentences"),
                "uncertain_sentences": overall.get("uncertain_sentences"),
                "engine": result.get("engine"),
                "flagged": (result.get("report") or {}).get("summary", {}).get("flagged_count")
                if kind == "deep" else None,
            }
        )
    elif kind == "humanize":
        preservation = result.get("preservation") or {}
        stats = result.get("stats") or {}
        summary.update(
            {
                "mode": result.get("mode"),
                "mode_label": result.get("mode_label"),
                "engine": result.get("engine"),
                "changes": stats.get("change_count"),
                "similarity": preservation.get("similarity"),
                "verdict": preservation.get("verdict"),
                "word_delta": stats.get("word_delta"),
            }
        )
    elif kind == "grammar":
        stats = result.get("stats") or {}
        summary.update(
            {
                "total": stats.get("total"),
                "critical": stats.get("critical"),
                "warnings": stats.get("warnings"),
                "style": stats.get("style"),
                "engine": result.get("engine"),
                "provider": (result.get("provider") or {}).get("name"),
                "flesch": (result.get("readability") or {}).get("flesch"),
            }
        )
    elif kind == "plagiarism":
        overall = result.get("overall") or {}
        summary.update(
            {
                "similarity": overall.get("similarity"),
                "risk": overall.get("risk"),
                "matched_passages": overall.get("matched_passage_count"),
                "matched_sentences": overall.get("matched_sentences"),
                "engine": result.get("engine"),
            }
        )
    return summary


def save_analysis(
    user_id: str,
    kind: str,
    text: str,
    result: dict[str, Any],
    title: str | None = None,
    document_id: str | None = None,
) -> str:
    analysis_id = new_id()
    summary = summarize_result(kind, result, text)
    execute(
        """INSERT INTO analyses
           (id, user_id, document_id, kind, title, input_text, result_json, summary_json, word_count, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            analysis_id,
            user_id,
            document_id,
            kind,
            (title or derive_title(text))[:160],
            text,
            json.dumps(result, ensure_ascii=False, default=str),
            json.dumps(summary, ensure_ascii=False, default=str),
            summary["words"],
            now_iso(),
        ),
    )
    return analysis_id


def list_analyses(user_id: str, kind: str | None = None, limit: int = 20, offset: int = 0) -> dict[str, Any]:
    params: list[Any] = [user_id]
    where = "WHERE user_id = ?"
    if kind and kind != "all":
        where += " AND kind = ?"
        params.append(kind)
    total_row = fetch_one(f"SELECT COUNT(*) AS n FROM analyses {where}", tuple(params))
    rows = fetch_all(
        f"""SELECT id, kind, title, summary_json, word_count, document_id, created_at
            FROM analyses {where} ORDER BY created_at DESC LIMIT ? OFFSET ?""",
        tuple(params + [limit, offset]),
    )
    items = []
    for row in rows:
        items.append(
            {
                "id": row["id"],
                "kind": row["kind"],
                "title": row["title"],
                "summary": load_json(row["summary_json"], {}) or {},
                "word_count": row["word_count"],
                "document_id": row["document_id"],
                "created_at": row["created_at"],
            }
        )
    return {"items": items, "total": int(total_row["n"]) if total_row else 0, "limit": limit, "offset": offset}


def get_analysis(user_id: str, analysis_id: str) -> dict[str, Any]:
    row = fetch_one("SELECT * FROM analyses WHERE id = ? AND user_id = ?", (analysis_id, user_id))
    if not row:
        raise HTTPException(status_code=404, detail="Analysis not found.")
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "document_id": row["document_id"],
        "input_text": row["input_text"],
        "result": load_json(row["result_json"], {}) or {},
        "summary": load_json(row["summary_json"], {}) or {},
        "word_count": row["word_count"],
        "created_at": row["created_at"],
    }


def delete_analysis(user_id: str, analysis_id: str) -> None:
    count = execute("DELETE FROM analyses WHERE id = ? AND user_id = ?", (analysis_id, user_id))
    if not count:
        raise HTTPException(status_code=404, detail="Analysis not found.")


def clear_history(user_id: str) -> int:
    return execute("DELETE FROM analyses WHERE user_id = ?", (user_id,))


def log_usage(user_id: str, provider: str, action: str, units: int = 0) -> None:
    try:
        execute(
            "INSERT INTO usage_events (user_id, provider, action, units, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, provider[:60], action[:60], max(0, int(units or 0)), now_iso()),
        )
    except Exception:
        # Usage logging must never break a user-facing request.
        pass


def usage_summary(user_id: str, days: int = 30) -> dict[str, Any]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).replace(microsecond=0).isoformat()
    rows = fetch_all(
        """SELECT provider, action, COUNT(*) AS calls, COALESCE(SUM(units), 0) AS units
           FROM usage_events WHERE user_id = ? AND created_at >= ?
           GROUP BY provider, action ORDER BY calls DESC""",
        (user_id, cutoff),
    )
    total = sum(int(r["calls"]) for r in rows)
    return {
        "window_days": days,
        "total_calls": total,
        "by_provider": [
            {
                "provider": r["provider"],
                "action": r["action"],
                "calls": int(r["calls"]),
                "units": int(r["units"]),
            }
            for r in rows
        ],
    }


def dashboard(user_id: str) -> dict[str, Any]:
    counts = fetch_one(
        """SELECT
             (SELECT COUNT(*) FROM analyses WHERE user_id = ?) AS analyses,
             (SELECT COUNT(*) FROM documents WHERE user_id = ?) AS documents,
             (SELECT COALESCE(SUM(word_count), 0) FROM analyses WHERE user_id = ?) AS words,
             (SELECT COUNT(*) FROM reference_docs WHERE user_id = ?) AS references_
        """,
        (user_id, user_id, user_id, user_id),
    ) or {}

    by_kind_rows = fetch_all(
        "SELECT kind, COUNT(*) AS n FROM analyses WHERE user_id = ? GROUP BY kind", (user_id,)
    )
    by_kind = {r["kind"]: int(r["n"]) for r in by_kind_rows}

    recent_rows = fetch_all(
        """SELECT id, kind, title, summary_json, word_count, created_at
           FROM analyses WHERE user_id = ? ORDER BY created_at DESC LIMIT 8""",
        (user_id,),
    )
    recent = [
        {
            "id": r["id"],
            "kind": r["kind"],
            "title": r["title"],
            "summary": load_json(r["summary_json"], {}) or {},
            "word_count": r["word_count"],
            "created_at": r["created_at"],
        }
        for r in recent_rows
    ]

    ai_reports = 0
    ai_leaning = 0
    human_leaning = 0
    for item in recent:
        if item["kind"] in {"ai", "deep"}:
            ai_reports += 1
            classification = (item["summary"] or {}).get("classification")
            if classification == "ai-leaning":
                ai_leaning += 1
            elif classification == "human-leaning":
                human_leaning += 1

    # Daily activity for the last 14 days.
    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=i)) for i in range(13, -1, -1)]
    activity_rows = fetch_all(
        "SELECT created_at FROM analyses WHERE user_id = ? AND created_at >= ?",
        (user_id, (datetime.now(timezone.utc) - timedelta(days=14)).replace(microsecond=0).isoformat()),
    )
    per_day: Counter[str] = Counter()
    for row in activity_rows:
        per_day[str(row["created_at"])[:10]] += 1
    activity = [
        {"date": d.isoformat(), "label": d.strftime("%b %d"), "count": per_day.get(d.isoformat(), 0)}
        for d in days
    ]

    return {
        "totals": {
            "analyses": int(counts.get("analyses", 0)),
            "documents": int(counts.get("documents", 0)),
            "words": int(counts.get("words", 0)),
            "references": int(counts.get("references_", 0)),
            "ai_reports_recent": ai_reports,
            "ai_leaning_recent": ai_leaning,
            "human_leaning_recent": human_leaning,
        },
        "by_kind": by_kind,
        "recent": recent,
        "activity": activity,
        "tips": _dashboard_tips(by_kind, int(counts.get("analyses", 0))),
    }


def _dashboard_tips(by_kind: dict[str, int], total: int) -> list[str]:
    tips = []
    if total == 0:
        tips.append("Paste text into the Detector or upload a document to create your first report.")
    if by_kind.get("ai", 0) + by_kind.get("deep", 0) == 0 and total > 0:
        tips.append("Run an AI-signal analysis to see sentence-level evidence, not just a single number.")
    if by_kind.get("plagiarism", 0) == 0:
        tips.append("Add reference documents to your library so originality checks compare against your own sources.")
    if by_kind.get("grammar", 0) == 0:
        tips.append("Use the Grammar view to catch spelling, agreement, and clarity issues before exporting.")
    tips.append("Every report includes confidence and caveats. Read them before acting on a score.")
    return tips
