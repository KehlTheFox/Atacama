# core/chat_users.py

import json
import os
import tempfile
from pathlib import Path
from config import DATA_PATH


USERS_FILE = Path(DATA_PATH) / "chat_users.json"


def _load() -> dict:
    try:
        with USERS_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def register_chat_user(chat_id, user_id, name="", username=None) -> dict:
    """Register or refresh a user's display details for a chat."""
    if chat_id is None or user_id is None:
        raise ValueError("chat_id and user_id are required")
    data = _load()
    chat_users = data.setdefault(str(chat_id), {})
    entry = chat_users.setdefault(str(user_id), {"user_id": int(user_id)})
    if name:
        entry["name"] = name
    if username:
        entry["username"] = username.lstrip("@")
    USERS_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=str(USERS_FILE.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
        os.replace(temp_name, USERS_FILE)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return dict(entry)


def get_chat_users(chat_id) -> list[dict]:
    return list(_load().get(str(chat_id), {}).values())


def find_chat_user(chat_id, name: str) -> dict | None:
    """Resolve a unique name/username; ambiguous matches return None."""
    needle = (name or "").strip().lstrip("@").casefold()
    if not needle:
        return None
    matches = []
    for user in get_chat_users(chat_id):
        full_name = str(user.get("name", "")).strip().casefold()
        username = str(user.get("username", "")).strip().lstrip("@").casefold()
        name_parts = full_name.split()
        if needle == username or needle == full_name or needle in name_parts:
            matches.append(user)
    return matches[0] if len(matches) == 1 else None
