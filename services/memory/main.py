"""Memory service: tasks and Mem0 semantic recall."""

from __future__ import annotations

import os

from fastapi import Depends, FastAPI

import memory
from paths import is_task_workspace_dir, user_workspace_root
from service_common.internal import verify_internal
from service_common.schemas import SummaryBody, TaskBody, TurnBody

app = FastAPI(title="Termai Memory Service")


@app.get("/health")
def health():
    return {"status": "ok"}


# ── Agent memory backend (internal) ──────────────────────────────────────────


@app.post("/internal/tasks")
def save_task(body: TaskBody, user_id: str = Depends(verify_internal)):
    memory.save_task(user_id, body.task, body.workspace, body.summary)
    return {"ok": True}


@app.post("/internal/tasks/summary")
def update_summary(body: SummaryBody, user_id: str = Depends(verify_internal)):
    memory.update_summary(user_id, body.workspace, body.summary)
    return {"ok": True}


@app.get("/internal/memory/context")
def memory_context(user_id: str = Depends(verify_internal)):
    return {"context": memory.get_memory_context(user_id)}


@app.get("/internal/memory/prompt-section")
def memory_prompt_section(query: str, user_id: str = Depends(verify_internal)):
    return {"section": memory.get_memory_prompt_section(user_id, query)}


@app.post("/internal/memory/turn")
def save_turn(body: TurnBody, user_id: str = Depends(verify_internal)):
    memory.save_conversation_turn(
        user_id,
        body.user_message,
        body.assistant_message,
        workspace=body.workspace,
    )
    return {"ok": True}


# ── Public API surface (via gateway) ─────────────────────────────────────────


@app.get("/internal/tasks")
def list_tasks(user_id: str = Depends(verify_internal)):
    return {"tasks": memory.get_all_tasks(user_id)}


@app.delete("/internal/memory/conversation")
def clear_conversation(user_id: str = Depends(verify_internal)):
    memory.clear_conversation_memory(user_id)
    return {"ok": True}


@app.get("/internal/memory/stats")
def memory_stats(user_id: str = Depends(verify_internal)):
    tasks = memory.get_all_tasks(user_id)
    chat_turns = memory.get_conversation_turn_count(user_id)
    user_ws = user_workspace_root(user_id)
    try:
        folder_count = len([
            d for d in os.listdir(user_ws)
            if os.path.isdir(os.path.join(user_ws, d)) and is_task_workspace_dir(d)
        ])
    except OSError:
        folder_count = 0
    return {
        "task_count": len(tasks),
        "conversation_turns": chat_turns,
        "folder_count": folder_count,
        "user_id": user_id,
    }


@app.post("/internal/memory/sync")
def sync_workspaces(user_id: str = Depends(verify_internal)):
    memory.sync_workspaces_to_memory(user_id)
    return {"ok": True}
