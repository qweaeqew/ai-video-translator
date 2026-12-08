from __future__ import annotations

import logging
import os
import threading
from pathlib import Path

from . import config  # noqa: F401  (sets PATH for ffmpeg before gigaam is imported)
from .subtitles import words_from_segments
from .types import ASRResult, Segment, Word

logger = logging.getLogger(__name__)

_MODEL = None
_MODEL_DEVICE: str | None = None
_LOCK = threading.Lock()
MODEL_NAME = "GigaAM-Multilingual-v2 (RNN-T)"


def is_loaded() -> bool:
    return _MODEL is not None


def model_device() -> str | None:
    return _MODEL_DEVICE


def load_model():
    global _MODEL, _MODEL_DEVICE
    with _LOCK:
        if _MODEL is not None:
            return _MODEL

        import torch
        import gigaam

        requested = os.environ.get("VT_DEVICE", "auto").lower()
        if requested == "cpu":
            device = "cpu"
        elif requested == "cuda":
            device = "cuda"
        else:
            device = "cuda" if torch.cuda.is_available() else "cpu"
        if device == "cuda" and not torch.cuda.is_available():
            logger.warning("CUDA недоступна, GigaAM будет работать на CPU")
            device = "cpu"

        logger.info("Загружаю %s на %s", MODEL_NAME, device)
        _MODEL = gigaam.load_model(
            "multilingual_v2_rnnt",
            fp16_encoder=device == "cuda",
            device=device,
            language="auto",
        )
        _MODEL_DEVICE = device
        if device == "cuda":
            logger.info("GigaAM загружена: %s", torch.cuda.get_device_name(0))
        return _MODEL


def transcribe(wav_path: str | Path, language: str = "auto") -> ASRResult:
    """Run long-form ASR with word-level timestamps."""
    model = load_model()
    language = language or "auto"
    logger.info("Распознавание: %s (language=%s)", Path(wav_path).name, language)
    result = model.transcribe_longform(
        str(wav_path),
        word_timestamps=True,
        language=language,
        fr_batch_size=16,
    )

    # Dual-head model returns a dict: use the formatted ("e2e") head, unless empty.
    if isinstance(result, dict):
        e2e = result.get("e2e")
        head = e2e if e2e is not None and getattr(e2e, "segments", None) else (
            result.get("raw") or next(iter(result.values()), None)
        )
    else:
        head = result
    if head is None:
        return ASRResult(text="")

    segments = [
        Segment(
            text=(getattr(seg, "text", "") or "").strip(),
            start=float(getattr(seg, "start", 0.0) or 0.0),
            end=float(getattr(seg, "end", 0.0) or 0.0),
        )
        for seg in getattr(head, "segments", [])
        if (getattr(seg, "text", "") or "").strip()
    ]

    words: list[Word] = []
    for word in getattr(head, "words", None) or []:
        text = (getattr(word, "text", "") or "").strip()
        if not text:
            continue
        words.append(
            Word(
                text=text,
                start=float(getattr(word, "start", 0.0) or 0.0),
                end=float(getattr(word, "end", 0.0) or 0.0),
            )
        )

    if not words and segments:
        logger.warning("Модель не вернула таймкоды слов, использую посегментную оценку")
        words = words_from_segments(segments)

    text = " ".join(seg.text for seg in segments).strip()
    logger.info("Распознано сегментов: %d, слов: %d", len(segments), len(words))
    return ASRResult(text=text, words=words, segments=segments)
