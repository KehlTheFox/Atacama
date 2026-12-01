# core/tools/registry.py

import inspect
from core.chat_users import find_chat_user

from .calculator import calculate
from .web_browser import (
    web_search,
    web_open,
)
from .web_sources import (
    format_sources_for_tool,
)
from .tasks import (
    create_task,
    list_tasks,
    complete_task,
    delete_task,
)
from config import TOOLS_ENABLED
from core.atlas.ATLAS import is_enabled_for_chat as atlas_is_enabled_for_chat
from core.atlas.compiler import atlas_remember as compile_atlas_remember

# -------------------------------------------------
# Описание web search
# -------------------------------------------------

WEB_SEARCH_DESCRIPTION = (
    "Используй этот инструмент, когда нужна "
    "информация из интернета.\n\n"

    "Ты самостоятельно выбираешь подходящий "
    "доверенный источник и самостоятельно "
    "формируешь полный URL страницы поиска "
    "или релевантной страницы этого источника.\n\n"

    f"{format_sources_for_tool()}\n\n"

    "Сначала отдавай предпочтение доверенным "
    "источникам из списка выше.\n"

    "После получения страницы используй "
    "web_open для открытия конкретных страниц "
    "и ссылок, найденных на сайте.\n\n"

    "Не нужно просить Python выбрать источник "
    "за тебя. Решение о том, какой источник "
    "использовать и какие страницы открывать, "
    "принимаешь ты."
)


# -------------------------------------------------
# Отправка сообщения Agent Core
# -------------------------------------------------

async def agent_send_message(
        text: str,
        chat_id: int,
        recipient: str,
        send_message_callback=None,
):
    """
    Отправляет сообщение из Agent Core
    в Telegram-чат.

    Получатель разрешается по имени из списка пользователей чата.
    """

    if not text or not text.strip():
        raise ValueError(
            "Текст сообщения не может быть пустым."
        )

    if chat_id is None:
        raise ValueError(
            "Не указан chat_id."
        )

    user = find_chat_user(chat_id, recipient)
    if user is None:
        raise ValueError(
            f"Пользователь «{recipient}» не найден или имя неоднозначно."
        )
    recipient_user_id = user["user_id"]
    recipient_name = user.get("name", recipient)

    if send_message_callback is None:
        raise ValueError(
            "Не настроен канал отправки сообщений."
        )

    message_text = text.strip()

    print(
        "[AGENT SEND MESSAGE] "
        f"chat_id={chat_id}, "
        f"recipient_name={recipient_name}"
    )

    print(
        "[AGENT SEND MESSAGE] "
        f"text={message_text}"
    )

    result = await send_message_callback(
        chat_id=chat_id,
        text=message_text,
        recipient_type="user",
        recipient_user_id=recipient_user_id,
        recipient_name=recipient_name,
    )

    return {
        "status": "ok",
        "chat_id": chat_id,
        "recipient_type": "user",
        "recipient_name": recipient_name,
        "text": message_text,
        "telegram_result": result,
    }



# -------------------------------------------------
# Agent Core: сознательно ничего не делать
# -------------------------------------------------

async def agent_nothing():
    """
    Завершает Agent Loop без каких-либо действий.

    Это настоящий tool call, а не текстовый маркер.
    Используется, когда Agent Core решил, что
    проснувшемуся агенту сейчас ничего делать не нужно.
    """

    print(
        "[AGENT NOTHING] "
        "Agent decided to do nothing."
    )

    return {
        "status": "nothing",
    }


# -------------------------------------------------
# Atlas: явное сохранение воспоминания
# -------------------------------------------------

async def atlas_remember(
        text: str,
        chat_id: int,
):
    """Передаёт выбранный Gemma текст существующему Atlas Compiler."""
    if not isinstance(text, str) or not text.strip():
        return {
            "status": "error",
            "json_committed": False,
            "error": "Текст воспоминания пуст или имеет неверный формат.",
        }

    try:
        result = await compile_atlas_remember(
            chat_id=chat_id,
            content=text.strip(),
        )
    except Exception as exc:
        print(f"[ATLAS REMEMBER] Compiler failed for chat {chat_id}: {exc}")
        return {
            "status": "error",
            "json_committed": False,
            "error": str(exc),
        }

    json_committed = bool(result.get("json_committed"))
    index_result = result.get("index") or {}
    index_updated = bool(index_result.get("updated"))
    index_error = result.get("index_error")
    created = result.get("memories") or []
    created_count = int(result.get("created_count", len(created)) or 0)
    duplicate_count = int(result.get("skipped_exact_duplicates", 0) or 0)

    if not json_committed:
        status = "error"
    elif index_error or not index_updated:
        status = "partial_success"
    elif created_count == 0:
        status = "no_new_memories"
    else:
        status = "success"

    return {
        "status": status,
        "json_committed": json_committed,
        "index_updated": index_updated,
        "created_count": created_count,
        "extracted_count": int(result.get("extracted_count", 0) or 0),
        "skipped_exact_duplicates": duplicate_count,
        "indexed_count": index_result.get("indexed"),
        "created_memories": [
            {
                "id": item.get("id"),
                "type": item.get("type"),
                "summary": item.get("summary", ""),
            }
            for item in created
            if isinstance(item, dict)
        ],
        "index_error": index_error,
    }


