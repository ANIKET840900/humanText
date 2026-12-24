"""Dashboard, history, settings, provider status, metadata, and health."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..config import settings
from ..db import fetch_one, purge_old_analyses, save_user_settings, user_settings
from ..engines.humanizer import MODE_GUIDE, MODE_LABELS
from ..engines.neural import embeddings, neural
from ..services.history import (
    clear_history,
    dashboard,
    delete_analysis,
    get_analysis,
    list_analyses,
    usage_summary,
)
from .deps import clamp_limit, require_user

router = APIRouter(tags=["system"])


class SettingsUpdate(BaseModel):
    theme: str | None = Field(default=None, pattern="^(dark|light|system)$")
    language: str | None = Field(default=None, max_length=20)
    humanizer_mode: str | None = Field(default=None, max_length=30)
    save_history: bool | None = None
    retention_days: int | None = Field(default=None, ge=0, le=365)
    use_wikipedia: bool | None = None
    reduce_motion: bool | None = None
    purge_now: bool | None = None


@router.get("/dashboard")
def get_dashboard(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return dashboard(user["id"])


@router.get("/history")
def history(
    kind: str = Query(default="all", max_length=30),
    limit: int = Query(default=20),
    offset: int = Query(default=0, ge=0),
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    return list_analyses(user["id"], kind=kind, limit=clamp_limit(limit, 20, 100), offset=offset)


@router.get("/history/{analysis_id}")
def history_detail(analysis_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return get_analysis(user["id"], analysis_id)


@router.delete("/history/{analysis_id}")
def history_delete(analysis_id: str, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    delete_analysis(user["id"], analysis_id)
    return {"ok": True}


@router.delete("/history")
def history_clear(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    deleted = clear_history(user["id"])
    return {"ok": True, "deleted": deleted}


@router.get("/settings")
def get_settings(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {
        "settings": user_settings(user),
        "options": {
            "themes": ["dark", "light", "system"],
            "retention_days": {"min": 0, "max": 365, "note": "0 keeps history indefinitely until you delete it."},
            "humanizer_modes": [
                {"id": key, "label": label, "description": MODE_GUIDE.get(key, "")} for key, label in MODE_LABELS.items()
            ],
        },
    }


@router.patch("/settings")
def patch_settings(payload: SettingsUpdate, user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    purge_now = bool(updates.pop("purge_now", False))
    if "language" in updates and updates["language"] is not None:
        updates["language"] = (updates["language"] or "auto").strip().lower()[:20] or "auto"
    if "humanizer_mode" in updates and updates["humanizer_mode"] is not None:
        if updates["humanizer_mode"] not in MODE_LABELS:
            raise HTTPException(status_code=400, detail="Unknown humanizer mode.")
    settings_now = save_user_settings(user["id"], updates)
    purged = 0
    if purge_now:
        purged = purge_old_analyses(user["id"], int(settings_now.get("retention_days", 30)))
    return {"settings": settings_now, "purged": purged}


def _provider_row(
    provider_id: str,
    name: str,
    status: str,
    configured: bool,
    detail: str,
    requires_key: bool = False,
    local: bool = False,
) -> dict[str, Any]:
    return {
        "id": provider_id,
        "name": name,
        "status": status,
        "configured": configured,
        "detail": detail,
        "requires_key": requires_key,
        "local": local,
    }


@router.get("/providers")
def providers(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    config = settings.provider_status()
    rows: list[dict[str, Any]] = []
    rows.append(
        _provider_row(
            "neural_detector",
            "Local neural AI detector",
            neural.status,
            settings.enable_neural_detector,
            (
                f"{settings.detector_model}. HC3-trained English model; estimates, not proof. "
                + (neural.error or "")
            ).strip(),
            local=True,
        )
    )
    rows.append(
        _provider_row(
            "embeddings",
            "Local semantic embeddings",
            embeddings.status,
            settings.enable_embeddings,
            f"{settings.embedding_model}. Used for meaning-preservation similarity.",
            local=True,
        )
    )
    lt = config["languagetool"]
    rows.append(
        _provider_row(
            "languagetool",
            "LanguageTool grammar API",
            "configured" if lt["configured"] else "disabled",
            lt["configured"],
            (
                "Self-hosted LanguageTool endpoint."
                if lt.get("self_host")
                else "Public LanguageTool endpoint (about 20 requests/min, 20k chars/request)."
            ),
        )
    )
    rows.append(
        _provider_row(
            "wikipedia",
            "Wikipedia originality source",
            "configured" if config["wikipedia"]["configured"] else "disabled",
            config["wikipedia"]["configured"],
            "Public MediaWiki API. Checks live articles; not a full-web index.",
        )
    )
    web = config["web_search"]
    rows.append(
        _provider_row(
            "web_search",
            "Web search provider",
            "configured" if web["configured"] else "not_configured",
            web["configured"],
            (
                f"{web['provider']} is configured for additional web results."
                if web["configured"]
                else "Set SERPAPI_KEY or GOOGLE_CSE_KEY + GOOGLE_CSE_ID to search beyond Wikipedia."
            ),
            requires_key=True,
        )
    )
    llm = config["llm_humanizer"]
    if llm["configured"]:
        if llm["provider"] == "openai":
            llm_detail = f"OpenAI model {llm['model']} is configured. Preservation checks still gate the output."
        else:
            llm_detail = f"Local Ollama model {llm['model']} is ready. Rewrites run on this machine; preservation checks gate the output."
    else:
        llm_detail = (
            "Optional. Start Ollama and pull the configured model, or set an OpenAI key, for AI rewriting. "
            "The built-in local editorial humanizer works without any provider."
        )
    rows.append(
        _provider_row(
            "llm_humanizer",
            "LLM rewriting provider",
            "configured" if llm["configured"] else "not_configured",
            llm["configured"],
            llm_detail,
            requires_key=llm["provider"] == "openai",
            local=llm["provider"] != "openai",
        )
    )
    paid = [
        ("copyleaks", "Copyleaks", config["copyleaks"]["configured"], "Requires COPYLEAKS_EMAIL and COPYLEAKS_API_KEY."),
        ("gptzero", "GPTZero", config["gptzero"]["configured"], "Requires GPTZERO_API_KEY."),
        ("originality", "Originality.ai", config["originality"]["configured"], "Requires ORIGINALITY_API_KEY."),
        ("winston", "Winston AI", config["winston"]["configured"], "Requires WINSTON_API_KEY."),
    ]
    for provider_id, name, configured, note in paid:
        rows.append(
            _provider_row(
                provider_id,
                name,
                "configured" if configured else "not_configured",
                configured,
                (
                    f"{name} key detected. Adapter can be enabled through configuration."
                    if configured
                    else note + " No score is shown until a real response is returned."
                ),
                requires_key=True,
            )
        )
    return {
        "providers": rows,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "A provider shown as not_configured was not queried. Unavailable providers are never simulated.",
    }


@router.get("/usage")
def usage(
    days: int = Query(default=30, ge=1, le=365),
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    return usage_summary(user["id"], days=days)


@router.get("/meta")
def meta() -> dict[str, Any]:
    return {
        "app": {"name": settings.app_name, "version": settings.version},
        "limits": {
            "max_text_chars": settings.max_text_chars,
            "max_upload_bytes": settings.max_upload_bytes,
            "max_upload_mb": round(settings.max_upload_bytes / (1024 * 1024), 1),
            "max_reference_docs": 100,
            "session_days": settings.session_days,
        },
        "humanizer_modes": [
            {"id": key, "label": label, "description": MODE_GUIDE.get(key, "")} for key, label in MODE_LABELS.items()
        ],
        "languages": [
            {"id": "auto", "label": "Auto-detect"},
            {"id": "en", "label": "English"},
            {"id": "es", "label": "Spanish"},
            {"id": "fr", "label": "French"},
            {"id": "de", "label": "German"},
            {"id": "pt", "label": "Portuguese"},
            {"id": "it", "label": "Italian"},
            {"id": "nl", "label": "Dutch"},
            {"id": "pl", "label": "Polish"},
            {"id": "ru", "label": "Russian"},
            {"id": "ar", "label": "Arabic"},
            {"id": "hi", "label": "Hindi"},
            {"id": "ja", "label": "Japanese"},
            {"id": "ko", "label": "Korean"},
            {"id": "zh", "label": "Chinese"},
        ],
        "document_formats": ["txt", "md", "docx", "pdf"],
        "export_formats": ["txt", "md", "docx", "pdf"],
        "report_formats": ["json", "md", "pdf"],
        "history_kinds": ["ai", "deep", "humanize", "grammar", "plagiarism"],
        "demo": {"enabled": settings.demo_enabled, "email": settings.demo_email if settings.demo_enabled else None},
        "disclaimer": "All scores are estimates and signals, not verdicts about authorship or misconduct.",
    }


@router.get("/health")
def health() -> dict[str, Any]:
    database = "ok"
    try:
        fetch_one("SELECT 1 AS ok")
    except Exception as exc:
        database = f"error: {type(exc).__name__}"
    return {
        "status": "ok" if database == "ok" else "degraded",
        "version": settings.version,
        "time": datetime.now(timezone.utc).isoformat(),
        "database": database,
        "demo_enabled": settings.demo_enabled,
        "models": {"detector": neural.status, "embeddings": embeddings.status},
    }
