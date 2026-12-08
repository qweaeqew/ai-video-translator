from __future__ import annotations

import json
import logging
import math
import queue
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from . import asr
from .config import OUTPUTS_DIR, require_ffmpeg
from .ffmpeg_tools import (
    embed_subtitles,
    extract_audio,
    iter_burn_subtitles,
    probe_media,
)
from .languages import LANGUAGES
from .engine_backend import ENGINE_LABEL, MODEL_LABEL, MODEL_LICENSE, MODEL_SIZE_GB
from .subtitles import (
    build_cues,
    to_ass,
    to_plain_text,
    to_srt,
    to_vtt,
    words_from_segments,
)
from .translate import GigaChatTranslator
from .types import Cue, JobOptions, JobResult, ProgressEvent

logger = logging.getLogger(__name__)


def _await_future(
    future: Future,
    *,
    start: float,
    end: float,
    message: str,
    estimate_seconds: float,
) -> Iterator[ProgressEvent]:
    """Yield smooth progress while a blocking model call runs in a worker."""
    began = time.monotonic()
    while not future.done():
        elapsed = time.monotonic() - began
        if estimate_seconds > 0:
            fraction = start + (end - start) * (1.0 - math.exp(-elapsed / estimate_seconds))
            fraction = min(end - 0.005, fraction)
            indeterminate = False
        else:
            fraction = start
            indeterminate = True
        yield ProgressEvent(
            fraction=fraction,
            message=f"{message} · {elapsed:.0f} с",
            indeterminate=indeterminate,
        )
        time.sleep(1.0)
    return future.result()


def _detect_language(text: str) -> tuple[Optional[str], float]:
    """Best-effort language ID for display and same-language shortcuts."""
    try:
        from langdetect import DetectorFactory, detect_langs

        DetectorFactory.seed = 0
        sample = " ".join(text.split())
        if len(sample) < 80:
            return None, 0.0
        for candidate in detect_langs(sample[:6000]):
            code = candidate.lang.lower()
            if code in LANGUAGES:
                return code, float(candidate.prob)
    except Exception as exc:
        logger.debug("Определение языка не удалось: %s", exc)
    return None, 0.0


def _safe_slug(name: str, fallback: str = "video") -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")
    return (slug[:40] or fallback).strip("_") or fallback


def _create_job_dir(options: JobOptions) -> Path:
    base = Path(options.output_dir) if options.output_dir else OUTPUTS_DIR
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug = _safe_slug(Path(options.input_path).stem)
    candidate = base / f"{stamp}_{slug}"
    counter = 2
    while candidate.exists():
        candidate = base / f"{stamp}_{slug}_{counter}"
        counter += 1
    candidate.mkdir(parents=True)
    return candidate


