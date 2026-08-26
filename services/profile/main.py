"""Profile service: persona files and skills CRUD."""

from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException

import persona
import skills
from auth import load_all_users
from service_common.internal import verify_internal
from service_common.schemas import PersonaBody, SkillBody, SkillCreateBody

app = FastAPI(title="Termai Profile Service")


@app.get("/health")
def health():
    return {"status": "ok"}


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
    display = load_all_users().get(user_id, {}).get("name", user_id)
    try:
        persona.reset_persona_file(user_id, filename, display)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@app.post("/internal/persona/ensure")
def ensure_persona(user_id: str = Depends(verify_internal)):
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
