"""HumanText application entry point.

FastAPI serves the JSON API under /api and the zero-build frontend from
frontend/. Security headers, CSRF protection, and rate limiting are applied to
every request through small, explicit middleware.
"""
from __future__ import annotations

import os
import traceback
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import cleanup_sessions, init_db
from .engines.neural import warmup_models
from .routers import analyze, auth, documents, export, grammar, humanize, plagiarism, system
from .security import SlidingWindowLimiter, client_ip, ensure_demo_user

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "media-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    init_db()
    ensure_demo_user()
    cleanup_sessions()
    if os.environ.get("WARMUP_MODELS", "1").lower() not in {"0", "false", "no"}:
        warmup_models()
    yield


app = FastAPI(
    title=f"{settings.app_name} API",
    version=settings.version,
    description=(
        "AI-signal detection, meaning-preserving humanization, originality checks, "
        "grammar review, and writing analytics. Results are estimates, not verdicts."
    ),
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------

rate_limiter = SlidingWindowLimiter()
RATE_GROUPS = [
    ("/api/auth", 40, 60),
    ("/api/analyze", 30, 60),
    ("/api/humanize", 45, 60),
    ("/api/grammar", 30, 60),
    ("/api/plagiarism/check", 20, 60),
    ("/api/export", 60, 60),
]
DEFAULT_LIMIT = (300, 60)
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
STATUS_CODES = {
    400: "VALIDATION",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    409: "CONFLICT",
    413: "TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
    422: "VALIDATION",
    429: "RATE_LIMITED",
    500: "INTERNAL",
    503: "PROVIDER_UNAVAILABLE",
}


def _limit_for(path: str) -> tuple[int, int]:
    for prefix, limit, window in RATE_GROUPS:
        if path.startswith(prefix):
            return limit, window
    return DEFAULT_LIMIT


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    path = request.url.path
    if (
        settings.rate_limit_enabled
        and path.startswith("/api")
        and path != "/api/health"
        and request.method != "OPTIONS"
    ):
        limit, window = _limit_for(path)
        allowed, retry = rate_limiter.check(f"{client_ip(request)}:{path.rsplit('/', 1)[0]}", limit, window)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": f"Too many requests. Try again in about {retry} seconds.",
                    "code": "RATE_LIMITED",
                    "retry_after": retry,
                },
                headers={"Retry-After": str(retry)},
            )
    return await call_next(request)


@app.middleware("http")
async def csrf_middleware(request: Request, call_next):
    if request.method in MUTATING and request.url.path.startswith("/api"):
        if request.headers.get("x-requested-with") != "HumanText":
            return JSONResponse(
                status_code=403,
                content={
                    "detail": "Missing or invalid X-Requested-With header. Refresh the app and try again.",
                    "code": "CSRF",
                },
            )
        origin = request.headers.get("origin")
        if origin:
            parsed = urlparse(origin)
            host = request.headers.get("host", "")
            if parsed.netloc and parsed.netloc != host:
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Cross-origin request blocked.", "code": "CSRF"},
                )
    return await call_next(request)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    # Reports and settings must never be cached by a shared browser profile.
    # Static assets revalidate cheaply (ETag -> 304) so a local install always
    # picks up updated CSS/JS without a hard refresh.
    if path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    response.headers.setdefault("Content-Security-Policy", CSP)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
    )
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
    return response


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict):
        payload = dict(detail)
    else:
        payload = {"detail": detail}
    payload.setdefault("code", STATUS_CODES.get(exc.status_code, "ERROR"))
    return JSONResponse(status_code=exc.status_code, content=payload, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = jsonable_encoder(exc.errors())
    first = errors[0] if errors else {}
    location = ".".join(str(part) for part in first.get("loc", []) if part not in {"body", "query", "path"})
    message = first.get("msg", "Invalid request.")
    if location:
        message = f"{location}: {message}"
    return JSONResponse(
        status_code=422,
        content={"detail": message, "code": "VALIDATION", "errors": errors[:12]},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    if settings.debug:
        traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred.", "code": "INTERNAL"},
    )


# ---------------------------------------------------------------------------
# API routers
# ---------------------------------------------------------------------------

for router in (
    auth.router,
    analyze.router,
    humanize.router,
    grammar.router,
    plagiarism.router,
    documents.router,
    system.router,
    export.router,
):
    app.include_router(router, prefix="/api")


# ---------------------------------------------------------------------------
# Frontend (zero-build SPA)
# ---------------------------------------------------------------------------

FRONTEND = settings.frontend_dir
ASSETS = FRONTEND / "assets"
if ASSETS.exists():
    app.mount("/assets", StaticFiles(directory=str(ASSETS)), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
async def spa(full_path: str):
    if full_path.startswith("api") or full_path.startswith("assets"):
        raise HTTPException(status_code=404, detail="Not found.")
    index = FRONTEND / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="Frontend not installed.")
    # Serve a real static file when one exists, otherwise fall back to the SPA.
    if full_path:
        candidate = (FRONTEND / full_path).resolve()
        try:
            candidate.relative_to(FRONTEND.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found.")
        if candidate.is_file():
            return FileResponse(candidate)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
