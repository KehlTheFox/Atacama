
# config.py
import os

from TOKEN import BOT_TOKEN

# -------------------------------------------------
# Токен Telegram бота
# -------------------------------------------------
TELEGRAM_TOKEN = BOT_TOKEN



# -------------------------------------------------
# Белый список
# -------------------------------------------------
WHITELIST_CHATS = [ # Массив из ID чатов, в которых доступна активность ИИ-агента.
    <chat_id>,
    <chat_id>
]


# -------------------------------------------------
# Пути
# -------------------------------------------------
DATA_PATH = "data"
CHATS_PATH = os.path.join(DATA_PATH, "chats")
ADDS_PATH = os.path.join(DATA_PATH, "adds")
LIST_FILE = os.path.join(ADDS_PATH, "list.json")

ADDONS_PATH = "adds"
ADDONS_DATA_PATH = os.path.join(ADDONS_PATH, "data")
ADDONS_LIST_PATH = os.path.join(ADDONS_PATH, "list.json")

MEDIA_PATH = os.path.join(DATA_PATH, "media")
os.makedirs(MEDIA_PATH, exist_ok=True)


# -------------------------------------------------
# Настройки LLM
# -------------------------------------------------
LLM_BASE_URL = "http://localhost:1234/v1"
LLM_MODEL = "local-model"

### Семплеры генерации ядра 
# Параметры семплеров указаны для Gemma 4 26B A3. Для других LLM необходимо использовать другие параметры.
TEMPERATURE = 0.75
TOP_K = 62
TOP_P = 0.8
MIN_P = 0.05
REPEAT_PENALTY = 1.1

### Мультимодальность модуля ядра
VISION_ENABLED = 0 # Отправлять изображения непосредственно в LLM для их обработки.
AUDIO_ENABLED = 0 # Отправлять звуковые файлы непосредственно в LLM для их обработки.

# Локальное распознавание голосовых и аудиосообщений через faster-whisper.
# При включённом Whisper аудио сначала преобразуется в обычный текст.
WHISPER_ENABLED = True
WHISPER_MODEL = "small"
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE_TYPE = "int8_float32"
WHISPER_CPU_THREADS = 6
WHISPER_LANGUAGE = "ru"
WHISPER_BEAM_SIZE = 5


# -------------------------------------------------
# Настройки памяти
# -------------------------------------------------
# Short-Term Memory
MAX_MEMORY_MESSAGES = 40 # Максимум сообщений, удерживаемых в краткосрочной памяти.

# Long-Term Memory
LTM_ENABLED = True # Включение или отключение долгосрочной памяти. ГЛОБАЛЬНЫЙ переключатель модуля LTM.

LTM_CHAT_IDS = [ # Массив чатов, для которых доступна LTM.
    <chat_id>,
    <chat_id>,
]

LTM_UPDATE_INTERVAL = 40 # Интервал обновления LTM. Каждые Х сообщений.
LTM_LENGHT = 325 # Целевая длина LTM в словах. Фактическое значение в промте = "LTM_LENGHT +- 25"


# -------------------------------------------------
# ATLAS — долгосрочная структурированная память
# -------------------------------------------------
# Глобальный переключатель.
ATLAS_ENABLED = True

# Даже при ATLAS_ENABLED=True доступ разрешён только этим чатам.
# По умолчанию список пуст — Atlas закрыт для всех.
ATLAS_CHAT_IDS = [
    <chat_id>,
    <chat_id>,
]

ATLAS_DATA_PATH = os.path.join(DATA_PATH, "atlas")

# Atlas Compiler / LM Studio embeddings

ATLAS_EMBEDDINGS_ENABLED = True
ATLAS_EMBEDDING_MODEL = "text-embedding-bge-m3@q8_0" # Точный model id, который LM Studio (или иное) показывает в API.
ATLAS_EMBEDDING_BASE_URL = LLM_BASE_URL
ATLAS_EMBEDDING_TIMEOUT = 180
ATLAS_EMBEDDING_BATCH_SIZE = 16
ATLAS_EMBEDDING_INDEX_PATH = os.path.join(ATLAS_DATA_PATH, "index")

