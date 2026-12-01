# core/llm_lock.py

import asyncio


# Общий замок для всех обращений к локальной LLM.
#
# LM Studio / llama.cpp должны получать только один
# inference-запрос одновременно.
LLM_LOCK = asyncio.Lock()