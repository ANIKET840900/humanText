"""Grammar and style endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..config import settings
from ..engines.grammar import apply_corrections, check_grammar
from ..services.history import log_usage, save_analysis
from .deps import require_user, should_save

router = APIRouter(prefix="/grammar", tags=["grammar"])


class GrammarPayload(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_text_chars)
    language: str = Field(default="auto", max_length=20)
    save: bool = True
    use_languagetool: bool = True
    title: str | None = Field(default=None, max_length=160)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text cannot be empty.")
        return value


class Correction(BaseModel):
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    replacement: str = Field(max_length=20000)


class ApplyPayload(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_text_chars)
    corrections: list[Correction] = Field(default_factory=list, max_length=3000)


@router.post("/check")
def check(payload: GrammarPayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        result = check_grammar(
            payload.text, language=payload.language, use_languagetool=payload.use_languagetool
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"The grammar checker failed ({type(exc).__name__})."
        ) from exc
    saved = should_save(user, payload.save)
    analysis_id = None
    if saved:
        analysis_id = save_analysis(user["id"], "grammar", payload.text, result, title=payload.title)
    log_usage(user["id"], (result.get("provider") or {}).get("name", "local"), "grammar", len(payload.text))
    return {**result, "analysis_id": analysis_id, "saved": saved}


@router.post("/apply")
def apply(payload: ApplyPayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    corrections = [c.model_dump() for c in payload.corrections]
    result = apply_corrections(payload.text, corrections)
    return result
