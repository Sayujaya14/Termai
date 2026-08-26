"""Pluggable memory backend: local imports or HTTP to memory-service."""

from __future__ import annotations

import os
from typing import Protocol

import httpx

MEMORY_URL = os.getenv("TERMAI_MEMORY_URL", "").rstrip("/")
INTERNAL_TOKEN = os.getenv("TERMAI_INTERNAL_TOKEN", "dev-internal-token")


class MemoryBackend(Protocol):
    def save_task(self, user_id: str, task: str, workspace: str, summary: str = "") -> None: ...
    def update_summary(self, user_id: str, workspace: str, summary: str) -> None: ...
    def get_memory_context(self, user_id: str) -> str: ...
    def get_memory_prompt_section(self, user_id: str, query: str) -> str: ...
    def save_conversation_turn(
        self,
        user_id: str,
        user_message: str,
        assistant_message: str,
        *,
        workspace: str = "",
    ) -> None: ...


class LocalMemoryBackend:
    def save_task(self, user_id: str, task: str, workspace: str, summary: str = "") -> None:
        import memory
        memory.save_task(user_id, task, workspace, summary)

    def update_summary(self, user_id: str, workspace: str, summary: str) -> None:
        import memory
        memory.update_summary(user_id, workspace, summary)

    def get_memory_context(self, user_id: str) -> str:
        import memory
        return memory.get_memory_context(user_id)

    def get_memory_prompt_section(self, user_id: str, query: str) -> str:
        import memory
        return memory.get_memory_prompt_section(user_id, query)

    def save_conversation_turn(
        self,
        user_id: str,
        user_message: str,
        assistant_message: str,
        *,
        workspace: str = "",
    ) -> None:
        import memory
        memory.save_conversation_turn(
            user_id, user_message, assistant_message, workspace=workspace
        )


class HttpMemoryBackend:
    def __init__(self, base_url: str, user_id: str):
        self.base_url = base_url.rstrip("/")
        self.user_id = user_id
        self._headers = {
            "X-Internal-Token": INTERNAL_TOKEN,
            "X-User-Id": user_id,
        }

    def _post(self, path: str, json: dict | None = None) -> None:
        with httpx.Client(timeout=120.0) as client:
            r = client.post(f"{self.base_url}{path}", json=json or {}, headers=self._headers)
            r.raise_for_status()

    def _get(self, path: str, params: dict | None = None) -> dict | str:
        with httpx.Client(timeout=120.0) as client:
            r = client.get(f"{self.base_url}{path}", params=params, headers=self._headers)
            r.raise_for_status()
            if r.headers.get("content-type", "").startswith("application/json"):
                return r.json()
            return r.text

    def save_task(self, user_id: str, task: str, workspace: str, summary: str = "") -> None:
        self._post("/internal/tasks", {"task": task, "workspace": workspace, "summary": summary})

    def update_summary(self, user_id: str, workspace: str, summary: str) -> None:
        self._post("/internal/tasks/summary", {"workspace": workspace, "summary": summary})

    def get_memory_context(self, user_id: str) -> str:
        data = self._get("/internal/memory/context")
        return data if isinstance(data, str) else data.get("context", "")

    def get_memory_prompt_section(self, user_id: str, query: str) -> str:
        data = self._get("/internal/memory/prompt-section", {"query": query})
        return data if isinstance(data, str) else data.get("section", "")

    def save_conversation_turn(
        self,
        user_id: str,
        user_message: str,
        assistant_message: str,
        *,
        workspace: str = "",
    ) -> None:
        self._post(
            "/internal/memory/turn",
            {
                "user_message": user_message,
                "assistant_message": assistant_message,
                "workspace": workspace,
            },
        )


_backend: MemoryBackend | None = None


def get_memory_backend(user_id: str) -> MemoryBackend:
    global _backend
    if MEMORY_URL:
        return HttpMemoryBackend(MEMORY_URL, user_id)
    if _backend is None:
        _backend = LocalMemoryBackend()
    return _backend
