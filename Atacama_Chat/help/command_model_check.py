# HELP MODULE
import asyncio
import json
import requests
import psutil

from pynvml import (
                    nvmlInit, nvmlDeviceGetCount,
                    nvmlDeviceGetHandleByIndex, nvmlDeviceGetMemoryInfo,
                    nvmlShutdown
                )

LM_STUDIO_URL = "http://localhost:1234/api/v1/models"
LM_STUDIO_LOAD_URL = "http://localhost:1234/api/v1/models/load"
LM_STUDIO_UNLOAD_URL = "http://localhost:1234/api/v1/models/unload"

# Значения параметров загрузки по умолчанию
DEFAULT_LOAD_CONFIG = {
    "context_length": 40000,
    "eval_batch_size": 2048,
    "flash_attention": True,
    "num_experts": 8,
    "offload_kv_cache_to_gpu": True,
    "echo_load_config": True,
}

DEFAULT_EMBEDDING_LOAD_CONFIG = {
    "context_length": 5000,
    "echo_load_config": True,
}



def _fetch_models_sync() -> dict:
    """Синхронная функция запроса списка моделей через requests."""
    response = requests.get(LM_STUDIO_URL, timeout=5.0)
    return response.json()


def _unload_model_sync(instance_id: str) -> dict:
    """Синхронный POST-запрос на выгрузку модели из памяти."""
    payload = {"instance_id": instance_id}
    headers = {"Content-Type": "application/json"}

    response = requests.post(
        LM_STUDIO_UNLOAD_URL,
        json=payload,
        headers=headers,
        timeout=30.0,
    )
    return response.json()


def _unload_all_active_models_sync() -> list[str]:
    """Находит все загруженные модели и выгружает их."""
    unloaded_ids = []
    try:
        data = _fetch_models_sync()
        models = data.get("models", [])

        for model in models:
            loaded_instances = model.get("loaded_instances", [])
            for instance in loaded_instances:
                instance_id = instance.get("id")
                if instance_id:
                    _unload_model_sync(instance_id)
                    unloaded_ids.append(instance_id)
    except Exception as e:
        print(f"[DEBUG LM Studio] Ошибка при выгрузке моделей: {e}")

    return unloaded_ids


async def unload_all_models() -> str:
    try:
        unloaded_ids = await asyncio.to_thread(_unload_all_active_models_sync)

        if not unloaded_ids:
            return "ℹ️ Активных моделей для выгрузки не найдено."

        unloaded_list = ", ".join([f"<code>{m}</code>" for m in unloaded_ids])
        return f"✅ Модели выгружены из памяти:\n{unloaded_list}"

    except Exception as e:
        return f"❌ Ошибка выгрузки моделей: {e}"


async def get_models_list() -> str:
    """Асинхронная обёртка для получения списка моделей."""
    try:
        data = await asyncio.to_thread(_fetch_models_sync)

        models = data.get("models", [])
        if not models:
            return "ℹ️ Список моделей пуст или не получен."

        models_text = "<b>🤖 Доступные модели LM Studio:</b>\n\n"

        for idx, model in enumerate(models, 1):
            display_name = model.get("display_name") or model.get(
                "key", "Без названия"
            )
            model_type = model.get("type", "llm").upper()
            params = model.get("params_string") or ""
            quant = model.get("quantization", {}).get("name", "")

            loaded_instances = model.get("loaded_instances", [])
            is_loaded = len(loaded_instances) > 0

            status_icon = (
                "🟢 <b>[АКТИВНА]</b>" if is_loaded else "⚪ <i>[На диске]</i>"
            )

            extra_info = []
            if params:
                extra_info.append(params)
            if quant:
                extra_info.append(quant)

            extra_str = f" ({', '.join(extra_info)})" if extra_info else ""

            models_text += (
                f"{idx}. {status_icon} <b>{display_name}</b>{extra_str}\n"
                f"    └ Key: <code>{model.get('key')}</code>\n\n"
            )

        return models_text

    except requests.exceptions.RequestException as e:
        return f"❌ Ошибка подключения к LM Studio: {e}"
    except Exception as e:
        return f"❌ Ошибка обработки ответа от LM Studio: {e}"


