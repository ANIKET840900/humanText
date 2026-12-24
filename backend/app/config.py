"""Application configuration loaded from environment variables.

A tiny dotenv reader keeps the app dependency-free while still supporting a
local .env file. Real deployments should inject secrets through the platform.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        # Do not overwrite values explicitly provided by the process.
        os.environ.setdefault(key, value)


_load_dotenv(ROOT / ".env")


def _str(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _path(name: str, default: str) -> Path:
    value = Path(_str(name, default))
    return value if value.is_absolute() else ROOT / value


_OLLAMA_CACHE: dict[str, tuple[float, dict]] = {}


def _ollama_probe(base_url: str, wanted_model: str, ttl: float = 20.0) -> dict:
    """Return reachability and model readiness for a local Ollama server.

    The probe is cached for a few seconds because provider status is requested
    on several pages. A missing server must never break the app: the humanizer
    falls back to the local editorial engine and says so.
    """
    base_url = (base_url or "").rstrip("/")
    if not base_url:
        return {"reachable": False, "models": [], "model_ready": False, "model": wanted_model}
    now = time.monotonic()
    cached = _OLLAMA_CACHE.get(base_url)
    if cached and now - cached[0] < ttl:
        return {**cached[1], "model": wanted_model}
    result = {"reachable": False, "models": [], "model_ready": False, "model": wanted_model}
    try:
        import httpx

        with httpx.Client(timeout=2.0) as client:
            response = client.get(f"{base_url}/api/tags")
            response.raise_for_status()
            data = response.json()
        names = [
            str(item.get("name") or item.get("model") or "")
            for item in data.get("models", [])
            if item.get("name") or item.get("model")
        ]
        result["reachable"] = True
        result["models"] = names

        def family(name: str) -> str:
            return name.split(":", 1)[0].lower()

        wanted_family = family(wanted_model)
        exact = wanted_model in names or f"{wanted_model}:latest" in names
        family_match = any(family(name) == wanted_family for name in names)
        result["model_ready"] = bool(exact or family_match)
    except Exception:
        pass
    _OLLAMA_CACHE[base_url] = (now, result)
    return result


@dataclass(frozen=True)
class Settings:
    app_name: str = "HumanText"
    version: str = "1.0.0"
    debug: bool = field(default_factory=lambda: _bool("DEBUG", False))
    host: str = field(default_factory=lambda: _str("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: _int("PORT", 8000))

    root: Path = ROOT
    data_dir: Path = field(default_factory=lambda: _path("DATA_DIR", "data"))
    database_path: Path = field(default_factory=lambda: _path("DATABASE_PATH", "data/humantext.db"))
    frontend_dir: Path = ROOT / "frontend"

    session_days: int = field(default_factory=lambda: _int("SESSION_DAYS", 7))
    cookie_secure: bool = field(default_factory=lambda: _bool("COOKIE_SECURE", False))
    cookie_name: str = "ht_session"

    max_text_chars: int = field(default_factory=lambda: _int("MAX_TEXT_CHARS", 200_000))
    max_upload_bytes: int = field(default_factory=lambda: _int("MAX_UPLOAD_BYTES", 8 * 1024 * 1024))

    enable_neural_detector: bool = field(default_factory=lambda: _bool("ENABLE_NEURAL_DETECTOR", True))
    detector_model: str = field(default_factory=lambda: _str("DETECTOR_MODEL", "Hello-SimpleAI/chatgpt-detector-roberta"))
    enable_embeddings: bool = field(default_factory=lambda: _bool("ENABLE_EMBEDDINGS", True))
    embedding_model: str = field(default_factory=lambda: _str("EMBEDDING_MODEL", "sentence-transformers/paraphrase-MiniLM-L3-v2"))

    enable_languagetool: bool = field(default_factory=lambda: _bool("ENABLE_LANGUAGETOOL", True))
    languagetool_url: str = field(default_factory=lambda: _str("LANGUAGETOOL_URL", "https://api.languagetool.org/v2/check"))
    languagetool_api_key: str = field(default_factory=lambda: _str("LANGUAGETOOL_API_KEY"))
    languagetool_timeout: float = field(default_factory=lambda: _float("LANGUAGETOOL_TIMEOUT", 12))

    enable_wiki_check: bool = field(default_factory=lambda: _bool("ENABLE_WIKI_CHECK", True))
    wiki_max_queries: int = field(default_factory=lambda: _int("WIKI_MAX_QUERIES", 6))
    wiki_timeout: float = field(default_factory=lambda: _float("WIKI_TIMEOUT", 12))

    search_provider: str = field(default_factory=lambda: _str("SEARCH_PROVIDER").lower())
    serpapi_key: str = field(default_factory=lambda: _str("SERPAPI_KEY"))
    google_cse_key: str = field(default_factory=lambda: _str("GOOGLE_CSE_KEY"))
    google_cse_id: str = field(default_factory=lambda: _str("GOOGLE_CSE_ID"))

    copyleaks_email: str = field(default_factory=lambda: _str("COPYLEAKS_EMAIL"))
    copyleaks_api_key: str = field(default_factory=lambda: _str("COPYLEAKS_API_KEY"))
    gptzero_api_key: str = field(default_factory=lambda: _str("GPTZERO_API_KEY"))
    originality_api_key: str = field(default_factory=lambda: _str("ORIGINALITY_API_KEY"))
    winston_api_key: str = field(default_factory=lambda: _str("WINSTON_API_KEY"))

    humanizer_provider: str = field(default_factory=lambda: _str("HUMANIZER_PROVIDER", "auto").lower())
    openai_api_key: str = field(default_factory=lambda: _str("OPENAI_API_KEY"))
    openai_base_url: str = field(default_factory=lambda: _str("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"))
    openai_model: str = field(default_factory=lambda: _str("OPENAI_MODEL", "gpt-4o-mini"))
    ollama_base_url: str = field(default_factory=lambda: _str("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"))
    ollama_model: str = field(default_factory=lambda: _str("OLLAMA_MODEL", "qwen2.5:3b"))

    demo_enabled: bool = field(default_factory=lambda: _bool("DEMO_ENABLED", True))
    demo_email: str = field(default_factory=lambda: _str("DEMO_EMAIL", "demo@humantext.local"))
    demo_password: str = field(default_factory=lambda: _str("DEMO_PASSWORD", "demo1234"))

    rate_limit_enabled: bool = field(default_factory=lambda: _bool("RATE_LIMIT_ENABLED", True))

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

    def ollama_status(self) -> dict:
        """Probe the local Ollama server (cached briefly to keep status calls cheap)."""
        return _ollama_probe(self.ollama_base_url, self.ollama_model)

    @property
    def llm_configured(self) -> bool:
        if self.humanizer_provider == "openai":
            return bool(self.openai_api_key)
        if self.humanizer_provider in {"ollama", "auto"}:
            if self.humanizer_provider == "auto" and self.openai_api_key:
                return True
            status = self.ollama_status()
            return bool(status.get("reachable") and status.get("model_ready"))
        return False

    def provider_status(self) -> dict:
        llm_status = self.ollama_status()
        return {
            "neural_detector": {
                "configured": self.enable_neural_detector,
                "local": True,
                "model": self.detector_model,
            },
            "embeddings": {"configured": self.enable_embeddings, "local": True, "model": self.embedding_model},
            "languagetool": {"configured": self.enable_languagetool, "self_host": self.languagetool_url.startswith("http://127.0.0.1") or self.languagetool_url.startswith("http://localhost")},
            "wikipedia": {"configured": self.enable_wiki_check, "public": True},
            "web_search": {
                "configured": bool(
                    (self.search_provider == "serpapi" and self.serpapi_key)
                    or (self.search_provider == "google_cse" and self.google_cse_key and self.google_cse_id)
                ),
                "provider": self.search_provider or None,
            },
            "llm_humanizer": {
                "configured": self.llm_configured,
                "provider": self.humanizer_provider,
                "model": self.openai_model if self.humanizer_provider == "openai" else self.ollama_model,
                "ollama_reachable": llm_status.get("reachable", False),
                "ollama_models": llm_status.get("models", []),
                "model_ready": llm_status.get("model_ready", False),
            },
            "copyleaks": {"configured": bool(self.copyleaks_email and self.copyleaks_api_key)},
            "gptzero": {"configured": bool(self.gptzero_api_key)},
            "originality": {"configured": bool(self.originality_api_key)},
            "winston": {"configured": bool(self.winston_api_key)},
        }


settings = Settings()
settings.ensure_dirs()
