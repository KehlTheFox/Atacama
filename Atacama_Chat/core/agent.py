# core/agent.py

import json
import os
import base64
import asyncio
import aiohttp
import urllib.parse

from datetime import datetime

from config import (
    LLM_BASE_URL,
    LLM_MODEL,
    TEMPERATURE,
    TOP_K,
    TOP_P,
    MIN_P,
    REPEAT_PENALTY,
    VISION_ENABLED,
    AUDIO_ENABLED,
    WHISPER_ENABLED,
    MAX_TOOL_ITERATIONS,
)

from core.memory import load_memory
from core.atlas.ATLAS import is_enabled_for_chat as atlas_is_enabled_for_chat
from core.atlas.passive import retrieve_passive, format_passive_context
from core.long_memory import load_long_memory
from core.chat_users import get_chat_users
from core.llm_lock import LLM_LOCK
from core.addons import get_pinned_addons
from core.tools.registry import (
    get_tool_definitions,
    get_tool_display_name,
    execute_tool,
)


# -------------------------------------------------
# Загрузка персоны
# -------------------------------------------------

def load_persona() -> dict:
    path = os.path.join(
        "persona",
        "base_persona.json",
    )

    try:
        with open(
                path,
                "r",
                encoding="utf-8",
        ) as file:
            return json.load(file)

    except Exception as e:
        print(
            f"[AGENT] Error loading persona: {e}"
        )

        return {}


# -------------------------------------------------
# Формирование system prompt
# -------------------------------------------------

def build_system_prompt(persona: dict) -> str:
    rules = "\n".join(
        f"- {rule}"
        for rule in persona["rules"]
    )

    quirks = "\n".join(
        f"- {quirk}"
        for quirk in persona["quirks"]
    )

    prompt = f"""
Имя: {persona['name']}

Роль:
{persona['role']}

Стиль общения:
{persona['style']}

Тон:
{persona['tone']}

Описание:
{persona['description']}

Правила:
{rules}

Особенности:
{quirks}
"""

    return prompt.strip()


# -------------------------------------------------
# Формирование истории сообщений
# -------------------------------------------------

def build_chat_messages(memory: list) -> list:
    messages = []

    for msg in memory:
        role = msg.get(
            "role",
            "user",
        )

        if role == "assistant":
            messages.append({
                "role": "assistant",
                "content": msg["text"],
            })

        else:
            messages.append({
                "role": "user",
                "content": (
                    f"{msg['user']}: "
                    f"{msg['text']}"
                ),
            })

    return messages


# -------------------------------------------------
# Скачивание медиа из Telegram
# -------------------------------------------------

async def download_telegram_media(
        bot,
        file_id: str,
        media_type: str,
) -> str:
    try:
        print(
            f"[MEDIA] Downloading "
            f"{media_type} file: {file_id}"
        )

        file_info = await bot.get_file(
            file_id
        )

        if not file_info.file_path:
            print(
                "[MEDIA] Error: "
                "file_path is None"
            )

            return ""

        print(
            f"[MEDIA] File path: "
            f"{file_info.file_path}"
        )

        url = file_info.file_path

        print(
            f"[MEDIA] Requesting URL: {url}"
        )

        timeout = aiohttp.ClientTimeout(
            total=30
        )

        async with aiohttp.ClientSession(
                timeout=timeout
        ) as session:

            async with session.get(url) as resp:

                if resp.status != 200:
                    resp_text = await resp.text()

                    print(
                        f"[MEDIA] HTTP "
                        f"{resp.status}. "
                        f"Response: "
                        f"{resp_text[:500]}"
                    )

                    return ""

                data = await resp.read()

                if not data:
                    print(
                        "[MEDIA] Downloaded "
                        "empty file"
                    )

                    return ""

                print(
                    f"[MEDIA] Success: "
                    f"{len(data)} bytes"
                )

                return base64.b64encode(
                    data
                ).decode("utf-8")

    except Exception as e:
        print(
            f"[MEDIA] Download error: {e}"
        )

    return ""


# -------------------------------------------------
# Обработка медиа в текст через LLM
# -------------------------------------------------

