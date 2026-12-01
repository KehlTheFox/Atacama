# core/task_scheduler.py

import asyncio
from datetime import datetime, timedelta

from core.tools.tasks import (
    _load_tasks,
    _save_tasks,
)


# -------------------------------------------------
# Настройки
# -------------------------------------------------

TASK_SCHEDULER_INTERVAL = 5


# -------------------------------------------------
# Проверка задач одного чата
# -------------------------------------------------

def check_tasks_for_chat(chat_id: int):
    """
    Проверяет задачи конкретного чата.

    Пока scheduler только обнаруживает задачи,
    время которых наступило, и помечает их
    last_triggered_at.

    Возвращает список сработавших задач.
    """

    data = _load_tasks(chat_id)

    now = datetime.now().astimezone()

    triggered = []

    changed = False

    for task in data.get("tasks", []):

        if task.get("status") != "pending":
            continue

        remind_at = task.get("remind_at")

        if not remind_at:
            continue

        repeat_seconds = task.get("repeat_interval_seconds")
        is_repeat = isinstance(repeat_seconds, int) and repeat_seconds > 0

        # Одноразовая задача срабатывает только один раз.
        if task.get("last_triggered_at") and not is_repeat:
            continue

        try:
            remind_time = datetime.fromisoformat(
                remind_at
            )

            if remind_time.tzinfo is None:
                remind_time = remind_time.replace(
                    tzinfo=now.tzinfo
                )

        except Exception as e:
            print(
                f"[TASK SCHEDULER] "
                f"Некорректный remind_at "
                f"у {task.get('id')}: "
                f"{remind_at} ({e})"
            )
            continue

        if remind_time > now:
            continue

        task["last_triggered_at"] = now.isoformat()
        task["trigger_count"] = int(task.get("trigger_count", 0)) + 1

        if is_repeat:
            next_time = remind_time + timedelta(seconds=repeat_seconds)
            while next_time <= now:
                next_time += timedelta(seconds=repeat_seconds)
            task["remind_at"] = next_time.isoformat()

        triggered.append(task)

        changed = True

        print(
            f"[TASK SCHEDULER] "
            f"Task triggered: "
            f"{task.get('id')} "
            f"({task.get('title')})"
        )

    if changed:
        _save_tasks(
            chat_id,
            data,
        )

    return triggered


# -------------------------------------------------
# Основной цикл scheduler
# -------------------------------------------------

async def task_scheduler_loop(
        chat_ids: list[int],
        on_task_triggered,
):
    """
    Фоновый цикл проверки задач.

    Когда задача срабатывает, scheduler
    передаёт её наружу через callback.

    Scheduler сам не решает, что делать с задачей.
    """

    print(
        "[TASK SCHEDULER] "
        "Scheduler started."
    )

    while True:
        try:
            for chat_id in chat_ids:
                triggered = check_tasks_for_chat(
                    chat_id
                )

                if not triggered:
                    continue

                print(
                    f"[TASK SCHEDULER] "
                    f"Chat {chat_id}: "
                    f"{len(triggered)} "
                    f"task(s) triggered."
                )

                for task in triggered:
                    try:
                        await on_task_triggered(
                            task
                        )

                    except Exception as e:
                        print(
                            "[TASK SCHEDULER] "
                            "Task callback error: "
                            f"{e}"
                        )

        except Exception as e:
            print(
                "[TASK SCHEDULER] "
                f"Loop error: {e}"
            )

        await asyncio.sleep(
            TASK_SCHEDULER_INTERVAL
        )
