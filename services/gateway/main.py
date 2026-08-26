"""API gateway: JWT validation, route proxying, SSE passthrough."""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel

from service_common.jwt_util import decode_token

AUTH_URL = os.getenv("AUTH_URL", "http://auth:8001").rstrip("/")
MEMORY_URL = os.getenv("MEMORY_URL", "http://memory:8002").rstrip("/")
AGENT_URL = os.getenv("AGENT_URL", "http://agent:8003").rstrip("/")
INTERNAL_TOKEN = os.getenv("TERMAI_INTERNAL_TOKEN", "dev-internal-token")
WEB_URL = os.getenv("TERMAI_WEB_URL", "http://localhost:8501").rstrip("/")
GATEWAY_PUBLIC_URL = os.getenv("TERMAI_GATEWAY_PUBLIC_URL", "http://localhost:8000").rstrip("/")
GOOGLE_CALLBACK_PATH = "/api/v1/auth/google/callback"


def _oauth_redirect_uri() -> str:
    """Public callback URL for Google OAuth (must match Google Cloud Console)."""
    from config import GOOGLE_REDIRECT_URI

    configured = (GOOGLE_REDIRECT_URI or "").strip().rstrip("/")
    if configured.endswith(GOOGLE_CALLBACK_PATH):
        return configured
    return f"{GATEWAY_PUBLIC_URL}{GOOGLE_CALLBACK_PATH}"