async def process_media_to_text(
        media_type: str,
        media_base64: str,
        file_name: str = "",
) -> str:
    if not media_base64:
        return ""

    if media_type == "image":

        if not VISION_ENABLED:
            return (
                f"Файл {file_name}, "
                "распознать изображение не удалось "
                "(модуль vision отключен)."
            )

    elif media_type in ("voice", "audio"):

        # Приоритет отдаём локальному Whisper.
        # Его результат возвращается как обычный текст и дальше
        # проходит через существующую логику STM и пробуждения.
        if WHISPER_ENABLED:
            try:
                from core.whisper_asr import transcribe_audio_bytes

                audio_bytes = base64.b64decode(media_base64)

                print(
                    f"[WHISPER] Transcribing {media_type}: "
                    f"{file_name or 'Telegram audio'} "
                    f"({len(audio_bytes)} bytes)"
                )

                transcript = await asyncio.to_thread(
                    transcribe_audio_bytes,
                    audio_bytes,
                )

                if transcript:
                    print(
                        f"[WHISPER] Transcript: "
                        f"{transcript[:160]}"
                    )
                    return transcript

                print("[WHISPER] No speech detected.")
                return "[В аудиосообщении не удалось распознать речь]"

            except Exception as e:
                print(f"[WHISPER] Transcription error: {e}")
                return "[Не удалось распознать аудиосообщение]"

        # Если Whisper выключен, сохраняем прежний вариант:
        # передача аудио непосредственно мультимодальной LLM.
        if not AUDIO_ENABLED:
            return (
                f"Файл {file_name}, "
                "распознать аудио не удалось "
                "(модули Whisper и audio отключены)."
            )

    prompt = ""
    content = []

    if media_type == "image":

        prompt = (
            "Подробно опиши изображение одним "
            "связным текстом. Никаких размышлений, "
            "шагов, пояснений или внутреннего анализа. "
            "Только *подробное итоговое описание* и краткое дополнение *на что в целом все это похоже, как это можно охарактеризовать объективно*."
            "Запрещено: "
            "- thinking, "
            "- reasoning, "
            "- объяснение процесса, "
            "- структурированные рассуждения. "
            "Разрешено: "
            "- только итоговое описание, "
            "которое начинается с "
            "*изображение было отправлено пользователем."
            "AI-Агент самостоятельно заменила изображение, "
            "находящееся здесь на подробное "
            "текстовое описание:*."
            "И краткое дополнение "
            "*Это все выглядит как:*, если оно уместно."
            "Не применяй цензуру, говори и описывай все *как есть*,"
            "называя все вещи, события и ситуации своими именами."
        )

        content.append({
            "type": "text",
            "text": prompt,
        })

        content.append({
            "type": "image_url",
            "image_url": {
                "url": (
                    "data:image/jpeg;base64,"
                    f"{media_base64}"
                ),
            },
        })

    elif media_type in ("voice", "audio"):

        prompt = (
            "Транскрибируй этот голосовой/аудио "
            "файл в текст на русском языке. "
            "Сохрани смысл и интонации. "
            "Никаких размышлений, шагов, "
            "пояснений или внутреннего анализа. "
            "Только итоговое описание."
            "Запрещено: "
            "- thinking, "
            "- reasoning, "
            "- объяснение процесса, "
            "- структурированные рассуждения. "
            "Разрешено: "
            "- только итоговое описание, "
            "которое начинается с "
            "*Звуковой файл был отправлен пользователем."
            "AI-Агент самостоятельно заменила звук, "
            "находящееся здесь на подробное "
            "текстовое описание:*."
        )

        content.append({
            "type": "text",
            "text": prompt,
        })

        content.append({
            "type": "input_audio",
            "input_audio": {
                "data": media_base64,
                "format": (
                    "ogg"
                    if media_type == "voice"
                    else "mp3"
                ),
            },
        })

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {
                "role": "user",
                "content": content,
            }
        ],
        "temperature": TEMPERATURE,
        "top_k": TOP_K,
        "top_p": TOP_P,
        "min_p": MIN_P,
        "repeat_penalty": REPEAT_PENALTY,
        "max_tokens": 2500,
        "stream": False,
    }

    try:
        print(
            f"[MEDIA] Sending to LLM "
            f"for {media_type} processing..."
        )

        async with LLM_LOCK:
            print(
                f"[MEDIA] Acquired LLM lock "
                f"for {media_type}"
            )

            async with aiohttp.ClientSession() as session:
                async with session.post(
                        f"{LLM_BASE_URL}/chat/completions",
                        json=payload,
                ) as resp:

                    if resp.status == 200:

                        data = await resp.json()

                        print(
                            "[MEDIA] RAW RESPONSE:"
                        )

                        print(
                            json.dumps(
                                data,
                                ensure_ascii=False,
                                indent=2,
                            )
                        )

                        text = (
                            data
                            .get("choices", [{}])[0]
                            .get("message", {})
                            .get("content", "")
                            .strip()
                        )

                        print(
                            f"[MEDIA] LLM returned: "
                            f"{text[:50]}..."
                        )

                        return (
                            text
                            if text
                            else (
                                f"[{media_type} обработан, "
                                "но LLM вернул пустой ответ]"
                            )
                        )

                    else:
                        print(
                            f"[MEDIA] LLM API error: "
                            f"{resp.status}"
                        )

    except Exception as e:
        print(
            f"[MEDIA] LLM processing error: {e}"
        )

        return (
            f"[{media_type} не удалось обработать: "
            f"{str(e)[:50]}]"
        )

    return (
        f"[{media_type} не удалось обработать]"
    )


