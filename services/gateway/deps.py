"""Gateway shared dependencies and proxy helpers."""

from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import Header, HTTPException

from service_common.jwt_util import decode_token

AUTH_URL = os.getenv("AUTH_URL", "http://auth:8001").rstrip("/")
MEMORY_URL = os.getenv("MEMORY_URL", "http://memory:8002").rstrip("/")
PROFILE_URL = os.getenv("PROFILE_URL", "http://profile:8004").rstrip("/")
AGENT_URL = os.getenv("AGENT_URL", "http://agent:8003").rstrip("/")
INTERNAL_TOKEN = os.getenv("TERMAI_INTERNAL_TOKEN", "dev-internal-token")
WEB_URL = os.getenv("TERMAI_WEB_URL", "http://localhost:8501").rstrip("/")
GATEWAY_PUBLIC_URL = os.getenv("TERMAI_GATEWAY_PUBLIC_URL", "http://localhost:8000").rstrip("/")
GOOGLE_CALLBACK_PATH = "/api/v1/auth/google/callback"


def oauth_redirect_uri() -> str:
    from config import GOOGLE_REDIRECT_URI

    configured = (GOOGLE_REDIRECT_URI or "").strip().rstrip("/")
    if configured.endswith(GOOGLE_CALLBACK_PATH):
        return configured
    return f"{GATEWAY_PUBLIC_URL}{GOOGLE_CALLBACK_PATH}"


def internal_headers(user_id: str) -> dict[str, str]:
    return {
        "X-Internal-Token": INTERNAL_TOKEN,
        "X-User-Id": user_id,
    }


def extract_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    return authorization[7:].strip()


def current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    token = extract_bearer(authorization)
    try:
        payload = decode_token(token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    return {"user_id": user_id, "name": payload.get("name", user_id), "token": token}


async def proxy_json(
    method: str,
    url: str,
    *,
    user_id: str | None = None,
    json: dict | None = None,
    params: dict | None = None,
) -> Any:
    headers = internal_headers(user_id) if user_id else {}
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.request(method, url, json=json, params=params, headers=headers)
    if r.status_code >= 400:
        detail = r.text
        try:
            detail = r.json().get("detail", detail)
        except Exception:
            pass
        raise HTTPException(status_code=r.status_code, detail=detail)
    if r.headers.get("content-type", "").startswith("application/json"):
        return r.json()
    return r.text
