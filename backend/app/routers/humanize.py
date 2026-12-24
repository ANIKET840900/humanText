"""Humanization endpoints."""
from __future__ import annotations

import secrets
import threading
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..config import settings
from ..engines.humanizer import MODE_LABELS, humanize, regenerate_sentence
from ..services.history import log_usage, save_analysis
from .deps import require_user, should_save

router = APIRouter(prefix="/humanize", tags=["humanize"])

VALID_PROVIDERS = {"auto", "local", "llm", "openai", "ollama"}

# Long AI rewrites outlive proxy request limits when the app is exposed through a
# tunnel. Jobs run in a worker thread; the client polls a short endpoint.
_JOBS: dict[str, dict[str, Any]] = {}
_JOBS_LOCK = threading.Lock()
_JOB_TTL_SECONDS = 3600
_JOB_MAX_ACTIVE_PER_USER = 2


def _purge_jobs() -> None:
    cutoff = time.time() - _JOB_TTL_SECONDS
    with _JOBS_LOCK:
        expired = [job_id for job_id, job in _JOBS.items() if job.get("updated", 0) < cutoff]
        for job_id in expired:
            _JOBS.pop(job_id, None)


def _set_job(job_id: str, **fields: Any) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is not None:
            job.update(fields)
            job["updated"] = time.time()


def _run_job(job_id: str, payload: "HumanizePayload", user: dict[str, Any]) -> None:
    _set_job(job_id, status="running")
    try:
        result = humanize(
            payload.text,
            mode=payload.mode,
            language=payload.language,
            provider=payload.provider,
            seed=payload.seed,
        )
        saved = should_save(user, payload.save)
        analysis_id = None
        if saved:
            analysis_id = save_analysis(user["id"], "humanize", payload.text, result, title=payload.title)
        log_usage(user["id"], f"humanizer:{result.get('engine', 'local')}", result.get("mode", "balanced"), len(payload.text))
        _set_job(job_id, status="done", result={**result, "analysis_id": analysis_id, "saved": saved})
    except ValueError as exc:
        _set_job(job_id, status="error", error=str(exc))
    except Exception as exc:
        _set_job(
            job_id,
            status="error",
            error=f"The humanizer failed ({type(exc).__name__}). The original text was not changed.",
        )



class HumanizePayload(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_text_chars)
    mode: str = Field(default="balanced", max_length=30)
    language: str = Field(default="auto", max_length=20)
    provider: str = Field(default="auto", max_length=20)
    save: bool = True
    title: str | None = Field(default=None, max_length=160)
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Text cannot be empty.")
        return value

    @field_validator("mode")
    @classmethod
    def _mode(cls, value: str) -> str:
        value = (value or "balanced").strip().lower()
        return value if value in MODE_LABELS else "balanced"

    @field_validator("provider")
    @classmethod
    def _provider(cls, value: str) -> str:
        value = (value or "auto").strip().lower()
        return value if value in VALID_PROVIDERS else "auto"


class SentencePayload(BaseModel):
    sentence: str = Field(min_length=1, max_length=6000)
    context: str = Field(default="", max_length=20000)
    mode: str = Field(default="balanced", max_length=30)
    seed: int | None = None


@router.post("")
def run_humanize(payload: HumanizePayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        result = humanize(
            payload.text,
            mode=payload.mode,
            language=payload.language,
            provider=payload.provider,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"The humanizer failed ({type(exc).__name__}). The original text was not changed.",
        ) from exc
    saved = should_save(user, payload.save)
    analysis_id = None
    if saved:
        analysis_id = save_analysis(user["id"], "humanize", payload.text, result, title=payload.title)
    log_usage(user["id"], f"humanizer:{result.get('engine', 'local')}", result.get("mode", "balanced"), len(payload.text))
    return {**result, "analysis_id": analysis_id, "saved": saved}


@router.post("/jobs", status_code=202)
def start_humanize_job(payload: HumanizePayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    """Start a rewrite in the background and return a pollable job id."""
    _purge_jobs()
    with _JOBS_LOCK:
        active = sum(
            1
            for job in _JOBS.values()
            if job.get("user_id") == user["id"] and job.get("status") in {"queued", "running"}
        )
    if active >= _JOB_MAX_ACTIVE_PER_USER:
        raise HTTPException(
            status_code=429,
            detail="Two rewrites are already running. Wait for one to finish before starting another.",
        )
    job_id = secrets.token_urlsafe(18)
    with _JOBS_LOCK:
        _JOBS[job_id] = {
            "id": job_id,
            "user_id": user["id"],
            "status": "queued",
            "mode": payload.mode,
            "result": None,
            "error": None,
            "created": time.time(),
            "updated": time.time(),
        }
    threading.Thread(target=_run_job, args=(job_id, payload, user), daemon=True, name=f"humanize-{job_id[:6]}").start()
    return {"id": job_id, "status": "queued", "poll": f"/api/humanize/jobs/{job_id}"}


@router.get("/jobs/{job_id}")
def get_humanize_job(job_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    _purge_jobs()
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is None or job.get("user_id") != user["id"]:
            raise HTTPException(status_code=404, detail="This rewrite job was not found or has expired.")
        return {
            "id": job["id"],
            "status": job["status"],
            "mode": job.get("mode"),
            "result": job.get("result"),
            "error": job.get("error"),
        }


@router.post("/sentence")
def run_sentence(payload: SentencePayload, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    try:
        result = regenerate_sentence(
            payload.sentence,
            context=payload.context,
            mode=payload.mode if payload.mode in MODE_LABELS else "balanced",
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    log_usage(user["id"], "humanizer:local", "sentence", len(payload.sentence))
    return result
