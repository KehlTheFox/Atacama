[Readme in English]

# Atacama

**An experimental personal AI agent.**

Atacama is an open-source personal AI research and experimentation project focused on exploring the technologies and concepts behind modern AI systems.

Built around a locally hosted Large Language Model (LLM), Atacama combines conversational interaction, persistent memory, tool usage and autonomous agent behavior.

The project serves as a practical environment for studying and experimenting with:

- Large Language Models and their APIs
- AI agent architectures and agent loops
- Short-term and long-term memory systems
- Semantic search and vector embeddings
- Tool calling and external integrations
- Autonomous behavior and event-driven execution
- Context management and persona design

Atacama is not intended to be a universal AI framework. It is an evolving personal project developed through experimentation, implementation and continuous learning.

---

## Philosophy

Atacama is first and foremost a personal research and experimentation project.

Its primary purpose is to explore and better understand the technologies and concepts behind modern AI systems, including Large Language Models, AI agents, memory architectures, tool integration and autonomous behavior.

Rather than relying solely on theoretical study, Atacama serves as a practical environment for experimentation, implementation and learning.

The project evolves through continuous exploration, testing and refinement.

---

## Features

### Conversational Agent

- Telegram-based conversational interface.
- Integration with a locally hosted LLM through an OpenAI-compatible API.
- Configurable agent persona and system instructions.
- Context-aware conversation handling.
- Support for agent-initiated messages.

### Memory System

Atacama uses several complementary memory mechanisms.

**Short-Term Memory (STM)**
- Stores recent conversation messages.
- Maintains a configurable conversation context window.
- Provides recent interaction history to the agent.

**Long-Term Memory (LTM)**
- Periodically summarizes conversation history.
- Uses the LLM to maintain a compact representation of relevant information.
- Keeps long-term context separate from the recent message history.

**ATLAS — Structured Long-Term Memory**

ATLAS is an additional memory subsystem designed to store and retrieve structured memories.

Its current implementation includes:

- Structured memory records.
- Memory categorization and status management.
- JSON-based canonical storage.
- Derived vector indexes.
- Semantic retrieval using embeddings.
- Passive memory retrieval based on the current message and conversation history.
- Memory compilation from text through an LLM.

ATLAS is designed as a separate subsystem rather than a replacement for STM or LTM.

### Agent Core

The Agent Core handles the agent's reasoning and interaction loop.

It provides:

- LLM interaction.
- Tool calling and execution.
- Multi-step tool-use cycles.
- Internal event handling.
- Agent-initiated actions.
- Configurable limits on tool iterations (Agent-loop).

### Autonomous Behavior

Atacama includes mechanisms that allow the agent to act without waiting for a direct user message.

**Idle Mode**
- Periodic heartbeat events.
- Checks based on conversation activity or a timer.
- Allows the Agent Core to decide whether to take action or remain inactive.

**Task Scheduler**
- Background task monitoring.
- Scheduled and recurring tasks.
- Task-triggered Agent Core events.

### Tools

The agent has access to a configurable tool system.

Available tool integrations include:

- Calculator.
- Task creation and management.
- Web search and page opening.
- ATLAS memory storage.
- Agent-initiated messaging.
- Explicit no-action termination (Agent-loop).

Tool availability can be configured individually.

### Additional Context

**Lorebook / Addons**

A system for loading persistent and temporary additional instructions into the agent's context.

It supports global and chat-specific instructions.

---

## Architecture

At a high level, Atacama consists of several interconnected subsystems:

```text

 [First subsystem] - Activation of an agent under external influence, a message in a Telegram chat
                 Telegram
                    |
                    v
               Telegram Bot
                    |
                    v
                Agent Core
                    |
          +---------+---------+
          |         |         |
          v         v         v
         LLM      Memory    Tools
                  System
                    |
          +---------+---------+
          |         |         |
          v         v         v
          STM      LTM      ATLAS
                              |
                          Embeddings
                              |
                         Vector Index


[Second subsystem] - Agent activation by influence from within - heartbeat or remembered task
          +-------------------------+
          |                         |
          v                         v
      Idle Mode               Task Scheduler
          |                         |
          +-----------+-------------+
                      |
                      v
                 Agent Events
                      |
                      v
                 Agent Core
                      |
            +---------+---------+
            |         |         |
            v         v         v
           LLM      Memory    Tools
                    System
                      |
            +---------+---------+
            |         |         |
            v         v         v
            STM      LTM      ATLAS
                                |
                           Embeddings
                                |
                          Vector Index
```

This diagram represents the conceptual architecture rather than every internal dependency.

---

## Project Structure

