"""
Per-user memory: SQLite task log + Mem0 semantic recall.

Tasks:  workspaces/<user>/state.db
Recall: workspaces/<user>/.mem0/
"""

import os
import re

from paths import is_task_workspace_dir, user_workspace_root, validate_user_id

_WORKSPACE_TS = re.compile(r"_\d{8}_\d{6}$")


def _task_label_from_folder(folder_name: str) -> str:
    label = _WORKSPACE_TS.sub("", folder_name)
    return label.replace("_", " ").strip() or folder_name


def save_task(user_id: str, task: str, workspace: str, summary: str = "") -> None:
    validate_user_id(user_id)
    import state_db

    state_db.save_task(user_id, task, workspace, summary)


def update_summary(user_id: str, workspace: str, summary: str) -> None:
    validate_user_id(user_id)
    import state_db

    state_db.update_summary(user_id, workspace, summary)


def get_memory_context(user_id: str) -> str:
    validate_user_id(user_id)
    import state_db

    tasks = state_db.list_tasks(user_id)[-5:]
    if not tasks:
        return ""
    lines = ["Previous tasks:"]
    for t in tasks:
        summary = f" → {t['summary']}" if t.get("summary") else ""
        lines.append(f"  [{t['timestamp']}] {t['task']}{summary}")
        lines.append(f"    Workspace: {t['workspace']}")
    return "\n".join(lines)


def sync_workspaces_to_memory(user_id: str) -> None:
    validate_user_id(user_id)
    import state_db

    root = user_workspace_root(user_id)
    if not os.path.isdir(root):
        return
    known = state_db.known_workspaces(user_id)
    for name in sorted(os.listdir(root)):
        if not is_task_workspace_dir(name):
            continue
        path = os.path.join(root, name)
        if not os.path.isdir(path) or path in known or name in known:
            continue
        state_db.save_task(
            user_id,
            _task_label_from_folder(name),
            path,
            "(recovered from workspace folder on disk)",
        )


def get_all_tasks(user_id: str) -> list:
    validate_user_id(user_id)
    sync_workspaces_to_memory(user_id)
    import state_db

    return state_db.list_tasks(user_id)


def get_memory_prompt_section(user_id: str, query: str) -> str:
    """Relevant Mem0 facts for injection into the system prompt."""
    validate_user_id(user_id)
    import mem0_store

    facts = mem0_store.search_memories(user_id, query)
    if not facts:
        return ""
    lines = "\n".join(f"- {fact}" for fact in facts)
    return (
        "\n\nRelevant memories from past conversations with this user:\n"
        f"{lines}\n"
        "Use these when answering questions about prior context or preferences."
    )


def save_conversation_turn(
    user_id: str,
    user_message: str,
    assistant_message: str,
    *,
    workspace: str = "",
) -> None:
    validate_user_id(user_id)
    import mem0_store

    mem0_store.add_turn(user_id, user_message, assistant_message)


def get_conversation_turn_count(user_id: str) -> int:
    validate_user_id(user_id)
    import mem0_store

    return mem0_store.memory_count(user_id)


def clear_conversation_memory(user_id: str) -> None:
    validate_user_id(user_id)
    import mem0_store

    mem0_store.clear_memories(user_id)