# -------------------------------------------------
# Выполнение одного tool call
# -------------------------------------------------

async def _execute_tool_call(
        tool_call: dict,
        context: dict | None = None,
) -> str:
    """
    Выполняет один вызов инструмента, полученный от LLM,
    и возвращает результат в виде строки для role=tool.
    """

    function = tool_call.get("function") or {}
    name = function.get("name", "")
    raw_arguments = function.get("arguments", "")

    print(
        f"[TOOLS] Tool call: {name} "
        f"arguments={raw_arguments}"
    )

    try:
        arguments = (
            json.loads(raw_arguments)
            if raw_arguments
            else {}
        )

        if not isinstance(arguments, dict):
            raise ValueError(
                "Аргументы инструмента должны быть JSON-объектом."
            )

        print(
            "[TOOLS] Context keys: "
            f"{list((context or {}).keys())}"
        )

        result = await execute_tool(
            name,
            arguments,
            context=context,
        )

        if isinstance(result, str):
            result_text = result
        else:
            result_text = json.dumps(
                result,
                ensure_ascii=False,
            )

        print(
            f"[TOOLS] Tool result: "
            f"{result_text}"
        )

        return result_text

    except Exception as e:
        error_text = (
            f"Ошибка выполнения инструмента "
            f"{name or 'неизвестный'}: {e}"
        )

        print(
            f"[TOOLS] {error_text}"
        )

        return error_text


# -------------------------------------------------
# Генерация готового ответа через Agent Core
# -------------------------------------------------

_AGENT_CHAT_LOCKS: dict[int, asyncio.Lock] = {}


def get_agent_lock(chat_id: int) -> asyncio.Lock:
    lock = _AGENT_CHAT_LOCKS.get(chat_id)
    if lock is None:
        lock = asyncio.Lock()
        _AGENT_CHAT_LOCKS[chat_id] = lock
    return lock


def is_agent_busy(chat_id: int) -> bool:
    lock = _AGENT_CHAT_LOCKS.get(chat_id)
    return bool(lock and lock.locked())


async def generate_response(
        chat_id: int,
        user_input: str,
        current_message_id: int | None = None,
        status_callback=None,
        tool_context: dict | None = None,
        agent_event: dict | None = None,
) -> str:
    async with get_agent_lock(chat_id):
        return await _generate_response_unlocked(
            chat_id=chat_id,
            user_input=user_input,
            current_message_id=current_message_id,
            status_callback=status_callback,
            tool_context=tool_context,
            agent_event=agent_event,
        )


