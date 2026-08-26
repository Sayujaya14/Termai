"""Agent event callback protocol (web SSE, CLI, tests)."""

from __future__ import annotations

from typing import Callable, Protocol

# event_type: thinking | tool | output | done | cost | workspace | skill | error
AgentCallback = Callable[[str, str], None]


class AgentEventPublisher(Protocol):
    """Publish agent run events to a consumer (Streamlit queue, SSE, console)."""

    def __call__(self, event_type: str, content: str) -> None: ...
