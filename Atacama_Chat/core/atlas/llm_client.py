"""Small LM Studio client used by Atlas Compiler (does not import Agent Core)."""
from __future__ import annotations

import aiohttp

from config import (
    LLM_BASE_URL,
    LLM_MODEL,
    ATLAS_COMPILER_TIMEOUT,
    ATLAS_COMPILER_MAX_OUTPUT_TOKENS,
    ATLAS_COMPILER_TEMPERATURE,
    TOP_K,
    TOP_P,
    MIN_P,
)
from core.llm_lock import LLM_LOCK


class AtlasLLMError(RuntimeError):
    pass


async def complete_json(system_prompt: str, user_prompt: str) -> str:
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": ATLAS_COMPILER_TEMPERATURE,
        "max_tokens": ATLAS_COMPILER_MAX_OUTPUT_TOKENS,
        "top_k": TOP_K,
        "top_p": TOP_P,
        "min_p": MIN_P,
        "stream": False,
    }
    timeout = aiohttp.ClientTimeout(total=ATLAS_COMPILER_TIMEOUT)
    url = f"{LLM_BASE_URL.rstrip('/')}/chat/completions"
    try:
        async with LLM_LOCK:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, json=payload) as response:
                    body = await response.text()
                    if response.status != 200:
                        raise AtlasLLMError(f"LM Studio вернула HTTP {response.status}: {body[:1200]}")
        import json
        data = json.loads(body)
        choices = data.get("choices") or []
        if not choices:
            raise AtlasLLMError("LM Studio вернула ответ без choices.")
        content = (choices[0].get("message") or {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise AtlasLLMError("LM Studio вернула пустой ответ.")
        return content.strip()
    except AtlasLLMError:
        raise
    except Exception as exc:
        raise AtlasLLMError(f"Ошибка обращения к LM Studio: {exc}") from exc
