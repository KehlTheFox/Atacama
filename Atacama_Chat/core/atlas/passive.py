"""Passive Atlas retrieval: current message (A) + STM context blocks (B)."""
from __future__ import annotations

from typing import Any

from config import (
    ATLAS_PASSIVE_MESSAGE_TOP_K,
    ATLAS_PASSIVE_STM_TOP_K,
    ATLAS_PASSIVE_STM_BLOCK_CHARS,
    ATLAS_PASSIVE_MESSAGE_MIN_SCORE,
    ATLAS_PASSIVE_STM_MIN_SCORE,
    ATLAS_PASSIVE_MAX_RESULTS,
    ATLAS_PASSIVE_TOKEN_BUDGET,
)
from .embeddings import search_many_index


def _speaker_label(message: dict[str, Any]) -> str:
    role = str(message.get("role", "user")).lower()
    if role == "assistant":
        return "Атакама"
    name = str(message.get("user") or "Пользователь").strip()
    return name or "Пользователь"


def build_stm_blocks(memory: list[dict[str, Any]], max_chars: int | None = None) -> list[dict[str, Any]]:
    """Group complete STM messages into blocks; split only an oversized message."""
    limit = max(1, int(max_chars or ATLAS_PASSIVE_STM_BLOCK_CHARS))
    blocks: list[dict[str, Any]] = []
    current_parts: list[str] = []
    current_length = 0
    current_indices: list[int] = []

    def flush() -> None:
        nonlocal current_parts, current_length, current_indices
        if current_parts:
            blocks.append({
                "index": len(blocks) + 1,
                "message_start": min(current_indices),
                "message_end": max(current_indices),
                "text": "\n\n".join(current_parts),
            })
        current_parts, current_length, current_indices = [], 0, []

    for position, message in enumerate(memory, start=1):
        if not isinstance(message, dict):
            continue
        body = str(message.get("text") or "").strip()
        if not body:
            continue
        rendered = f"{_speaker_label(message)}: {body}"

        if len(rendered) > limit:
            flush()
            # Keep the speaker marker on every fragment so its role is retained.
            speaker = _speaker_label(message)
            body_text = body
            first_prefix = f"{speaker}: "
            continuation_prefix = f"{speaker} (продолжение): "
            first_size = max(1, limit - len(first_prefix))
            first_piece = body_text[:first_size]
            blocks.append({
                "index": len(blocks) + 1,
                "message_start": position,
                "message_end": position,
                "text": first_prefix + first_piece,
            })
            offset = len(first_piece)
            next_size = max(1, limit - len(continuation_prefix))
            while offset < len(body_text):
                piece = body_text[offset:offset + next_size]
                blocks.append({
                    "index": len(blocks) + 1,
                    "message_start": position,
                    "message_end": position,
                    "text": continuation_prefix + piece,
                })
                offset += len(piece)
            continue

        extra = len(rendered) + (2 if current_parts else 0)
        if current_parts and current_length + extra > limit:
            flush()
            extra = len(rendered)
        current_parts.append(rendered)
        current_length += extra
        current_indices.append(position)

    flush()
    return blocks


def _memory_text(memory: dict[str, Any]) -> str:
    parts = [memory.get("summary", ""), memory.get("content", "")]
    parts.extend(memory.get("tags") or [])
    parts.extend(memory.get("entities") or [])
    return "\n".join(str(part) for part in parts if part)


