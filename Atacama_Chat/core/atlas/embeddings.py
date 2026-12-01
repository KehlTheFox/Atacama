"""LM Studio embeddings client and rebuildable JSON vector index.

The index is derived from Atlas JSON and may always be rebuilt.
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any

import aiohttp

from config import (
    ATLAS_EMBEDDINGS_ENABLED, ATLAS_EMBEDDING_MODEL, ATLAS_EMBEDDING_BASE_URL,
    ATLAS_EMBEDDING_TIMEOUT, ATLAS_EMBEDDING_BATCH_SIZE, ATLAS_EMBEDDING_INDEX_PATH,
)
from core.llm_lock import LLM_LOCK
from .ATLAS import _require_access, list_memories


class EmbeddingError(RuntimeError):
    pass


def _index_file(chat_id: int) -> Path:
    return Path(ATLAS_EMBEDDING_INDEX_PATH) / f"chat_{chat_id}.json"


def _atomic_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n"); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try: os.unlink(tmp)
        except OSError: pass
        raise


async def embed_texts(texts: list[str]) -> list[list[float]]:
    if not ATLAS_EMBEDDINGS_ENABLED:
        raise EmbeddingError("Embeddings отключены в config.py.")
    if not texts:
        return []
    vectors: list[list[float] | None] = [None] * len(texts)
    batch_size = max(1, int(ATLAS_EMBEDDING_BATCH_SIZE))
    timeout = aiohttp.ClientTimeout(total=ATLAS_EMBEDDING_TIMEOUT)
    url = f"{ATLAS_EMBEDDING_BASE_URL.rstrip('/')}/embeddings"
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for start in range(0, len(texts), batch_size):
            batch = texts[start:start + batch_size]
            payload = {"model": ATLAS_EMBEDDING_MODEL, "input": batch}
            try:
                async with LLM_LOCK:
                    async with session.post(url, json=payload) as response:
                        body = await response.text()
                        if response.status != 200:
                            raise EmbeddingError(f"Embeddings API HTTP {response.status}: {body[:1000]}")
                data = json.loads(body)
                rows = data.get("data") or []
                if len(rows) != len(batch):
                    raise EmbeddingError(f"API вернула {len(rows)} векторов для {len(batch)} текстов.")
                for row in rows:
                    idx = row.get("index")
                    if isinstance(idx, int) and 0 <= idx < len(batch):
                        vectors[start + idx] = row.get("embedding")
                    else:
                        # Некоторые OpenAI-compatible endpoints не возвращают index.
                        pass
                if any(vectors[start + i] is None for i in range(len(batch))):
                    ordered = sorted(rows, key=lambda x: x.get("index", 0))
                    for i, row in enumerate(ordered):
                        vectors[start + i] = row.get("embedding")
            except EmbeddingError:
                raise
            except Exception as exc:
                raise EmbeddingError(f"Не удалось получить embeddings: {exc}") from exc
    result = []
    dimension = None
    for vector in vectors:
        if not isinstance(vector, list) or not vector:
            raise EmbeddingError("API вернула некорректный embedding-вектор.")
        if dimension is None: dimension = len(vector)
        if len(vector) != dimension:
            raise EmbeddingError("Размерность векторов в одном ответе различается.")
        if not all(isinstance(x, (int, float)) and math.isfinite(float(x)) for x in vector):
            raise EmbeddingError("Вектор содержит некорректные числовые значения.")
        result.append([float(x) for x in vector])
    return result


def _read_index(chat_id: int) -> dict[str, Any] | None:
    """Read an existing index. Missing is rebuildable; malformed is an explicit error."""
    path = _index_file(chat_id)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise EmbeddingError(
            f"Не удалось прочитать Atlas index {path}: {exc}. "
            "Файл не изменён; запустите rebuild_index() после проверки."
        ) from exc
    if not isinstance(data, dict):
        raise EmbeddingError(f"Некорректный корень Atlas index: {path}.")
    if data.get("chat_id") != chat_id:
        raise EmbeddingError(f"chat_id в Atlas index {path} не совпадает с запрошенным.")
    if data.get("model") != ATLAS_EMBEDDING_MODEL:
        raise EmbeddingError(
            f"Модель Atlas index ({data.get('model')!r}) не совпадает с текущей "
            f"({ATLAS_EMBEDDING_MODEL!r}). Выполните rebuild_index()."
        )
    if not isinstance(data.get("records"), list):
        raise EmbeddingError(f"Поле records в Atlas index {path} должно быть списком.")
    return data


async def sync_memories(chat_id: int, memories: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Upsert active objects in the derived index; candidate memories stay out of retrieval."""
    _require_access(chat_id)
    if not ATLAS_EMBEDDINGS_ENABLED:
        return {"updated": False, "reason": "disabled", "indexed": 0}
    memories = memories if memories is not None else list_memories(chat_id)
    eligible = [m for m in memories if m.get("status") == "active"]
    old = _read_index(chat_id)
    old_records = {r.get("id"): r for r in (old or {}).get("records", []) if isinstance(r, dict)}
    by_id = {m["id"]: m for m in eligible}
    # Existing vectors can be reused only for the exact same source text.
    pending = [m for m in eligible if not (old_records.get(m["id"]) and old_records[m["id"]].get("text") == _embedding_text(m))]
    vectors = await embed_texts([_embedding_text(m) for m in pending]) if pending else []
    vector_by_id = {m["id"]: v for m, v in zip(pending, vectors)}
    records = []
    for memory in eligible:
        previous = old_records.get(memory["id"])
        vector = vector_by_id.get(memory["id"])
        if vector is None and previous and previous.get("text") == _embedding_text(memory):
            vector = previous.get("vector")
        if not isinstance(vector, list):
            raise EmbeddingError(f"Не удалось получить вектор для {memory['id']}.")
        records.append({"id": memory["id"], "text": _embedding_text(memory), "vector": vector})
    dimension = len(records[0]["vector"]) if records else (old or {}).get("dimension")
    index = {"index_version": 1, "chat_id": chat_id, "model": ATLAS_EMBEDDING_MODEL,
             "dimension": dimension, "records": records}
    _atomic_json(_index_file(chat_id), index)
    return {"updated": True, "rebuilt": old is None, "indexed": len(records), "dimension": dimension, "model": ATLAS_EMBEDDING_MODEL}


