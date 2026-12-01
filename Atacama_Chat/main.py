
# main.py

#Atacama_Chat/
#|
#|-- config.py
#|-- main.py
#|-- TOKEN.py
#|
#|-- adds/
#|   |-- list.json
#|   |-- data/
#|
#|-- core/
#|   |-- addons.py
#|   |-- agent.py
#|   |-- bot.py
#|   |-- chat_users.py
#|   |-- idle.py
#|   |-- llm_lock.py
#|   |-- long_memory.py
#|   |-- memory.py
#|   |-- task_scheduler.py
#|   |-- whisper_asr.py
#|   |
#|   |-- atlas/
#|   |   |-- ATLAS.py
#|   |   |-- compiler.py
#|   |   |-- embeddings.py
#|   |   |-- importer.py
#|   |   |-- llm_client.py
#|   |   |-- passive.py
#|   |
#|   |-- tools/
#|       |-- calculator.py
#|       |-- registry.py
#|       |-- tasks.py
#|       |-- web_browser.py
#|       |-- web_sources.py
#|
#|-- data/
#|   |-- atlas/
#|   |   |-- index/
#|   |-- chats/
#|   |-- media/
#|   |-- tasks/
#|
#|-- help/
#|
#|-- persona/
#|   |-- base_persona.json
#|
#|-- tests/



from core.bot import run_bot


if __name__ == "__main__":
    run_bot()