def _estimated_tokens(memory: dict[str, Any]) -> int:
    # Без токенизатора конкретной LLM это намеренно консервативная оценка.
    return max(1, (len(_memory_text(memory)) + 3) // 4)


async def retrieve_passive(
    chat_id: int,
    user_message: str,
    stm: list[dict[str, Any]],
    *,
    message_top_k: int | None = None,
    stm_top_k: int | None = None,
    stm_block_chars: int | None = None,
    message_min_score: float | None = None,
    stm_min_score: float | None = None,
    max_results: int | None = None,
    token_budget: int | None = None,
) -> dict[str, Any]:
    """Run independent A/B searches, merge by memory ID and apply shared budgets."""
    if not isinstance(user_message, str) or not user_message.strip():
        raise ValueError("user_message не может быть пустым.")

    a_limit = max(0, int(ATLAS_PASSIVE_MESSAGE_TOP_K if message_top_k is None else message_top_k))
    b_limit = max(0, int(ATLAS_PASSIVE_STM_TOP_K if stm_top_k is None else stm_top_k))
    a_threshold = float(ATLAS_PASSIVE_MESSAGE_MIN_SCORE if message_min_score is None else message_min_score)
    b_threshold = float(ATLAS_PASSIVE_STM_MIN_SCORE if stm_min_score is None else stm_min_score)
    result_limit = max(0, int(ATLAS_PASSIVE_MAX_RESULTS if max_results is None else max_results))
    budget = max(0, int(ATLAS_PASSIVE_TOKEN_BUDGET if token_budget is None else token_budget))

    blocks = build_stm_blocks(stm, stm_block_chars)
    queries = []
    message_query_index = None
    if a_limit > 0:
        message_query_index = len(queries)
        queries.append(user_message.strip())
    block_query_indices = []
    if b_limit > 0:
        for block in blocks:
            block_query_indices.append(len(queries))
            queries.append(block["text"])

    # A и все B embeddings отправляются одним пакетным вызовом.
    query_results = await search_many_index(chat_id, queries, limit=max(a_limit, b_limit, 1)) if queries else []
    message_hits_raw = query_results[message_query_index][:a_limit] if message_query_index is not None else []
    message_hits = [hit for hit in message_hits_raw if hit["score"] >= a_threshold]

    merged: dict[str, dict[str, Any]] = {}

    def add_hit(hit: dict[str, Any], source: dict[str, Any]) -> None:
        memory = hit["memory"]
        memory_id = memory["id"]
        entry = merged.setdefault(memory_id, {
            "memory": memory,
            "score": float(hit["score"]),
            "sources": [],
        })
        entry["score"] = max(entry["score"], float(hit["score"]))
        if source not in entry["sources"]:
            entry["sources"].append(source)

    for hit in message_hits:
        add_hit(hit, {"kind": "A", "label": "текущее сообщение"})

    block_debug = []
    if b_limit > 0:
        for block_index, block in enumerate(blocks):
            query_index = block_query_indices[block_index]
            raw_hits = query_results[query_index] if query_index < len(query_results) else []
            accepted = [hit for hit in raw_hits[:b_limit] if hit["score"] >= b_threshold]
            for hit in accepted:
                add_hit(hit, {
                    "kind": "B",
                    "block": block["index"],
                    "message_start": block["message_start"],
                    "message_end": block["message_end"],
                })
            block_debug.append({**block, "hits": accepted, "raw_hits": raw_hits[:b_limit]})
    else:
        block_debug = [{**block, "hits": [], "raw_hits": []} for block in blocks]

    ranked = sorted(merged.values(), key=lambda item: item["score"], reverse=True)
    selected = []
    used_tokens = 0
    skipped_budget = []
    for item in ranked:
        if len(selected) >= result_limit:
            break
        cost = _estimated_tokens(item["memory"])
        if used_tokens + cost > budget:
            skipped_budget.append({"id": item["memory"]["id"], "estimated_tokens": cost})
            continue
        selected.append(item)
        used_tokens += cost

    return {
        "chat_id": chat_id,
        "user_message": user_message,
        "stm_blocks": block_debug,
        "message_hits": message_hits,
        "merged_hits": ranked,
        "selected_memories": selected,
        "stats": {
            "message_queries": 1 if message_query_index is not None else 0,
            "stm_queries": len(blocks) if b_limit > 0 else 0,
            "stm_blocks": len(blocks),
            "unique_hits": len(ranked),
            "selected": len(selected),
            "estimated_tokens": used_tokens,
            "token_budget": budget,
            "skipped_by_budget": skipped_budget,
        },
    }


def format_passive_context(result: dict[str, Any]) -> str:
    """Render selected Atlas memories as a clearly qualified context block."""
    selected = result.get("selected_memories") or []
    if not selected:
        return ""

    lines = [
        "[ATLAS_PASSIVE_MEMORY]",
        "Ниже приведены вероятные воспоминания из долгосрочной памяти Атакамы.",
        "Они могут быть полезны для ответа, но не являются гарантированно точными фактами.",
        "Относись к этому так, как будто Атакама сама вспомнила эту информацию, если информация окажется актуальной и подходящей.",
        "Учитывай релевантность и согласованность с текущим разговором; не выдавай сомнительное воспоминание за достоверное."
    ]
    for number, item in enumerate(selected, start=1):
        memory = item["memory"]
        source_labels = []
        for source in item.get("sources", []):
            if source.get("kind") == "A":
                source_labels.append("текущее сообщение")
            elif source.get("kind") == "B":
                source_labels.append(f"STM-блок {source.get('block')}")
        lines.append(
            f"\n{number}. [{memory.get('type', 'unknown')}] "
            f"(релевантность: {item.get('score', 0.0):.3f}; "
            f"источник: {', '.join(source_labels) or 'Atlas'})"
        )
        if memory.get("summary"):
            lines.append(f"Кратко: {memory['summary']}")
        lines.append(f"Содержание: {memory.get('content', '')}")
        if memory.get("tags"):
            lines.append("Теги: " + ", ".join(memory["tags"]))
        if memory.get("entities"):
            lines.append("Сущности: " + ", ".join(memory["entities"]))
    lines.append("[/ATLAS_PASSIVE_MEMORY]")
    return "\n".join(lines)
