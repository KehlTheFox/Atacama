# core/idle.py

import json
import os
import asyncio
import random

from config import (
    CHATS_PATH,
    IDLE_ENABLED,
    IDLE_MESSAGE_CHATS,
    IDLE_TIMER_CHATS,
    IDLE_MESSAGE_INTERVAL,
    IDLE_MIN_MESSAGES_AFTER_SPEAK,
    IDLE_TIMER_INTERVAL,
)


from core.memory import (
    load_memory,
)
from core.long_memory import (
    load_long_memory,
)
from core.addons import (
    get_active_addons,
    get_pinned_addons,
)


# -------------------------------------------------
# Пути
# -------------------------------------------------

def get_idle_path(chat_id: int) -> str:
    """
    Возвращает путь к файлу состояния Idle.
    """

    return os.path.join(
        CHATS_PATH,
        f"chat_{chat_id}_idle.json"
    )


# -------------------------------------------------
# Проверка доступности Idle
# -------------------------------------------------

def is_idle_enabled_for_chat(chat_id: int) -> bool:
    """
    Проверяет, включён ли Idle глобально
    и разрешён ли он для конкретного чата.
    """

    if not IDLE_ENABLED:
        return False

    return (
        chat_id in IDLE_MESSAGE_CHATS
        or chat_id in IDLE_TIMER_CHATS
    )


# -------------------------------------------------
# Состояние Idle
# -------------------------------------------------

def load_idle_data(chat_id: int) -> dict:
    """
    Загружает состояние Idle.

    Если файла нет или он повреждён,
    создаётся чистое состояние.
    """

    path = get_idle_path(chat_id)

    default_data = {
        "chat_id": chat_id,
        "messages_since_check": 0,
        "messages_since_speak": 0,
    }

    if not os.path.exists(path):
        return default_data

    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError(
                "Idle file must contain a JSON object"
            )

        data.setdefault("chat_id", chat_id)
        data.setdefault("messages_since_check", 0)
        data.setdefault("messages_since_speak", 0)

        return data

    except Exception as e:
        print(
            f"[IDLE] Data load error for chat {chat_id}: {e}"
        )

        return default_data


def save_idle_data(chat_id: int, data: dict):
    """
    Сохраняет состояние Idle.
    """

    path = get_idle_path(chat_id)

    try:
        with open(path, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                ensure_ascii=False,
                indent=2
            )

    except Exception as e:
        print(
            f"[IDLE] Data save error for chat {chat_id}: {e}"
        )


# -------------------------------------------------
# Регистрация человеческого сообщения
# -------------------------------------------------

def register_message_for_idle(chat_id: int) -> bool:
    """
    Регистрирует одно человеческое сообщение.

    Возвращает True, если после регистрации
    пришло время запускать Stage 1.

    Сообщения самого Агента сюда НЕ передаются.
    """

    if not is_idle_enabled_for_chat(chat_id):
        return False

    data = load_idle_data(chat_id)

    data["messages_since_check"] = (
        data.get("messages_since_check", 0) + 1
    )

    data["messages_since_speak"] = (
        data.get("messages_since_speak", 0) + 1
    )

    should_check = (
        data["messages_since_check"] >= IDLE_MESSAGE_INTERVAL
        and
        data["messages_since_speak"] >= IDLE_MIN_MESSAGES_AFTER_SPEAK
    )

    save_idle_data(chat_id, data)

    print(
        f"[IDLE] Chat {chat_id}: "
        f"messages_since_check="
        f"{data['messages_since_check']}/"
        f"{IDLE_MESSAGE_INTERVAL}, "
        f"messages_since_speak="
        f"{data['messages_since_speak']}/"
        f"{IDLE_MIN_MESSAGES_AFTER_SPEAK}"
    )

    if not should_check:
        return False

    # Проверка назначена.
    #
    # Сбрасываем счётчик сразу, чтобы следующая проверка
    # не была запущена повторно, пока текущая ещё выполняется.
    data["messages_since_check"] = 0

    save_idle_data(chat_id, data)

    return True


