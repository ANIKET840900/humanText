"""Originality / plagiarism endpoints and reference library."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..config import settings
from ..db import execute, fetch_all, fetch_one, now_iso
from ..engines.plagiarism import check_plagiarism
from ..engines.text_utils import safe_truncate, word_count
from ..security import new_id
from ..services.history import log_usage, save_analysis
from .deps import require_user, should_save

router = APIRouter(prefix="/plagiarism", tags=["plagiarism"])

MAX_REFERENCES = 100


class PlagiarismPayload(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_text_chars)
    language: str = Field(default="auto", max_length=20)
    use_wiki: bool = True
    use_web: bool = False
    save: bool = True
    title: str | None = Field(default=None, max_length=160)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text cannot be empty.")
        return value


class ReferencePayload(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    source_url: str | None = Field(default=None, max_length=1000)
    content: str = Field(min_length=30, max_length=settings.max_text_chars)


def _user_references(user_id: str) -> list[dict[str, Any]]:
    return fetch_all(
        "SELECT id, title, source_url, content FROM reference_docs WHERE user_id = ? ORDER BY created_at ASC",
        (user_id,),
    )


@router.post("/check")
def check(payload: PlagiarismPayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    references = _user_references(user["id"])
    try:
        result = check_plagiarism(
            payload.text,
            references=references,
            use_wiki=payload.use_wiki,
            use_web=payload.use_web,
            language=payload.language,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"The originality check failed ({type(exc).__name__}). No similarity score was fabricated.",
        ) from exc
    saved = should_save(user, payload.save)
    analysis_id = None
    if saved:
        analysis_id = save_analysis(user["id"], "plagiarism", payload.text, result, title=payload.title)
    log_usage(user["id"], "plagiarism", "check", len(payload.text))
    return {**result, "analysis_id": analysis_id, "saved": saved}


@router.get("/references")
def list_references(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    rows = fetch_all(
        """SELECT id, title, source_url, content, created_at FROM reference_docs
           WHERE user_id = ? ORDER BY created_at DESC""",
        (user["id"],),
    )
    items = [
        {
            "id": row["id"],
            "title": row["title"],
            "source_url": row["source_url"],
            "chars": len(row["content"]),
            "words": word_count(row["content"]),
            "preview": safe_truncate(" ".join(row["content"].split()), 180),
            "created_at": row["created_at"],
        }
        for row in rows
    ]
    return {"items": items, "total": len(items), "limit": MAX_REFERENCES}


@router.post("/references")
def add_reference(payload: ReferencePayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    count = fetch_one("SELECT COUNT(*) AS n FROM reference_docs WHERE user_id = ?", (user["id"],))
    if count and int(count["n"]) >= MAX_REFERENCES:
        raise HTTPException(
            status_code=400,
            detail=f"Your reference library is limited to {MAX_REFERENCES} documents. Remove one first.",
        )
    title = payload.title.strip()
    content = payload.content.strip()
    if not title or not content:
        raise HTTPException(status_code=400, detail="Title and content are required.")
    source_url = (payload.source_url or "").strip() or None
    if source_url and not source_url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Source URL must start with http:// or https://.")
    ref_id = new_id()
    execute(
        """INSERT INTO reference_docs (id, user_id, title, source_url, content, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (ref_id, user["id"], title, source_url, content, now_iso()),
    )
    return {
        "item": {
            "id": ref_id,
            "title": title,
            "source_url": source_url,
            "chars": len(content),
            "words": word_count(content),
            "preview": safe_truncate(" ".join(content.split()), 180),
        }
    }


@router.delete("/references/{reference_id}")
def delete_reference(reference_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    count = execute("DELETE FROM reference_docs WHERE id = ? AND user_id = ?", (reference_id, user["id"]))
    if not count:
        raise HTTPException(status_code=404, detail="Reference not found.")
    return {"ok": True}
