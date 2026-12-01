
# HELP MODULE

# -------------------------------------------------
# При запуске принудительно вызывает calculator tool.
# -------------------------------------------------
import asyncio
import aiohttp
import json


URL = "http://localhost:1234/v1/chat/completions"


async def main():
    payload = {
        "model": "local-model",

        "messages": [
            {
                "role": "user",
                "content": "Сколько будет 25 умножить на 17?"
            }
        ],

        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "calculator",
                    "description": "Выполняет математические вычисления.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "expression": {
                                "type": "string",
                                "description": "Математическое выражение для вычисления."
                            }
                        },
                        "required": [
                            "expression"
                        ]
                    }
                }
            }
        ],

        "tool_choice": "auto",

        "temperature": 0.0,
        "stream": False,
    }

    print("=" * 60)
    print("ОТПРАВЛЯЕМ ЗАПРОС")
    print("=" * 60)

    print(json.dumps(
        payload,
        ensure_ascii=False,
        indent=2
    ))

    print()
    print("=" * 60)
    print("ОТВЕТ LM STUDIO")
    print("=" * 60)

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                URL,
                json=payload,
            ) as response:

                print("HTTP STATUS:", response.status)
                print()

                text = await response.text()

                print(text)

    except Exception as e:
        print()
        print("ОШИБКА:")
        print(repr(e))


if __name__ == "__main__":
    asyncio.run(main())