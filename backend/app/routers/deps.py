"""Shared router dependencies."""
from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, Request

from ..db import user_settings
from ..security import get_current_user


def require_user(request: Request) -> dict[str, Any]:
    return get_current_user(request)


def current_settings(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return user_settings(user)


def should_save(user: dict[str, Any], requested: bool) -> bool:
    """History is saved only when both the request and the user setting allow it."""
    return bool(requested) and bool(user_settings(user).get("save_history", True))


def clamp_limit(value: int, default: int = 20, maximum: int = 100) -> int:
    if value is None:
        return default
    try:
        value = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(maximum, value))


def require_non_empty(value: str, field: str = "text") -> str:
    if not value or not value.strip():
        raise HTTPException(status_code=400, detail=f"The {field} field cannot be empty.")
    return value
