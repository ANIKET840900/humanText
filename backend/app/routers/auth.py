"""Authentication and account endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..db import execute, fetch_one, user_settings
from ..security import (
    authenticate,
    clear_session_cookie,
    create_user,
    delete_user,
    ensure_demo_user,
    hash_password,
    issue_session,
    normalize_email,
    public_user,
    set_session_cookie,
    validate_password,
    verify_password,
)
from ..config import settings
from .deps import require_user

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    name: str = Field(default="", max_length=80)
    password: str = Field(min_length=8, max_length=200)


class LoginPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class ProfilePayload(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=254)


class PasswordPayload(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class DeletePayload(BaseModel):
    password: str = Field(min_length=1, max_length=200)


def _session_response(user: dict[str, Any], request: Request, response: Response) -> dict[str, Any]:
    token = issue_session(user["id"], request)
    set_session_cookie(response, token, request)
    return {"user": public_user(user), "settings": user_settings(user)}


@router.post("/register")
def register(payload: RegisterPayload, request: Request, response: Response) -> dict[str, Any]:
    user = create_user(payload.email, payload.name, payload.password)
    return _session_response(user, request, response)


@router.post("/login")
def login(payload: LoginPayload, request: Request, response: Response) -> dict[str, Any]:
    user = authenticate(payload.email, payload.password)
    return _session_response(user, request, response)


@router.post("/demo")
def demo(request: Request, response: Response) -> dict[str, Any]:
    if not settings.demo_enabled:
        raise HTTPException(status_code=404, detail="The demo account is disabled on this installation.")
    ensure_demo_user()
    user = authenticate(settings.demo_email, settings.demo_password)
    return _session_response(user, request, response)


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    from ..security import logout as do_logout

    do_logout(request)
    clear_session_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"user": public_user(user), "settings": user_settings(user)}


@router.patch("/profile")
def update_profile(
    payload: ProfilePayload, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    updates: list[str] = []
    params: list[Any] = []
    if payload.name is not None:
        name = payload.name.strip()[:80]
        if not name:
            raise HTTPException(status_code=400, detail="Name cannot be empty.")
        updates.append("name = ?")
        params.append(name)
    if payload.email is not None:
        email = normalize_email(payload.email)
        existing = fetch_one("SELECT id FROM users WHERE email = ? AND id != ?", (email, user["id"]))
        if existing:
            raise HTTPException(status_code=409, detail="That email is already in use.")
        updates.append("email = ?")
        params.append(email)
    if not updates:
        return {"user": public_user(user)}
    params.append(user["id"])
    execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", tuple(params))
    fresh = fetch_one("SELECT * FROM users WHERE id = ?", (user["id"],))
    assert fresh is not None
    return {"user": public_user(fresh)}


@router.post("/password")
def change_password(
    payload: PasswordPayload, request: Request, response: Response, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    if not verify_password(payload.current_password, user["password_hash"], user["salt"]):
        raise HTTPException(status_code=400, detail="Your current password is incorrect.")
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="Choose a password different from your current one.")
    validate_password(payload.new_password)
    password_hash, salt = hash_password(payload.new_password)
    execute(
        "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
        (password_hash, salt, user["id"]),
    )
    # Invalidate every existing session, then issue a fresh one for this device.
    execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    token = issue_session(user["id"], request)
    set_session_cookie(response, token, request)
    return {"ok": True, "message": "Password updated. Other devices were signed out."}


@router.delete("/account")
def delete_account(
    payload: DeletePayload, response: Response, user: dict[str, Any] = Depends(require_user)
) -> dict[str, Any]:
    if not verify_password(payload.password, user["password_hash"], user["salt"]):
        raise HTTPException(status_code=400, detail="Password is incorrect.")
    delete_user(user["id"])
    clear_session_cookie(response)
    return {"ok": True, "message": "Account and all stored data were deleted."}
