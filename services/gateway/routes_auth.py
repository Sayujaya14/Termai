"""Gateway auth and settings routes."""

from __future__ import annotations

from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse

from service_common.schemas import LlmSettingsBody, LoginBody, ThemeBody
from services.gateway.deps import (
    AUTH_URL,
    WEB_URL,
    current_user,
    oauth_redirect_uri,
    proxy_json,
)

router = APIRouter(tags=["auth"])


@router.post("/api/v1/auth/login")
async def login(body: LoginBody):
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(f"{AUTH_URL}/internal/login", json=body.model_dump())
    if r.status_code >= 400:
        raise HTTPException(status_code=r.status_code, detail=r.json().get("detail", r.text))
    return r.json()


@router.get("/api/v1/auth/ready")
async def auth_ready():
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(f"{AUTH_URL}/internal/auth/ready")
    r.raise_for_status()
    return r.json()


@router.get("/api/v1/auth/google/url")
async def google_url():
    redirect_uri = oauth_redirect_uri()
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(
            f"{AUTH_URL}/internal/google/url",
            params={"redirect_uri": redirect_uri},
        )
    if r.status_code >= 400:
        raise HTTPException(status_code=r.status_code, detail=r.json().get("detail", r.text))
    return r.json()


@router.get("/api/v1/auth/google/callback")
async def google_callback(code: str = Query(...), state: str = Query(...)):
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(
            f"{AUTH_URL}/internal/google/callback",
            params={"code": code, "state": state},
        )
    if r.status_code >= 400:
        raise HTTPException(status_code=r.status_code, detail=r.json().get("detail", r.text))
    data = r.json()
    token = data["token"]
    params = urlencode({"token": token, "user_id": data["user_id"], "name": data["name"]})
    return RedirectResponse(url=f"{WEB_URL}/?{params}")


@router.get("/api/v1/auth/me")
async def me(user: dict = Depends(current_user)):
    return await proxy_json("GET", f"{AUTH_URL}/internal/me", user_id=user["user_id"])


@router.get("/api/v1/settings/llm")
async def get_llm(user: dict = Depends(current_user)):
    return await proxy_json("GET", f"{AUTH_URL}/internal/settings/llm", user_id=user["user_id"])


@router.put("/api/v1/settings/llm")
async def put_llm(body: LlmSettingsBody, user: dict = Depends(current_user)):
    return await proxy_json(
        "PUT",
        f"{AUTH_URL}/internal/settings/llm",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@router.post("/api/v1/settings/llm/test")
async def test_llm(body: LlmSettingsBody | None = None, user: dict = Depends(current_user)):
    return await proxy_json(
        "POST",
        f"{AUTH_URL}/internal/settings/llm/test",
        user_id=user["user_id"],
        json=body.model_dump() if body else None,
    )


@router.delete("/api/v1/settings/llm")
async def delete_llm(user: dict = Depends(current_user)):
    return await proxy_json("DELETE", f"{AUTH_URL}/internal/settings/llm", user_id=user["user_id"])


@router.get("/api/v1/settings/theme")
async def get_theme(user: dict = Depends(current_user)):
    return await proxy_json("GET", f"{AUTH_URL}/internal/settings/theme", user_id=user["user_id"])


@router.put("/api/v1/settings/theme")
async def put_theme(body: ThemeBody, user: dict = Depends(current_user)):
    return await proxy_json(
        "PUT",
        f"{AUTH_URL}/internal/settings/theme",
        user_id=user["user_id"],
        json=body.model_dump(),
    )