# -------------------------------------------------
# Реестр инструментов
# -------------------------------------------------

TOOLS = {
    "calculator": {
        "function": calculate,
        "display_name": "калькулятор",
        "description": (
            "Выполняет математические вычисления. "
            "Используй этот инструмент для точного "
            "вычисления математических выражений."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": (
                        "Математическое выражение, "
                        "например \"25 * 17\" "
                        "или \"(100 + 50) / 3\"."
                    ),
                }
            },
            "required": [
                "expression"
            ],
        },
    },

    "web_search": {
        "function": web_search,
        "display_name": "поиск в интернете",
        "description": WEB_SEARCH_DESCRIPTION,
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": (
                        "Полный HTTP или HTTPS URL "
                        "страницы поиска или "
                        "релевантной страницы "
                        "доверенного источника."
                    ),
                }
            },
            "required": [
                "url"
            ],
        },
    },

    "web_open": {
        "function": web_open,
        "display_name": "открытие страницы",
        "description": (
            "Открывает конкретную веб-страницу "
            "или ссылку через локальный браузер "
            "и возвращает её текст и ссылки.\n\n"

            "Используй URL, полученный из web_search "
            "или найденный среди ссылок уже "
            "открытой доверенной страницы.\n\n"

            "Открывай только доверенные источники."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": (
                        "Полный HTTP или HTTPS URL "
                        "страницы."
                    ),
                }
            },
            "required": [
                "url"
            ],
        },
    },

    "create_task": {
        "function": create_task,
        "display_name": "создание задачи",
        "description": (
            "Создаёт задачу и сохраняет её в системе задач. "
            "Используй этот инструмент, когда пользователь "
            "просит напомнить, сделать что-то позже, "
            "или когда ИИ-Агенту нужно запланировать "
            "собственное действие.\n\n"

            "assigned_to='current_user' означает "
            "пользователя, который сейчас разговаривает "
            "с ИИ-Агентом.\n"

            "assigned_to='atacama' означает саму Атаку.\n\n"

            "Не придумывай Telegram ID пользователей "
            "или чата: эти данные добавляются системой "
            "автоматически.\n\n"
            
            "Повторение необязательно. Если пользователь просит регулярную задачу, "
            "укажи repeat_every и repeat_unit, а remind_at задай как время первого срабатывания. "
            "Поддерживаются минуты, часы, дни и недели."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": (
                        "Краткое название задачи."
                    ),
                },
                "instruction": {
                    "type": "string",
                    "description": (
                        "Подробная инструкция, что "
                        "нужно сделать при срабатывании "
                        "задачи."
                    ),
                },
                "assigned_to": {
                    "type": "string",
                    "enum": [
                        "current_user",
                        "atacama",
                    ],
                    "description": (
                        "Кому принадлежит задача."
                    ),
                },
                "remind_at": {
                    "type": "string",
                    "description": (
                        "Время напоминания, если оно "
                        "было указано пользователем. "
                        "Пока сохраняется как строка."
                        "Указывай как точное время, никаких *через Х минут*"
                    ),
                },
                "repeat_every": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Каждые N единиц времени; указывай вместе с repeat_unit только для повторяющейся задачи.",
                },
                "repeat_unit": {
                    "type": "string",
                    "enum": ["minutes", "hours", "days", "weeks"],
                    "description": "Единица периода повторения.",
                },
            },
            "required": [
                "title",
            ],
        },
    },

    "list_tasks": {
        "function": list_tasks,
        "display_name": "просмотр списка задач",
        "description": (
            "Показывает задачи текущего пользователя "
            "и задачи ИИ-Агента в текущем чате. "
            "Для повторяющихся задач также показывает период и число срабатываний."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": [
                        "active",
                        "completed",
                        "all",
                    ],
                    "description": (
                        "Какие задачи показать."
                    ),
                },
            },
            "required": [],
        },
    },

    "complete_task": {
        "function": complete_task,
        "display_name": "завершение задачи",
        "description": (
            "Помечает существующую задачу "
            "текущего пользователя или ИИ-Агента "
            "как выполненную."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": (
                        "ID задачи."
                    ),
                },
            },
            "required": [
                "task_id",
            ],
        },
    },

    "delete_task": {
        "function": delete_task,
        "display_name": "удаление задачи",
        "description": (
            "Удаляет существующую задачу "
            "текущего пользователя или ИИ-Агента."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "task_id": {
                    "type": "string",
                    "description": (
                        "ID задачи."
                    ),
                },
            },
            "required": [
                "task_id",
            ],
        },
    },

    "atlas_remember": {
        "function": atlas_remember,
        "display_name": "сохранение воспоминания в Atlas",
        "description": (
            "Сохраняет выбранную тобой информацию из текущего контекста беседы "
            "в долговременную память Atlas через существующий Compiler.\n\n"
            "Используй инструмент, когда пользователь ЯВНО просит что-либо запомнить, "
            "сохранить в памяти или не забывать. Не сохраняй факты автоматически "
            "только потому, что они кажутся интересными.\n\n"
            "Ты видишь контекст беседы самостоятельно. Выдели из него только "
            "информацию, которую действительно нужно запомнить, и передай её "
            "самостоятельным связным текстом в аргументе text. Не передавай всю STM, "
            "историю диалога или нерелевантные детали. Сохраняй важные имена, числа, "
            "даты, оговорки и причинно-следственные связи; не додумывай отсутствующие факты.\n\n"
            "Compiler сам определит количество и границы чанков, создаст записи "
            "и обновит векторный индекс. Не пытайся сегментировать текст самостоятельно.\n\n"
            "После получения результата самостоятельно реши, что делать дальше. "
            "Статус success означает, что JSON сохранён и индекс обновлён. "
            "partial_success означает, что JSON сохранён, но индекс не обновлён "
            "или возникла ошибка индексации. no_new_memories означает, что новых "
            "записей не создано (например, информация уже существует). error означает, "
            "что сохранение не состоялось. Не утверждай, что информация сохранена, "
            "если результат этого не подтверждает."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": (
                        "Только выбранное содержание воспоминания в самостоятельной "
                        "формулировке. Не вся история беседы."
                    ),
                },
            },
            "required": ["text"],
        },
    },

    "agent_send_message": {
        "function": agent_send_message,
        "display_name": "отправка сообщения",
        "description": (
            "Отправляет сообщение конкретному пользователю чата через Agent Core.\n\n"

            "Используй этот инструмент, если внутреннее "
            "событие требует сообщить что-либо "
            "конкретному пользователю.\n\n"
            
            "Так-же используй этот инструмент, если необходимо"
            "предоставить промежуточный результат пользователю"
            "между использованиями других инструментов, до полного окончания Agent_loop.\n\n"

            "Укажи имя или username получателя так, как он известен в чате. "
            "Telegram ID и chat_id не указывай: система разрешает имя в пользователя."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": (
                        "Текст сообщения, которое нужно "
                        "отправить получателю."
                    ),
                },
                "recipient": {
                    "type": "string",
                    "description": "Имя или username получателя из списка пользователей текущего чата.",
                },
            },
            "required": [
                "text",
                "recipient",
            ],
        },
    },

    "agent_nothing": {
        "function": agent_nothing,
        "display_name": "ничего не делать",
        "description": (
            "Завершает текущий Agent Loop без каких-либо "
            "действий и без отправки сообщения пользователю. "
            "Используй этот инструмент, если после оценки "
            "события никаких действий сейчас не требуется."
        ),
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },

    },

}