def _embedding_text(memory: dict[str, Any]) -> str:
    summary = memory.get("summary", "").strip()
    content = memory.get("content", "").strip()
    tags = ", ".join(memory.get("tags") or [])
    entities = ", ".join(memory.get("entities") or [])
    return "\n".join(x for x in [f"Суть: {summary}" if summary else "", f"Содержание: {content}", f"Теги: {tags}" if tags else "", f"Сущности: {entities}" if entities else ""] if x)


async def rebuild_index(chat_id: int) -> dict[str, Any]:
    """Rebuild the complete derived index from canonical Atlas JSON."""
    _require_access(chat_id)
    path = _index_file(chat_id)
    try:
        if path.exists(): path.unlink()
    except OSError:
        pass
    return await sync_memories(chat_id, list_memories(chat_id))


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)); nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


async def search_many_index(
    chat_id: int,
    queries: list[str],
    *,
    limit: int = 5,
) -> list[list[dict[str, Any]]]:
    """Search several queries against one chat index using one batched embedding call.

    The returned list has the same order and length as ``queries``. Each item
    contains up to ``limit`` active Atlas memories with cosine scores.
    """
    _require_access(chat_id)
    clean_queries = [q.strip() for q in queries if isinstance(q, str) and q.strip()]
    if len(clean_queries) != len(queries):
        raise ValueError("Все queries должны быть непустыми строками.")
    if not clean_queries:
        return []

    index = _read_index(chat_id)
    if index is None:
        await rebuild_index(chat_id)
        index = _read_index(chat_id)
    if not index or not index.get("records"):
        return [[] for _ in clean_queries]

    query_vectors = await embed_texts(clean_queries)
    dimension = index.get("dimension")
    if any(len(vector) != dimension for vector in query_vectors):
        raise EmbeddingError("Размерность query-вектора не совпадает с индексом. Перестройте индекс.")

    records = index.get("records")
    if not isinstance(records, list):
        raise EmbeddingError("Некорректная структура records в Atlas index.")
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get("vector"), list):
            raise EmbeddingError("В Atlas index обнаружена некорректная запись.")
        if len(record["vector"]) != dimension:
            raise EmbeddingError(f"Некорректная размерность вектора записи {record.get('id')!r}.")
        if not all(isinstance(value, (int, float)) and math.isfinite(float(value)) for value in record["vector"]):
            raise EmbeddingError(f"Вектор записи {record.get('id')!r} содержит некорректные числа.")

    memories = {m["id"]: m for m in list_memories(chat_id, status="active")}
    count = max(0, int(limit))
    results: list[list[dict[str, Any]]] = []
    for query_vector in query_vectors:
        scored = []
        for record in records:
            memory_id = record.get("id")
            memory = memories.get(memory_id)
            if memory is None:
                continue
            scored.append((memory_id, _cosine(query_vector, record["vector"])))
        scored.sort(key=lambda item: item[1], reverse=True)
        results.append([
            {"score": score, "memory": memories[memory_id].copy()}
            for memory_id, score in scored[:count]
        ])
    return results


async def search_index(chat_id: int, query: str, *, limit: int = 5) -> list[dict[str, Any]]:
    """Search one query; compatibility wrapper around the batched Retriever primitive."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query не может быть пустым.")
    results = await search_many_index(chat_id, [query], limit=limit)
    return results[0] if results else []