```text
Atacama_Chat/
|
|-- config.py
|-- main.py
|-- TOKEN.py
|
|-- adds/
|   |-- list.json
|   |-- data/
|
|-- core/
|   |-- addons.py
|   |-- agent.py
|   |-- bot.py
|   |-- chat_users.py
|   |-- idle.py
|   |-- llm_lock.py
|   |-- long_memory.py
|   |-- memory.py
|   |-- task_scheduler.py
|   |-- whisper_asr.py
|   |
|   |-- atlas/
|   |   |-- ATLAS.py
|   |   |-- compiler.py
|   |   |-- embeddings.py
|   |   |-- importer.py
|   |   |-- llm_client.py
|   |   |-- passive.py
|   |
|   |-- tools/
|       |-- calculator.py
|       |-- registry.py
|       |-- tasks.py
|       |-- web_browser.py
|       |-- web_sources.py
|
|-- data/
|   |-- atlas/
|   |   |-- index/
|   |-- chats/
|   |-- media/
|   |-- tasks/
|
|-- help/
|
|-- persona/
|   |-- base_persona.json
|
|-- tests/
```

### Main Components

| Component | Purpose |
|---|---|
| `main.py` | Application entry point |
| `config.py` | Main configuration |
| `core/agent.py` | Agent Core and reasoning loop |
| `core/bot.py` | Telegram integration |
| `core/memory.py` | Short-term memory |
| `core/long_memory.py` | Long-term memory |
| `core/idle.py` | Autonomous heartbeat mechanism |
| `core/task_scheduler.py` | Scheduled task execution |
| `core/addons.py` | Additional context and instructions |
| `core/atlas/` | Structured memory subsystem |
| `core/tools/` | Agent tools and tool registry |
| `persona/` | Agent persona configuration |
| `data/` | Runtime data and persistent storage |
| `tests/` | Tests and experimental utilities |
| `help/` | Development and diagnostic utilities |

---

## Technology

The project is primarily written in Python.

Current architectural choices include:

- Python and asynchronous execution.
- Telegram Bot API.
- OpenAI-compatible LLM API.
- Local LLM inference server.
- JSON-based persistent storage.
- Vector embeddings for semantic memory retrieval.

The default configuration uses a local API endpoint:

```text
http://localhost:1234/v1
```

This endpoint can be changed in `config.py`.

ATLAS uses a separate embedding configuration and supports semantic retrieval through vector representations.

---

## Configuration

The main configuration is located in `config.py`.

It contains settings for:

- LLM endpoint and model.
- Generation parameters.
- Telegram chat whitelist.
- STM and LTM behavior.
- ATLAS memory and embedding settings.
- Idle Mode.
- Task and tool availability.

The Telegram bot token is currently loaded from `TOKEN.py`.

---

## Telegram Commands

The current bot implementation includes the following commands:

| Command | Description |
|---|---|
| `/help` | Display help information |
| `/info` | Display agent information |
| `/clear` | Clear short-term conversation history |
| `/clear_ltm` | Clear long-term memory |
| `/models` | Display available model information |
| `/load` | Load a model |
| `/unload` | Unload a model |

The bot also accepts text messages, photos, voice messages and audio messages. Actual image and audio processing depends on the corresponding configuration and modules.

---

## Development Status

Atacama is an experimental project under active development.
Its architecture and individual components may change as new ideas are tested and existing implementations are improved.
Not all features are necessarily enabled by default.
The project is primarily maintained as a personal research environment, so stability, backward compatibility and production readiness are not guaranteed.

---

## License

This project is distributed under the MIT License.
You are free to use, modify, distribute and incorporate the source code into other projects, including commercial projects, subject to the terms of the license.

_______________________________________________________

[Readme на русском языке]

# Atacama

**Экспериментальный персональный ИИ-агент.**

Atacama — это open-source проект для персональных исследований и экспериментов в области ИИ, сосредоточенный на изучении технологий и концепций, лежащих в основе современных систем искусственного интеллекта.

Построенная вокруг локально размещенной большой языковой модели (LLM), Atacama сочетает в себе возможности диалогового взаимодействия, постоянной памяти, использования инструментов и автономного поведения агента.

Проект служит практической средой для изучения и экспериментов с:

- Большими языковыми моделями (LLM) и их API
- Архитектурами ИИ-агентов и циклами рассуждений (agent loops)
- Системами краткосрочной и долгосрочной памяти
- Семантическим поиском и векторными эмбеддингами
- Вызовом инструментов (tool calling) и внешними интеграциями
- Автономным поведением и событийно-ориентированным выполнением
- Управлением контекстом и проектированием персоны (persona design)

Atacama не является универсальным фреймворком для ИИ. Это развивающийся личный проект, создаваемый через эксперименты, реализацию и непрерывное обучение.

