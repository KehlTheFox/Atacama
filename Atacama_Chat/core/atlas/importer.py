"""Text/TXT input preparation for Atlas Compiler."""
from __future__ import annotations

from pathlib import Path
from config import ATLAS_SINGLE_REQUEST_CHARS, ATLAS_DOCUMENT_PART_CHARS


def read_txt(path: str | Path) -> str:
    path = Path(path)
    if path.suffix.lower() != ".txt":
        raise ValueError("Atlas Importer на первом этапе принимает только TXT-файлы.")
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError("TXT-файл пуст.")
    return text


def split_document(text: str, *, single_limit: int | None = None, part_size: int | None = None) -> list[str]:
    """Split technically by character count, preferring nearby paragraph/sentence boundaries."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Документ пуст.")
    single_limit = ATLAS_SINGLE_REQUEST_CHARS if single_limit is None else int(single_limit)
    part_size = ATLAS_DOCUMENT_PART_CHARS if part_size is None else int(part_size)
    if single_limit < 1 or part_size < 1:
        raise ValueError("Порог и размер части должны быть положительными числами.")
    if len(text) <= single_limit:
        return [text.strip()]

    parts, remaining = [], text.strip()
    while len(remaining) > part_size:
        lower = max(1, int(part_size * 0.65))
        upper = min(len(remaining), int(part_size * 1.15))
        candidates = []
        for marker in ("\n\n", "\n", ". ", "! ", "? ", "; "):
            pos = remaining.rfind(marker, lower, upper)
            if pos >= 0:
                candidates.append(pos + len(marker))
        cut = max(candidates) if candidates else part_size
        piece = remaining[:cut]
        if not piece.strip():
            cut = part_size
            piece = remaining[:cut]
        parts.append(piece)
        remaining = remaining[cut:]
    if remaining.strip():
        parts.append(remaining)
    return parts
