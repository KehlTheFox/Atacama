
# HELP MODULE

# -------------------------------------------------
# Тестирует активную LLM на умение работать с tool use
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
                        "type": "string"
                    }
                },
                "required": ["expression"]
            }
        }
    }
]


async def main():

    # -----------------------------------------
    # Первый запрос
    # -----------------------------------------

    messages = [
        {
            "role": "user",
            "content": "Сколько будет 25 умножить на 17?"
        }
    ]

    payload = {
        "model": "local-model",
        "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
        "stream": False,
        "temperature": 0.0,
    }

    print("=" * 60)
    print("ПЕРВЫЙ ЗАПРОС")
    print("=" * 60)

    async with aiohttp.ClientSession() as session:

        async with session.post(URL, json=payload) as response:
            data = await response.json()

    print(json.dumps(data, ensure_ascii=False, indent=2))

    message = data["choices"][0]["message"]

    tool_call = message["tool_calls"][0]

    tool_id = tool_call["id"]

    print()
    print("TOOL ID:")
    print(tool_id)

    # -----------------------------------------
    # Эмулируем работу инструмента
    # -----------------------------------------

    tool_result = "425"

    messages.append(message)

    messages.append({
        "role": "tool",
        "tool_call_id": tool_id,
        "content": tool_result
    })

    print()
    print("=" * 60)
    print("ВТОРОЙ ЗАПРОС")
    print("=" * 60)

    print(json.dumps(messages, ensure_ascii=False, indent=2))

    second_payload = {
        "model": "local-model",
        "messages": messages,
        "stream": False,
        "temperature": 0.0,
    }

    async with aiohttp.ClientSession() as session:

        async with session.post(
            URL,
            json=second_payload
        ) as response:

            second_data = await response.json()

    print()
    print("=" * 60)
    print("ФИНАЛЬНЫЙ ОТВЕТ")
    print("=" * 60)

    print(json.dumps(
        second_data,
        ensure_ascii=False,
        indent=2
    ))


if __name__ == "__main__":
    asyncio.run(main())