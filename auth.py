"""Username/password and Google OAuth auth backed by users.json."""

import json
import os
import re
import sys

import bcrypt

from paths import GOOGLE_USER_ID_RE, USER_ID_RE, users_file_path

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
USERS_FILE = users_file_path()
USERNAME_RE = USER_ID_RE


def _load_users_raw() -> dict:
    """Load users.json as a dict (empty if missing or invalid)."""
    if not os.path.exists(USERS_FILE):
        return {}
    with open(USERS_FILE, "r") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


def _save_users_raw(data: dict) -> None:
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def _valid_user_key(username: str) -> bool:
    return bool(USERNAME_RE.match(username) or GOOGLE_USER_ID_RE.match(username))


def load_all_users() -> dict[str, dict]:
    """All users from users.json (password and Google)."""
    users = {}
    for username, info in _load_users_raw().items():
        if not _valid_user_key(username) or not isinstance(info, dict):
            continue
        entry: dict = {"name": info.get("name", username)}
        if "password_hash" in info:
            entry["password_hash"] = info["password_hash"]
        if info.get("auth_provider") == "google":
            entry["auth_provider"] = "google"
            entry["google_sub"] = info.get("google_sub", "")
            entry["email"] = info.get("email", "")
        users[username] = entry
    return users


def load_users() -> dict[str, dict]:
    """Return validated password users: username -> {name, password_hash}."""
    users = {}
    for username, info in load_all_users().items():
        if not USERNAME_RE.match(username):
            continue
        if "password_hash" not in info:
            continue
        users[username] = {
            "name": info["name"],
            "password_hash": info["password_hash"],
        }
    return users


def register_or_update_google_user(
    user_id: str,
    name: str,
    email: str,
    google_sub: str,
) -> None:
    """Persist or refresh a Google-authenticated user in users.json."""
    data = _load_users_raw()
    existing = data.get(user_id, {})
    entry = dict(existing) if isinstance(existing, dict) else {}
    entry.update({
        "name": name,
        "auth_provider": "google",
        "google_sub": google_sub,
        "email": email,
    })
    data[user_id] = entry
    _save_users_raw(data)


def verify_password(username: str, password: str) -> bool:
    """Check plaintext password against stored bcrypt hash."""
    users = load_users()
    user = users.get(username)
    if not user:
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            user["password_hash"].encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def authenticate(username: str, password: str) -> dict | None:
    """On success return {user_id, name}; otherwise None."""
    username = username.strip().lower()
    if not USERNAME_RE.match(username):
        return None
    if not verify_password(username, password):
        return None
    user = load_users()[username]
    return {"user_id": username, "name": user["name"]}


def hash_password(password: str) -> str:
    """Generate bcrypt hash for users.json (CLI: python auth.py hash-password)."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def users_file_ready() -> bool:
    """True if at least one valid password user exists in users.json."""
    return bool(load_users())


def auth_ready() -> bool:
    """True when password login or Google OAuth is available."""
    from google_auth import google_oauth_configured

    return users_file_ready() or google_oauth_configured()


# ── Streamlit session helpers (see auth_ui.py) ───────────────────────────────

from auth_ui import (  # noqa: E402
    get_current_user_id,
    handle_google_oauth_callback,
    is_logged_in,
    login_session,
    logout_session,
    render_login_page,
)

# ── CLI ──────────────────────────────────────────────────────────────────────

def cli_resolve_user(args: list[str]) -> tuple[str | None, list[str]]:
    """Parse --user and --password from argv; returns (user_id, remaining_args)."""
    user_id = None
    password = os.getenv("TERMAI_PASSWORD", "")
    rest = []
    i = 0
    while i < len(args):
        if args[i] == "--user" and i + 1 < len(args):
            user_id = args[i + 1].strip().lower()
            i += 2
        elif args[i] == "--password" and i + 1 < len(args):
            password = args[i + 1]
            i += 2
        else:
            rest.append(args[i])
            i += 1
    if user_id and password:
        if authenticate(user_id, password):
            return user_id, rest
        print("Invalid username or password.", file=sys.stderr)
        sys.exit(1)
    if user_id:
        print("CLI requires --password or TERMAI_PASSWORD env var.", file=sys.stderr)
        sys.exit(1)
    return None, rest


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] != "hash-password":
        print("Usage: python auth.py hash-password <plain_password>")
        sys.exit(1)
    print(hash_password(sys.argv[2]))
