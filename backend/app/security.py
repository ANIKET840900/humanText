"""Authentication, session, and request-protection helpers."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Request, Response

from .config import settings
from .db import DEFAULT_SETTINGS, execute, fetch_one, get_conn, now_iso, parse_iso

PBKDF2_ITERATIONS = 310_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def new_id() -> str:
    return str(uuid.uuid4())


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
    )
    return digest.hex(), salt


def verify_password(password: str, stored_hash: str, salt: str) -> bool:
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, stored_hash)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def validate_password(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if len(password) > 200:
        raise HTTPException(status_code=400, detail="Password is too long.")


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return email


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "plan": user.get("plan", "free"),
        "created_at": user.get("created_at"),
        "last_login_at": user.get("last_login_at"),
    }


def create_user(email: str, name: str, password: str) -> dict[str, Any]:
    email = normalize_email(email)
    name = (name or "").strip()[:80] or email.split("@")[0]
    validate_password(password)
    if fetch_one("SELECT id FROM users WHERE email = ?", (email,)):
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    password_hash, salt = hash_password(password)
    user_id = new_id()
    execute(
        """INSERT INTO users (id, email, name, password_hash, salt, plan, settings_json, created_at)
           VALUES (?, ?, ?, ?, ?, 'free', ?, ?)""",
        (user_id, email, name, password_hash, salt, "{}", now_iso()),
    )
    user = fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    assert user is not None
    return user


def ensure_demo_user() -> None:
    if not settings.demo_enabled:
        return
    existing = fetch_one("SELECT id FROM users WHERE email = ?", (settings.demo_email.lower(),))
    if existing:
        return
    try:
        create_user(settings.demo_email, "Demo Writer", settings.demo_password)
    except HTTPException:
        pass


def authenticate(email: str, password: str) -> dict[str, Any]:
    email = (email or "").strip().lower()
    user = fetch_one("SELECT * FROM users WHERE email = ?", (email,))
    if not user or not verify_password(password, user["password_hash"], user["salt"]):
        # Constant-ish response to avoid account enumeration.
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso(), user["id"]))
    user["last_login_at"] = now_iso()
    return user


def issue_session(user_id: str, request: Request) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(days=settings.session_days)).replace(microsecond=0).isoformat()
    ip = request.client.host if request.client else None
    ua = (request.headers.get("user-agent") or "")[:300]
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO sessions (id, user_id, token_hash, created_at, expires_at, ip, user_agent)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (new_id(), user_id, token_hash(token), now_iso(), expires, ip, ua),
        )
    return token


def set_session_cookie(response: Response, token: str, request: Request) -> None:
    forwarded = (request.headers.get("x-forwarded-proto") or "").lower()
    secure = settings.cookie_secure or request.url.scheme == "https" or forwarded == "https"
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(settings.cookie_name, path="/")


def get_current_user(request: Request) -> dict[str, Any]:
    token = request.cookies.get(settings.cookie_name)
    if not token:
        raise HTTPException(status_code=401, detail="Not signed in.")
    hashed = token_hash(token)
    row = fetch_one(
        """SELECT s.expires_at, u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ?""",
        (hashed,),
    )
    if not row:
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    if parse_iso(row["expires_at"]) < datetime.now(timezone.utc):
        execute("DELETE FROM sessions WHERE token_hash = ?", (hashed,))
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    return row


def logout(request: Request) -> None:
    token = request.cookies.get(settings.cookie_name)
    if token:
        execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))


def delete_user(user_id: str) -> None:
    execute("DELETE FROM users WHERE id = ?", (user_id,))


def settings_for(user: dict[str, Any]) -> dict[str, Any]:
    from .db import load_json

    merged = dict(DEFAULT_SETTINGS)
    merged.update(load_json(user.get("settings_json"), {}) or {})
    return merged


class SlidingWindowLimiter:
    """Small in-process rate limiter.

    For multi-worker deployments, back this with Redis. The interface is kept
    intentionally simple so that swap is mechanical.
    """

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry = max(1, int(window_seconds - (now - bucket[0])) + 1)
                return False, retry
            bucket.append(now)
            # Opportunistic cleanup to avoid unbounded growth.
            if len(self._events) > 10_000:
                stale = [k for k, v in self._events.items() if not v or v[-1] < cutoff]
                for k in stale[:5000]:
                    self._events.pop(k, None)
            return True, 0


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return request.client.host if request.client else "unknown"