# -------------------------------------------------
# Регистрация самостоятельной реплики
# -------------------------------------------------

def register_idle_speech(chat_id: int):
    """
    Сообщает Idle, что Агент только что
    самостоятельно написал сообщение.
    """

    if not is_idle_enabled_for_chat(chat_id):
        return

    data = load_idle_data(chat_id)

    data["messages_since_speak"] = 0
    data["messages_since_check"] = 0

    save_idle_data(chat_id, data)

    print(
        f"[IDLE] Chat {chat_id}: "
        f"spontaneous speech registered"
    )


# -------------------------------------------------
# Формирование контекста
# -------------------------------------------------

def format_stm_for_idle(stm: list) -> str:
    """
    Преобразует STM в компактный текстовый формат.
    """

    lines = []

    for message in stm:
        role = message.get("role", "user")
        user = message.get("user", "")
        text = message.get("text", "")

        lines.append(
            f"{role} | {user}: {text}"
        )

    return "\n".join(lines)


def build_idle_addons_context(chat_id: int) -> tuple[str, str]:
    """
    Загружает pinned и active addons для Idle.

    Возвращает:
        (pinned_text, active_text)

    Pinned addon'ы:
        - постоянный контекст;
        - не используют TTL.

    Active addon'ы:
        - временный контекст;
        - используют TTL.

    Если один и тот же addon одновременно pinned
    и active, он добавляется только как pinned.
    """

    pinned_addons = get_pinned_addons(chat_id)
    active_addons = get_active_addons(chat_id)

    pinned_files = {
        addon.get("name")
        for addon in pinned_addons
        if addon.get("name")
    }

    # Не дублируем pinned addon в active.
    active_addons = [
        addon
        for addon in active_addons
        if addon.get("name") not in pinned_files
    ]

    pinned_parts = []

    for addon in pinned_addons:
        content = addon.get("content", "")

        if not content:
            continue

        name = addon.get("name", "unknown")

        pinned_parts.append(
            f"--- {name} ---\n"
            f"{content}"
        )

    active_parts = []

    for addon in active_addons:
        content = addon.get("content", "")

        if not content:
            continue

        name = addon.get("name", "unknown")

        active_parts.append(
            f"--- {name} ---\n"
            f"{content}"
        )

    return (
        "\n\n".join(pinned_parts),
        "\n\n".join(active_parts),
    )


def build_idle_context(chat_id: int) -> tuple[str, str, str, str]:
    """
    Возвращает полный контекст Idle:

        LTM
        STM
        pinned addons
        active addons
    """

    ltm = load_long_memory(chat_id)
    stm = load_memory(chat_id)

    pinned_text, active_text = build_idle_addons_context(
        chat_id
    )

    if not ltm:
        ltm = "(LTM пока пуста)"

    if not stm:
        stm_text = "(STM пуста)"
    else:
        stm_text = format_stm_for_idle(stm)

    if not pinned_text:
        pinned_text = "(Pinned addons отсутствуют)"

    if not active_text:
        active_text = "(Active addons отсутствуют)"

    return (
        ltm,
        stm_text,
        pinned_text,
        active_text,
    )


# -------------------------------------------------
# Agent Loop heartbeat
# -------------------------------------------------

