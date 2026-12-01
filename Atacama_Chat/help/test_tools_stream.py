
# HELP MODULE

# -------------------------------------------------
# Тестирование с использованием stream. Не актуально.
# -------------------------------------------------

import asyncio
import aiohttp
import json


URL = "http://localhost:1234/v1/chat/completions"


TOOLS = [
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
                        "description": "Математическое выражение."
                    }
                },
                "required": ["expression"]
            }
        }
    }
]


async def main():

    payload = {
        "model": "local-model",

        "messages": [
            {
                "role": "user",
                "content": "Сколько будет 1234 умножить на 567?"
            }
        ],

        "tools": TOOLS,
        "tool_choice": "auto",

        "temperature": 0.0,

        "stream": True,

        "stream_options": {
            "include_usage": True
        },
    }

    print("=" * 60)
    print("STREAMING TOOL TEST")
    print("=" * 60)

    print()
    print("ОТПРАВЛЯЕМ:")
    print(json.dumps(
        payload,
        ensure_ascii=False,
        indent=2
    ))

    print()
    print("=" * 60)
    print("RAW STREAM")
    print("=" * 60)

    try:

        async with aiohttp.ClientSession() as session:

            async with session.post(
                URL,
                json=payload,
            ) as response:

                print("HTTP STATUS:", response.status)
                print()

                async for raw_line in response.content:

                    line = (
                        raw_line
                        .decode("utf-8")
                        .strip()
                    )

                    if not line:
                        continue

                    print("CHUNK:")
                    print(line)
                    print()

    except Exception as e:

        print()
        print("=" * 60)
        print("ОШИБКА")
        print("=" * 60)

        print(repr(e))


if __name__ == "__main__":
    asyncio.run(main())