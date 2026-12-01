# core/long_memory.py

import json
import os
import asyncio
import aiohttp
from datetime import datetime

from config import (
    CHATS_PATH,
    LTM_ENABLED,
    LTM_CHAT_IDS,
    LTM_UPDATE_INTERVAL,
    LLM_BASE_URL,
    LLM_MODEL,
    TEMPERATURE,
    TOP_K,
    TOP_P,
    MIN_P,
    LTM_LENGHT,
)

from core.memory import load_memory
from core.llm_lock import LLM_LOCK


# -------------------------------------------------
# Пути
# -------------------------------------------------

def get_ltm_path(chat_id: int) -> str:
    """
    Возвращает путь к файлу долговременной памяти чата.
    """
    return os.path.join(
        CHATS_PATH,
        f"chat_{chat_id}_ltm.json"
    )


# -------------------------------------------------
# Проверка доступности LTM
# -------------------------------------------------

def is_ltm_enabled_for_chat(chat_id: int) -> bool:
    """
    Проверяет, включена ли LTM глобально
    и разрешена ли она для конкретного чата.
    """
    if not LTM_ENABLED:
        return False

    return chat_id in LTM_CHAT_IDS


# -------------------------------------------------
# Загрузка LTM
# -------------------------------------------------

def load_long_memory(chat_id: int) -> str:
    """
    Загружает текст долговременной памяти.

    Если файла нет, LTM пуста.
    Если файл повреждён — возвращается пустая LTM.
    """

    path = get_ltm_path(chat_id)

    if not os.path.exists(path):
        return ""

    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)

        return data.get("memory", "")

    except Exception as e:
        print(
            f"[LTM] Load error for chat {chat_id}: {e}"
        )
        return ""


# -------------------------------------------------
# Загрузка данных LTM целиком
# -------------------------------------------------

def load_ltm_data(chat_id: int) -> dict:
    """
    Загружает весь JSON-файл LTM.

    Используется для получения не только текста памяти,
    но и служебных данных.
    """

    path = get_ltm_path(chat_id)

    if not os.path.exists(path):
        return {
            "chat_id": chat_id,
            "updated_at": None,
            "memory": "",
            "messages_since_update": 0,
        }

    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError("LTM file must contain a JSON object")

        data.setdefault("chat_id", chat_id)
        data.setdefault("updated_at", None)
        data.setdefault("memory", "")
        data.setdefault("messages_since_update", 0)

        return data

    except Exception as e:
        print(
            f"[LTM] Data load error for chat {chat_id}: {e}"
        )

        return {
            "chat_id": chat_id,
            "updated_at": None,
            "memory": "",
            "messages_since_update": 0,
        }


# -------------------------------------------------
# Сохранение LTM
# -------------------------------------------------

