# core/addons.py
"""Загрузка постоянных системных инструкций Lorebook.

Lorebook больше не выполняет поиск по содержимому, активацию модулей
или управление временным контекстом. Он только загружает TXT-файлы,
помеченные pin=true, для global и конкретного chat_id.
"""

import json
import os

from config import (
    ADDONS_LIST_PATH,
    ADDONS_DATA_PATH,
)


def log(msg: str) -> None:
    print(f"[ADDONS] {msg}")


def load_addons_list() -> list:
    """Загружает старый формат list.json без обязательной миграции."""
    try:
        with open(ADDONS_LIST_PATH, "r", encoding="utf-8") as file:
            data = json.load(file)

        if not isinstance(data, list):
            log("list.json должен содержать JSON-массив.")
            return []

        return [item for item in data if isinstance(item, dict)]

    except FileNotFoundError:
        log(f"Файл списка не найден: {ADDONS_LIST_PATH}")
    except json.JSONDecodeError as e:
        log(f"Ошибка JSON в list.json: {e}")
    except Exception as e:
        log(f"Ошибка загрузки list.json: {e}")

    return []


def read_addon_file(file_name: str):
    """Читает TXT-инструкцию. Возвращает None при ошибке."""
    if not isinstance(file_name, str) or not file_name.strip():
        return None

    # В списке разрешены только имена файлов, не произвольные пути.
    safe_name = os.path.basename(file_name.strip())
    if safe_name != file_name.strip() or safe_name in (".", ".."):
        log(f"Некорректное имя файла инструкции: {file_name!r}")
        return None

    file_path = os.path.join(ADDONS_DATA_PATH, safe_name)

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        log(f"Файл инструкции не найден: '{file_path}'")
    except Exception as e:
        log(f"Ошибка чтения файла '{safe_name}': {e}")

    return None


def addon_available_in_chat(addon: dict, chat_id: int) -> bool:
    """Проверяет область действия: global либо точный chat_id."""
    location = addon.get("location", "")

    if location == "global":
        return True

    if location in ("", None) or isinstance(location, bool):
        return False

    try:
        return int(location) == int(chat_id)
    except (TypeError, ValueError):
        return False


def get_pinned_addons(chat_id: int) -> list:
    """Возвращает постоянные инструкции: сначала global, затем чатовые.

    Порядок файлов внутри каждой области сохраняется таким, как в list.json.
    Один и тот же файл не добавляется дважды.
    """
    entries = load_addons_list()
    results = []
    seen_files = set()

    # Два прохода гарантируют, что глобальные инструкции всегда идут первыми.
    for scope in ("global", "chat"):
        for addon in entries:
            if addon.get("pin") is not True:
                continue

            location = addon.get("location", "")
            is_global = location == "global"

            if scope == "global" and not is_global:
                continue
            if scope == "chat" and (
                is_global or not addon_available_in_chat(addon, chat_id)
            ):
                continue

            file_name = addon.get("file")
            if not isinstance(file_name, str) or not file_name.strip():
                log("Пропущена запись pin=true без имени файла.")
                continue

            file_name = file_name.strip()
            if file_name in seen_files:
                continue

            content = read_addon_file(file_name)
            if content is None:
                continue

            seen_files.add(file_name)
            results.append({
                "name": file_name,
                "content": content,
                "location": location,
            })

            log(f"Загружена постоянная инструкция '{file_name}' для чата {chat_id}.")

    return results


# Совместимость со старым вспомогательным кодом Idle.
# Временных/активируемых addons больше не существует.
def get_active_addons(chat_id: int) -> list:
    return []


def get_active_addon(chat_id: int):
    return None
