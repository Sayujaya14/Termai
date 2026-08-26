"""Auth service: login, JWT, users.json LLM/theme, Google OAuth."""

from __future__ import annotations

import os
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel

from auth import (
    authenticate,
    load_all_users,
    register_or_update_google_user,
    users_file_ready,
)
from google_auth import (
    build_google_auth_url,
    complete_google_oauth,
    google_oauth_configured,
)
from service_common.internal import verify_internal
from service_common.jwt_util import create_token
from user_llm import (
    clear_user_llm,
    get_user_llm,
    get_user_theme,
    llm_status_summary,
    save_user_llm,
    save_user_theme,
    test_llm_connection,
)

app = FastAPI(title="Termai Auth Service")


class LoginBody(BaseModel):
    username: str
    password: str


class LlmSettingsBody(BaseModel):
    provider: str
    api_key: str = ""
    base_url: str
    model: str
    fallback_model: str = ""
    max_output_tokens: int | None = None


class ThemeBody(BaseModel):
    theme: str


def _user_info(user_id: str) -> dict[str, Any]:
    users = load_all_users()
    info = users.get(user_id, {})
    return {"user_id": user_id, "name": info.get("name", user_id)}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/internal/login")
def login(body: LoginBody):
    session = authenticate(body.username, body.password)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_token(session["user_id"], session["name"])
    return {"token": token, **session}


@app.get("/internal/google/url")
def google_url(redirect_uri: str = Query(...)):
    if not google_oauth_configured():
        raise HTTPException(status_code=503, detail="Google OAuth not configured")
    try:
        url = build_google_auth_url(redirect_uri)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"url": url}


@app.get("/internal/google/callback")
def google_callback(code: str = Query(...), state: str = Query(...)):
    if not google_oauth_configured():
        raise HTTPException(status_code=503, detail="Google OAuth not configured")
    try:
        result = complete_google_oauth(code, state)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not result:
        raise HTTPException(status_code=400, detail="Google sign-in failed")
    register_or_update_google_user(
        result["user_id"],
        result["name"],
        result.get("email", ""),
        result["google_sub"],
    )
    token = create_token(result["user_id"], result["name"])
    return {"token": token, **result}


@app.get("/internal/me")
def me(user_id: str = Depends(verify_internal)):
    return _user_info(user_id)


@app.get("/internal/settings/llm")
def get_llm_settings(user_id: str = Depends(verify_internal)):
    stored = get_user_llm(user_id)
    status = llm_status_summary(user_id)
    return {"stored": stored, "status": status}


@app.put("/internal/settings/llm")
def put_llm_settings(body: LlmSettingsBody, user_id: str = Depends(verify_internal)):
    try:
        save_user_llm(
            user_id,
            provider=body.provider,
            api_key=body.api_key,
            base_url=body.base_url,
            model=body.model,
            fallback_model=body.fallback_model,
            max_output_tokens=body.max_output_tokens,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@app.post("/internal/settings/llm/test")
def test_llm(body: LlmSettingsBody | None = None, user_id: str = Depends(verify_internal)):
    if body is not None:
        try:
            save_user_llm(
                user_id,
                provider=body.provider,
                api_key=body.api_key,
                base_url=body.base_url,
                model=body.model,
                fallback_model=body.fallback_model,
                max_output_tokens=body.max_output_tokens,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    ok, msg = test_llm_connection(user_id)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.delete("/internal/settings/llm")
def delete_llm_settings(user_id: str = Depends(verify_internal)):
    clear_user_llm(user_id)
    return {"ok": True}


@app.get("/internal/settings/theme")
def get_theme(user_id: str = Depends(verify_internal)):
    return {"theme": get_user_theme(user_id)}


@app.put("/internal/settings/theme")
def put_theme(body: ThemeBody, user_id: str = Depends(verify_internal)):
    try:
        save_user_theme(user_id, body.theme)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@app.get("/internal/auth/ready")
def auth_ready_status():
    return {
        "password_ready": users_file_ready(),
        "google_ready": google_oauth_configured(),
    }
