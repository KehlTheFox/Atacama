
# core/bot.py

import re
import asyncio
from html import escape

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from core.memory import add_message
from core.chat_users import register_chat_user
from core.agent import (
    generate_response,
    handle_agent_event,
    download_telegram_media,
    process_media_to_text,
)
from core.long_memory import (
    register_message_for_ltm,
    should_update_long_memory,
    schedule_long_memory_update,
    delete_long_memory,
)
from core.idle import (
    register_message_for_idle,
    schedule_idle,
    idle_timer_loop,
)
from core.task_scheduler import (
    task_scheduler_loop,
)
from config import (
    TELEGRAM_TOKEN,
    WHITELIST_CHATS,
    BOT_NAMES,
    AGENT_NAME,
)
from help.command_model_check import (
    get_models_list,
    load_model,
    unload_all_models,
    _unload_all_active_models_sync,
)




# -------------------------------------------------
# Проверка: сообщение обращено к боту?
# -------------------------------------------------

def is_bot_trigger(message_text: str) -> bool:
    if not message_text:
        return False

    text = message_text.strip().lower()

    for name in BOT_NAMES:
        pattern = rf"^{re.escape(name)}(?:[\s\.,:!?]|$)"

        if re.match(pattern, text):
            return True

    return False


# -------------------------------------------------
# Проверка: это ответ на сообщение бота?
# -------------------------------------------------

async def is_reply_to_bot(update: Update) -> bool:
    message = update.message

    if not message or not message.reply_to_message:
        return False

    reply_user = message.reply_to_message.from_user

    return reply_user.is_bot if reply_user else False


# -------------------------------------------------
# Проверка администратора
# -------------------------------------------------

