"""Document ingestion, storage helpers, and safe file handling."""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile

from ..config import settings
from ..db import execute, fetch_all, fetch_one, now_iso
from ..security import new_id
from ..engines.text_utils import word_count

ALLOWED_EXTENSIONS = {".txt", ".md", ".docx", ".pdf"}
MAX_NAME = 160


def clean_name(name: str, fallback: str = "document") -> str:
    name = Path(name or fallback).name
    name = re.sub(r"[^\w\s.\-()]+", "_", name, flags=re.UNICODE).strip(" .")
    return (name or fallback)[:MAX_NAME]


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            if "\x00" in text:
                continue
            return text
        except UnicodeDecodeError:
            continue
    raise HTTPException(status_code=400, detail="Could not decode the text file. Use UTF-8, UTF-16, or Latin-1.")


def extract_docx(data: bytes) -> str:
    if not data.startswith(b"PK"):
        raise HTTPException(status_code=400, detail="That file is not a valid DOCX document.")
    try:
        import docx
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read the DOCX file: {exc}") from exc
    parts = []
    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower() if para.style else ""
        if style.startswith("heading"):
            parts.append(f"\n{text}\n")
        else:
            parts.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n\n".join(parts)


def extract_pdf(data: bytes) -> str:
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="That file is not a valid PDF document.")
    try:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Could not read the PDF file: {exc}") from exc
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            raise HTTPException(status_code=400, detail="Encrypted PDFs are not supported. Remove the password and try again.")
    parts = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            continue
        if text.strip():
            parts.append(text.strip())
    return "\n\n".join(parts)


def extract_upload(filename: str, data: bytes) -> dict[str, Any]:
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB limit.",
        )
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    name = clean_name(filename)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported file type. Upload TXT, MD, DOCX, or PDF.")
    if ext in {".txt", ".md"}:
        text = _decode_text(data)
        kind = ext.lstrip(".")
    elif ext == ".docx":
        text = extract_docx(data)
        kind = "docx"
    else:
        text = extract_pdf(data)
        kind = "pdf"
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        raise HTTPException(
            status_code=422,
            detail="No extractable text was found. Scanned PDFs need OCR, which is not included.",
        )
    if len(text) > settings.max_text_chars:
        raise HTTPException(
            status_code=413,
            detail=f"Extracted text exceeds the {settings.max_text_chars:,} character limit.",
        )
    return {
        "text": text,
        "name": name,
        "kind": kind,
        "words": word_count(text),
        "chars": len(text),
    }


def save_document(user_id: str, name: str, text: str, kind: str = "txt") -> dict[str, Any]:
    if not text.strip():
        raise HTTPException(status_code=400, detail="Document text is empty.")
    if len(text) > settings.max_text_chars:
        raise HTTPException(status_code=413, detail="Document is too large.")
    doc_id = new_id()
    ts = now_iso()
    execute(
        """INSERT INTO documents (id, user_id, name, kind, content, word_count, char_count, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (doc_id, user_id, clean_name(name, "document.txt"), kind, text, word_count(text), len(text), ts, ts),
    )
    item = fetch_one("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
    assert item is not None
    return serialise_document(item)


def serialise_document(row: dict[str, Any], include_content: bool = False) -> dict[str, Any]:
    out = {
        "id": row["id"],
        "name": row["name"],
        "kind": row["kind"],
        "word_count": row["word_count"],
        "char_count": row["char_count"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_content:
        out["content"] = row["content"]
    return out


def list_documents(user_id: str) -> list[dict[str, Any]]:
    rows = fetch_all("SELECT * FROM documents WHERE user_id = ? ORDER BY updated_at DESC", (user_id,))
    return [serialise_document(r) for r in rows]


def get_document(user_id: str, doc_id: str, include_content: bool = True) -> dict[str, Any]:
    row = fetch_one("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
    if not row:
        raise HTTPException(status_code=404, detail="Document not found.")
    return serialise_document(row, include_content=include_content)


def update_document(user_id: str, doc_id: str, name: str | None = None, text: str | None = None) -> dict[str, Any]:
    current = fetch_one("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
    if not current:
        raise HTTPException(status_code=404, detail="Document not found.")
    new_name = clean_name(name) if name else current["name"]
    new_text = current["content"] if text is None else text
    if text is not None and len(text) > settings.max_text_chars:
        raise HTTPException(status_code=413, detail="Document is too large.")
    execute(
        "UPDATE documents SET name = ?, content = ?, word_count = ?, char_count = ?, updated_at = ? WHERE id = ? AND user_id = ?",
        (new_name, new_text, word_count(new_text), len(new_text), now_iso(), doc_id, user_id),
    )
    return get_document(user_id, doc_id)


def delete_document(user_id: str, doc_id: str) -> None:
    count = execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (doc_id, user_id))
    if not count:
        raise HTTPException(status_code=404, detail="Document not found.")
