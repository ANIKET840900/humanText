"""AI-signal and deep-scan endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..config import settings
from ..engines.detector import analyze_text
from ..services.documents import get_document
from ..services.history import log_usage, save_analysis
from .deps import require_user, should_save

router = APIRouter(prefix="/analyze", tags=["analysis"])


class AnalyzePayload(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_text_chars)
    language: str = Field(default="auto", max_length=20)
    save: bool = True
    title: str | None = Field(default=None, max_length=160)
    document_id: str | None = Field(default=None, max_length=64)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text cannot be empty.")
        return value

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        return (value or "auto").strip().lower()[:20] or "auto"


def _run(payload: AnalyzePayload, user: dict[str, Any], deep: bool) -> dict[str, Any]:
    if payload.document_id:
        get_document(user["id"], payload.document_id, include_content=False)
    try:
        result = analyze_text(payload.text, language=payload.language, deep=deep)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # never leak a stack trace to the client
        raise HTTPException(
            status_code=500,
            detail=f"The analysis engine failed ({type(exc).__name__}). Try a shorter text or disable the neural model.",
        ) from exc
    kind = "deep" if deep else "ai"
    saved = should_save(user, payload.save)
    analysis_id = None
    if saved:
        analysis_id = save_analysis(
            user["id"], kind, payload.text, result, title=payload.title, document_id=payload.document_id
        )
    log_usage(user["id"], result.get("engine", "detector"), kind, result.get("overall", {}).get("words", 0))
    return {**result, "analysis_id": analysis_id, "saved": saved}


@router.post("/ai")
def analyze_ai(payload: AnalyzePayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return _run(payload, user, deep=False)


@router.post("/deep")
def analyze_deep(payload: AnalyzePayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return _run(payload, user, deep=True)