async def is_chat_admin(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    """
    Проверяет, является ли отправитель сообщения
    администратором текущего чата.
    """

    chat_id = update.effective_chat.id
    user_id = update.effective_user.id

    try:
        admins = await context.bot.get_chat_administrators(chat_id)

        return any(
            admin.user.id == user_id
            for admin in admins
        )

    except Exception:
        return False


# -------------------------------------------------
# Команда /info
# -------------------------------------------------

async def info_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.message

    if not message:
        return

    chat = message.chat

    info_text = (
        f"Название: {chat.title}\n"
        f"ID чата: {chat.id}\n"
        f"Тип: {chat.type}"
    )

    await message.reply_text(info_text)


# -------------------------------------------------
# Команда /clear
# -------------------------------------------------

async def clear_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat_id = update.effective_chat.id

    # Проверяем, является ли пользователь администратором
    is_admin = await is_chat_admin(update, context)

    if not is_admin:
        await update.message.reply_text(
            "❌ У вас нет прав для очистки памяти."
        )
        return

    # Очищаем ТОЛЬКО краткосрочную память.
    from core.memory import delete_memory

    delete_memory(chat_id)

    await update.message.reply_text(
        "✅ Память чата очищена."
    )


# -------------------------------------------------
# Команда /clear_ltm
# -------------------------------------------------

async def clear_ltm_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat_id = update.effective_chat.id

    # Проверяем, является ли пользователь администратором
    is_admin = await is_chat_admin(update, context)

    if not is_admin:
        await update.message.reply_text(
            "❌ У вас нет прав для очистки долговременной памяти."
        )
        return

    # Очищаем ТОЛЬКО долговременную память.
    # STM при этом не затрагивается.
    delete_long_memory(chat_id)

    await update.message.reply_text(
        "✅ Долговременная память чата очищена."
    )


# -------------------------------------------------
# Команда /models
# -------------------------------------------------

async def models_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.message
    if not message:
        return

    # Проверяем, является ли пользователь администратором
    is_admin = await is_chat_admin(update, context)
    if not is_admin:
        await message.reply_text("❌ У вас нет прав для загрузки моделей.")
        return

    # Отправляем сообщение, что список моделей загружается
    status_msg = await message.reply_text("⏳ Получаю список моделей...")

    # Получаем отформатированный список моделей из model_check
    models_text = await get_models_list()

    # Изменяем сообщение на готовый результат с поддержкой HTML-разметки
    await status_msg.edit_text(
        models_text,
        parse_mode="HTML"
    )


# -------------------------------------------------
# Команда /unload
# -------------------------------------------------
async def unload_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.message
    if not message:
        return

    is_admin = await is_chat_admin(update, context)
    if not is_admin:
        await message.reply_text("❌ У вас нет прав для выгрузки моделей.")
        return

    result_text = await unload_all_models()
    await message.reply_text(result_text, parse_mode="HTML")


# -------------------------------------------------
# Команда /load
# -------------------------------------------------

# -------------------------------------------------
# Команда /load
# -------------------------------------------------
async def load_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.message
    if not message:
        return

    is_admin = await is_chat_admin(update, context)
    if not is_admin:
        await message.reply_text("❌ У вас нет прав для загрузки моделей.")
        return

    # Дефолтные модели и алиасы
    DEFAULT_GEMMA_KEY = "google/gemma-4-26b-a4b-qat"
    DEFAULT_BGE_KEY = "text-embedding-bge-m3"
    MODEL_ALIASES = {
        "gemma": DEFAULT_GEMMA_KEY,
        "bge": DEFAULT_BGE_KEY,
    }

    # -------------------------------------------------
    # Сценарий 1: /load БЕЗ аргументов
    # Выгружаем всё вручную, затем загружаем Gemma + BGE
    # -------------------------------------------------
    if not context.args:
        status_msg = await message.reply_text(
            "⏳ Выгружаю все модели и загружаю <b>Gemma</b> + <b>BGE</b>...",
            parse_mode="HTML",
        )

        # 1. Явно выгружаем все активные модели
        await asyncio.to_thread(_unload_all_active_models_sync)

        # 2. Загружаем Gemma
        gemma_result = await load_model(DEFAULT_GEMMA_KEY, force_unload=False)
        # 3. Загружаем BGE
        bge_result = await load_model(DEFAULT_BGE_KEY, force_unload=False)

        # Формируем итоговый ответ
        combined = (
            "✅ Все модели успешно выгружены.\n\n"
            f"{gemma_result}\n\n"
            f"{bge_result}"
        )
        await status_msg.edit_text(combined, parse_mode="HTML")
        return

    # -------------------------------------------------
    # Сценарий 2: /load <alias> или /load <key>
    # Точечная загрузка БЕЗ выгрузки других моделей
    # -------------------------------------------------
    requested_model = context.args[0].strip()
    model_key = MODEL_ALIASES.get(requested_model.lower(), requested_model)

    status_msg = await message.reply_text(
        f"⏳ Начинаю загрузку модели <code>{model_key}</code>...\n"
        f"<i>Это может занять некоторое время.</i>",
        parse_mode="HTML",
    )

    # force_unload=False гарантирует, что остальные модели останутся в памяти
    result_text = await load_model(model_key, force_unload=False)
    await status_msg.edit_text(result_text, parse_mode="HTML")


# -------------------------------------------------
# Команда /help
# -------------------------------------------------
async def help_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.message
    if not message:
        return

    help_text = (
        "🤖 <b>Доступные команды:</b>\n\n"
        "<code>/info</code> — Информация о текущем чате, получение chat-ID\n"
        "<code>/clear</code> 👾 — Очистить краткосрочную память\n"
        "<code>/clear_ltm</code> 👾— Очистить долговременную память\n"
        "<code>/models</code> 👾— Список загруженных моделей \n"
        "<code>/unload</code> 👾— Выгрузить все модели \n"
        "<code>/load N</code> 👾— Загрузить модель N ( N = gemma, bge). Без аргументов: пакетная загрузка по дефолту.\n\n"
    )

    await message.reply_text(help_text, parse_mode="HTML")


# -------------------------------------------------
# Главный обработчик сообщений
# -------------------------------------------------

async def message_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    message = update.message

    if not message:
        return

    # -------------------------------------------------
    # Проверяем whitelist
    # -------------------------------------------------

    chat_id = message.chat_id

    print(f"[DEBUG] Message from chat: {chat_id}")

    if chat_id not in WHITELIST_CHATS:
        print("[DEBUG] Chat not in whitelist")
        return

    if message.from_user:
        register_chat_user(
            chat_id,
            message.from_user.id,
            message.from_user.full_name,
            message.from_user.username,
        )

    # -------------------------------------------------
    # Извлекаем текст и подписи
    # -------------------------------------------------

    text = message.text or ""
    caption = message.caption or ""

    combined_text = (
        f"{caption}\n{text}".strip()
        if caption
        else text
    )

    # -------------------------------------------------
    # Обработка медиа
    # -------------------------------------------------

    media_type = None
    media_base64 = None
    file_name = ""

    if message.photo:
        media_type = "image"
        file_id = message.photo[-1].file_id

        # У фото нет file_name,
        # поэтому оставляем пустую строку
        file_name = ""

        media_base64 = await download_telegram_media(
            context.bot,
            file_id,
            media_type,
        )

    elif message.voice:
        media_type = "voice"
        file_id = message.voice.file_id
        file_name = getattr(message.voice, "file_name", "") or ""

        media_base64 = await download_telegram_media(
            context.bot,
            file_id,
            media_type,
        )

    elif message.audio:
        media_type = "audio"
        file_id = message.audio.file_id
        file_name = message.audio.file_name or ""

        media_base64 = await download_telegram_media(
            context.bot,
            file_id,
            media_type,
        )

    # -------------------------------------------------
    # Если есть медиа, обрабатываем его в текст
    # -------------------------------------------------

    if media_base64:
        print(
            f"[DEBUG] Media detected: "
            f"{media_type}, "
            f"size: {len(media_base64)} chars"
        )

        media_text = await process_media_to_text(
            media_type,
            media_base64,
            file_name,
        )

        # Объединяем описание медиа
        # с исходным текстом
        combined_text = (
            f"{media_text}\n{combined_text}".strip()
            if combined_text
            else media_text
        )

        print(
            f"[DEBUG] Combined text length: "
            f"{len(combined_text)}"
        )

    else:
        print(
            f"[DEBUG] No media or download failed. "
            f"Media type: {media_type}"
        )

    # -------------------------------------------------
    # Проверяем, обращено ли сообщение к боту.
    # Lorebook загружается Agent Core автоматически;
    # ручной активации справочников больше нет.
    # -------------------------------------------------

    triggered = is_bot_trigger(combined_text)
    replied = await is_reply_to_bot(update)

    # -------------------------------------------------
    # Сохраняем сообщение в STM
    # -------------------------------------------------

    add_message(
        chat_id=chat_id,
        user_name=message.from_user.full_name,
        text=combined_text,
        message_id=message.message_id,
        role="user",
        reply_to_message_id=(
            message.reply_to_message.message_id
            if message.reply_to_message
            else None
        ),
    )

    # -------------------------------------------------
    # Регистрируем сообщение в счётчике LTM.
    #
    # Само сообщение уже находится в STM.
    # Здесь мы только увеличиваем количество
    # сообщений после последнего обновления LTM.
    # -------------------------------------------------

    register_message_for_ltm(chat_id)

    print(
        f"[DEBUG] Final message text: "
        f"{combined_text[:100]}..."
    )

    # -------------------------------------------------
    # Если это не обращение к боту —
    # проверяем Idle.
    #
    # В Idle попадают только обычные человеческие
    # сообщения, которые не обращены к Атаке.
    #
    # Важно:
    # register_message_for_idle() также увеличивает
    # cooldown после самостоятельной реплики Агента.
    # -------------------------------------------------

    if not triggered and not replied:

        if register_message_for_idle(chat_id):
            print(
                f"[IDLE] Check threshold reached "
                f"for chat {chat_id}"
            )

            # Idle запускается в фоне.
            #
            # Основной обработчик Telegram не ждёт
            # Stage 1 / Stage 2.
            schedule_idle(
                chat_id,
                context.bot,
            )

        return

    # -------------------------------------------------
    # Генерация обычного ответа Агента
    # -------------------------------------------------

    try:
        bot_message = await message.reply_text("⏳")

        async def update_agent_status(
                status: str,
                tool_names=None,
        ):
            if status == "tools":
                try:
                    if tool_names:
                        tools_text = ", ".join(
                            tool_names
                        )

                        status_text = (
                            "⚙️ использует инструменты "
                            f"для ответа: {tools_text} ⚙️"
                        )

                    else:
                        status_text = (
                            "⚙️ использует инструменты "
                            "для ответа ⚙️"
                        )

                    await bot_message.edit_text(
                        status_text
                    )

                except Exception as status_error:
                    print(
                        f"[BOT] Status edit error: "
                        f"{status_error}"
                    )

        async def send_agent_message_callback(
                chat_id,
                text,
                recipient_type=None,
                recipient_user_id=None,
                recipient_name=None,
        ):
            return await send_agent_message(
                context.bot,
                chat_id,
                text,
                recipient_type=recipient_type,
                recipient_user_id=recipient_user_id,
                recipient_name=recipient_name,
            )

        tool_context = {
            "chat_id": chat_id,
            "creator_id": (
                message.from_user.id
                if message.from_user
                else 0
            ),
            "creator_name": (
                message.from_user.full_name
                if message.from_user
                else "Неизвестный пользователь"
            ),
            "send_message_callback":
                send_agent_message_callback,
        }

        full_response = await generate_response(
            chat_id,
            combined_text,
            current_message_id=message.message_id,
            status_callback=update_agent_status,
            tool_context=tool_context,
        )

        await bot_message.edit_text(
            full_response
        )

    except Exception as e:
        print(
            f"[BOT] Generation error: {e}"
        )

        full_response = (
            "Ошибка при генерации ответа."
        )

    # -------------------------------------------------
    # Сохраняем ответ бота в STM
    # -------------------------------------------------

    add_message(
        chat_id=chat_id,
        user_name=AGENT_NAME,
        text=full_response,
        message_id=bot_message.message_id,
        role="assistant",
        reply_to_message_id=message.message_id,
    )

    # -------------------------------------------------
    # Регистрируем ответ бота для LTM
    # -------------------------------------------------

    register_message_for_ltm(chat_id)

    # -------------------------------------------------
    # Проверяем, пора ли обновлять LTM
    # -------------------------------------------------

    if should_update_long_memory(chat_id):
        print(
            f"[LTM] Update threshold reached "
            f"for chat {chat_id}"
        )

        schedule_long_memory_update(chat_id)



# -------------------------------------------------
# Единый канал исходящих сообщений Agent Core
# -------------------------------------------------

async def send_agent_message(
        bot,
        chat_id,
        text,
        recipient_type=None,
        recipient_user_id=None,
        recipient_name=None,
):
    """
    Единый канал отправки сообщений,
    инициированных Agent Core.

    После успешной отправки в Telegram
    сообщение автоматически сохраняется:
        - в STM;
        - в счётчик LTM;
        - при необходимости запускает обновление LTM.

    Это единая точка для:
        - TASK_TRIGGERED;
        - IDLE_TRIGGERED;
        - будущих SYSTEM_EVENT;
        - других автономных действий Agent Core.
    """

    if not text or not text.strip():
        raise ValueError(
            "Agent Core message cannot be empty."
        )

    message_text = text.strip()

    print(
        "[BOT] Sending Agent Core message "
        f"to chat {chat_id}"
    )

    # -------------------------------------------------
    # Формируем отображаемый текст Telegram.
    #
    # Если сообщение адресное, Telegram получает
    # кликабельное упоминание пользователя.
    #
    # В STM сохраняем обычный человеческий текст,
    # без HTML-разметки.
    # -------------------------------------------------

    outgoing_text = message_text

    if (
        recipient_type == "user"
        and recipient_user_id is not None
    ):
        mention_name = escape(
            recipient_name or "пользователь"
        )

        outgoing_text = (
            f'<a href="tg://user?id={recipient_user_id}">'
            f"{mention_name}</a>, "
            f"{escape(message_text)}"
        )

    # -------------------------------------------------
    # Сначала реально отправляем сообщение.
    # -------------------------------------------------

    sent_message = await bot.send_message(
        chat_id=chat_id,
        text=outgoing_text,
        parse_mode=(
            "HTML"
            if outgoing_text != message_text
            else None
        ),
    )

    print(
        "[BOT] Agent Core message sent: "
        f"{sent_message.message_id}"
    )

    # -------------------------------------------------
    # Только после успешной отправки —
    # сохраняем сообщение в STM.
    # -------------------------------------------------

    add_message(
        chat_id=chat_id,
        user_name=AGENT_NAME,
        text=message_text,
        message_id=sent_message.message_id,
        role="assistant",
        reply_to_message_id=None,
    )

    print(
        "[MEMORY] Agent Core message saved to STM: "
        f"{sent_message.message_id}"
    )

    # -------------------------------------------------
    # Регистрируем сообщение для LTM.
    # -------------------------------------------------

    register_message_for_ltm(chat_id)

    # -------------------------------------------------
    # При необходимости планируем обновление LTM.
    # -------------------------------------------------

    if should_update_long_memory(chat_id):
        print(
            "[LTM] Update threshold reached "
            f"for chat {chat_id}"
        )

        schedule_long_memory_update(chat_id)

    return {
        "message_id": sent_message.message_id,
    }


# -------------------------------------------------
# Обработка срабатывания задачи
# -------------------------------------------------

async def handle_task_triggered(
        task,
        bot,
):
    """
    Передаёт сработавшую задачу в Agent Core
    как внутреннее событие.
    """

    print(
        "[TASK TRIGGERED] "
        f"{task.get('id')}"
    )

    print(
        "[TASK TRIGGERED] "
        f"Chat: {task.get('chat_id')}"
    )

    print(
        "[TASK TRIGGERED] "
        f"Title: {task.get('title')}"
    )

    event = {
        "type": "TASK_TRIGGERED",
        "task": task,
    }

    response = await handle_agent_event(
        event,
        send_message_callback=(
            lambda **kwargs: send_agent_message(
                bot,
                **kwargs,
            )
        ),
    )

    print(
        "[TASK TRIGGERED] "
        f"Agent response: {response}"
    )


# -------------------------------------------------
# Запуск фоновых задач
# -------------------------------------------------

async def post_init(application):
    """
    Запускает фоновые задачи после инициализации
    Telegram Application.
    """

    async def on_task_triggered(task):
        await handle_task_triggered(
            task,
            application.bot,
        )

    asyncio.create_task(
        task_scheduler_loop(
            WHITELIST_CHATS,
            on_task_triggered,
        )
    )

    print(
        "[TASK SCHEDULER] "
        "Background task created."
    )

    asyncio.create_task(
        idle_timer_loop(
            application.bot,
        )
    )

    print(
        "[IDLE TIMER] "
        "Background task created."
    )




# -------------------------------------------------
# Запуск бота
# -------------------------------------------------

def run_bot():
    app = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(
        CommandHandler(
            "info",
            info_command,
        )
    )

    app.add_handler(
        CommandHandler(
            "clear",
            clear_command,
        )
    )

    app.add_handler(
        CommandHandler(
            "clear_ltm",
            clear_ltm_command,
        )
    )

    app.add_handler(
        CommandHandler(
            "models",
            models_command,
        )
    )

    app.add_handler(
        CommandHandler(
            "unload",
            unload_command,
        )
    )


    app.add_handler(
        CommandHandler(
            "load",
            load_command,
        )
    )

    app.add_handler(
        CommandHandler(
            "help",
            help_command,
        )
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT
            | filters.PHOTO
            | filters.VOICE
            | filters.AUDIO,
            message_handler,
        )
    )

    print("[Atacama] Bot started")

    app.run_polling()
