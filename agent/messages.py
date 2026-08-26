"""Message list helpers for the agent LLM loop."""

from config import MAX_TOKENS


def get_role(m) -> str:
    """Extract message role from dict or OpenAI message object."""
    return m.get("role") if isinstance(m, dict) else m.role


def trim_messages(messages: list) -> list:
    """Drop oldest non-system messages when context exceeds MAX_TOKENS budget."""
    system = [m for m in messages if get_role(m) == "system"]
    rest = [m for m in messages if get_role(m) != "system"]
    total = sum(len(str(m)) for m in rest)
    while total > MAX_TOKENS * 4 and len(rest) > 2:
        rest.pop(0)
        total = sum(len(str(m)) for m in rest)
    return system + rest


def build_messages(system_content: str, user_content: str) -> list[dict]:
    return [{"role": "system", "content": system_content}, {"role": "user", "content": user_content}]