def save_long_memory(
    chat_id: int,
    memory_text: str,
    messages_since_update: int = 0,
):
    """
    Сохраняет долговременную память.

    Сам текст памяти находится в поле 'memory'.

    messages_since_update — количество сообщений,
    накопившихся после последнего обновления LTM.
    """

    path = get_ltm_path(chat_id)

    data = {
        "chat_id": chat_id,
        "updated_at": datetime.utcnow().isoformat(),
        "memory": memory_text,
        "messages_since_update": messages_since_update,
    }

    try:
        with open(path, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

        print(
            f"[LTM] Saved long-term memory "
            f"for chat {chat_id}"
        )

    except Exception as e:
        print(
            f"[LTM] Save error for chat {chat_id}: {e}"
        )


# -------------------------------------------------
# Удаление LTM
# -------------------------------------------------

def delete_long_memory(chat_id: int):
    """
    Полностью удаляет LTM текущего чата.

    STM при этом никак не затрагивается.
    """

    path = get_ltm_path(chat_id)

    if not os.path.exists(path):
        print(
            f"[LTM] No long-term memory to delete "
            f"for chat {chat_id}"
        )
        return

    try:
        os.remove(path)

        print(
            f"[LTM] Long-term memory cleared "
            f"for chat {chat_id}"
        )

    except Exception as e:
        print(
            f"[LTM] Error deleting long-term memory "
            f"for chat {chat_id}: {e}"
        )


# -------------------------------------------------
# Счётчик сообщений
# -------------------------------------------------

def register_message_for_ltm(chat_id: int):
    """
    Регистрирует одно новое сообщение для LTM.

    Это НЕ сохраняет сообщение в LTM.

    Здесь мы только увеличиваем счётчик сообщений,
    накопившихся после последнего обновления.

    Само сообщение уже находится в STM.
    """

    if not is_ltm_enabled_for_chat(chat_id):
        return

    data = load_ltm_data(chat_id)

    data["messages_since_update"] = (
        data.get("messages_since_update", 0) + 1
    )

    path = get_ltm_path(chat_id)

    try:
        with open(path, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

        print(
            f"[LTM] Message counter for chat "
            f"{chat_id}: "
            f"{data['messages_since_update']}/"
            f"{LTM_UPDATE_INTERVAL}"
        )

    except Exception as e:
        print(
            f"[LTM] Counter save error "
            f"for chat {chat_id}: {e}"
        )


# -------------------------------------------------
# Проверка необходимости обновления
# -------------------------------------------------

def should_update_long_memory(chat_id: int) -> bool:
    """
    Проверяет, накопилось ли достаточно новых сообщений
    для обновления LTM.
    """

    if not is_ltm_enabled_for_chat(chat_id):
        return False

    data = load_ltm_data(chat_id)

    messages_since_update = data.get(
        "messages_since_update",
        0
    )

    return messages_since_update >= LTM_UPDATE_INTERVAL


# -------------------------------------------------
# Формирование STM для LLM
# -------------------------------------------------

def format_stm_for_ltm(stm: list) -> str:
    """
    Преобразует STM в компактный текстовый формат
    для передачи LLM при обновлении LTM.
    """

    lines = []

    for message in stm:
        timestamp = message.get("timestamp", "")
        role = message.get("role", "user")
        user = message.get("user", "")
        text = message.get("text", "")

        lines.append(
            f"[{timestamp}] "
            f"{role} | "
            f"{user}: "
            f"{text}"
        )

    return "\n".join(lines)


# -------------------------------------------------
# Промпт обновления LTM
# -------------------------------------------------

def build_ltm_prompt(
    current_ltm: str,
    stm: list,
) -> str:
    """
    Формирует запрос к LLM для обновления LTM.
    """

    if current_ltm:
        old_memory = current_ltm
    else:
        old_memory = "(LTM пока пуста)"

    stm_text = format_stm_for_ltm(stm)

    ltm_lenght_min = LTM_LENGHT - 25
    ltm_lenght_max = LTM_LENGHT + 25

    return f"""
Ты управляешь долговременной памятью этого чата.

Твоя задача — обновить существующую долговременную память
на основе текущей краткосрочной памяти (STM).

Текущая долговременная память:

--- LTM START ---
{old_memory}
--- LTM END ---

Текущая краткосрочная память:

--- STM START ---
{stm_text}
--- STM END ---

Правила обновления LTM:

1. Сохраняй устойчивые и важные сведения о чате
   и его участниках.

2. Сохраняй важные факты, предпочтения, проекты,
   договорённости, решения и другую информацию,
   которая может быть полезна в будущих разговорах.

3. Если новая информация уточняет или исправляет
   старую информацию — обнови старую информацию.

4. Если старая информация больше не актуальна,
   замени её актуальной информацией.

5. Не сохраняй обычный бессмысленный трёп,
   случайные фразы и временную информацию,
   которая не имеет значения для будущих разговоров.

6. Не дублируй информацию без необходимости.

7. Не выдумывай никаких фактов.

8. Используй только информацию, присутствующую
   в текущей LTM или STM.

9. LTM должна представлять собой актуальное состояние
   знаний о чате, а не стенограмму разговора.

10. Сохраняй память компактной, но не удаляй важные
    сведения только ради краткости. Целевая длина LTM = {ltm_lenght_min} ~ {ltm_lenght_max} слов.

11. Ты можешь самостоятельно организовывать структуру
    LTM. Используй понятные категории, если они помогают
    сохранить информацию.

12. Не добавляй никаких пояснений о своей работе.

Верни ТОЛЬКО полный обновлённый текст LTM.
""".strip()



# -------------------------------------------------
# Фоновые задачи обновления LTM
# -------------------------------------------------

_ltm_tasks: dict[int, asyncio.Task] = {}


def schedule_long_memory_update(chat_id: int):
    """
    Запускает обновление LTM в фоне.

    Если для этого чата обновление уже выполняется,
    вторую задачу не создаём.
    """

    if not is_ltm_enabled_for_chat(chat_id):
        return

    existing_task = _ltm_tasks.get(chat_id)

    if existing_task is not None and not existing_task.done():
        print(
            f"[LTM] Update already running "
            f"for chat {chat_id}"
        )
        return

    task = asyncio.create_task(
        update_long_memory(chat_id)
    )

    _ltm_tasks[chat_id] = task

    def cleanup(completed_task):
        _ltm_tasks.pop(chat_id, None)

        try:
            completed_task.result()
        except Exception as e:
            print(
                f"[LTM] Background task error "
                f"for chat {chat_id}: {e}"
            )

    task.add_done_callback(cleanup)


# -------------------------------------------------
# Обновление LTM через LLM
# -------------------------------------------------

async def update_long_memory(chat_id: int) -> bool:
    """
    Обновляет LTM текущего чата через LLM.

    LLM получает:
        - существующую LTM;
        - всю текущую STM.

    После успешного обновления счётчик сообщений
    сбрасывается в 0.

    Возвращает True при успехе и False при ошибке.
    """

    if not is_ltm_enabled_for_chat(chat_id):
        return False

    stm = load_memory(chat_id)

    if not stm:
        print(
            f"[LTM] STM is empty, "
            f"nothing to update for chat {chat_id}"
        )
        return False

    data = load_ltm_data(chat_id)

    current_ltm = data.get("memory", "")

    prompt = build_ltm_prompt(
        current_ltm=current_ltm,
        stm=stm,
    )

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Ты аккуратно поддерживаешь "
                    "долговременную память AI-бота. "
                    "Твоя задача — вернуть только "
                    "обновлённый текст LTM."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        "temperature": TEMPERATURE,
        "top_k": TOP_K,
        "top_p": TOP_P,
        "min_p": MIN_P,
        "stream": False,
    }

    print(
        f"[LTM] Updating long-term memory "
        f"for chat {chat_id}..."
    )

    try:
        async with LLM_LOCK:
            print(
                f"[LTM] Acquired LLM lock "
                f"for chat {chat_id}"
            )

            async with aiohttp.ClientSession() as session:
                async with session.post(
                        f"{LLM_BASE_URL}/chat/completions",
                        json=payload
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()

                        print(
                            f"[LTM] LLM API error "
                            f"{response.status}: "
                            f"{error_text[:500]}"
                        )

                        return False

                    result = await response.json()

        new_memory = (
            result
            .get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
            .strip()
        )

        if not new_memory:
            print(
                f"[LTM] LLM returned empty memory "
                f"for chat {chat_id}"
            )
            return False

        save_long_memory(
            chat_id=chat_id,
            memory_text=new_memory,
            messages_since_update=0,
        )

        print(
            f"[LTM] Successfully updated "
            f"long-term memory for chat {chat_id}"
        )

        return True

    except Exception as e:
        print(
            f"[LTM] Update error for chat "
            f"{chat_id}: {e}"
        )

        return False