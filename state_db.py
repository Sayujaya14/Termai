"""Per-user task log in workspaces/<user>/state.db (SQLite)."""

import os
import sqlite3
import threading
from datetime import datetime

from paths import user_state_db, validate_user_id

_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    task TEXT NOT NULL,
    workspace TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_tasks_workspace ON tasks(workspace);
"""


def _lock(user_id: str) -> threading.Lock:
    with _locks_guard:
        if user_id not in _locks:
            _locks[user_id] = threading.Lock()
        return _locks[user_id]


def _connect(user_id: str) -> sqlite3.Connection:
    path = user_state_db(user_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def save_task(user_id: str, task: str, workspace: str, summary: str = "") -> None:
    user_id = validate_user_id(user_id)
    with _lock(user_id):
        conn = _connect(user_id)
        try:
            conn.execute(
                "INSERT INTO tasks (timestamp, task, workspace, summary) VALUES (?, ?, ?, ?)",
                (datetime.now().strftime("%Y-%m-%d %H:%M"), task, workspace, summary),
            )
            conn.execute(
                "DELETE FROM tasks WHERE id NOT IN (SELECT id FROM tasks ORDER BY id DESC LIMIT 20)"
            )
            conn.commit()
        finally:
            conn.close()


def update_summary(user_id: str, workspace: str, summary: str) -> None:
    user_id = validate_user_id(user_id)
    with _lock(user_id):
        conn = _connect(user_id)
        try:
            row = conn.execute(
                "SELECT id FROM tasks WHERE workspace = ? ORDER BY id DESC LIMIT 1",
                (workspace,),
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE tasks SET summary = ? WHERE id = ?",
                    (summary[:200], row["id"]),
                )
                conn.commit()
        finally:
            conn.close()


def list_tasks(user_id: str, *, limit: int = 20) -> list[dict]:
    user_id = validate_user_id(user_id)
    with _lock(user_id):
        conn = _connect(user_id)
        try:
            rows = conn.execute(
                "SELECT timestamp, task, workspace, summary FROM tasks ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]
        finally:
            conn.close()


def task_count(user_id: str) -> int:
    user_id = validate_user_id(user_id)
    with _lock(user_id):
        conn = _connect(user_id)
        try:
            return conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        finally:
            conn.close()


def known_workspaces(user_id: str) -> set[str]:
    user_id = validate_user_id(user_id)
    with _lock(user_id):
        conn = _connect(user_id)
        try:
            rows = conn.execute("SELECT workspace FROM tasks").fetchall()
            names = set()
            for row in rows:
                ws = row["workspace"] or ""
                names.add(ws)
                if ws and not ws.startswith("(chat"):
                    names.add(os.path.basename(ws.rstrip("/")))
            return names
        finally:
            conn.close()
