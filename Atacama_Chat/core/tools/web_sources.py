# core/tools/web_sources.py

from urllib.parse import urlparse


# -------------------------------------------------
# Доверенные источники
# -------------------------------------------------

SOURCES = {
    "wikipedia": {
        "name": "Wikipedia",
        "domains": {
            "ru.wikipedia.org",
            "en.wikipedia.org",
        },
        "url": "https://ru.wikipedia.org/",
        "description": (
            "Общая энциклопедическая информация "
            "по широкому кругу тем."
        ),
    },

    "python_docs": {
        "name": "Python Documentation",
        "domains": {
            "docs.python.org",
        },
        "url": "https://docs.python.org/3/",
        "description": (
            "Официальная документация Python."
        ),
    },
}


# -------------------------------------------------
# Список разрешённых доменов
# -------------------------------------------------

def get_allowed_domains() -> set[str]:
    domains = set()

    for source in SOURCES.values():
        domains.update(
            source["domains"]
        )

    return domains


# -------------------------------------------------
# Проверка URL
# -------------------------------------------------

def is_trusted_url(url: str) -> bool:
    try:
        parsed = urlparse(url)

        if parsed.scheme not in {
            "http",
            "https",
        }:
            return False

        hostname = (
            parsed.hostname
            or ""
        ).lower()

        if not hostname:
            return False

        allowed_domains = (
            get_allowed_domains()
        )

        # Разрешаем сам домен и его поддомены.
        for domain in allowed_domains:
            if (
                hostname == domain
                or hostname.endswith(
                    "." + domain
                )
            ):
                return True

        return False

    except Exception:
        return False


# -------------------------------------------------
# Формирование каталога для описания web_search
# -------------------------------------------------

def format_sources_for_tool() -> str:
    lines = [
        "Доступные доверенные источники:",
        "",
    ]

    for source in SOURCES.values():
        lines.append(
            f"{source['name']}"
        )

        lines.append(
            f"Главная страница: "
            f"{source['url']}"
        )

        lines.append(
            f"Назначение: "
            f"{source['description']}"
        )

        lines.append("")

    return "\n".join(lines).strip()