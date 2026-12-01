"""Atlas Compiler: Gemma semantic extraction -> validation -> batch JSON commit -> embeddings."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from config import ATLAS_COMPILER_MAX_RETRIES, ATLAS_COMPILER_SCRATCHPAD_MAX_CHARS
from . import ATLAS
from .embeddings import sync_memories
from .importer import read_txt, split_document
from .llm_client import complete_json


SYSTEM_PROMPT = """Ты — смысловой Compiler долгосрочной памяти Atlas. Ты получаешь данные для дальнейшего запоминания системой.
Твоя задача — превращать исходный материал в самостоятельные, полезные и точные объекты памяти. 
При создании объектов памяти учитывай, что они в дальнейшем будут преобразованы в чанки векторного хранилища данных.

Правила:
1. Самостоятельно определяй смысловые границы объектов. Технические части документа НЕ являются границами памяти.
2. Объединяй сведения из разных частей, если они относятся к одному устойчивому факту/событию/процедуре и связь не теряется.
3. Не создавай повторные объекты для уже извлечённых фактов. При необходимости уточняй ранее извлечённый объект.
4. Не выдумывай факты и не повышай уверенность без оснований. Неопределённое классифицируй как type=unknown.
5. Выбирай type только из: episodic, semantic, procedural, reference, unknown.
6. Каждый content должен быть понятен без исходного документа и без соседних объектов. Сохраняй существенные детали, оговорки, даты, числа и причинно-следственные связи.
7. summary — короткая поисковая формулировка. tags и entities — массивы строк. confidence — число от 0 до 1.
8. Не создавай id, chat_id, source, status или timestamps: их назначит Python.
9. Возвращай ПОЛНЫЙ накопленный набор объектов по всему документу, а не только новые объекты текущей части. Ранее полученные объекты можно уточнять и объединять, если текущий фрагмент даёт недостающую связь.
10. Scratchpad — короткая рабочая шпаргалка о темах, сущностях, незавершённых связях и уже обработанных фактах. Не включай туда длинные пересказы.
11. В случае запоминания точной технической информации - заполняй поле content максимально точно, сверяясь с исходными данными. Не теряй точные номера, VIN, OEM и иную точную техническую информацию.
12. В случае запоминания художественной информации или событий - заполняй поле content подробно, запоминая основные события и ключевые элементы : кто, что, где, как, почему, зачем, когда.
13. В случае запоминания общей информации - заполняй поле content в обычном режиме, будь достаточно подробным и внимательным, не упускай важные детали.
14. В случае запоминания списков и массивов информации - каждый логический блок, абзац или раздел должен стать отдельным чанком памяти. Важно точно перенести информацию из спика в чанки памяти, ничего не потеряв.

Ответ — только корректный JSON без Markdown и пояснений, строго такой формы:
{"memories":[{
"type":"semantic",
"content":"...",
"summary":"...",
"tags":["..."],
"entities":["..."],
"confidence":0.9}],
"scratchpad":"..."
}

