
# HELP MODULE

# -------------------------------------------------
# При запуске отправляет тестовый tool call
# -------------------------------------------------

import json

from core.tools.registry import execute_tool


# Это практически точная копия tool_call,
# который нам только что прислала Gemma.

tool_call = {
    "type": "function",
    "id": "test-tool-call-001",
    "function": {
        "name": "calculator",
        "arguments": "{\"expression\":\"25 * 17\"}",
    },
}


print("=" * 60)
print("ПОЛУЧЕН TOOL CALL")
print("=" * 60)

print(json.dumps(
    tool_call,
    ensure_ascii=False,
    indent=2,
))


# --------------------------------------------------
# Извлекаем данные так, как это будет делать Agent
# --------------------------------------------------

function_name = tool_call["function"]["name"]

arguments_raw = tool_call["function"]["arguments"]

arguments = json.loads(arguments_raw)


print()
print("=" * 60)
print("РАСПАРСЕННЫЕ ДАННЫЕ")
print("=" * 60)

print("NAME:")
print(function_name)

print()

print("ARGUMENTS:")
print(arguments)


# --------------------------------------------------
# Передаём вызов в Registry
# --------------------------------------------------

result = execute_tool(
    function_name,
    arguments,
)


print()
print("=" * 60)
print("РЕЗУЛЬТАТ TOOL")
print("=" * 60)

print(result)


# --------------------------------------------------
# Формируем сообщение, которое потом
# Agent Core вернёт модели
# --------------------------------------------------

tool_message = {
    "role": "tool",
    "tool_call_id": tool_call["id"],
    "content": str(result),
}


print()
print("=" * 60)
print("ГОТОВОЕ TOOL MESSAGE")
print("=" * 60)

print(json.dumps(
    tool_message,
    ensure_ascii=False,
    indent=2,
))