
# HELP MODULE

# -------------------------------------------------
# Модуль для тестирования *registry.py*. Не актуально.
# -------------------------------------------------

from core.tools.registry import (
    get_tool_definitions,
    execute_tool,
)


print("=" * 60)
print("ОПИСАНИЯ ИНСТРУМЕНТОВ")
print("=" * 60)

print(get_tool_definitions())


print()
print("=" * 60)
print("ТЕСТ CALCULATOR")
print("=" * 60)

tests = [
    "25 * 17",
    "(100 + 50) / 3",
    "2 ** 10",
    "100 % 7",
]


for expression in tests:

    result = execute_tool(
        "calculator",
        {
            "expression": expression
        }
    )

    print(f"{expression} = {result}")


print()
print("=" * 60)
print("ТЕСТ ОШИБКИ")
print("=" * 60)

try:

    execute_tool(
        "calculator",
        {
            "expression": "10 / 0"
        }
    )

except Exception as e:

    print(type(e).__name__)
    print(e)