async def run_idle(chat_id: int, bot) -> bool:
    """
    Будит Agent Core по heartbeat-событию.

    Idle больше не генерирует собственную реплику напрямую.
    Он только создаёт IDLE_TRIGGERED, после чего Agent Core
    самостоятельно решает, использовать ли tools, написать ли
    пользователю или ничего не делать.
    """

    if not is_idle_enabled_for_chat(chat_id):
        return False

    # Если другой Agent Loop уже выполняется в этом чате,
    # heartbeat не ставим в очередь: это именно heartbeat,
    # а не обязательная задача.
    from core.agent import (
        handle_agent_event,
        is_agent_busy,
    )

    if is_agent_busy(chat_id):
        print(
            f"[IDLE] Chat {chat_id}: "
            f"Agent Loop already running -> SKIP"
        )
        return False

    async def send_agent_message(
            chat_id,
            text,
            recipient_type=None,
            recipient_user_id=None,
            recipient_name=None,
    ):
        """
        Канал отправки Agent Core для Idle.

        Импорт Telegram-бота сюда не нужен: callback получает
        готовый bot из run_idle().
        """

        outgoing_text = text

        if (
                recipient_type == "user"
                and recipient_user_id is not None
        ):
            from html import escape

            mention_name = escape(
                recipient_name or "пользователь"
            )

            outgoing_text = (
                f'<a href="tg://user?id={recipient_user_id}">'
                f"{mention_name}</a>, {escape(text)}"
            )

        message = await bot.send_message(
            chat_id=chat_id,
            text=outgoing_text,
            parse_mode=(
                "HTML"
                if outgoing_text != text
                else None
            ),
        )

        print(
            "[IDLE] Agent Core message sent: "
            f"{message.message_id}"
        )

        # Самостоятельное сообщение считается Idle-речью:
        # после него начинается новый cooldown.
        register_idle_speech(chat_id)

        return {
            "message_id": message.message_id,
        }

    event = {
        "type": "IDLE_TRIGGERED",
        "data": {
            "chat_id": chat_id,
            "reason": "heartbeat",
        },
    }

    response = await handle_agent_event(
        event,
        send_message_callback=send_agent_message,
    )

    print(
        f"[IDLE] Chat {chat_id}: "
        f"Agent response: {response}"
    )

    return bool(
        response
        and response.get("action") == "send_message"
    )


# -------------------------------------------------
# Планирование Idle-задачи
# -------------------------------------------------

_idle_tasks: dict[int, asyncio.Task] = {}


def schedule_idle(chat_id: int, bot):
    """
    Запускает один heartbeat Agent Loop в фоне.

    Для одного чата одновременно может существовать
    только одна heartbeat-задача.
    """

    if not is_idle_enabled_for_chat(chat_id):
        return

    existing_task = _idle_tasks.get(chat_id)

    if existing_task is not None and not existing_task.done():
        print(
            f"[IDLE] Task already running "
            f"for chat {chat_id}"
        )
        return

    task = asyncio.create_task(
        run_idle(chat_id, bot)
    )

    _idle_tasks[chat_id] = task

    def cleanup(completed_task):
        _idle_tasks.pop(chat_id, None)

        try:
            completed_task.result()
        except Exception as e:
            print(
                f"[IDLE] Background task error "
                f"for chat {chat_id}: {e}"
            )

    task.add_done_callback(cleanup)


# -------------------------------------------------
# Timer heartbeat
# -------------------------------------------------

_timer_task: asyncio.Task | None = None


async def idle_timer_loop(bot):
    """
    Периодический heartbeat для чатов из IDLE_TIMER_CHATS.

    Таймер только будит Agent Core. Решение о действиях
    принимает сам Agent Loop.
    """

    from config import (
        IDLE_TIMER_CHATS,
        IDLE_TIMER_INTERVAL,
    )

    print(
        "[IDLE TIMER] Started. "
        f"interval={IDLE_TIMER_INTERVAL}s, "
        f"chats={IDLE_TIMER_CHATS}"
    )

    while True:
        try:
            await asyncio.sleep(
                max(1, IDLE_TIMER_INTERVAL)
            )

            for chat_id in IDLE_TIMER_CHATS:
                if not is_idle_enabled_for_chat(chat_id):
                    continue

                print(
                    f"[IDLE TIMER] Triggering chat {chat_id}"
                )

                schedule_idle(
                    chat_id,
                    bot,
                )

        except asyncio.CancelledError:
            print("[IDLE TIMER] Cancelled.")
            raise

        except Exception as e:
            print(
                f"[IDLE TIMER] Loop error: {e}"
            )