# Atlas Passive Retrieval. Лимиты и пороги — стартовые значения для калибровки.
ATLAS_PASSIVE_MESSAGE_TOP_K = 5          # A: сколько воспоминаний искать по крайнему сообщению в чате.
ATLAS_PASSIVE_STM_TOP_K = 1              # B: сколько искать на каждый БЛОК_STM; 0 отключает B.
ATLAS_PASSIVE_STM_BLOCK_CHARS = 3000     # Максимальный размер БЛОКА_STM в символах. Вся STM разбивается на STM_BLOCK_CHARS.
ATLAS_PASSIVE_MESSAGE_MIN_SCORE = 0.70   # Порог схожести для А выдачи Атласа.
ATLAS_PASSIVE_STM_MIN_SCORE = 0.70       # Порог схожести для B выдачи Атласа.
ATLAS_PASSIVE_MAX_RESULTS = 8            # Общий лимит воспоминаний после объединения A и B.
ATLAS_PASSIVE_TOKEN_BUDGET = 4000        # Приблизительный бюджет в символах; оценка: 1 токен ~= 4 символа.

# Atlas Compiler: размер текста измеряется в символах, не токенах.
ATLAS_SINGLE_REQUEST_CHARS = 5000             # Размер текста для запоминания "за один раз". Если тескта больше - разбиваем на части.
ATLAS_DOCUMENT_PART_CHARS = 2500              # Размер каждой части текста для запоминания, если превышен размер SINGLE_REQUEST_CHARS.
ATLAS_COMPILER_MAX_RETRIES = 2                # Количество повторных попыток создания чанка памяти при неудачной генерации.
ATLAS_COMPILER_MAX_OUTPUT_TOKENS = 10_000     # Budget исходящих символов при создании чанков памяти. Защита от Bad loop.
ATLAS_COMPILER_TEMPERATURE = 0.1              #
ATLAS_COMPILER_TIMEOUT = 600                  #
ATLAS_COMPILER_SCRATCHPAD_MAX_CHARS = 5_000   # Максимальный размер "записки" в символах. "Записка" - информация, передаваемая внутри компиллера между итерациями его работы при создании чанков памяти.


# -------------------------------------------------
# IDLE MODE
# -------------------------------------------------
# Пробуждение агента по таймеру или количеству сообщений в чате. 
# После пробуждения агент самостоятельно решает свои дальнейшие действия - написать в чат, воспользоваться инструментов или ничего не делать и опять "заснуть".
IDLE_ENABLED = True

# Heartbeat по количеству человеческих сообщений. Пробуждение каждые IDLE_MESSAGE_INTERVAL
IDLE_MESSAGE_CHATS = [
    <chat_id>,
    <chat_id>,
]

# Heartbeat по таймеру. Пробуждение каждые IDLE_TIMER_INTERVAL, независимо от IDLE_MESSAGE_INTERVAL
IDLE_TIMER_CHATS = [
    <chat_id>,
    <chat_id>,
]

IDLE_MESSAGE_INTERVAL = 5         # После скольких человеческих сообщений будить Agent Core.

IDLE_MIN_MESSAGES_AFTER_SPEAK = 6 # Минимальное количество человеческих сообщений после самостоятельного сообщения Атакамы, прежде чем message-heartbeat сможет сработать снова.

IDLE_TIMER_INTERVAL = 1800        # Интервал timer-heartbeat в секундах.


# -------------------------------------------------
# Tools
# -------------------------------------------------

TOOLS_ENABLED = {
    ###- Калькулятор -###
    "calculator": True, # Калькулятор

    ###- Веб браузер -###
    "web_search": False, # Поиск в интернете. MWP
    "web_open": False, # Открытие веб-страниц, переход по ссылкам. MWP

    ###- Календарь задач -###
    "create_task": True, # Создать задачу
    "list_tasks": True, # Посмотреть список задач
    "complete_task": True, # Завершить задачу
    "delete_task": True, # Удалить задачу

    ###- Atlas — долговременная память -###
    "atlas_remember": True, # Сохранение воспоминаний через Atlas Compiler

    ###- Инициация диалога, агент пишет первым -###
    "agent_send_message": True, # Отправка сообщения конкретному пользователю из Agent_loop
    "agent_nothing": True, # Безопасный выход из Agent_loop. Действие "Ничего не делать"
}
MAX_TOOL_ITERATIONS = 10

# -------------------------------------------------
# Варианты имени Агента
# -------------------------------------------------
# BOT_NAMES и AGENT_NAME должны коррелировать между собой, иначе произойдет распад квази-личности Агента.
BOT_NAMES = [ #Варианты имени ИИ-агента для вызова в телеграмм-чате через телеграмм-бота.
    "атакама",
    "атакам",
    "Атакама",
    "Атакам",
    "atacama",
    "Atacama",
    "atakama",
    "Atacama",
    "ата",
    "Ата"
]
AGENT_NAME = "Атакама" # Имя ИИ-агента, используемое в промтах.
