"""Injectable dependencies for agent runs (testable, swappable)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from memory_backend import MemoryBackend, get_memory_backend


DisplayNameLookup = Callable[[str], str]
PersonaBootstrap = Callable[[str, str], None]


def default_display_name(user_id: str) -> str:
    try:
        from auth import load_users

        return load_users().get(user_id, {}).get("name", user_id)
    except Exception:
        return user_id


def default_ensure_persona(user_id: str, display_name: str) -> None:
    from persona import ensure_persona_files

    ensure_persona_files(user_id, display_name)


@dataclass
class AgentDeps:
    """Runtime dependencies for one agent run."""

    user_id: str
    memory: MemoryBackend
    display_name: str
    ensure_persona: PersonaBootstrap

    @classmethod
    def for_user(
        cls,
        user_id: str,
        *,
        memory: MemoryBackend | None = None,
        display_name: str | None = None,
        ensure_persona: PersonaBootstrap | None = None,
    ) -> AgentDeps:
        return cls(
            user_id=user_id,
            memory=memory or get_memory_backend(user_id),
            display_name=display_name or default_display_name(user_id),
            ensure_persona=ensure_persona or default_ensure_persona,
        )
