"""Backward-compatible shim — use agent package directly."""

from agent.runner import answer_directly, run_agent
from agent.messages import get_role, trim_messages

__all__ = ["answer_directly", "get_role", "run_agent", "trim_messages"]
