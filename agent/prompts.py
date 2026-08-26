"""Prompt assembly for chat-only and full agent runs."""

from __future__ import annotations

from datetime import datetime

from config import SYSTEM_PROMPT
from memory_backend import MemoryBackend
from persona import build_system_prompt
from skills import format_skill_catalog, load_skill_instructions


def chat_memory_label() -> str:
    return f"(chat/{datetime.now().strftime('%Y%m%d_%H%M%S')})"


def build_chat_system(user_id: str, display_name: str, mem: MemoryBackend, task: str) -> tuple[str, str]:
    """Return (system_prompt, mem_section) for chat-only mode."""
    system = build_system_prompt(
        user_id, SYSTEM_PROMPT, chat_only=True, display_name=display_name
    )
    chat_system = (
        system
        + "\n\nFor this message: answer concisely in plain text. "
        "Do NOT create files, do NOT use tools, do NOT write code unless explicitly asked. "
        "For greetings only (hi, hello), reply briefly — do NOT repeat or continue prior tasks."
    )
    catalog = format_skill_catalog(user_id)
    if catalog:
        chat_system += (
            "\n\nYour available skill guides (built-in + this user's personal skills). "
            "When asked what skills you have, list these exactly — do not invent others:\n"
            + catalog
        )
    mem_section = mem.get_memory_prompt_section(user_id, task)
    if mem_section:
        chat_system += mem_section
    return chat_system, mem_section


def build_chat_user_content(
    task: str,
    user_id: str,
    mem: MemoryBackend,
    *,
    needs_memory_log: bool,
) -> str:
    if not needs_memory_log:
        return task
    task_log = mem.get_memory_context(user_id)
    if not task_log:
        return task
    return f"{task}\n\nTask log (chronological — use to recall earlier questions):\n{task_log}"


def build_full_run_prompts(
    user_id: str,
    display_name: str,
    task: str,
    workspace: str,
    agent_home: str,
    mem: MemoryBackend,
    *,
    upload_section: str = "",
    skill_file: str | None = None,
) -> tuple[str, str, str, str | None]:
    """Return (system_content, user_content, mem_section, skill_id)."""
    memory_ctx = mem.get_memory_context(user_id)
    memory_section = f"\n\nMemory (past tasks):\n{memory_ctx}" if memory_ctx else ""

    skill = None
    skill_section = ""
    if skill_file:
        skill = load_skill_instructions(skill_file, user_id)
        skill_section = f"\n\nRelevant skill guide:\n{skill}" if skill else ""

    system_content = build_system_prompt(user_id, SYSTEM_PROMPT, display_name=display_name)
    mem_section = mem.get_memory_prompt_section(user_id, task)
    if mem_section:
        system_content += mem_section

    user_content = (
        f"Task workspace (save all scripts and outputs here): {workspace}\n"
        f"Agent home (persona + memory files): {agent_home}\n"
        f"Always use absolute paths. Task outputs must start with {workspace}/"
        f"{upload_section}{memory_section}{skill_section}\n\nTask: {task}"
    )
    return system_content, user_content, mem_section, skill_file if skill else None
