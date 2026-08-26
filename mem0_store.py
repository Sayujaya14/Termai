"""Per-user semantic memory via Mem0 (workspaces/<user>/.mem0/)."""

import os
import threading

from paths import user_mem0_dir, validate_user_id

_instances: dict[str, object] = {}
_locks: dict[str, threading.Lock] = {}
_guard = threading.Lock()


def _user_lock(user_id: str) -> threading.Lock:
    with _guard:
        if user_id not in _locks:
            _locks[user_id] = threading.Lock()
        return _locks[user_id]


def _build_config(user_id: str, mem0_dir: str) -> dict:
    from user_llm import resolve_llm_for_run

    resolved = resolve_llm_for_run(user_id)
    llm_cfg = {
        "model": resolved.model,
        "api_key": resolved.api_key,
        "openai_base_url": resolved.base_url,
    }
    return {
        "vector_store": {
            "provider": "qdrant",
            "config": {
                "path": os.path.join(mem0_dir, "qdrant"),
                "on_disk": True,
            },
        },
        "history_db_path": os.path.join(mem0_dir, "history.db"),
        "llm": {"provider": "openai", "config": llm_cfg},
        "embedder": {
            "provider": "openai",
            "config": {**llm_cfg, "model": "text-embedding-3-small"},
        },
    }


def _memory(user_id: str):
    user_id = validate_user_id(user_id)
    with _user_lock(user_id):
        if user_id in _instances:
            return _instances[user_id]
        from user_llm import llm_ready

        if not llm_ready(user_id):
            return None
        mem0_dir = user_mem0_dir(user_id)
        os.makedirs(mem0_dir, exist_ok=True)
        os.environ.setdefault("MEM0_DIR", mem0_dir)
        from mem0 import Memory

        inst = Memory.from_config(_build_config(user_id, mem0_dir))
        _instances[user_id] = inst
        return inst


def search_memories(user_id: str, query: str) -> list[str]:
    mem = _memory(user_id)
    if mem is None or not (query or "").strip():
        return []
    try:
        result = mem.search(query=query, filters={"user_id": user_id})
        rows = result.get("results", []) if isinstance(result, dict) else result
        return [
            row.get("memory", "").strip()
            for row in rows
            if isinstance(row, dict) and row.get("memory")
        ]
    except Exception:
        return []


def add_turn(
    user_id: str,
    user_message: str,
    assistant_message: str,
    *,
    infer: bool = True,
) -> None:
    mem = _memory(user_id)
    if mem is None:
        return
    try:
        mem.add(
            [
                {"role": "user", "content": user_message},
                {"role": "assistant", "content": assistant_message},
            ],
            user_id=user_id,
            infer=infer,
        )
    except Exception:
        pass


def memory_count(user_id: str) -> int:
    mem = _memory(user_id)
    if mem is None:
        return 0
    try:
        result = mem.get_all(filters={"user_id": user_id}, top_k=100)
        rows = result.get("results", []) if isinstance(result, dict) else result
        return len(rows or [])
    except Exception:
        return 0


def clear_memories(user_id: str) -> None:
    mem = _memory(user_id)
    if mem is None:
        return
    try:
        mem.delete_all(user_id=user_id)
    except Exception:
        pass
    with _guard:
        _instances.pop(validate_user_id(user_id), None)
