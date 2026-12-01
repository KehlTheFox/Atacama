# core/tools/tasks.py

import json
import os
from datetime import datetime
from config import AGENT_NAME


REPEAT_UNITS = {
    "minutes": 60,
    "hours": 60 * 60,
    "days": 24 * 60 * 60,
    "weeks": 7 * 24 * 60 * 60,
}


TASKS_PATH = os.path.join(
    "data",
    "tasks",
)


# -------------------------------------------------
# Вспомогательные функции
# -------------------------------------------------

def _get_tasks_path(chat_id: int) -> str:
    return os.path.join(
        TASKS_PATH,
        f"chat_{chat_id}.json",
    )


def _ensure_tasks_directory():
    os.makedirs(
        TASKS_PATH,
        exist_ok=True,
    )


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def _normalize_remind_at(remind_at: str | None) -> str | None:
    """
    Нормализует время напоминания.

    Если timezone уже указан — оставляет время как есть.
    Если timezone отсутствует — считает время локальным
    временем текущей системы и добавляет её timezone.
    """
    if not remind_at or not remind_at.strip():
        return None

    remind_at = remind_at.strip()

    try:
        remind_time = datetime.fromisoformat(
            remind_at
        )
    except ValueError:
        # Оставляем исходное значение.
        # Scheduler позже сообщит об ошибке формата.
        return remind_at

    if remind_time.tzinfo is None:
        remind_time = remind_time.replace(
            tzinfo=datetime.now().astimezone().tzinfo
        )

    return remind_time.isoformat()


def _load_tasks(chat_id: int) -> dict:
    _ensure_tasks_directory()

    path = _get_tasks_path(chat_id)

    if not os.path.exists(path):
        return {
            "chat_id": chat_id,
            "next_id": 1,
            "tasks": [],
        }

    try:
        with open(
                path,
                "r",
                encoding="utf-8",
        ) as file:
            data = json.load(file)

        if not isinstance(data, dict):
            raise ValueError(
                "Файл задач должен содержать JSON-объект."
            )

        data.setdefault(
            "chat_id",
            chat_id,
        )

        data.setdefault(
            "next_id",
            1,
        )

        data.setdefault(
            "tasks",
            [],
        )

        if not isinstance(
                data["tasks"],
                list,
        ):
            raise ValueError(
                "Поле tasks должно быть списком."
            )

        return data

    except Exception as e:
        print(
            f"[TASKS] Ошибка загрузки задач "
            f"чата {chat_id}: {e}"
        )

        return {
            "chat_id": chat_id,
            "next_id": 1,
            "tasks": [],
        }


def _save_tasks(
        chat_id: int,
        data: dict,
):
    _ensure_tasks_directory()

    path = _get_tasks_path(chat_id)

    with open(
            path,
            "w",
            encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )


def _generate_task_id(data: dict) -> str:
    next_id = data.get(
        "next_id",
        1,
    )

    task_id = (
        f"task_{next_id:06d}"
    )

    data["next_id"] = next_id + 1

    return task_id


# -------------------------------------------------
# Создание задачи
# -------------------------------------------------

def create_task(
        chat_id: int,
        creator_id: int,
        creator_name: str,
        title: str,
        instruction: str = "",
        assigned_to: str = "current_user",
        remind_at: str = "",
        repeat_every: int | None = None,
        repeat_unit: str | None = None,
):
    """
    Создаёт задачу в конкретном Telegram-чате.

    chat_id / creator_id / creator_name
    приходят из доверенного контекста Agent Core,
    а не от LLM.

    assigned_to:
        current_user -> пользователь, отправивший запрос
        {AGENT_NAME} -> сам ИИ-Агент
    """

    if not title or not title.strip():
        raise ValueError(
            "Название задачи не может быть пустым."
        )

    assigned_to = (
        assigned_to.strip().lower()
        if assigned_to
        else "current_user"
    )

    if assigned_to not in {
        "current_user",
        "atacama",
    }:
        raise ValueError(
            "assigned_to должен быть "
            "'current_user' или 'atacama'."
        )

    repeat_interval_seconds = None
    if repeat_every is not None or repeat_unit is not None:
        if not isinstance(repeat_every, int) or isinstance(repeat_every, bool) or repeat_every <= 0:
            raise ValueError("repeat_every должен быть положительным целым числом.")
        repeat_unit = (repeat_unit or "").strip().lower()
        if repeat_unit not in REPEAT_UNITS:
            raise ValueError("repeat_unit должен быть minutes, hours, days или weeks.")
        if not remind_at or not remind_at.strip():
            raise ValueError("Для повторяющейся задачи укажи первое время remind_at.")
        repeat_interval_seconds = repeat_every * REPEAT_UNITS[repeat_unit]

    if assigned_to == "current_user":
        assignee = {
            "type": "user",
            "user_id": creator_id,
            "name": creator_name,
        }

    else:
        assignee = {
            "type": AGENT_NAME,
            "name": AGENT_NAME,
        }

    data = _load_tasks(
        chat_id
    )

    task_id = _generate_task_id(
        data
    )

    task = {
        "id": task_id,

        "chat_id": chat_id,

        "created_by": {
            "type": "user",
            "user_id": creator_id,
            "name": creator_name,
        },

        "assigned_to": assignee,

        "title": title.strip(),

        "instruction": (
            instruction.strip()
            if instruction
            else ""
        ),

        "remind_at": _normalize_remind_at(
         remind_at

        ),

        "status": "pending",

        "created_at": _now_iso(),

        "completed_at": None,

        "last_triggered_at": None,

        "repeat_every": repeat_every,

        "repeat_unit": repeat_unit if repeat_interval_seconds else None,

        "repeat_interval_seconds": repeat_interval_seconds,

        "trigger_count": 0,
    }

    data["tasks"].append(
        task
    )

    _save_tasks(
        chat_id,
        data,
    )

    print(
        f"[TASKS] Created task "
        f"{task_id} in chat {chat_id}: "
        f"{task['title']} "
        f"assigned_to={assignee}"
    )

    return task