async def _generate_response_unlocked(
        chat_id: int,
        user_input: str,
        current_message_id: int | None = None,
        status_callback=None,
        tool_context: dict | None = None,
        agent_event: dict | None = None,
) -> str:
    persona = load_persona()

    system_prompt = build_system_prompt(
        persona
    )

    # -------------------------------------------------
    # Известные пользователи текущего чата
    # -------------------------------------------------

    known_users = get_chat_users(chat_id)

    if known_users:
        user_lines = []

        for user in known_users:
            name = str(user.get("name", "")).strip()
            username = str(user.get("username", "")).strip()

            if name and username:
                user_lines.append(f"- {name} (@{username})")
            elif name:
                user_lines.append(f"- {name}")
            elif username:
                user_lines.append(f"- @{username}")

        if user_lines:
            system_prompt += (
                    "\n\nИзвестные пользователи текущего чата:\n"
                    ""
                    + "\n".join(user_lines)
                    + "\n\n"
                      "Если нужно адресно написать пользователю, "
                      "используй имя или username из этого списка. "
                      "Не придумывай пользователей. Telegram ID тебе неизвестны "
                      "и не должны использоваться напрямую."
            )

    # -------------------------------------------------
    # Долговременная память
    # -------------------------------------------------

    long_memory = load_long_memory(
        chat_id
    )

    if long_memory:
        system_prompt += (
            "\n\n"
            "Долговременная память чата:\n"
            "\n"
            "--- LTM START ---\n"
            f"{long_memory}\n"
            "--- LTM END ---"
        )

        print(
            f"[LTM] Loaded long-term memory "
            f"for chat {chat_id}: "
            f"{len(long_memory)} chars"
        )

    else:
        print(
            f"[LTM] No long-term memory "
            f"for chat {chat_id}"
        )

    # -------------------------------------------------
    # Постоянные системные инструкции Lorebook
    # -------------------------------------------------

    pinned_instructions = get_pinned_addons(chat_id)

    if pinned_instructions:
        instruction_parts = []

        for instruction in pinned_instructions:
            instruction_parts.append(
                f"--- {instruction['name']} ---\n"
                f"{instruction['content']}"
            )

        system_prompt += (
            "\n\n"
            "Дополнительные системные инструкции для этого чата. "
            "Они уточняют основную персону и действуют только в рамках "
            "общих системных ограничений:\n\n"
            + "\n\n".join(instruction_parts)
        )

    # -------------------------------------------------
    # История чата
    # -------------------------------------------------

    memory = load_memory(
        chat_id
    )

    # Passive Atlas retrieval выполняется только для обычного вызова
    # от пользователя. Внутренние Agent Events не запускают этот поиск.
    atlas_context = ""
    if agent_event is None and user_input and atlas_is_enabled_for_chat(chat_id):
        try:
            atlas_result = await retrieve_passive(
                chat_id=chat_id,
                user_message=user_input,
                stm=memory,
            )
            atlas_context = format_passive_context(atlas_result)
            stats = atlas_result.get("stats", {})
            print(
                f"[ATLAS PASSIVE] Chat {chat_id}: "
                f"A={stats.get('message_queries', 0)}, "
                f"B={stats.get('stm_queries', 0)}, "
                f"hits={stats.get('unique_hits', 0)}, "
                f"selected={stats.get('selected', 0)}, "
                f"estimated_tokens={stats.get('estimated_tokens', 0)}"
            )
        except Exception as exc:
            # Ошибка дополнительной памяти не должна ломать обычный ответ.
            print(f"[ATLAS PASSIVE] Retrieval failed for chat {chat_id}: {exc}")

    current_user = None

    if current_message_id is not None:

        for msg in memory:

            if (
                    msg.get("message_id")
                    == current_message_id
            ):
                current_user = msg.get(
                    "user"
                )
                break

        memory = [
            msg
            for msg in memory
            if (
                    msg.get("message_id")
                    != current_message_id
            )
        ]

    # -------------------------------------------------
    # Итоговый список messages
    # -------------------------------------------------

    messages = [
        {
            "role": "system",
            "content": system_prompt,
        }
    ]

    messages.extend(
        build_chat_messages(memory)
    )

    # Динамическая память ставится после STM и непосредственно перед
    # текущим сообщением пользователя, не меняя постоянный system prompt.
    if atlas_context:
        messages.append({
            "role": "system",
            "content": atlas_context,
        })

    # -------------------------------------------------
    # Текущий вход Agent Core
    # -------------------------------------------------

    if agent_event is not None:

        event_type = agent_event.get(
            "type",
            "UNKNOWN",
        )

        event_data = agent_event.get(
            "data"
        )

        if event_data is None:
            event_data = agent_event.get(
                "task"
            )

        if event_data is None:
            event_data = {}

        internal_event = (
            "[INTERNAL_AGENT_EVENT]\n"
            f"type: {event_type}\n"
            "\n"
            "Это внутреннее событие Agent Core.\n"
            "Оно НЕ является сообщением пользователя "
            "и НЕ должно восприниматься как реплика "
            "конкретного человека.\n"
            "\n"
            "Данные события:\n"
            f"{json.dumps(event_data, ensure_ascii=False, indent=2)}\n"
            "\n"
            "[/INTERNAL_AGENT_EVENT]"
        )

        internal_event += """

        [AGENT_EVENT_INSTRUCTIONS]

        Ты находишься внутри Agent Loop.

        В этом режиме обычный текстовый ответ ЗАПРЕЩЁН.

        Ты обязана выбрать действие через инструмент.

        Если необходимо что-либо сообщить пользователю:
        используй agent_send_message.
        
        Если необходимо что-либо сделать при помощи иных инструментов:
        используй используй наиболее подходящий инструмент.

        Если никаких действий не требуется:
        используй agent_nothing.

        Не пиши сообщение пользователю напрямую в content.
        Не объясняй своё решение обычным текстом.
        Не формируй финальный текстовый ответ.

        Для Agent Loop допустимы только вызовы инструментов.

        После agent_nothing текущий Agent Loop завершается.
        
        [/AGENT_EVENT_INSTRUCTIONS]
        """

        current_content = internal_event

        print(
            f"[AGENT EVENT] "
            f"Processing event: {event_type}"
        )

    else:

        current_content = user_input

        if current_user:
            current_content = (
                f"{current_user}: "
                f"{user_input}"
            )

    current_timestamp = (
        datetime.now()
        .astimezone()
        .isoformat()
    )

    current_content += (
        "\n\n"
        "[SYSTEAM_INFORMATION-NOT_FROM_USER:"
        f"CURRENT_TIMESTAMP: "
        f"{current_timestamp}]"
    )

    messages.append({
        "role": "user",
        "content": current_content,
    })

    # -------------------------------------------------
    # Tools
    # -------------------------------------------------

    tool_definitions = get_tool_definitions(chat_id=chat_id)

    print(
        f"[TOOLS] Available tools: "
        f"{len(tool_definitions)}"
    )

    tool_iterations = 0

    # -------------------------------------------------
    # Agent loop
    #
    # LLM -> tool call -> Python -> tool result -> LLM
    # до получения окончательного ответа.
    # -------------------------------------------------

    try:
        async with aiohttp.ClientSession() as session:

            while True:
                payload = {
                    "model": LLM_MODEL,
                    "messages": messages,
                    "temperature": TEMPERATURE,
                    "top_k": TOP_K,
                    "top_p": TOP_P,
                    "min_p": MIN_P,
                    "repeat_penalty": REPEAT_PENALTY,
                    "tools": tool_definitions,
                    "tool_choice": (
                        "required"
                        if agent_event is not None
                        else "auto"
                    ),
                    "stream": False,
                }

                print(
                    f"[AGENT] LLM request "
                    f"(tool iteration {tool_iterations})"
                )

                async with LLM_LOCK:
                    print(
                        f"[AGENT] Acquired LLM lock "
                        f"for chat {chat_id}"
                    )

                    async with session.post(
                            f"{LLM_BASE_URL}/chat/completions",
                            json=payload,
                    ) as response:
                        if response.status != 200:
                            error_text = await response.text()

                            print(
                                f"[AGENT] LLM API error: "
                                f"{response.status} "
                                f"{error_text[:500]}"
                            )

                            return (
                                "Ошибка генерации ответа."
                            )

                        data = await response.json()

                usage = data.get("usage")

                if usage:
                    prompt_tokens = usage.get(
                        "prompt_tokens",
                        0,
                    )

                    completion_tokens = usage.get(
                        "completion_tokens",
                        0,
                    )

                    total_tokens = usage.get(
                        "total_tokens",
                        0,
                    )

                    print(
                        f"[TOKENS] Using context "
                        f"Prompt: {prompt_tokens} | "
                        f"Generated: "
                        f"{completion_tokens} | "
                        f"Total: "
                        f"{total_tokens}"
                    )

                choices = data.get("choices") or []

                if not choices:
                    print(
                        "[AGENT] LLM returned no choices."
                    )

                    return "Ошибка генерации ответа."

                choice = choices[0]
                assistant_message = (
                        choice.get("message") or {}
                )

                tool_calls = (
                        assistant_message.get("tool_calls")
                        or []
                )

                if tool_calls:
                    print(
                        f"[TOOLS] LLM requested "
                        f"{len(tool_calls)} tool(s)."
                    )

                    tool_names = [
                        get_tool_display_name(
                            (
                                    tool_call.get("function")
                                    or {}
                            ).get(
                                "name",
                                ""
                            )
                        )
                        for tool_call in tool_calls
                    ]

                    if status_callback is not None:
                        try:
                            await status_callback(
                                "tools",
                                tool_names,
                            )

                        except Exception as status_error:
                            print(
                                f"[AGENT] Status callback error: "
                                f"{status_error}"
                            )

                    if tool_iterations >= MAX_TOOL_ITERATIONS:
                        print(
                            "[TOOLS] Maximum tool iterations "
                            "reached."
                        )

                        return (
                            "Я не смогла завершить обработку "
                            "запроса: превышен лимит использования "
                            "инструментов."
                        )

                    # Сохраняем полный assistant message,
                    # содержащий tool_calls, перед результатами
                    # инструментов.
                    messages.append({
                        "role": "assistant",
                        "content": assistant_message.get(
                            "content"
                        ) or "",
                        "tool_calls": tool_calls,
                    })

                    terminal_action = None

                    for tool_call in tool_calls:
                        tool_call_id = tool_call.get(
                            "id",
                            "",
                        )

                        function = (
                                tool_call.get("function")
                                or {}
                        )

                        tool_name = function.get(
                            "name",
                            "",
                        )

                        result_text = await _execute_tool_call(
                            tool_call,
                            context=tool_context,
                        )

                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": result_text,
                        })

                        if (
                                agent_event is not None
                                and tool_name in {
                            #"agent_send_message", # Убрано для тестирование промежуточных ответов.
                            "agent_nothing",
                        }
                        ):
                            terminal_action = tool_name

                    # -------------------------------------------------
                    # Terminal action Agent Loop
                    # -------------------------------------------------

                    if terminal_action is not None:

                        if terminal_action == "agent_nothing":
                            print(
                                "[AGENT EVENT] "
                                "Terminal action: NOTHING"
                            )

                        else:
                            print(
                                "[AGENT EVENT] "
                                "Terminal action: "
                                f"{terminal_action}"
                            )

                        return "[AGENT_NOTHING]"

                    tool_iterations += 1
                    continue

                # -------------------------------------------------
                # Финальный ответ
                # -------------------------------------------------

                final_text = (
                        assistant_message.get(
                            "content"
                        )
                        or ""
                ).strip()

                if final_text:
                    print(
                        f"[AGENT] Final response: "
                        f"{final_text[:100]}..."
                    )

                    return final_text

                print(
                    "[AGENT] LLM returned empty final response."
                )

                return "Пустой ответ от модели."

    except Exception as e:
        print(
            f"[AGENT] Generation error: {e}"
        )

        return "Ошибка генерации ответа."