def translate_video(options: JobOptions) -> Iterator[ProgressEvent]:
    """Full pipeline. Yields progress; the final event carries JobResult."""
    started = time.monotonic()
    input_path = Path(options.input_path)
    if not input_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {input_path}")
    require_ffmpeg()
    if options.source != "auto" and options.source not in LANGUAGES:
        raise ValueError(f"Неподдерживаемый исходный язык: {options.source}")
    if options.target not in LANGUAGES:
        raise ValueError(f"Неподдерживаемый целевой язык: {options.target}")

    job_dir = _create_job_dir(options)
    audio_path = job_dir / "audio.wav"
    warnings: list[str] = []

    yield ProgressEvent(0.01, "Читаю параметры видео…")
    media = probe_media(input_path)
    if not media.has_audio:
        raise RuntimeError("В файле нет аудиодорожки — распознавать нечего.")
    if media.has_video:
        media_label = f"Видео: {media.width}×{media.height}, {media.duration:.0f} с."
    else:
        media_label = f"Аудио: {media.duration:.0f} с."
    yield ProgressEvent(0.03, f"{media_label} Извлекаю аудио…")
    extract_audio(input_path, audio_path)
    yield ProgressEvent(0.07, "Аудио извлечено (16 кГц, моно).")

    # ---- ASR -------------------------------------------------------------
    if not asr.is_loaded():
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(asr.load_model)
            yield from _await_future(
                future,
                start=0.08,
                end=0.19,
                message="Загружаю GigaAM-Multilingual-v2 (первый запуск может занять несколько минут)",
                estimate_seconds=25.0,
            )

    asr_estimate = max(12.0, media.duration * 0.35)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(asr.transcribe, audio_path, options.source)
        asr_result = yield from _await_future(
            future,
            start=0.19,
            end=0.52,
            message="Распознаю речь",
            estimate_seconds=asr_estimate,
        )
    yield ProgressEvent(
        0.54,
        f"Распознано: {len(asr_result.segments)} фрагментов, {len(asr_result.words)} слов.",
    )

    # ---- Cue building ----------------------------------------------------
    cues = build_cues(
        asr_result.words,
        max_chars=options.max_chars,
        max_lines=2,
        max_duration=7.0,
        audio_duration=media.duration or None,
    )
    if not cues and asr_result.segments:
        cues = build_cues(
            words_from_segments(asr_result.segments),
            max_chars=options.max_chars,
            max_lines=2,
            max_duration=7.0,
            audio_duration=media.duration or None,
        )
    if not cues:
        raise RuntimeError("Речь не найдена или модель не вернула текст.")

    sample_text = " ".join(cue.text for cue in cues)
    if options.source != "auto":
        detected, confidence = options.source, 1.0
    else:
        detected, confidence = _detect_language(sample_text)
    detected_text = LANGUAGES[detected].ru_name if detected in LANGUAGES else "не определён"
    yield ProgressEvent(
        0.57,
        f"Сформировано {len(cues)} реплик. Язык: {detected_text}.",
    )

    # ---- Translation -----------------------------------------------------
    glossary = options.glossary
    if glossary:
        if not glossary.entries:
            warnings.append(f"Словарь «{glossary.name}» пуст — подсказки не используются.")
            yield ProgressEvent(0.575, f"Словарь «{glossary.name}» пуст — пропускаю.")
            glossary = None
        elif not glossary.applies_to(options.target):
            warning = (
                f"Словарь «{glossary.name}» предназначен для языка "
                f"{LANGUAGES.get(glossary.target_lang, glossary.target_lang)} — "
                "для выбранного языка перевода он не используется."
            )
            warnings.append(warning)
            yield ProgressEvent(0.575, warning)
            glossary = None
        else:
            yield ProgressEvent(
                0.575,
                f"Словарь «{glossary.name}»: {len(glossary.entries)} терминов.",
            )

    same_language = options.target == options.source
    if same_language:
        glossary = None
        for cue in cues:
            cue.translation = cue.text
        yield ProgressEvent(
            0.90,
            "Исходный и целевой языки совпадают — перевод не требуется.",
        )
    else:
        translator = GigaChatTranslator()
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(translator.load)
            yield from _await_future(
                future,
                start=0.58,
                end=0.66,
                message=f"Загружаю {MODEL_LABEL} (первый раз ~{MODEL_SIZE_GB:.1f} ГБ)",
                estimate_seconds=300.0,
            )
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(translator.warmup, options.target)
            yield from _await_future(
                future,
                start=0.66,
                end=0.70,
                message="Прогреваю модель перевода",
                estimate_seconds=60.0,
            )

        texts = [cue.text for cue in cues]
        total = len(texts)
        done = 0
        events: queue.Queue = queue.Queue()
        began = time.monotonic()
        source_for_prompt = detected if detected in LANGUAGES else options.source

        def translate_worker() -> None:
            try:
                for start, translated in translator.iter_translate(
                    texts,
                    options.target,
                    glossary=glossary,
                    source_code=source_for_prompt,
                ):
                    events.put(("item", start, translated))
                events.put(("done", 0, []))
            except Exception as exc:  # propagated in the main thread
                events.put(("error", 0, exc))

        worker = threading.Thread(target=translate_worker, daemon=True)
        worker.start()
        while True:
            try:
                kind, start, payload = events.get(timeout=1.0)
            except queue.Empty:
                elapsed = time.monotonic() - began
                fraction = 0.70 + 0.24 * (done / max(1, total))
                yield ProgressEvent(
                    fraction,
                    f"Перевод на {LANGUAGES[options.target].ru_name.lower()}: "
                    f"{done}/{total} · {elapsed:.0f} с",
                )
                continue
            if kind == "item":
                for offset, value in enumerate(payload):
                    cues[start + offset].translation = value
                done = min(total, start + len(payload))
                fraction = 0.70 + 0.24 * (done / max(1, total))
                yield ProgressEvent(
                    fraction,
                    f"Перевод на {LANGUAGES[options.target].ru_name.lower()}: {done}/{total}",
                )
                continue
            if kind == "error":
                raise payload
            break
        yield ProgressEvent(0.94, "Перевод готов.")

    # ---- Subtitle files --------------------------------------------------
    yield ProgressEvent(0.95, "Сохраняю субтитры…")
    original_srt = job_dir / "original.srt"
    translated_srt = job_dir / "translated.srt"
    vtt_path = job_dir / "subtitles.vtt"
    ass_path = job_dir / "subs.ass"
    original_txt = job_dir / "original.txt"
    translated_txt = job_dir / "translated.txt"
    bilingual_srt: Optional[Path] = None

    original_srt.write_text(
        to_srt(cues, translated=False, max_chars=options.max_chars, max_lines=2),
        encoding="utf-8",
    )
    translated_srt.write_text(
        to_srt(cues, translated=True, max_chars=options.max_chars, max_lines=3),
        encoding="utf-8",
    )
    vtt_path.write_text(
        to_vtt(
            cues,
            translated=True,
            bilingual=options.bilingual,
            max_chars=options.max_chars,
            max_lines=3,
        ),
        encoding="utf-8",
    )
    original_txt.write_text(to_plain_text(cues, translated=False), encoding="utf-8")
    translated_txt.write_text(to_plain_text(cues, translated=True), encoding="utf-8")
    if options.bilingual:
        bilingual_srt = job_dir / "bilingual.srt"
        bilingual_srt.write_text(
            to_srt(
                cues,
                translated=True,
                bilingual=True,
                max_chars=options.max_chars,
                max_lines=3,
            ),
            encoding="utf-8",
        )

    ass_path.write_text(
        to_ass(
            cues,
            width=media.width or 1920,
            height=media.height or 1080,
            font_size=options.font_size,
            bilingual=options.bilingual,
            max_chars=options.max_chars,
            max_lines=3,
        ),
        encoding="utf-8",
    )

    if not options.keep_audio:
        audio_path.unlink(missing_ok=True)

    # ---- Subtitle track / burn-in ---------------------------------------
    video_path: Optional[Path] = None
    if options.burn_in:
        if not media.has_video:
            warnings.append("В файле нет видеодорожки: прожигание субтитров пропущено.")
        else:
            video_path = job_dir / "translated.mp4"
            yield ProgressEvent(0.96, "Прожигаю субтитры в видео…")
            try:
                for fraction, message in iter_burn_subtitles(
                    input_path,
                    ass_path,
                    video_path,
                    duration=media.duration,
                ):
                    yield ProgressEvent(0.96 + 0.035 * fraction, message)
            except Exception as exc:
                logger.exception("Не удалось прожигать субтитры")
                warnings.append(f"Не удалось прожигать субтитры: {exc}")
                video_path.unlink(missing_ok=True)
                video_path = None
    elif options.embed:
        if not media.has_video:
            warnings.append("В файле нет видеодорожки: дорожка субтитров не встроена.")
        else:
            subtitle_track = (
                bilingual_srt
                if options.bilingual and bilingual_srt is not None
                else translated_srt
            )
            yield ProgressEvent(0.96, "Встраиваю дорожку субтитров в видеофайл…")
            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(
                        embed_subtitles,
                        input_path,
                        subtitle_track,
                        job_dir,
                        basename="translated",
                        language_code=options.target,
                    )
                    video_path = yield from _await_future(
                        future,
                        start=0.96,
                        end=0.995,
                        message="Встраиваю дорожку субтитров",
                        estimate_seconds=15.0,
                    )
            except Exception as exc:
                logger.exception("Не удалось встроить дорожку субтитров")
                warnings.append(f"Не удалось встроить дорожку субтитров: {exc}")
                video_path = None

    elapsed = time.monotonic() - started
    metadata = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "input": str(input_path),
        "input_name": input_path.name,
        "source_requested": options.source,
        "target": options.target,
        "detected_language": detected,
        "detected_language_confidence": round(confidence, 3),
        "duration_sec": round(media.duration, 3),
        "media": {
            "width": media.width,
            "height": media.height,
            "fps": round(media.fps, 3),
            "has_video": media.has_video,
            "has_audio": media.has_audio,
        },
        "models": {
            "asr": "GigaAM-Multilingual-v2 (RNN-T)",
            "translation": MODEL_LABEL,
            "translation_license": MODEL_LICENSE,
            "translation_engine": ENGINE_LABEL,
        },
        "glossary": (
            {"name": glossary.name, "entries": len(glossary.entries)}
            if glossary
            else None
        ),
        "cues": len(cues),
        "options": {
            "embed": options.embed,
            "burn_in": options.burn_in,
            "bilingual": options.bilingual,
            "max_chars": options.max_chars,
            "font_size": options.font_size,
        },
        "warnings": warnings,
        "elapsed_sec": round(elapsed, 1),
        "files": {
            "original_srt": original_srt.name,
            "translated_srt": translated_srt.name,
            "vtt": vtt_path.name,
            "ass": ass_path.name,
            "bilingual_srt": bilingual_srt.name if bilingual_srt else None,
            "video": video_path.name if video_path else None,
        },
    }
    (job_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    result = JobResult(
        job_dir=job_dir,
        translated_srt=translated_srt,
        original_srt=original_srt,
        vtt=vtt_path,
        ass=ass_path,
        bilingual_srt=bilingual_srt,
        video_path=video_path,
        cues=cues,
        metadata=metadata,
        duration=media.duration,
        detected_language=detected,
        warnings=warnings,
    )
    yield ProgressEvent(1.0, "Готово!", result=result)
