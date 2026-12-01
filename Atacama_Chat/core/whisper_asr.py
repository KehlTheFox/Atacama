# core/whisper_asr.py

"""Локальное распознавание Telegram voice/audio через faster-whisper."""

import io
import threading

from faster_whisper import WhisperModel

from config import (
    WHISPER_MODEL,
    WHISPER_DEVICE,
    WHISPER_COMPUTE_TYPE,
    WHISPER_CPU_THREADS,
    WHISPER_LANGUAGE,
    WHISPER_BEAM_SIZE,
)


_MODEL = None
_ASR_LOCK = threading.Lock()


def transcribe_audio_bytes(audio_bytes: bytes) -> str:
    """Распознаёт аудио из памяти и возвращает только текст.

    Модель загружается при первом вызове и затем переиспользуется.
    Блокировка сериализует распознавание, чтобы несколько голосовых
    не запускали конкурирующие вычисления на CPU.
    """
    if not audio_bytes:
        return ""

    global _MODEL

    with _ASR_LOCK:
        if _MODEL is None:
            print(
                "[WHISPER] Loading model: "
                f"{WHISPER_MODEL}, {WHISPER_DEVICE}, "
                f"{WHISPER_COMPUTE_TYPE}, "
                f"{WHISPER_CPU_THREADS} threads"
            )

            _MODEL = WhisperModel(
                WHISPER_MODEL,
                device=WHISPER_DEVICE,
                compute_type=WHISPER_COMPUTE_TYPE,
                cpu_threads=WHISPER_CPU_THREADS,
                num_workers=1,
            )

            print("[WHISPER] Model loaded.")

        audio_stream = io.BytesIO(audio_bytes)

        segments, info = _MODEL.transcribe(
            audio_stream,
            language=WHISPER_LANGUAGE,
            beam_size=WHISPER_BEAM_SIZE,
            vad_filter=True,
        )

        # transcribe() возвращает ленивый генератор: распознавание
        # фактически выполняется во время прохода по segments.
        transcript = "".join(
            segment.text for segment in segments
        ).strip()

        print(
            "[WHISPER] Finished: "
            f"language={info.language}, "
            f"probability={info.language_probability:.3f}"
        )

        return transcript