---

## Философия

Atacama — это прежде всего проект для личных исследований и экспериментов.

Его основная цель — изучение и более глубокое понимание технологий и концепций, лежащих в основе современных систем ИИ, включая большие языковые модели, ИИ-агентов, архитектуры памяти, интеграцию инструментов и автономное поведение.

Вместо того чтобы полагаться исключительно на теоретические исследования, Atacama служит практической средой для экспериментов, внедрения и обучения.

Проект развивается через постоянное исследование, тестирование и совершенствование.

---

## Возможности

### Разговорный агент

- Интерфейс общения на базе Telegram.
- Интеграция с локально размещенной LLM через OpenAI-совместимый API.
- Настраиваемая персона агента и системные инструкции.
- Обработка диалогов с учетом контекста.
- Поддержка сообщений, инициированных самим агентом.

### Система памяти

Atacama использует несколько взаимодополняющих механизмов памяти.

**Кратковременная память (STM)**
- Хранит недавние сообщения диалога.
- Поддерживает настраиваемое окно контекста беседы.
- Предоставляет агенту историю последних взаимодействий.

**Долговременная память (LTM)**
- Периодически суммирует историю разговора.
- Использует LLM для поддержания компактного представления релевантной информации.
- Хранит долгосрочный контекст отдельно от истории недавних сообщений.

**ATLAS — Структурированная долговременная память**

ATLAS — это дополнительная подсистема памяти, предназначенная для хранения и извлечения структурированных воспоминаний.

Ее текущая реализация включает:

- Структурированные записи памяти.
- Категоризацию памяти и управление статусами.
- Каноническое хранилище на базе JSON.
- Производные векторные индексы.
- Семантический поиск с использованием эмбеддингов.
- Пассивное извлечение памяти на основе текущего сообщения и истории разговора.
- Компиляцию памяти из текста с помощью LLM.

ATLAS спроектирована как отдельная подсистема, а не как замена STM или LTM.

### Ядро агента (Agent Core)

Ядро агента управляет циклом рассуждений и взаимодействия агента.

Оно обеспечивает:

- Взаимодействие с LLM.
- Вызов и выполнение инструментов.
- Многошаговые циклы использования инструментов.
- Внутреннюю обработку событий.
- Действия, инициированные агентом.
- Настраиваемые лимиты на итерации использования инструментов (Agent-loop).

### Автономное поведение

Atacama включает механизмы, которые позволяют агенту действовать, не дожидаясь прямого сообщения от пользователя.

**Режим ожидания (Idle Mode)**
- Периодические события проверки активности (heartbeat).
- Проверки на основе активности диалога или таймера.
- Позволяет Ядру агента решить, нужно ли предпринять действие или оставаться неактивным.

**Планировщик задач (Task Scheduler)**
- Мониторинг фоновых задач.
- Запланированные и повторяющиеся задачи.
- События Ядра агента, вызванные задачами.

### Инструменты (Tools)

Агент имеет доступ к настраиваемой системе инструментов.

Доступные интеграции инструментов включают:

- Калькулятор.
- Создание и управление задачами.
- Поиск в вебе и открытие страниц.
- Хранилище памяти ATLAS.
- Отправка сообщений, инициированных агентом.
- Явное завершение Agent-loop без совершения действий.

Доступность инструментов может настраиваться индивидуально.

### Дополнительный контекст

**Lorebook / Аддоны**

Система для загрузки постоянных и временных дополнительных инструкций в контекст агента.

Поддерживает как глобальные, так и специфичные для конкретного чата инструкции.

---

## Архитектура

На высоком уровне Atacama состоит из нескольких взаимосвязанных подсистем:

```text

 [Первая подсистема] - Активация агента под внешним воздействием, сообщение в Telegram-чате
                 Telegram
                    |
                    v
               Telegram Bot
                    |
                    v
                Agent Core
                    |
          +---------+---------+
          |         |         |
          v         v         v
         LLM      Memory    Tools
                  System
                    |
          +---------+---------+
          |         |         |
          v         v         v
          STM      LTM      ATLAS
                              |
                          Embeddings
                              |
                         Vector Index


[Вторая подсистема] - Активация агента внутренним воздействием — heartbeat или запомненная задача
          +-------------------------+
          |                         |
          v                         v
      Idle Mode               Task Scheduler
          |                         |
          +-----------+-------------+
                      |
                      v
                 Agent Events
                      |
                      v
                 Agent Core
                      |
            +---------+---------+
            |         |         |
            v         v         v
           LLM      Memory    Tools
                    System
                      |
            +---------+---------+
            |         |         |
            v         v         v
            STM      LTM      ATLAS
                                |
                           Embeddings
                                |
                          Vector Index
```

