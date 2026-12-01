# core/memory.py

import json
import os
from datetime import datetime

from config import CHATS_PATH, MAX_MEMORY_MESSAGES


# -------------------------------------------------
# Создание папки памяти
# -------------------------------------------------
os.makedirs(CHATS_PATH, exist_ok=True)


# -------------------------------------------------
# Путь к памяти чата
# -------------------------------------------------
def get_chat_memory_path(chat_id: int) -> str:
    return os.path.join(CHATS_PATH, f"chat_{chat_id}.json")


# -------------------------------------------------
# Загрузка памяти
# -------------------------------------------------
def load_memory(chat_id: int) -> list:
    path = get_chat_memory_path(chat_id)

    if not os.path.exists(path):
        return []

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)

    except Exception as e:
        print(f"[MEMORY] Load error: {e}")
        return []


# -------------------------------------------------
# Сохранение памяти
# -------------------------------------------------
def save_memory(chat_id: int, memory: list):
    path = get_chat_memory_path(chat_id)

    try:
        with open(path, "w", encoding="utf-8") as file:
            json.dump(memory, file, ensure_ascii=False, indent=2)

    except Exception as e:
        print(f"[MEMORY] Save error: {e}")


# -------------------------------------------------
# Удаление памяти
# -------------------------------------------------
def delete_memory(chat_id: int):
    path = get_chat_memory_path(chat_id)
    if os.path.exists(path):
        try:
            os.remove(path)
            print(f"[MEMORY] Memory cleared for chat: {chat_id}")
        except Exception as e:
            print(f"[MEMORY] Error deleting memory: {e}")


# -------------------------------------------------
# Добавление сообщения
# -------------------------------------------------
def add_message(
    chat_id: int,
    user_name: str,
    text: str,
    message_id: int,
    role: str = "user",
    reply_to_message_id: int | None = None,
):
    memory = load_memory(chat_id)

    message_data = {
        "timestamp": datetime.now().astimezone().isoformat(),
        "role": role,
        "user": user_name,
        "text": text,
        "message_id": message_id,
        "reply_to": reply_to_message_id,
    }

    memory.append(message_data)

    # Оставляем только последние N сообщений
    memory = memory[-MAX_MEMORY_MESSAGES:]

    save_memory(chat_id, memory)