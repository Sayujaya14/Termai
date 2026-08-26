"""Agent package: run loop, prompts, tool execution."""

from agent.runner import answer_directly, run_agent
from agent.messages import get_role, trim_messages
from agent.deps import AgentDeps
from agent_callbacks import AgentCallback

__all__ = [
    "AgentCallback",
    "AgentDeps",
    "answer_directly",
    "get_role",
    "run_agent",
    "trim_messages",
]
