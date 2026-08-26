"""Memory service: tasks, Mem0, persona, skills."""

from __future__ import annotations

import os
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

import memory
import persona
import skills
from paths import is_task_workspace_dir, user_workspace_root
from service_common.internal import verify_internal

app = FastAPI(title="Termai Memory Service")


class TaskBody(BaseModel):
    task: str
    workspace: str
    summary: str = ""


class SummaryBody(BaseModel):
    workspace: str
    summary: str


class TurnBody(BaseModel):
    user_message: str
    assistant_message: str
    workspace: str = ""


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
    tasks = memory.get_all_tasks(user_id)
    return {"tasks": tasks}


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


@app.get("/internal/persona")
def list_persona(user_id: str = Depends(verify_internal)):
    return {"files": persona.list_persona_files(user_id)}


@app.get("/internal/persona/{filename}")
def get_persona(filename: str, user_id: str = Depends(verify_internal)):
    content = persona.read_persona_file(user_id, filename)
    return {"filename": filename, "content": content or ""}


@app.put("/internal/persona/{filename}")
def put_persona(filename: str, body: PersonaBody, user_id: str = Depends(verify_internal)):
    try:
        persona.write_persona_file(user_id, filename, body.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@app.post("/internal/persona/{filename}/reset")
def reset_persona(filename: str, user_id: str = Depends(verify_internal)):
    from auth import load_all_users

    display = load_all_users().get(user_id, {}).get("name", user_id)
    try:
        persona.reset_persona_file(user_id, filename, display)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@app.post("/internal/persona/ensure")
def ensure_persona(user_id: str = Depends(verify_internal)):
    from auth import load_all_users

    display = load_all_users().get(user_id, {}).get("name", user_id)
    persona.ensure_persona_files(user_id, display)
    return {"ok": True}


@app.get("/internal/skills/builtin")
def list_builtin():
    return {"skills": skills.list_builtin_skills()}


@app.get("/internal/skills/personal")
def list_personal(user_id: str = Depends(verify_internal)):
    return {"skills": skills.list_personal_skills(user_id)}


@app.get("/internal/skills/content/{skill_id:path}")
def skill_content(skill_id: str, user_id: str = Depends(verify_internal)):
    content = skills.read_skill_content(skill_id, user_id)
    return {"skill_id": skill_id, "content": content}


@app.post("/internal/skills/personal")
def create_skill(body: SkillCreateBody, user_id: str = Depends(verify_internal)):
    try:
        if body.content:
            content = body.content
            basename = skills.validate_skill_basename(body.filename)
        else:
            content = skills.build_skill_markdown(
                body.title, body.when_to_use, body.steps_and_rules
            )
            basename = skills.validate_skill_basename(
                body.filename or skills.slugify_skill_filename(body.title)
            )
        skill_id = skills.save_personal_skill(user_id, basename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"skill_id": skill_id}


@app.put("/internal/skills/personal/{filename}")
def update_skill(filename: str, body: SkillBody, user_id: str = Depends(verify_internal)):
    try:
        basename = skills.validate_skill_basename(filename)
        skill_id = skills.save_personal_skill(user_id, basename, body.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"skill_id": skill_id}


@app.delete("/internal/skills/personal/{filename}")
def delete_skill(filename: str, user_id: str = Depends(verify_internal)):
    try:
        skills.delete_personal_skill(user_id, filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@app.post("/internal/skills/personal/copy/{builtin_filename}")
def copy_skill(builtin_filename: str, user_id: str = Depends(verify_internal)):
    try:
        skill_id = skills.copy_builtin_to_personal(user_id, builtin_filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"skill_id": skill_id}


@app.post("/internal/memory/sync")
def sync_workspaces(user_id: str = Depends(verify_internal)):
    memory.sync_workspaces_to_memory(user_id)
    return {"ok": True}