# -------------------------------------------------
# Список задач
# -------------------------------------------------

def list_tasks(
        chat_id: int,
        creator_id: int,
        status: str = "active",
):
    """
    Возвращает задачи текущего чата.

    По умолчанию показывает только активные задачи
    текущего пользователя и задачи ИИ-Агента.
    """

    data = _load_tasks(
        chat_id
    )

    status = (
        status.strip().lower()
        if status
        else "active"
    )

    if status == "active":
        tasks = [
            task
            for task in data["tasks"]
            if task.get("status") == "pending"
            and (
                (
                    task.get("assigned_to", {})
                    .get("type")
                    == "atacama"
                )
                or
                (
                    task.get("assigned_to", {})
                    .get("type")
                    == "user"
                    and
                    task.get("assigned_to", {})
                    .get("user_id")
                    == creator_id
                )
            )
        ]

    elif status == "completed":
        tasks = [
            task
            for task in data["tasks"]
            if task.get("status") == "completed"
            and (
                (
                    task.get("assigned_to", {})
                    .get("type")
                    == "atacama"
                )
                or
                (
                    task.get("assigned_to", {})
                    .get("type")
                    == "user"
                    and
                    task.get("assigned_to", {})
                    .get("user_id")
                    == creator_id
                )
            )
        ]

    elif status == "all":
        tasks = data["tasks"]

    else:
        raise ValueError(
            "status должен быть "
            "'active', 'completed' или 'all'."
        )

    return {
        "chat_id": chat_id,
        "tasks": tasks,
    }


# -------------------------------------------------
# Завершение задачи
# -------------------------------------------------

def complete_task(
        chat_id: int,
        creator_id: int,
        task_id: str,
):
    data = _load_tasks(
        chat_id
    )

    for task in data["tasks"]:

        if task.get("id") != task_id:
            continue

        assignee = (
            task.get("assigned_to")
            or {}
        )

        is_owner = (
            assignee.get("type")
            == "atacama"
            or
            (
                assignee.get("type")
                == "user"
                and
                assignee.get("user_id")
                == creator_id
            )
        )

        if not is_owner:
            raise ValueError(
                "Эта задача принадлежит "
                "другому пользователю."
            )

        if task.get("status") == "completed":
            return task

        task["status"] = "completed"

        task["completed_at"] = (
            _now_iso()
        )

        _save_tasks(
            chat_id,
            data,
        )

        print(
            f"[TASKS] Completed task "
            f"{task_id} in chat {chat_id}"
        )

        return task

    raise ValueError(
        f"Задача с ID '{task_id}' не найдена."
    )


# -------------------------------------------------
# Удаление задачи
# -------------------------------------------------

def delete_task(
        chat_id: int,
        creator_id: int,
        task_id: str,
):
    data = _load_tasks(
        chat_id
    )

    for index, task in enumerate(
            data["tasks"]
    ):

        if task.get("id") != task_id:
            continue

        assignee = (
            task.get("assigned_to")
            or {}
        )

        is_owner = (
            assignee.get("type")
            == "atacama"
            or
            (
                assignee.get("type")
                == "user"
                and
                assignee.get("user_id")
                == creator_id
            )
        )

        if not is_owner:
            raise ValueError(
                "Эта задача принадлежит "
                "другому пользователю."
            )

        deleted_task = (
            data["tasks"].pop(index)
        )

        _save_tasks(
            chat_id,
            data,
        )

        print(
            f"[TASKS] Deleted task "
            f"{task_id} in chat {chat_id}"
        )

        return deleted_task

    raise ValueError(
        f"Задача с ID '{task_id}' не найдена."
    )