# -------------------------------------------------
# Получение инструмента
# -------------------------------------------------

def get_tool(name: str):
    return TOOLS.get(name)


# -------------------------------------------------
# Формирование OpenAI-compatible tool definitions
# -------------------------------------------------

def get_tool_definitions(chat_id: int | None = None):
    definitions = []

    for name, tool in TOOLS.items():

        if not TOOLS_ENABLED.get(name, False):
            continue

        # Atlas-инструменты не должны попадать в prompt чатов,
        # которым Atlas не разрешён конфигурацией.
        if name == "atlas_remember":
            if chat_id is None or not atlas_is_enabled_for_chat(chat_id):
                continue

        definitions.append({
            "type": "function",
            "function": {
                "name": name,
                "description": tool["description"],
                "parameters": tool["parameters"],
            },
        })

    return definitions


# -------------------------------------------------
# Отображаемое имя инструмента
# -------------------------------------------------

def get_tool_display_name(
        name: str,
) -> str:
    tool = get_tool(name)

    if tool is None:
        return name

    return tool.get(
        "display_name",
        name,
    )


# -------------------------------------------------
# Выполнение инструмента
# -------------------------------------------------

async def execute_tool(
        name: str,
        arguments: dict,
        context: dict | None = None,
):
    tool = get_tool(name)

    if tool is None:
        raise ValueError(
            f"Неизвестный инструмент: {name}"
        )

    if not TOOLS_ENABLED.get(
            name,
            False,
    ):
        raise ValueError(
            f"Инструмент отключён: {name}"
        )

    function = tool["function"]

    context = context or {}

    signature = inspect.signature(
        function
    )

    injected_arguments = {}

    for parameter_name in signature.parameters:
        if parameter_name in arguments:
            continue

        if parameter_name in context:
            injected_arguments[
                parameter_name
            ] = context[parameter_name]

    print(
        "[TOOLS] Injected arguments: "
        f"{list(injected_arguments.keys())}"
    )

    result = function(
        **arguments,
        **injected_arguments,
    )

    if inspect.isawaitable(result):
        result = await result

    return result
