"""
HTTP + SSE facade for the Termai API gateway.

Composes focused sub-clients; keeps backward-compatible TermaiClient API.
"""

from __future__ import annotations

from typing import Iterator

from web.clients.agent_client import AgentClient
from web.clients.auth_client import AuthClient
from web.clients.base import ApiError, DEFAULT_API_URL
from web.clients.memory_client import MemoryClient
from web.clients.profile_client import ProfileClient

__all__ = ["ApiError", "TermaiClient", "DEFAULT_API_URL"]


class TermaiClient:
    """Facade over Auth/Memory/Profile/Agent clients."""

    def __init__(self, token: str | None = None, base_url: str | None = None):
        self.auth = AuthClient(token=token, base_url=base_url)
        self.memory = MemoryClient(token=token, base_url=base_url)
        self.profile = ProfileClient(token=token, base_url=base_url)
        self.agent = AgentClient(token=token, base_url=base_url)

    @property
    def base_url(self) -> str:
        return self.auth.base_url

    @property
    def token(self) -> str | None:
        return self.auth.token

    # ── Auth (delegate) ──────────────────────────────────────────────────────

    def auth_ready(self) -> dict:
        return self.auth.auth_ready()

    def login(self, username: str, password: str) -> dict:
        return self.auth.login(username, password)

    def google_auth_url(self) -> str:
        return self.auth.google_auth_url()

    def me(self) -> dict:
        return self.auth.me()

    def get_llm_settings(self) -> dict:
        return self.auth.get_llm_settings()

    def save_llm_settings(self, **kwargs) -> dict:
        return self.auth.save_llm_settings(**kwargs)

    def test_llm_settings(self, **kwargs) -> dict:
        return self.auth.test_llm_settings(**kwargs)

    def clear_llm_settings(self) -> dict:
        return self.auth.clear_llm_settings()

    def get_theme(self) -> str:
        return self.auth.get_theme()

    def save_theme(self, theme: str) -> dict:
        return self.auth.save_theme(theme)

    # ── Memory (delegate) ──────────────────────────────────────────────────────

    def list_tasks(self) -> list:
        return self.memory.list_tasks()

    def clear_conversation(self) -> dict:
        return self.memory.clear_conversation()

    def memory_stats(self) -> dict:
        return self.memory.memory_stats()

    def sync_memory(self) -> dict:
        return self.memory.sync_memory()

    # ── Profile (delegate) ─────────────────────────────────────────────────────

    def ensure_persona(self) -> dict:
        return self.profile.ensure_persona()

    def list_persona_files(self) -> list:
        return self.profile.list_persona_files()

    def read_persona_file(self, filename: str) -> str:
        return self.profile.read_persona_file(filename)

    def write_persona_file(self, filename: str, content: str) -> dict:
        return self.profile.write_persona_file(filename, content)

    def reset_persona_file(self, filename: str) -> dict:
        return self.profile.reset_persona_file(filename)

    def list_builtin_skills(self) -> list:
        return self.profile.list_builtin_skills()

    def list_personal_skills(self) -> list:
        return self.profile.list_personal_skills()

    def read_skill_content(self, skill_id: str) -> str | None:
        return self.profile.read_skill_content(skill_id)

    def save_personal_skill(self, filename: str, content: str = "", **kwargs) -> str:
        return self.profile.save_personal_skill(filename, content, **kwargs)

    def delete_personal_skill(self, filename: str) -> dict:
        return self.profile.delete_personal_skill(filename)

    def copy_builtin_to_personal(self, builtin_filename: str) -> str:
        return self.profile.copy_builtin_to_personal(builtin_filename)

    # ── Agent (delegate) ─────────────────────────────────────────────────────

    def create_run(self, task: str, upload: tuple[str, bytes] | None = None) -> str:
        return self.agent.create_run(task, upload=upload)

    def iter_run_events(self, run_id: str) -> Iterator[tuple[str, str]]:
        yield from self.agent.iter_run_events(run_id)

    def download_run(self, run_id: str) -> tuple[bytes, str] | None:
        return self.agent.download_run(run_id)
