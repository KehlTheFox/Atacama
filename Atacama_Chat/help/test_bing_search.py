import asyncio

from playwright.async_api import async_playwright


SEARCH_URL = "https://www.bing.com/search?q="
BROWSER_TIMEOUT = 15000
MAX_RESULTS = 8


async def test_bing_search(query: str):
    print(f"=== BING SEARCH ===")
    print(f"Query: {query}")
    print()

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)

        page = await browser.new_page()
        page.set_default_timeout(BROWSER_TIMEOUT)

        try:
            from urllib.parse import quote_plus

            url = SEARCH_URL + quote_plus(query)

            print(f"[WEB] Opening: {url}")

            await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=BROWSER_TIMEOUT,
            )

            await page.wait_for_timeout(1000)

            print(f"[WEB] Final URL: {page.url}")
            print(f"[WEB] Title: {await page.title()}")

            # Показываем, что реально пришло от Bing.
            html = await page.content()

            print(f"[WEB] HTML length: {len(html)}")

            results = []

            result_nodes = await page.locator("li.b_algo").all()

            print(
                f"[WEB] Found result nodes: {len(result_nodes)}"
            )
            print()

            for node in result_nodes:
                if len(results) >= MAX_RESULTS:
                    break

                try:
                    link = node.locator("h2 a")

                    if await link.count() == 0:
                        continue

                    title = (await link.inner_text()).strip()
                    result_url = await link.get_attribute("href")

                    if not title or not result_url:
                        continue

                    snippet = ""

                    snippet_node = node.locator(".b_caption p")

                    if await snippet_node.count():
                        snippet = (
                            await snippet_node.inner_text()
                        ).strip()

                    results.append({
                        "title": title,
                        "url": result_url,
                        "snippet": snippet,
                    })

                except Exception as e:
                    print(
                        f"[WEB] Failed to parse result: {e}"
                    )

            if not results:
                print(
                    "[WEB] No results were parsed."
                )

                # Сохраняем страницу для диагностики.
                with open(
                    "debug_bing.html",
                    "w",
                    encoding="utf-8",
                ) as f:
                    f.write(html)

                print(
                    "[WEB] Saved page to debug_bing.html"
                )

                return

            print("=== RESULTS ===")
            print()

            for index, result in enumerate(
                results,
                start=1,
            ):
                print(f"{index}. {result['title']}")
                print(f"   URL: {result['url']}")

                if result["snippet"]:
                    print(
                        f"   {result['snippet']}"
                    )

                print()

        finally:
            await browser.close()


async def main():
    await test_bing_search(
        "Python programming language"
    )


if __name__ == "__main__":
    asyncio.run(main())