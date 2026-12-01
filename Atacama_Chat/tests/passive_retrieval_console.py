"""Интерактивная проверка Passive Atlas Retrieval без запуска Telegram/Agent Core.

Запуск из корня проекта:
    python -m tests.passive_retrieval_console
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

# Позволяет запускать файл напрямую из корня проекта.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import ATLAS_CHAT_IDS, ATLAS_ENABLED
from core.memory import load_memory, get_chat_memory_path
from core.atlas.ATLAS import is_enabled_for_chat
from core.atlas.passive import retrieve_passive


def print_hit(hit: dict, number: int) -> None:
    memory = hit["memory"]
    print(f"  {number}. {memory['id']} | score={hit['score']:.4f} | {memory.get('type')} | {memory.get('status')}")
    if memory.get("summary"):
        print(f"     Суть: {memory['summary']}")
    print(f"     Содержание: {memory.get('content', '')}")
    print(f"     Источники: {json.dumps(hit.get('sources', []), ensure_ascii=False)}")


async def run() -> None:
    print("=== ATLAS PASSIVE RETRIEVAL TEST ===")
    if not ATLAS_ENABLED:
        print("Atlas отключён в config.py.")
        return

    raw_chat_id = input("chat_id: ").strip()
    try:
        chat_id = int(raw_chat_id)
    except ValueError:
        print("chat_id должен быть целым числом.")
        return

    if not is_enabled_for_chat(chat_id):
        print(f"Atlas не разрешён для чата {chat_id}.")
        print(f"Разрешённые chat_id: {ATLAS_CHAT_IDS}")
        return

    stm_path = get_chat_memory_path(chat_id)
    stm = load_memory(chat_id)
    print(f"STM: {stm_path}")
    print(f"Загружено сообщений: {len(stm)}")

    user_message = input("\nТекущее сообщение пользователя: ").strip()
    if not user_message:
        print("Пустое сообщение — поиск отменён.")
        return

    try:
        result = await retrieve_passive(chat_id, user_message, stm)
    except Exception as exc:
        print(f"\nОШИБКА RETRIEVAL: {type(exc).__name__}: {exc}")
        raise

    print("\n--- STM BLOCKS ---")
    if not result["stm_blocks"]:
        print("Блоков нет.")
    for block in result["stm_blocks"]:
        print(f"\nБлок {block['index']} | сообщения {block['message_start']}–{block['message_end']} | {len(block['text'])} символов")
        print(block["text"][:1200] + ("…" if len(block["text"]) > 1200 else ""))
        print("  B hits:")
        if not block["raw_hits"]:
            print("    Нет результатов.")
        for hit in block["raw_hits"]:
            mark = "ACCEPT" if hit in block["hits"] else "BELOW THRESHOLD"
            print(f"    [{mark}] {hit['memory']['id']} | score={hit['score']:.4f} | {hit['memory'].get('summary', '')}")

    print("\n--- A: CURRENT MESSAGE ---")
    if not result["message_hits"]:
        print("Подходящих результатов нет.")
    for hit in result["message_hits"]:
        print_hit(hit, 1)

    print("\n--- MERGED / DEDUPLICATED ---")
    if not result["merged_hits"]:
        print("После порогов ничего не найдено.")
    for number, hit in enumerate(result["merged_hits"], start=1):
        print_hit(hit, number)

    print("\n--- FINAL CONTEXT (LIMITS APPLIED) ---")
    if not result["selected_memories"]:
        print("В финальный контекст ничего не добавлено.")
    for number, hit in enumerate(result["selected_memories"], start=1):
        print_hit(hit, number)

    print("\n--- STATS ---")
    for key, value in result["stats"].items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    asyncio.run(run())
