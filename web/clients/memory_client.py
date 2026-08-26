"""Memory and task history API client."""

from __future__ import annotations

from web.clients.base import BaseClient


class MemoryClient(BaseClient):
    def list_tasks(self) -> list:
        return self._request("GET", "/api/v1/tasks")["tasks"]

    def clear_conversation(self) -> dict:
        return self._request("DELETE", "/api/v1/memory/conversation")

    def memory_stats(self) -> dict:
        return self._request("GET", "/api/v1/memory/stats")

    def sync_memory(self) -> dict:
        return self._request("POST", "/api/v1/memory/sync")
