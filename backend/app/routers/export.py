"""Export endpoints for documents and analysis reports."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from ..config import settings
from ..services.export import export_document, export_report, slugify
from .deps import require_user

router = APIRouter(prefix="/export", tags=["export"])


class DocumentExport(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_text_chars)
    title: str = Field(default="document", max_length=160)
    format: str = Field(default="txt", pattern="^(txt|md|docx|pdf)$")


class ReportExport(BaseModel):
    kind: str = Field(default="ai", max_length=30)
    title: str = Field(default="HumanText report", max_length=160)
    result: dict[str, Any]
    format: str = Field(default="pdf", pattern="^(json|md|pdf)$")

    @field_validator("result")
    @classmethod
    def _result(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("Report result cannot be empty.")
        return value


@router.post("/document")
def document(payload: DocumentExport, user: dict[str, Any] = Depends(require_user)) -> Response:
    try:
        content, media_type, filename = export_document(payload.text, payload.format, payload.title)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Export failed ({type(exc).__name__}).") from exc
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/report")
def report(payload: ReportExport, user: dict[str, Any] = Depends(require_user)) -> Response:
    try:
        content, media_type, filename = export_report(
            payload.kind, payload.result, payload.format, payload.title
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report export failed ({type(exc).__name__}).") from exc
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
