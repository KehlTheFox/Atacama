# HELP MODULE

# -------------------------------------------------
# Тестирование web_browser.py
# -------------------------------------------------


import asyncio

from core.tools.web_browser import (
    web_search,
    web_open,
)


async def main():

    print("=== SEARCH ===")

    result = await web_search(
        "Python programming language"
    )

    print(result)

    print()
    print("=== OPEN ===")

    result = await web_open(
        "https://www.python.org/"
    )

    print(result)


asyncio.run(main())