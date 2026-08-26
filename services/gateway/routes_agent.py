"""Gateway agent run routes."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse

from service_common.schemas import RunBody
from services.gateway.deps import AGENT_URL, current_user, internal_headers, proxy_json

router = APIRouter(tags=["agent"])


@router.post("/api/v1/runs")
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
    return await proxy_json(
        "POST", f"{AGENT_URL}/internal/runs", user_id=user["user_id"], json=body
    )


@router.post("/api/v1/runs/json")
async def create_run_json(body: RunBody, user: dict = Depends(current_user)):
    return await proxy_json(
        "POST", f"{AGENT_URL}/internal/runs", user_id=user["user_id"], json=body.model_dump()
    )


@router.get("/api/v1/runs/{run_id}/events")
async def run_events(run_id: str, user: dict = Depends(current_user)):
    headers = internal_headers(user["user_id"])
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


@router.get("/api/v1/runs/{run_id}/download")
async def download_run(run_id: str, user: dict = Depends(current_user)):
    headers = internal_headers(user["user_id"])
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