app = FastAPI(title="Termai Gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


class PersonaBody(BaseModel):
    content: str


class SkillBody(BaseModel):
    content: str


class SkillCreateBody(BaseModel):
    filename: str
    title: str = ""
    when_to_use: str = ""
    steps_and_rules: str = ""
    content: str = ""


class RunBody(BaseModel):
    task: str
    upload_filename: str | None = None
    upload_data_b64: str | None = None


def _internal_headers(user_id: str) -> dict[str, str]:
    return {
        "X-Internal-Token": INTERNAL_TOKEN,
        "X-User-Id": user_id,
    }


def _extract_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    return authorization[7:].strip()


def current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    token = _extract_bearer(authorization)
    try:
        payload = decode_token(token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid token") from exc
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token payload")
    return {"user_id": user_id, "name": payload.get("name", user_id), "token": token}


async def _proxy_json(
    method: str,
    url: str,
    *,
    user_id: str | None = None,
    json: dict | None = None,
    params: dict | None = None,
) -> Any:
    headers = _internal_headers(user_id) if user_id else {}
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


@app.get("/health")
def health():
    return {"status": "ok"}


# ── Auth (public) ────────────────────────────────────────────────────────────


@app.post("/api/v1/auth/login")
async def login(body: LoginBody):
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(f"{AUTH_URL}/internal/login", json=body.model_dump())
    if r.status_code >= 400:
        raise HTTPException(status_code=r.status_code, detail=r.json().get("detail", r.text))
    return r.json()


@app.get("/api/v1/auth/ready")
async def auth_ready():
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(f"{AUTH_URL}/internal/auth/ready")
    r.raise_for_status()
    return r.json()


@app.get("/api/v1/auth/google/url")
async def google_url():
    redirect_uri = _oauth_redirect_uri()
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(
            f"{AUTH_URL}/internal/google/url",
            params={"redirect_uri": redirect_uri},
        )
    if r.status_code >= 400:
        raise HTTPException(status_code=r.status_code, detail=r.json().get("detail", r.text))
    return r.json()


@app.get("/api/v1/auth/google/callback")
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


@app.get("/api/v1/auth/me")
async def me(user: dict = Depends(current_user)):
    return await _proxy_json("GET", f"{AUTH_URL}/internal/me", user_id=user["user_id"])


@app.get("/api/v1/settings/llm")
async def get_llm(user: dict = Depends(current_user)):
    return await _proxy_json("GET", f"{AUTH_URL}/internal/settings/llm", user_id=user["user_id"])


@app.put("/api/v1/settings/llm")
async def put_llm(body: LlmSettingsBody, user: dict = Depends(current_user)):
    return await _proxy_json(
        "PUT",
        f"{AUTH_URL}/internal/settings/llm",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@app.post("/api/v1/settings/llm/test")
async def test_llm(body: LlmSettingsBody | None = None, user: dict = Depends(current_user)):
    return await _proxy_json(
        "POST",
        f"{AUTH_URL}/internal/settings/llm/test",
        user_id=user["user_id"],
        json=body.model_dump() if body else None,
    )


@app.delete("/api/v1/settings/llm")
async def delete_llm(user: dict = Depends(current_user)):
    return await _proxy_json("DELETE", f"{AUTH_URL}/internal/settings/llm", user_id=user["user_id"])


@app.get("/api/v1/settings/theme")
async def get_theme(user: dict = Depends(current_user)):
    return await _proxy_json("GET", f"{AUTH_URL}/internal/settings/theme", user_id=user["user_id"])


@app.put("/api/v1/settings/theme")
async def put_theme(body: ThemeBody, user: dict = Depends(current_user)):
    return await _proxy_json(
        "PUT",
        f"{AUTH_URL}/internal/settings/theme",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


# ── Memory ───────────────────────────────────────────────────────────────────


@app.get("/api/v1/tasks")
async def list_tasks(user: dict = Depends(current_user)):
    return await _proxy_json("GET", f"{MEMORY_URL}/internal/tasks", user_id=user["user_id"])


@app.delete("/api/v1/memory/conversation")
async def clear_conversation(user: dict = Depends(current_user)):
    return await _proxy_json(
        "DELETE", f"{MEMORY_URL}/internal/memory/conversation", user_id=user["user_id"]
    )


@app.get("/api/v1/memory/stats")
async def memory_stats(user: dict = Depends(current_user)):
    return await _proxy_json("GET", f"{MEMORY_URL}/internal/memory/stats", user_id=user["user_id"])


@app.post("/api/v1/memory/sync")
async def sync_memory(user: dict = Depends(current_user)):
    return await _proxy_json("POST", f"{MEMORY_URL}/internal/memory/sync", user_id=user["user_id"])


@app.get("/api/v1/persona")
async def list_persona(user: dict = Depends(current_user)):
    return await _proxy_json("GET", f"{MEMORY_URL}/internal/persona", user_id=user["user_id"])


@app.get("/api/v1/persona/{filename}")
async def get_persona(filename: str, user: dict = Depends(current_user)):
    return await _proxy_json(
        "GET", f"{MEMORY_URL}/internal/persona/{filename}", user_id=user["user_id"]
    )


@app.put("/api/v1/persona/{filename}")
async def put_persona(filename: str, body: PersonaBody, user: dict = Depends(current_user)):
    return await _proxy_json(
        "PUT",
        f"{MEMORY_URL}/internal/persona/{filename}",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@app.post("/api/v1/persona/{filename}/reset")
async def reset_persona(filename: str, user: dict = Depends(current_user)):
    return await _proxy_json(
        "POST",
        f"{MEMORY_URL}/internal/persona/{filename}/reset",
        user_id=user["user_id"],
    )


@app.post("/api/v1/persona/ensure")
async def ensure_persona(user: dict = Depends(current_user)):
    return await _proxy_json("POST", f"{MEMORY_URL}/internal/persona/ensure", user_id=user["user_id"])


@app.get("/api/v1/skills/builtin")
async def list_builtin_skills():
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(f"{MEMORY_URL}/internal/skills/builtin")
    r.raise_for_status()
    return r.json()


@app.get("/api/v1/skills/personal")
async def list_personal_skills(user: dict = Depends(current_user)):
    return await _proxy_json(
        "GET", f"{MEMORY_URL}/internal/skills/personal", user_id=user["user_id"]
    )


@app.get("/api/v1/skills/content/{skill_id:path}")
async def skill_content(skill_id: str, user: dict = Depends(current_user)):
    return await _proxy_json(
        "GET",
        f"{MEMORY_URL}/internal/skills/content/{skill_id}",
        user_id=user["user_id"],
    )


@app.post("/api/v1/skills/personal")
async def create_skill(body: SkillCreateBody, user: dict = Depends(current_user)):
    return await _proxy_json(
        "POST",
        f"{MEMORY_URL}/internal/skills/personal",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@app.put("/api/v1/skills/personal/{filename}")
async def update_skill(filename: str, body: SkillBody, user: dict = Depends(current_user)):
    return await _proxy_json(
        "PUT",
        f"{MEMORY_URL}/internal/skills/personal/{filename}",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@app.delete("/api/v1/skills/personal/{filename}")
async def delete_skill(filename: str, user: dict = Depends(current_user)):
    return await _proxy_json(
        "DELETE",
        f"{MEMORY_URL}/internal/skills/personal/{filename}",
        user_id=user["user_id"],
    )


@app.post("/api/v1/skills/personal/copy/{builtin_filename}")
async def copy_skill(builtin_filename: str, user: dict = Depends(current_user)):
    return await _proxy_json(
        "POST",
        f"{MEMORY_URL}/internal/skills/personal/copy/{builtin_filename}",
        user_id=user["user_id"],
    )


# ── Agent ────────────────────────────────────────────────────────────────────


@app.post("/api/v1/runs")
async def create_run(
    user: dict = Depends(current_user),
    task: str = Form(""),
    file: UploadFile | None = File(default=None),
):
    import base64

    body: dict[str, Any] = {"task": task}
    if file is not None and file.filename:
        data = await file.read()
        body["upload_filename"] = file.filename
        body["upload_data_b64"] = base64.b64encode(data).decode("ascii")
    return await _proxy_json(
        "POST", f"{AGENT_URL}/internal/runs", user_id=user["user_id"], json=body
    )


@app.post("/api/v1/runs/json")
async def create_run_json(body: RunBody, user: dict = Depends(current_user)):
    return await _proxy_json(
        "POST", f"{AGENT_URL}/internal/runs", user_id=user["user_id"], json=body.model_dump()
    )


@app.get("/api/v1/runs/{run_id}/events")
async def run_events(run_id: str, user: dict = Depends(current_user)):
    headers = _internal_headers(user["user_id"])
    client = httpx.AsyncClient(timeout=None)
    req = client.build_request(
        "GET",
        f"{AGENT_URL}/internal/runs/{run_id}/events",
        headers=headers,
    )

    async def stream():
        async with client.stream(req.method, req.url, headers=req.headers) as r:
            if r.status_code >= 400:
                body = await r.aread()
                raise HTTPException(status_code=r.status_code, detail=body.decode())
            async for chunk in r.aiter_bytes():
                yield chunk
        await client.aclose()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/v1/runs/{run_id}/download")
async def download_run(run_id: str, user: dict = Depends(current_user)):
    headers = _internal_headers(user["user_id"])
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.get(
            f"{AGENT_URL}/internal/runs/{run_id}/download",
            headers=headers,
        )
    if r.status_code >= 400:
        raise HTTPException(status_code=r.status_code, detail=r.text)
    return Response(
        content=r.content,
        media_type=r.headers.get("content-type", "application/zip"),
        headers=dict(r.headers),
    )
