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
- Configurable limits on tool iterations.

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
- Explicit no-action termination.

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

**Security note:** Never publish your Telegram bot token, private chat identifiers, personal conversation history or other sensitive runtime data.

Before publishing the repository, make sure that local secrets and private data are excluded from Git.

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

See [LICENSE](LICENSE) for details.
