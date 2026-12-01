# core/tools/web_browser.py

import asyncio

from urllib.parse import urlparse

from playwright.async_api import (
    async_playwright,
)

from .web_sources import (
    is_trusted_url,
)


# -------------------------------------------------
# Настройки
# -------------------------------------------------

BROWSER_TIMEOUT = 15000

MAX_PAGE_TEXT = 12000
MAX_LINKS = 40


# -------------------------------------------------
# Очистка текста
# -------------------------------------------------

def _clean_text(
        text: str,
) -> str:
    lines = []

    for line in text.splitlines():
        line = line.strip()

        if not line:
            continue

        lines.append(line)

    return "\n".join(lines)


# -------------------------------------------------
# Проверка URL
# -------------------------------------------------

def _validate_url(
        url: str,
) -> str | None:
    try:
        parsed = urlparse(url)

        if parsed.scheme not in {
            "http",
            "https",
        }:
            return (
                "Ошибка: разрешены только "
                "HTTP и HTTPS URL."
            )

        if not parsed.netloc:
            return (
                "Ошибка: некорректный URL."
            )

        if not is_trusted_url(url):
            return (
                "Ошибка: этот URL находится "
                "вне списка доверенных источников "
                "и не может быть открыт."
            )

        return None

    except Exception:
        return (
            "Ошибка: некорректный URL."
        )


# -------------------------------------------------
# Общая функция открытия страницы
# -------------------------------------------------

async def _open_page(
        url: str,
) -> str:
    validation_error = _validate_url(
        url
    )

    if validation_error:
        print(
            f"[WEB] Blocked URL: {url}"
        )

        return validation_error

    print(
        f"[WEB] Opening: {url}"
    )

    try:
        async with async_playwright() as p:

            browser = await p.chromium.launch(
                headless=True
            )

            try:
                page = await browser.new_page()

                await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=BROWSER_TIMEOUT,
                )

                await page.wait_for_timeout(
                    500
                )

                title = await page.title()

                # -------------------------------------------------
                # Удаляем элементы, которые не нужны
                # -------------------------------------------------

                await page.evaluate(
                    """
                    () => {
                        const selectors = [
                            'script',
                            'style',
                            'noscript',
                            'svg',
                            'canvas'
                        ];

                        for (const selector of selectors) {
                            document
                                .querySelectorAll(selector)
                                .forEach(el => el.remove());
                        }
                    }
                    """
                )

                # -------------------------------------------------
                # Основной текст страницы
                # -------------------------------------------------

                body_text = await page.locator(
                    "body"
                ).inner_text()

                body_text = _clean_text(
                    body_text
                )

                if len(body_text) > MAX_PAGE_TEXT:
                    body_text = (
                        body_text[
                            :MAX_PAGE_TEXT
                        ]
                        + "\n\n"
                        "[Текст страницы "
                        "обрезан по лимиту.]"
                    )

                # -------------------------------------------------
                # Ссылки
                # -------------------------------------------------

                links = []

                elements = await page.locator(
                    "a[href]"
                ).all()

                for element in elements:
                    try:
                        href = await element.get_attribute(
                            "href"
                        )

                        text = await element.inner_text()

                        if not href:
                            continue

                        href = href.strip()

                        if not href:
                            continue

                        # -------------------------------------------------
                        # Превращаем относительные URL в абсолютные
                        # -------------------------------------------------

                        absolute_url = await page.evaluate(
                            """
                            (href) => {
                                try {
                                    return new URL(
                                        href,
                                        document.baseURI
                                    ).href;
                                } catch {
                                    return null;
                                }
                            }
                            """,
                            href,
                        )

                        if not absolute_url:
                            continue

                        text = _clean_text(
                            text
                        )

                        # -------------------------------------------------
                        # Показываем модели только доверенные ссылки.
                        # -------------------------------------------------

                        if not is_trusted_url(
                                absolute_url
                        ):
                            continue

                        # -------------------------------------------------
                        # Не добавляем пустые ссылки
                        # -------------------------------------------------

                        if not text:
                            text = absolute_url

                        links.append({
                            "text": text,
                            "url": absolute_url,
                        })

                        if len(links) >= MAX_LINKS:
                            break

                    except Exception:
                        continue

                # -------------------------------------------------
                # Формирование результата
                # -------------------------------------------------

                result = [
                    "=== WEB PAGE ===",
                    f"URL: {url}",
                    f"Title: {title}",
                    "",
                    "=== TEXT ===",
                    body_text,
                    "",
                    "=== LINKS ===",
                ]

                if links:
                    for index, link in enumerate(
                            links,
                            start=1,
                    ):
                        result.append(
                            f"[{index}] "
                            f"{link['text']} "
                            f"-> "
                            f"{link['url']}"
                        )
                else:
                    result.append(
                        "Доверенных ссылок "
                        "на странице не найдено."
                    )

                return "\n".join(
                    result
                )

            finally:
                await browser.close()

    except asyncio.TimeoutError:
        print(
            f"[WEB] Timeout: {url}"
        )

        return (
            "Ошибка: страница не успела "
            "загрузиться в установленный "
            "лимит времени."
        )

    except Exception as e:
        print(
            f"[WEB] Error opening {url}: {e}"
        )

        return (
            "Ошибка при открытии страницы: "
            f"{e}"
        )


# -------------------------------------------------
# Web Search
# -------------------------------------------------

async def web_search(
        url: str,
) -> str:
    """
    Вход в веб-поиск.

    Модель самостоятельно выбирает
    доверенный источник и формирует URL.
    """

    print(
        f"[WEB SEARCH] URL selected by LLM: "
        f"{url}"
    )

    return await _open_page(
        url
    )


# -------------------------------------------------
# Web Open
# -------------------------------------------------

async def web_open(
        url: str,
) -> str:
    """
    Открывает конкретную страницу,
    выбранную моделью.
    """

    print(
        f"[WEB OPEN] URL selected by LLM: "
        f"{url}"
    )

    return await _open_page(
        url
    )