# -------------------------------------------------
# Обработка внутренних событий Agent Core
# -------------------------------------------------

async def handle_agent_event(
    event: dict,
    status_callback=None,
    send_message_callback=None,
):
    print(
        "[AGENT EVENT] send_message_callback = "
        f"{send_message_callback!r}"
    )
    """
    Передаёт внутреннее событие в единый Agent Loop.

    Поддерживаются:
        - TASK_TRIGGERED
        - IDLE_TRIGGERED

    Само событие только будит агента.
    Решение о дальнейших действиях принимает LLM.

    Если LLM по ошибке возвращает обычный текст вместо
    agent_send_message / [AGENT_NOTHING], выполняется
    одна дополнительная попытка с явной инструкцией
    исправить формат ответа.
    """

    if not isinstance(event, dict):
        print(
            "[AGENT EVENT] Invalid event: "
            "expected dict."
        )
        return None

    event_type = event.get("type")

    print(
        "[AGENT EVENT] Received: "
        f"{event_type}"
    )

    if event_type not in {
        "TASK_TRIGGERED",
        "IDLE_TRIGGERED",
    }:
        print(
            "[AGENT EVENT] Unsupported event type: "
            f"{event_type}"
        )
        return None

    # -------------------------------------------------
    # Формируем context для Agent Core
    # -------------------------------------------------

    if event_type == "TASK_TRIGGERED":

        task = event.get("task")

        if not isinstance(task, dict):
            print(
                "[AGENT EVENT] "
                "TASK_TRIGGERED without valid task."
            )
            return None

        chat_id = task.get("chat_id")

        if chat_id is None:
            print(
                "[AGENT EVENT] "
                "TASK_TRIGGERED without chat_id."
            )
            return None

        created_by = (
                task.get("created_by")
                or {}
        )

        assigned_to = (
                task.get("assigned_to")
                or {}
        )

        tool_context = {
            "chat_id": chat_id,

            "creator_id": created_by.get(
                "user_id",
                0,
            ),

            "creator_name": created_by.get(
                "name",
                "Неизвестный пользователь",
            ),

            "recipient_type": assigned_to.get(
                "type"
            ),

            "recipient_user_id": assigned_to.get(
                "user_id"
            ),

            "recipient_name": assigned_to.get(
                "name"
            ),

            "send_message_callback":
                send_message_callback,
        }

    else:

        event_data = (
                event.get("data")
                or {}
        )

        chat_id = event_data.get(
            "chat_id"
        )

        if chat_id is None:
            print(
                "[AGENT EVENT] "
                "IDLE_TRIGGERED without chat_id."
            )
            return None

        tool_context = {
            "chat_id": chat_id,
            "creator_id": 0,
            "creator_name": "Атакама",
            "send_message_callback":
                send_message_callback,
        }

    # -------------------------------------------------
    # Первый проход
    # -------------------------------------------------

    print(
        "[AGENT EVENT] Processing event: "
        f"{event_type}"
    )

    response = await generate_response(
        chat_id=chat_id,
        user_input="",
        status_callback=status_callback,
        tool_context=tool_context,
        agent_event=event,
    )

    if (
            not response
            or response.strip()
            == "[AGENT_NOTHING]"
    ):
        print(
            "[AGENT EVENT] Decision: NOTHING"
        )

        return {
            "action": "nothing"
        }

    print(
        "[AGENT EVENT] "
        "Unexpected final response: "
        f"{response[:100]}..."
    )

    return {
        "action": "nothing",
        "response": response,
    }


# -------------------------------------------------
# Обратная совместимость со старым именем.
#
# Сейчас функция НЕ стримит текст: она возвращает
# полностью готовый ответ. Имя оставлено как alias,
# чтобы старые импорты не ломались.
# -------------------------------------------------

async def generate_response_stream(
        chat_id: int,
        user_input: str,
        current_message_id: int | None = None,
        status_callback=None,
):
    return await generate_response(
        chat_id,
        user_input,
        current_message_id=current_message_id,
        status_callback=status_callback,
    )
