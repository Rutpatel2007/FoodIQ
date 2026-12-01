"""Productisation 3: login, logout, current user, own password change, and administration of users and the audit log."""
import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.app.security import auth

router = APIRouter()


def _ok(data):
    return {"status": "success", "data": data}


def _user(request: Request):
    return getattr(request.state, "user", None)


class LoginIn(BaseModel):
    username: str = Field(..., min_length=1, max_length=40)
    password: str = Field(..., min_length=1, max_length=200)


class PasswordIn(BaseModel):
    current_password: str = Field(..., max_length=200)
    new_password: str = Field(..., max_length=200)


class NewUserIn(BaseModel):
    username: str = Field(..., max_length=40)
    display_name: str = Field(..., min_length=2, max_length=96)
    role: str
    password: str = Field(..., max_length=200)


class UpdateUserIn(BaseModel):
    role: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, max_length=200)


@router.post("/auth/login", summary="Sign in (sets an HttpOnly session cookie)")
def login(body: LoginIn, request: Request, response: Response):
    try:
        res = auth.login(body.username, body.password, ip=request.client.host if request.client else None)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    response.set_cookie(auth.COOKIE, res["token"], httponly=True, samesite="strict", max_age=auth.session_hours() * 3600,
                        secure=os.getenv("FOODIQ_COOKIE_SECURE", "false").lower() == "true", path="/")
    return _ok(res["user"])


@router.post("/auth/logout", summary="Sign out")
def logout(request: Request, response: Response):
    auth.logout(request.cookies.get(auth.COOKIE))
    response.delete_cookie(auth.COOKIE, path="/")
    return _ok({"signed_out": True})


@router.get("/auth/me", summary="The signed-in user, or null")
def me(request: Request):
    return _ok(_user(request))


@router.post("/auth/password", summary="Change your own password")
def change_password(body: PasswordIn, request: Request):
    u = _user(request)
    try:
        auth.login(u["username"], body.current_password)  # re-verify (also audited)
        auth.update_user(u["username"], actor=u["username"], password=body.new_password)
    except auth.AuthError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return _ok({"changed": True, "note": "All sessions were signed out; sign in again."})


@router.get("/admin/users", summary="Users (admin)")
def users():
    return _ok(auth.list_users())


@router.post("/admin/users", summary="Create a user (admin)")
def create_user(body: NewUserIn, request: Request):
    try:
        return _ok(auth.create_user(body.username, body.display_name, body.role, body.password, actor=_user(request)["username"]))
    except auth.AuthError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/admin/users/{username}", summary="Change a user's role, status or password (admin)")
def update_user(username: str, body: UpdateUserIn, request: Request):
    try:
        return _ok(auth.update_user(username, actor=_user(request)["username"], role=body.role, is_active=body.is_active, password=body.password))
    except auth.AuthError as e:
        raise HTTPException(status_code=404 if "Unknown" in str(e) else 422, detail=str(e))


@router.get("/admin/audit", summary="Audit log, newest first (admin; read-only)")
def audit_log(limit: int = 200, action: Optional[str] = None):
    return _ok(auth.list_audit(limit, action))
