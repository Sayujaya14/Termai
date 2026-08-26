"""Gateway persona and skills routes."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends

from service_common.schemas import PersonaBody, SkillBody, SkillCreateBody
from services.gateway.deps import PROFILE_URL, current_user, proxy_json

router = APIRouter(tags=["profile"])


@router.get("/api/v1/persona")
async def list_persona(user: dict = Depends(current_user)):
    return await proxy_json("GET", f"{PROFILE_URL}/internal/persona", user_id=user["user_id"])


@router.get("/api/v1/persona/{filename}")
async def get_persona(filename: str, user: dict = Depends(current_user)):
    return await proxy_json(
        "GET", f"{PROFILE_URL}/internal/persona/{filename}", user_id=user["user_id"]
    )


@router.put("/api/v1/persona/{filename}")
async def put_persona(filename: str, body: PersonaBody, user: dict = Depends(current_user)):
    return await proxy_json(
        "PUT",
        f"{PROFILE_URL}/internal/persona/{filename}",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@router.post("/api/v1/persona/{filename}/reset")
async def reset_persona(filename: str, user: dict = Depends(current_user)):
    return await proxy_json(
        "POST",
        f"{PROFILE_URL}/internal/persona/{filename}/reset",
        user_id=user["user_id"],
    )


@router.post("/api/v1/persona/ensure")
async def ensure_persona(user: dict = Depends(current_user)):
    return await proxy_json("POST", f"{PROFILE_URL}/internal/persona/ensure", user_id=user["user_id"])


@router.get("/api/v1/skills/builtin")
async def list_builtin_skills():
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.get(f"{PROFILE_URL}/internal/skills/builtin")
    r.raise_for_status()
    return r.json()


@router.get("/api/v1/skills/personal")
async def list_personal_skills(user: dict = Depends(current_user)):
    return await proxy_json(
        "GET", f"{PROFILE_URL}/internal/skills/personal", user_id=user["user_id"]
    )


@router.get("/api/v1/skills/content/{skill_id:path}")
async def skill_content(skill_id: str, user: dict = Depends(current_user)):
    return await proxy_json(
        "GET",
        f"{PROFILE_URL}/internal/skills/content/{skill_id}",
        user_id=user["user_id"],
    )


@router.post("/api/v1/skills/personal")
async def create_skill(body: SkillCreateBody, user: dict = Depends(current_user)):
    return await proxy_json(
        "POST",
        f"{PROFILE_URL}/internal/skills/personal",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@router.put("/api/v1/skills/personal/{filename}")
async def update_skill(filename: str, body: SkillBody, user: dict = Depends(current_user)):
    return await proxy_json(
        "PUT",
        f"{PROFILE_URL}/internal/skills/personal/{filename}",
        user_id=user["user_id"],
        json=body.model_dump(),
    )


@router.delete("/api/v1/skills/personal/{filename}")
async def delete_skill(filename: str, user: dict = Depends(current_user)):
    return await proxy_json(
        "DELETE",
        f"{PROFILE_URL}/internal/skills/personal/{filename}",
        user_id=user["user_id"],
    )


@router.post("/api/v1/skills/personal/copy/{builtin_filename}")
async def copy_skill(builtin_filename: str, user: dict = Depends(current_user)):
    return await proxy_json(
        "POST",
        f"{PROFILE_URL}/internal/skills/personal/copy/{builtin_filename}",
        user_id=user["user_id"],
    )
