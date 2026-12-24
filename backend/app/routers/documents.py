"""Document library, upload, and download endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..config import settings
from ..services.documents import (
    delete_document,
    extract_upload,
    get_document,
    list_documents,
    save_document,
    update_document,
)
from ..services.export import MEDIA_TYPES, export_document, slugify
from .deps import require_user

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentPayload(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=settings.max_text_chars)
    kind: str = Field(default="txt", max_length=12)


class DocumentUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    text: str | None = Field(default=None, max_length=settings.max_text_chars)


@router.get("")
def index(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"items": list_documents(user["id"])}


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    save: bool = Form(True),
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB limit.",
        )
    extracted = extract_upload(file.filename or "document.txt", data)
    document_id = None
    if save:
        item = save_document(user["id"], extracted["name"], extracted["text"], extracted["kind"])
        document_id = item["id"]
    return {
        **extracted,
        "document_id": document_id,
        "saved": bool(document_id),
    }


@router.post("")
def create(payload: DocumentPayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    item = save_document(user["id"], payload.name, payload.text, payload.kind or "txt")
    return {"item": item}


@router.get("/{document_id}")
def detail(document_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"item": get_document(user["id"], document_id)}


@router.patch("/{document_id}")
def update(document_id: str, payload: DocumentUpdate, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    item = update_document(user["id"], document_id, name=payload.name, text=payload.text)
    return {"item": item}


@router.delete("/{document_id}")
def remove(document_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    delete_document(user["id"], document_id)
    return {"ok": True}


@router.get("/{document_id}/download")
def download(
    document_id: str,
    format: str = Query(default="txt", pattern="^(txt|md|docx|pdf)$"),
    user: dict[str, Any] = Depends(require_user),
) -> Response:
    item = get_document(user["id"], document_id)
    content, media_type, filename = export_document(item["content"], format, item["name"])
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{slugify(item["name"], "document")}.{format}"'},
    )