Эта диаграмма представляет концептуальную архитектуру, а не все внутренние зависимости.

---

## Структура проекта

```text
Atacama_Chat/
|
|-- config.py
|-- main.py
|-- TOKEN.py
|
|-- adds/
|   |-- list.json
|   |-- data/
|
|-- core/
|   |-- addons.py
|   |-- agent.py
|   |-- bot.py
|   |-- chat_users.py
|   |-- idle.py
|   |-- llm_lock.py
|   |-- long_memory.py
|   |-- memory.py
|   |-- task_scheduler.py
|   |-- whisper_asr.py
|   |
|   |-- atlas/
|   |   |-- ATLAS.py
|   |   |-- compiler.py
|   |   |-- embeddings.py
|   |   |-- importer.py
|   |   |-- llm_client.py
|   |   |-- passive.py
|   |
|   |-- tools/
|       |-- calculator.py
|       |-- registry.py
|       |-- tasks.py
|       |-- web_browser.py
|       |-- web_sources.py
|
|-- data/
|   |-- atlas/
|   |   |-- index/
|   |-- chats/
|   |-- media/
|   |-- tasks/
|
|-- help/
|
|-- persona/
|   |-- base_persona.json
|
|-- tests/
```

### Основные компоненты

| Компонент | Назначение |
|---|---|
| `main.py` | Точка входа в приложение |
| `config.py` | Основная конфигурация |
| `core/agent.py` | Ядро агента и цикл рассуждений |
| `core/bot.py` | Интеграция с Telegram |
| `core/memory.py` | Кратковременная память |
| `core/long_memory.py` | Долговременная память |
| `core/idle.py` | Механизм автономной проверки активности (heartbeat) |
| `core/task_scheduler.py` | Выполнение запланированных задач |
| `core/addons.py` | Дополнительный контекст и инструкции |
| `core/atlas/` | Подсистема структурированной памяти |
| `core/tools/` | Инструменты агента и реестр инструментов |
| `persona/` | Конфигурация персоны агента |
| `data/` | Данные среды выполнения и постоянное хранилище |
| `tests/` | Тесты и экспериментальные утилиты |
| `help/` | Утилиты для разработки и диагностики |

---

## Технологии

Проект в основном написан на Python.

Текущие архитектурные решения включают:

- Python и асинхронное выполнение.
- Telegram Bot API.
- OpenAI-совместимый LLM API.
- Локальный сервер инференса LLM.
- Постоянное хранилище на базе JSON.
- Векторные эмбеддинги для семантического извлечения памяти.

Конфигурация по умолчанию использует локальный эндпоинт:

```text
http://localhost:1234/v1
```

Этот эндпоинт можно изменить в `config.py`.

ATLAS использует отдельную конфигурацию эмбеддингов и поддерживает семантический поиск через векторные представления.

---

## Конфигурация

Основная конфигурация находится в `config.py`.

Она содержит настройки для:

- Эндпоинта LLM и модели.
- Параметров генерации.
- Белого списка чатов Telegram.
- Поведения STM и LTM.
- Настроек памяти ATLAS и эмбеддингов.
- Режима ожидания (Idle Mode).
- Доступности задач и инструментов.

Токен Telegram-бота в данный момент загружается из `TOKEN.py`.

---

## Команды Telegram

Текущая реализация бота включает следующие команды:

| Команда | Описание |
|---|---|
| `/help` | Показать справочную информацию |
| `/info` | Показать информацию об агенте |
| `/clear` | Очистить краткосрочную историю разговора |
| `/clear_ltm` | Очистить долговременную память |
| `/models` | Показать информацию о доступных моделях |
| `/load` | Загрузить модель |
| `/unload` | Выгрузить модель |

Бот также принимает текстовые сообщения, фотографии, голосовые и аудиосообщения. Фактическая обработка изображений и аудио зависит от соответствующей конфигурации и модулей.

---

## Статус разработки
Atacama — это экспериментальный проект, находящийся в активной разработке.
Его архитектура и отдельные компоненты могут меняться по мере тестирования новых идей и улучшения существующих реализаций.
Не все функции обязательно включены по умолчанию.
Проект в основном поддерживается как среда для личных исследований, поэтому стабильность, обратная совместимость и готовность к промышленной эксплуатации (production-ready) не гарантируются.

---

## Лицензия

Этот проект распространяется под лицензией MIT.
Вы можете свободно использовать, изменять, распространять и включать исходный код в другие проекты, включая коммерческие, в соответствии с условиями лицензии.
Подробности см. в [LICENSE](LICENSE).

See [LICENSE](LICENSE) for details.