def _load_model_sync(model_key: str, custom_config: dict = None, force_unload: bool = False) -> tuple[dict, list[str]]:
    """
    1. При force_unload=True выгружает все активные модели.
    2. Выполняет POST-запрос на загрузку нужной модели.
    """
    unloaded_models = []
    if force_unload:
        unloaded_models = _unload_all_active_models_sync()

    config = DEFAULT_LOAD_CONFIG.copy()
    if custom_config:
        config.update(custom_config)

    # Для embedding-моделей LM Studio не поддерживает LLM-specific параметры
    if "bge" in model_key.lower() or "embed" in model_key.lower():
        config = DEFAULT_EMBEDDING_LOAD_CONFIG.copy()
        if custom_config:
            config.update(custom_config)

    payload = {"model": model_key, **config}
    headers = {"Content-Type": "application/json"}

    response = requests.post(
        LM_STUDIO_LOAD_URL,
        json=payload,
        headers=headers,
        timeout=180.0,
    )
    return response.json(), unloaded_models


async def load_model(model_key: str, custom_config: dict = None, force_unload: bool = False) -> str:
    """Асинхронная обёртка для очистки памяти и загрузки новой модели."""
    try:
        data, unloaded_models = await asyncio.to_thread(
            _load_model_sync, model_key, custom_config, force_unload
        )

        unloaded_info = ""
        if unloaded_models:
            unloaded_list = ", ".join([f"<code>{m}</code>" for m in unloaded_models])
            unloaded_info = f"🗑 <b>Выгружены из памяти:</b> {unloaded_list}\n\n"

        if data.get("status") == "loaded":
            instance_id = data.get("instance_id", model_key)
            load_time = data.get("load_time_seconds", 0)
            model_type = data.get("type", "llm").upper()
            applied_config = data.get("load_config", {})

            ctx = applied_config.get("context_length", "N/A")
            flash_att = "Да" if applied_config.get("flash_attention") else "Нет"
            kv_gpu = "Да" if applied_config.get("offload_kv_cache_to_gpu") else "Нет"

            # ==========================================
            # Мониторинг RAM и VRAM
            # ==========================================
            ram_str = "N/A"
            vram_str = "N/A"
            try:
                ram = psutil.virtual_memory()
                ram_used_gb = ram.used / (1024**3)
                ram_free_gb = ram.available / (1024**3)
                ram_total_gb = ram.total / (1024**3)
                ram_str = f"{ram_used_gb:.1f} GB использовано | {ram_free_gb:.1f} GB свободно | Всего {ram_total_gb:.1f} GB)"

                nvmlInit()
                gpu_count = nvmlDeviceGetCount()
                vram_lines = []
                for i in range(gpu_count):
                    handle = nvmlDeviceGetHandleByIndex(i)
                    mem = nvmlDeviceGetMemoryInfo(handle)
                    used_gb = mem.used / (1024**3)
                    free_gb = mem.free / (1024**3)
                    total_gb = used_gb + free_gb
                    vram_lines.append(f"GPU {i}: {used_gb:.1f} GB использовано | {free_gb:.1f} GB свободно | Всего {total_gb:.1f} GB)")
                nvmlShutdown()
                vram_str = "<br>".join(vram_lines)
            except Exception:
                pass  # Оставляем N/A, если нет доступа к GPU или библиотек
            # ==========================================

            return (
                f"{unloaded_info}"
                f"✅ <b>Модель успешно загружена!</b>\n\n"
                f"• <b>ID:</b> <code>{instance_id}</code>\n"
                f"• <b>Тип:</b> {model_type}\n"
                f"• <b>Время загрузки:</b> {load_time:.2f} сек.\n"
                f"• <b>Context Length:</b> {ctx}\n"
                f"• <b>Flash Attention:</b> {flash_att}\n"
                f"• <b>KV Cache on GPU:</b> {kv_gpu}\n"
                f"• <b>TOTAL RAM:</b> {ram_str}\n"
                f"• <b>TOTAL VRAM:</b> {vram_str}"
            )
        elif "error" in data:
            return f"{unloaded_info}❌ <b>Ошибка LM Studio:</b> {data.get('error')}"
        else:
            return f"{unloaded_info}⚠️ <b>Ответ LM Studio:</b>\n<code>{json.dumps(data, ensure_ascii=False, indent=2)}</code>"

    except requests.exceptions.RequestException as e:
        return f"❌ Ошибка сетевого запроса к LM Studio: {e}"
    except Exception as e:
        return f"❌ Произошла ошибка при загрузке модели: {e}"

