"""Agent service: run tasks, SSE events, workspace downloads."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import threading
import uuid
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from agent import run_agent
from service_common.internal import verify_internal
from workspace_zip import zip_workspace

app = FastAPI(title="Termai Agent Service")

# In-memory run registry (single replica v1)
_run_queues: dict[str, asyncio.Queue] = {}
_run_meta: dict[str, dict[str, Any]] = {}
_run_lock = threading.Lock()


class RunBody(BaseModel):
    task: str
    upload_filename: str | None = None
    upload_data_b64: str | None = None


def _get_queue(run_id: str) -> asyncio.Queue:
    if run_id not in _run_queues:
        _run_queues[run_id] = asyncio.Queue()
    return _run_queues[run_id]


def _run_agent_thread(
    run_id: str,
    user_id: str,
    task: str,
    upload: tuple[str, bytes] | None,
    loop: asyncio.AbstractEventLoop,
):
    state = _run_meta[run_id]

    def callback(event_type: str, content: str):
        if event_type == "workspace":
            state["workspace"] = content
        payload = (event_type, content or "")
        state["events"].append(payload)
        loop.call_soon_threadsafe(_get_queue(run_id).put_nowait, payload)

    try:
        run_agent(task, user_id=user_id, callback=callback, upload=upload)
    except Exception as exc:
        payload = ("error", str(exc))
        state["events"].append(payload)
        loop.call_soon_threadsafe(_get_queue(run_id).put_nowait, payload)
        state["error"] = str(exc)
    finally:
        state["done"] = True
        loop.call_soon_threadsafe(_get_queue(run_id).put_nowait, ("__done__", ""))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/internal/runs")
async def create_run(body: RunBody, user_id: str = Depends(verify_internal)):
    task = (body.task or "").strip()
    upload = None
    if body.upload_data_b64 and body.upload_filename:
        try:
            data = base64.b64decode(body.upload_data_b64)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid upload data") from exc
        upload = (body.upload_filename, data)
    if not task and not upload:
        raise HTTPException(status_code=400, detail="Task or upload required")
    if not task:
        task = "Analyze the uploaded data file."

    run_id = uuid.uuid4().hex
    _run_meta[run_id] = {
        "run_id": run_id,
        "user_id": user_id,
        "task": task,
        "workspace": None,
        "done": False,
        "error": None,
        "events": [],
    }
    _get_queue(run_id)
    loop = asyncio.get_running_loop()
    thread = threading.Thread(
        target=_run_agent_thread,
        args=(run_id, user_id, task, upload, loop),
        daemon=True,
    )
    thread.start()
    return {"run_id": run_id}


@app.get("/internal/runs/{run_id}/events")
async def run_events(run_id: str, user_id: str = Depends(verify_internal)):
    state = _run_meta.get(run_id)
    if not state or state["user_id"] != user_id:
        raise HTTPException(status_code=404, detail="Run not found")

    async def event_stream():
        # Replay events already emitted (late subscribers)
        for event_type, content in state["events"]:
            if event_type == "__done__":
                continue
            yield f"event: {event_type}\ndata: {json.dumps(content)}\n\n"
        if state["done"]:
            yield f"event: stream_end\ndata: {json.dumps('')}\n\n"
            return

        q = _get_queue(run_id)
        while True:
            try:
                event_type, content = await asyncio.wait_for(q.get(), timeout=300.0)
            except asyncio.TimeoutError:
                yield f"event: ping\ndata: {json.dumps('')}\n\n"
                if state["done"]:
                    break
                continue
            if event_type == "__done__":
                break
            yield f"event: {event_type}\ndata: {json.dumps(content)}\n\n"
        yield f"event: stream_end\ndata: {json.dumps('')}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/internal/runs/{run_id}/download")
def download_run(run_id: str, user_id: str = Depends(verify_internal)):
    state = _run_meta.get(run_id)
    if not state or state["user_id"] != user_id:
        raise HTTPException(status_code=404, detail="Run not found")
    ws = state.get("workspace")
    if not ws or ws.startswith("(chat") or not os.path.isdir(ws):
        raise HTTPException(status_code=404, detail="No downloadable workspace")
    packed = zip_workspace(ws)
    if not packed:
        raise HTTPException(status_code=404, detail="Workspace empty or missing")
    data, filename = packed
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
