"""Gateway memory routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from services.gateway.deps import MEMORY_URL, current_user, proxy_json

router = APIRouter(tags=["memory"])


@router.get("/api/v1/tasks")
async def list_tasks(user: dict = Depends(current_user)):
    return await proxy_json("GET", f"{MEMORY_URL}/internal/tasks", user_id=user["user_id"])


@router.delete("/api/v1/memory/conversation")
async def clear_conversation(user: dict = Depends(current_user)):
    return await proxy_json(
        "DELETE", f"{MEMORY_URL}/internal/memory/conversation", user_id=user["user_id"]
    )


@router.get("/api/v1/memory/stats")
async def memory_stats(user: dict = Depends(current_user)):
    return await proxy_json("GET", f"{MEMORY_URL}/internal/memory/stats", user_id=user["user_id"])


@router.post("/api/v1/memory/sync")
async def sync_memory(user: dict = Depends(current_user)):
    return await proxy_json("POST", f"{MEMORY_URL}/internal/memory/sync", user_id=user["user_id"])
