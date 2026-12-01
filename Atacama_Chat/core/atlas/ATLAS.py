"""Atlas Foundation: per-chat, JSON-backed discrete memory objects.

JSON is the canonical source of truth. Embedding indexes are derived data.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

try:
    from config import ATLAS_ENABLED, ATLAS_CHAT_IDS, ATLAS_DATA_PATH
except ImportError:  # isolated tests may import this module without project config
    ATLAS_ENABLED = False
    ATLAS_CHAT_IDS = []
    ATLAS_DATA_PATH = os.path.join("data", "atlas")

SCHEMA_VERSION = 2
MEMORY_TYPES = {"episodic", "semantic", "procedural", "reference", "unknown"}
MEMORY_STATUSES = {"active", "candidate"}
SOURCE_KINDS = {"manual", "user", "conversation", "import", "system"}
_LOCKS: dict[int, threading.RLock] = {}
_LOCKS_GUARD = threading.Lock()


class AtlasError(Exception):
    """Base exception for Atlas operations."""


class AtlasDisabledError(AtlasError): pass
class AtlasAccessError(AtlasError): pass
class AtlasDataError(AtlasError): pass
class MemoryNotFoundError(AtlasError): pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _chat_lock(chat_id: int) -> threading.RLock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(chat_id, threading.RLock())


def _validate_chat_id(chat_id: int) -> int:
    if isinstance(chat_id, bool) or not isinstance(chat_id, int):
        raise ValueError("chat_id должен быть целым числом.")
    return chat_id


def is_enabled_for_chat(chat_id: int) -> bool:
    _validate_chat_id(chat_id)
    return bool(ATLAS_ENABLED) and chat_id in set(ATLAS_CHAT_IDS or [])


def _require_access(chat_id: int) -> int:
    chat_id = _validate_chat_id(chat_id)
    if not ATLAS_ENABLED:
        raise AtlasDisabledError("Atlas отключён в конфигурации.")
    if chat_id not in set(ATLAS_CHAT_IDS or []):
        raise AtlasAccessError(f"Atlas не разрешён для чата {chat_id}.")
    return chat_id


def _chat_path(chat_id: int) -> Path:
    return Path(ATLAS_DATA_PATH) / f"chat_{chat_id}.json"


def _empty_store(chat_id: int) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "chat_id": chat_id, "memories": []}


def _validate_memory(memory: Any, expected_chat_id: int | None = None) -> None:
    if not isinstance(memory, dict):
        raise AtlasDataError("Каждый объект памяти должен быть JSON-объектом.")
    required = {"id", "chat_id", "type", "status", "content", "summary", "tags",
                "entities", "source", "confidence", "created_at", "updated_at"}
    missing = required - memory.keys()
    if missing:
        raise AtlasDataError(f"В объекте памяти отсутствуют поля: {', '.join(sorted(missing))}.")
    if not isinstance(memory["id"], str) or not memory["id"].startswith("mem_"):
        raise AtlasDataError("Некорректный ID объекта памяти.")
    if isinstance(memory["chat_id"], bool) or not isinstance(memory["chat_id"], int):
        raise AtlasDataError("chat_id объекта памяти должен быть целым числом.")
    if expected_chat_id is not None and memory["chat_id"] != expected_chat_id:
        raise AtlasDataError("chat_id объекта памяти не совпадает с чатом хранилища.")
    if not isinstance(memory["type"], str) or memory["type"] not in MEMORY_TYPES:
        raise AtlasDataError(f"Неизвестный тип памяти: {memory['type']!r}.")
    if not isinstance(memory["status"], str) or memory["status"] not in MEMORY_STATUSES:
        raise AtlasDataError(f"Неизвестный статус памяти: {memory['status']!r}.")
    if not isinstance(memory["content"], str) or not memory["content"].strip():
        raise AtlasDataError("Поле content должно содержать непустой текст.")
    if not isinstance(memory["summary"], str):
        raise AtlasDataError("Поле summary должно быть строкой.")
    for field in ("tags", "entities"):
        if not isinstance(memory[field], list) or not all(isinstance(x, str) for x in memory[field]):
            raise AtlasDataError(f"Поле {field} должно быть списком строк.")
    source = memory["source"]
    if not isinstance(source, dict) or not isinstance(source.get("kind"), str) or source.get("kind") not in SOURCE_KINDS:
        raise AtlasDataError("source.kind должен быть одним из поддерживаемых типов источника.")
    confidence = memory["confidence"]
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise AtlasDataError("confidence должен быть числом от 0.0 до 1.0.")
    for field in ("created_at", "updated_at"):
        if not isinstance(memory[field], str) or not memory[field].strip():
            raise AtlasDataError(f"Поле {field} должно быть непустой строкой.")


def _load_store(chat_id: int) -> dict[str, Any]:
    path = _chat_path(chat_id)
    if not path.exists():
        return _empty_store(chat_id)
    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise AtlasDataError(
            f"Не удалось прочитать Atlas-файл {path}: {exc}. Исходный файл сохранён; автоматическое обнуление запрещено."
        ) from exc
    if not isinstance(data, dict):
        raise AtlasDataError("Корень Atlas-файла должен быть JSON-объектом.")
    version = data.get("schema_version")
    if version not in (1, SCHEMA_VERSION):
        raise AtlasDataError(f"Неподдерживаемая версия схемы Atlas: {version!r}.")
    if data.get("chat_id") != chat_id:
        raise AtlasDataError(f"Несовпадение chat_id в Atlas-файле: ожидался {chat_id}, получен {data.get('chat_id')!r}.")
    memories = data.get("memories")
    if not isinstance(memories, list):
        raise AtlasDataError("Поле memories должно быть списком.")
    seen: set[str] = set()
    for item in memories:
        # Schema v1 did not have status. Upgrade in memory; the next save writes v2.
        if version == 1 and isinstance(item, dict):
            item.setdefault("status", "active")
        _validate_memory(item, expected_chat_id=chat_id)
        if item["id"] in seen:
            raise AtlasDataError(f"Обнаружен повторяющийся ID памяти: {item['id']}")
        seen.add(item["id"])
    data["schema_version"] = SCHEMA_VERSION
    return data


def _atomic_save(chat_id: int, data: dict[str, Any]) -> None:
    path = _chat_path(chat_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    except Exception:
        try: os.unlink(temp_name)
        except OSError: pass
        raise


def _clean_strings(values: Iterable[str] | None) -> list[str]:
    if values is None: return []
    if not isinstance(values, (list, tuple, set)):
        raise ValueError("tags и entities должны быть списками строк.")
    result = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("tags и entities должны содержать только строки.")
        value = value.strip()
        if value and value not in result: result.append(value)
    return result


def _make_memory(chat_id: int, record: dict[str, Any], *, source_kind: str, source_reference: str | None) -> dict[str, Any]:
    if not isinstance(record, dict): raise ValueError("Каждая запись должна быть объектом.")
    content = record.get("content")
    if not isinstance(content, str) or not content.strip(): raise ValueError("content не может быть пустым.")
    memory_type = record.get("type", record.get("memory_type", "semantic"))
    status = record.get("status", "active")
    confidence = record.get("confidence", 1.0)
    if not isinstance(memory_type, str) or memory_type not in MEMORY_TYPES: raise ValueError(f"Недопустимый тип памяти: {memory_type!r}.")
    if not isinstance(status, str) or status not in MEMORY_STATUSES: raise ValueError(f"Недопустимый статус памяти: {status!r}.")
    if not isinstance(source_kind, str) or source_kind not in SOURCE_KINDS: raise ValueError(f"Недопустимый source_kind: {source_kind!r}.")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        raise ValueError("confidence должен быть числом от 0.0 до 1.0.")
    now = _now_iso()
    source = {"kind": source_kind, "reference": source_reference}
    return {
        "id": f"mem_{uuid.uuid4().hex}", "chat_id": chat_id, "type": memory_type,
        "status": status, "content": content.strip(),
        "summary": record.get("summary", "").strip() if isinstance(record.get("summary", ""), str) else "",
        "tags": _clean_strings(record.get("tags")), "entities": _clean_strings(record.get("entities")),
        "source": source, "confidence": float(confidence), "created_at": now, "updated_at": now,
    }


def _content_key(content: str) -> str:
    return " ".join(content.casefold().split())


def create_memories(chat_id: int, records: Iterable[dict[str, Any]], *, source_kind: str = "manual",
                    source_reference: str | None = None) -> dict[str, Any]:
    """Atomically append a batch. Exact content repeats are skipped idempotently."""
    chat_id = _require_access(chat_id)
    prepared = [_make_memory(chat_id, row, source_kind=source_kind, source_reference=source_reference) for row in records]
    with _chat_lock(chat_id):
        store = _load_store(chat_id)
        known = {_content_key(item["content"]) for item in store["memories"]}
        created, skipped = [], 0
        for item in prepared:
            key = _content_key(item["content"])
            if key in known:
                skipped += 1
                continue
            _validate_memory(item, expected_chat_id=chat_id)
            created.append(item)
            known.add(key)
        if created:
            store["memories"].extend(created)
            store["schema_version"] = SCHEMA_VERSION
            _atomic_save(chat_id, store)
    return {"created": [x.copy() for x in created], "created_count": len(created), "skipped_exact_duplicates": skipped}


def create_memory(chat_id: int, content: str, *, memory_type: str = "semantic", summary: str = "",
                  tags: Iterable[str] | None = None, entities: Iterable[str] | None = None,
                  source_kind: str = "manual", source_reference: str | None = None,
                  confidence: float = 1.0, status: str = "active") -> dict[str, Any]:
    result = create_memories(chat_id, [{"content": content, "type": memory_type, "summary": summary,
        "tags": list(tags or []), "entities": list(entities or []), "confidence": confidence, "status": status}],
        source_kind=source_kind, source_reference=source_reference)
    if not result["created"]:
        # Preserve the historical create_memory return shape while remaining idempotent.
        for item in list_memories(chat_id):
            if _content_key(item["content"]) == _content_key(content): return item
    return result["created"][0]


def list_memories(chat_id: int, *, memory_type: str | None = None, status: str | None = None) -> list[dict[str, Any]]:
    chat_id = _require_access(chat_id)
    if memory_type is not None and (not isinstance(memory_type, str) or memory_type not in MEMORY_TYPES): raise ValueError(f"Неизвестный тип памяти: {memory_type!r}.")
    if status is not None and (not isinstance(status, str) or status not in MEMORY_STATUSES): raise ValueError(f"Неизвестный статус: {status!r}.")
    with _chat_lock(chat_id):
        items = _load_store(chat_id)["memories"]
        return [x.copy() for x in items if (memory_type is None or x["type"] == memory_type) and (status is None or x["status"] == status)]


def get_memory(chat_id: int, memory_id: str) -> dict[str, Any]:
    chat_id = _require_access(chat_id)
    with _chat_lock(chat_id):
        for item in _load_store(chat_id)["memories"]:
            if item["id"] == memory_id: return item.copy()
    raise MemoryNotFoundError(f"Объект памяти {memory_id!r} не найден в чате {chat_id}.")


def update_memory(chat_id: int, memory_id: str, **changes: Any) -> dict[str, Any]:
    chat_id = _require_access(chat_id)
    forbidden = {"id", "chat_id", "created_at"}
    if forbidden.intersection(changes): raise ValueError("Нельзя изменять id, chat_id или created_at.")
    aliases = {"memory_type": "type", "source_kind": "_source_kind", "source_reference": "_source_reference"}
    normalized = {aliases.get(k, k): v for k, v in changes.items()}
    allowed = {"type", "status", "content", "summary", "tags", "entities", "confidence", "_source_kind", "_source_reference"}
    unknown = set(normalized) - allowed
    if unknown: raise ValueError(f"Недопустимые поля обновления: {', '.join(sorted(unknown))}.")
    with _chat_lock(chat_id):
        store = _load_store(chat_id)
        for item in store["memories"]:
            if item["id"] != memory_id: continue
            for key, value in normalized.items():
                if key == "_source_kind": item["source"]["kind"] = value
                elif key == "_source_reference": item["source"]["reference"] = value
                elif key in ("tags", "entities"): item[key] = _clean_strings(value)
                else: item[key] = value
            item["updated_at"] = _now_iso()
            _validate_memory(item, expected_chat_id=chat_id)
            _atomic_save(chat_id, store)
            return item.copy()
    raise MemoryNotFoundError(f"Объект памяти {memory_id!r} не найден в чате {chat_id}.")


def delete_memory(chat_id: int, memory_id: str) -> bool:
    chat_id = _require_access(chat_id)
    with _chat_lock(chat_id):
        store = _load_store(chat_id)
        before = len(store["memories"])
        store["memories"] = [x for x in store["memories"] if x["id"] != memory_id]
        if len(store["memories"]) == before: raise MemoryNotFoundError(f"Объект памяти {memory_id!r} не найден в чате {chat_id}.")
        _atomic_save(chat_id, store)
    return True


def get_store_path(chat_id: int) -> str:
    return str(_chat_path(_require_access(chat_id)))


__all__ = ["AtlasError", "AtlasDisabledError", "AtlasAccessError", "AtlasDataError", "MemoryNotFoundError",
           "is_enabled_for_chat", "create_memory", "create_memories", "list_memories", "get_memory",
           "update_memory", "delete_memory", "get_store_path", "MEMORY_TYPES", "MEMORY_STATUSES"]