"""


class AtlasCompilerError(RuntimeError):
    pass


def _extract_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise AtlasCompilerError("Gemma не вернула JSON-объект.")
        try: value = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc: raise AtlasCompilerError(f"Некорректный JSON от Gemma: {exc}") from exc
    if not isinstance(value, dict): raise AtlasCompilerError("Корень ответа Gemma должен быть JSON-объектом.")
    return value


def _validate_llm_result(value: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    memories = value.get("memories")
    if not isinstance(memories, list): raise AtlasCompilerError("В ответе Gemma поле memories должно быть списком.")
    clean = []
    allowed_types = ATLAS.MEMORY_TYPES
    for index, row in enumerate(memories):
        if not isinstance(row, dict): raise AtlasCompilerError(f"Объект памяти #{index + 1} не является JSON-объектом.")
        memory_type = row.get("type")
        if not isinstance(memory_type, str) or memory_type not in allowed_types: raise AtlasCompilerError(f"Объект #{index + 1}: недопустимый type={memory_type!r}.")
        content = row.get("content")
        summary = row.get("summary")
        tags = row.get("tags")
        entities = row.get("entities")
        confidence = row.get("confidence")
        if not isinstance(content, str) or not content.strip(): raise AtlasCompilerError(f"Объект #{index + 1}: content пуст или не строка.")
        if not isinstance(summary, str): raise AtlasCompilerError(f"Объект #{index + 1}: summary должен быть строкой.")
        if not isinstance(tags, list) or not all(isinstance(x, str) for x in tags): raise AtlasCompilerError(f"Объект #{index + 1}: tags должен быть списком строк.")
        if not isinstance(entities, list) or not all(isinstance(x, str) for x in entities): raise AtlasCompilerError(f"Объект #{index + 1}: entities должен быть списком строк.")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            raise AtlasCompilerError(f"Объект #{index + 1}: confidence должен быть числом от 0 до 1.")
        clean.append({"type": memory_type, "content": content.strip(), "summary": summary.strip(),
                      "tags": tags, "entities": entities, "confidence": float(confidence), "status": "active"})
    scratchpad = value.get("scratchpad", "")
    if not isinstance(scratchpad, str): raise AtlasCompilerError("scratchpad должен быть строкой.")
    return clean, scratchpad[:ATLAS_COMPILER_SCRATCHPAD_MAX_CHARS]


async def _compile_parts(parts: list[str], *, source_label: str) -> list[dict[str, Any]]:
    accumulated: list[dict[str, Any]] = []
    scratchpad = ""
    for part_number, part in enumerate(parts, start=1):
        last = part_number == len(parts)
        user_prompt = (
            f"Источник: {source_label}\nЧасть {part_number} из {len(parts)}.\n"
            f"Это {'последняя' if last else 'не последняя'} часть документа.\n\n"
            f"Предыдущая рабочая шпаргалка:\n{scratchpad or '(пока нет)'}\n\n"
            f"Уже извлечённый накопленный набор объектов (его нужно вернуть полностью, уточнив при необходимости):\n"
            f"{json.dumps(accumulated, ensure_ascii=False, indent=2)}\n\n"
            f"Текст текущей части:\n--- BEGIN SOURCE ---\n{part}\n--- END SOURCE ---\n\n"
            "Верни полный актуальный набор memories и обновлённый scratchpad. "
            "Не дроби объекты по техническим границам частей. "
            + ("На этом последнем проходе дополнительно проверь весь накопленный набор на пропуски, повторы и разорванные связи; не объединяй разные факты без основания." if last else "")
        )
        last_error = None
        for attempt in range(ATLAS_COMPILER_MAX_RETRIES + 1):
            try:
                raw = await complete_json(SYSTEM_PROMPT, user_prompt)
                value = _extract_json(raw)
                accumulated, scratchpad = _validate_llm_result(value)
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                if attempt >= ATLAS_COMPILER_MAX_RETRIES:
                    raise AtlasCompilerError(f"Не удалось обработать часть {part_number}/{len(parts)} после повторов: {exc}") from exc
                user_prompt += f"\n\nПредыдущий ответ не прошёл проверку: {exc}. Исправь формат/данные и верни полный JSON."
        if last_error and not accumulated:
            raise AtlasCompilerError(str(last_error))
    return accumulated


async def compile_text(chat_id: int, text: str, *, source_kind: str = "manual",
                       source_reference: str | None = None, source_label: str = "текст") -> dict[str, Any]:
    """Compile a text source. No Atlas writes occur unless all LLM passes validate."""
    if not ATLAS.is_enabled_for_chat(chat_id):
        # Raise the precise disabled/allowlist error, rather than silently refusing.
        ATLAS._require_access(chat_id)
    if not isinstance(text, str) or not text.strip(): raise ValueError("Исходный текст пуст.")
    parts = split_document(text)
    extracted = await _compile_parts(parts, source_label=source_label)
    # One atomic JSON batch is the commit point. LLM/validation failure above leaves Atlas untouched.
    saved = ATLAS.create_memories(chat_id, extracted, source_kind=source_kind, source_reference=source_reference)
    index_result = {"updated": False, "reason": "embeddings not attempted"}
    index_error = None
    try:
        # Refresh from canonical JSON so the index also catches up any prior failed index write.
        index_result = await sync_memories(chat_id, ATLAS.list_memories(chat_id))
    except Exception as exc:
        index_error = str(exc)
    return {
        "ok": True,
        "source": source_label,
        "parts_processed": len(parts),
        "extracted_count": len(extracted),
        "created_count": saved["created_count"],
        "skipped_exact_duplicates": saved["skipped_exact_duplicates"],
        "memories": saved["created"],
        "index": index_result,
        "index_error": index_error,
        "json_committed": True,
    }


async def import_txt(chat_id: int, path: str | Path) -> dict[str, Any]:
    path = Path(path)
    content = read_txt(path)
    return await compile_text(chat_id, content, source_kind="import", source_reference=path.name, source_label=path.name)


async def atlas_remember(chat_id: int, content: str, *, reference: str | None = None) -> dict[str, Any]:
    return await compile_text(chat_id, content, source_kind="user", source_reference=reference, source_label="явное воспоминание пользователя")
