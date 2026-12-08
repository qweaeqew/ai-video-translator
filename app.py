from __future__ import annotations

import argparse
import html
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Iterator, Optional

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import gradio as gr

from videotranslator.config import DICTIONARIES_DIR, OUTPUTS_DIR, ROOT_DIR
from videotranslator.glossary import (
    ANY_TARGET,
    Glossary,
    delete_glossary,
    glossary_choices,
    load_glossary,
    parse_rows,
    save_glossary,
)
from videotranslator.languages import (
    AUTO_CODE,
    LANGUAGES,
    format_duration,
    lang_name_ru,
    source_choices,
    target_choices,
)
from videotranslator.engine_backend import ENGINE_LABEL, MODEL_LABEL, MODEL_LICENSE, MODEL_SIZE_GB
from videotranslator.pipeline import translate_video
from videotranslator.types import JobOptions, JobResult

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("app")

VIDEO_TYPES = [
    ".mp4",
    ".mkv",
    ".mov",
    ".webm",
    ".avi",
    ".m4v",
    ".ts",
    ".flv",
    ".wmv",
    ".mpg",
    ".mpeg",
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".flac",
    ".ogg",
    ".opus",
]

CSS = """
.gradio-container {max-width: 1320px !important; margin: 0 auto !important;}
#vt-header {
  display: flex; align-items: center; gap: 18px; flex-wrap: wrap;
  padding: 24px 28px; margin: 4px 0 14px 0; border-radius: 22px;
  color: #fff; background: radial-gradient(1200px 400px at 0% 0%, #4338ca 0%, transparent 55%),
              linear-gradient(135deg, #111827 0%, #1e1b4b 55%, #312e81 100%);
  box-shadow: 0 18px 45px rgba(49, 46, 129, .22);
}
#vt-header .vt-icon {
  width: 58px; height: 58px; flex: 0 0 58px; display: grid; place-items: center;
  font-size: 28px; border-radius: 16px; background: rgba(255,255,255,.1);
  border: 1px solid rgba(255,255,255,.18);
}
#vt-header h1 {margin: 0; font-size: 30px; line-height: 1.15; letter-spacing: -.5px;}
#vt-header p {margin: 4px 0 0 0; opacity: .78; font-size: 14px;}
#vt-header .vt-badges {display: flex; gap: 8px; flex-wrap: wrap; margin-left: auto;}
#vt-header .vt-badges span {
  font-size: 11.5px; padding: 6px 10px; border-radius: 999px;
  background: rgba(255,255,255,.09); border: 1px solid rgba(255,255,255,.18);
  white-space: nowrap;
}
#vt-header .vt-badges .gpu {background: rgba(34,197,94,.18); border-color: rgba(34,197,94,.35);}
.vt-card {
  border: 1px solid var(--border-color-primary); border-radius: 18px;
  background: var(--block-background-fill); padding: 16px 18px !important;
  box-shadow: 0 10px 30px rgba(15, 23, 42, .05);
}
.vt-card h3 {margin-top: 2px !important;}
.vt-hint {font-size: 12.5px; color: var(--body-text-color-subdued); margin: -6px 0 10px 2px;}
.vt-note {font-size: 12px; color: var(--body-text-color-subdued); line-height: 1.5;}
.vt-progress-wrap {
  border: 1px solid var(--border-color-primary); border-radius: 14px;
  padding: 14px 16px; background: var(--block-background-fill);
}
.vt-progress-top {display: flex; justify-content: space-between; gap: 12px; align-items: baseline; margin-bottom: 9px;}
.vt-progress-message {font-size: 13.5px; font-weight: 600;}
.vt-progress-pct {font-size: 12px; color: var(--body-text-color-subdued); font-variant-numeric: tabular-nums;}
.vt-progress {height: 9px; background: var(--border-color-primary); border-radius: 999px; overflow: hidden;}
.vt-fill {height: 100%; width: 0%; border-radius: 999px;
  background: linear-gradient(90deg, #6366f1, #8b5cf6 55%, #ec4899);
  transition: width .35s ease;}
.vt-progress.is-indeterminate .vt-fill {width: 38%; animation: vt-slide 1.35s ease-in-out infinite;}
.vt-progress.is-done .vt-fill {background: linear-gradient(90deg, #10b981, #22c55e);}
.vt-progress.is-idle .vt-fill {width: 0;}
@keyframes vt-slide {0% {transform: translateX(-110%);} 100% {transform: translateX(300%);}}
.vt-log {
  margin-top: 12px; padding: 12px 14px; border-radius: 14px;
  background: #0b1120; color: #cbd5e1; border: 1px solid #1e293b;
  max-height: 250px; overflow-y: auto;
}
.vt-log-head {font-size: 10.5px; letter-spacing: .12em; text-transform: uppercase; color: #64748b; margin-bottom: 6px;}
.vt-log pre {margin: 0; white-space: pre-wrap; word-break: break-word;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; line-height: 1.55; color: #cbd5e1;}
#vt-run {
  min-height: 48px; font-size: 16px; font-weight: 700; border-radius: 12px;
  background: linear-gradient(135deg, #4f46e5, #7c3aed) !important; border: 0 !important;
  color: white !important; box-shadow: 0 10px 25px rgba(79, 70, 229, .28);
}
#vt-run:hover {filter: brightness(1.06);}
.vt-summary table {font-size: 12.5px;}
.vt-result h3 {margin: 0 0 6px 0; font-size: 20px;}
.vt-stats {display: flex; gap: 7px; flex-wrap: wrap; margin: 10px 0 8px 0;}
.vt-chip {
  font-size: 11.5px; padding: 5px 9px; border-radius: 999px;
  background: var(--block-background-fill); border: 1px solid var(--border-color-primary);
  color: var(--body-text-color);
}
.vt-chip.lang {border-color: rgba(99,102,241,.45); background: rgba(99,102,241,.12);}
.vt-path {font-size: 11.5px; color: var(--body-text-color-subdued); word-break: break-all; margin: 2px 0 10px;}
.vt-warning {
  font-size: 12.5px; padding: 9px 11px; border-radius: 10px; margin: 8px 0;
  background: rgba(245,158,11,.12); border: 1px solid rgba(245,158,11,.35);
}
.vt-preview {display: flex; flex-direction: column; gap: 0; margin-top: 8px;}
.vt-preview-row {
  display: flex; gap: 10px; padding: 9px 0;
  border-top: 1px solid var(--border-color-primary);
}
.vt-preview-row:first-child {border-top: 0;}
.vt-preview-time {
  flex: 0 0 38px; font-size: 10.5px; color: var(--body-text-color-subdued);
  font-variant-numeric: tabular-nums; padding-top: 2px;
}
.vt-preview-src {font-size: 12px; color: var(--body-text-color-subdued); line-height: 1.4; margin-bottom: 2px;}
.vt-preview-trans {font-size: 13px; line-height: 1.45; font-weight: 500;}
.vt-more {font-size: 11.5px; color: var(--body-text-color-subdued); padding-top: 8px;}
.vt-footer {text-align: center; font-size: 12px; color: var(--body-text-color-subdued); padding: 10px 0 18px;}
@media (max-width: 760px) {
  #vt-header {padding: 20px;}
  #vt-header h1 {font-size: 24px;}
  #vt-header .vt-badges {margin-left: 0;}
}
"""

THEME = gr.themes.Soft(
    primary_hue="indigo",
    secondary_hue="violet",
    neutral_hue="slate",
    radius_size="lg",
)


def _gpu_badge() -> str:
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=4,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip().splitlines()[0]
    except Exception:
        pass
    return "CPU"


def _progress_html(
    fraction: float,
    message: str,
    *,
    indeterminate: bool = False,
    done: bool = False,
    idle: bool = False,
) -> str:
    fraction = max(0.0, min(1.0, float(fraction or 0.0)))
    percent = int(round(fraction * 100))
    classes = "vt-progress"
    if idle:
        classes += " is-idle"
    elif done:
        classes += " is-done"
    elif indeterminate:
        classes += " is-indeterminate"
    style = "" if indeterminate or idle else f' style="width:{percent}%"'
    pct_text = "100%" if done else ("" if indeterminate or idle else f"{percent}%")
    return f"""
    <div class="vt-progress-wrap">
      <div class="vt-progress-top">
        <div class="vt-progress-message">{html.escape(message)}</div>
        <div class="vt-progress-pct">{pct_text}</div>
      </div>
      <div class="{classes}"><div class="vt-fill"{style}></div></div>
    </div>
    """


def _log_html(lines: list[str]) -> str:
    body = "<br>".join(html.escape(_shorten(line, 170)) for line in lines[-12:])
    return f"""
    <div class="vt-log">
      <div class="vt-log-head">Журнал обработки</div>
      <pre>{body}</pre>
    </div>
    """


def _shorten(text: str, limit: int = 90) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _cues_word(count: int) -> str:
    tail = count % 100
    if 11 <= tail <= 14:
        return "реплик"
    tail %= 10
    if tail == 1:
        return "реплика"
    if tail in (2, 3, 4):
        return "реплики"
    return "реплик"


def _terms_word(count: int) -> str:
    tail = count % 100
    if 11 <= tail <= 14:
        return "терминов"
    tail %= 10
    if tail == 1:
        return "термин"
    if tail in (2, 3, 4):
        return "термина"
    return "терминов"


def _summary_html(result: JobResult, elapsed: float) -> str:
    meta = result.metadata
    source_code = meta.get("source_requested", "auto")
    detected = result.detected_language
    if source_code == AUTO_CODE:
        if detected:
            source_label = f"{lang_name_ru(detected)} (авто)"
        else:
            source_label = "авто"
    else:
        source_label = lang_name_ru(source_code)
    target_label = lang_name_ru(meta.get("target", "ru"))

    try:
        folder = result.job_dir.relative_to(ROOT_DIR)
    except ValueError:
        folder = result.job_dir

    parts = [
        '<div class="vt-result">',
        "<h3>✅ Готово</h3>",
        '<div class="vt-stats">',
        f'<span class="vt-chip lang">{html.escape(source_label)} → {html.escape(target_label)}</span>',
        f'<span class="vt-chip">{format_duration(result.duration)}</span>',
        f'<span class="vt-chip">{len(result.cues)} {_cues_word(len(result.cues))}</span>',
        f'<span class="vt-chip">{elapsed:.0f} с</span>',
    ]
    glossary_meta = meta.get("glossary")
    if glossary_meta:
        entries_count = int(glossary_meta.get("entries", 0))
        parts.append(
            f'<span class="vt-chip">словарь: {entries_count} {_terms_word(entries_count)}</span>'
        )
    parts.extend(
        [
            "</div>",
            f'<div class="vt-path">Папка: <code>{html.escape(str(folder))}</code></div>',
        ]
    )
    if result.warnings:
        for warning in result.warnings:
            parts.append(f'<div class="vt-warning">⚠️ {html.escape(warning)}</div>')

    parts.append('<div class="vt-preview">')
    for index, cue in enumerate(result.cues[:8], start=1):
        original = html.escape(_shorten(cue.text, 120))
        translated = html.escape(_shorten(cue.translation or "", 120))
        parts.append(
            '<div class="vt-preview-row">'
            f'<div class="vt-preview-time">{format_duration(cue.start)}</div>'
            "<div>"
            f'<div class="vt-preview-src">{index}. {original}</div>'
            f'<div class="vt-preview-trans">{translated}</div>'
            "</div></div>"
        )
    parts.append("</div>")
    if len(result.cues) > 8:
        rest = len(result.cues) - 8
        parts.append(
            f'<div class="vt-more">…и ещё {rest} {_cues_word(rest)} — в файлах ниже.</div>'
        )

    if not result.video_path:
        opts = meta.get("options", {})
        if opts.get("embed") or opts.get("burn_in"):
            parts.append(
                '<div class="vt-warning">Видео с дорожкой субтитров не создано.</div>'
            )
        else:
            parts.append(
                '<div class="vt-more">Встраивание дорожки отключено — '
                "скачайте SRT/VTT/ASS ниже.</div>"
            )
    parts.append("</div>")
    return "".join(parts)


def _files_for(result: JobResult) -> list[str]:
    files: list[Path] = []
    if result.video_path and result.video_path.exists():
        files.append(result.video_path)
    files.extend(
        [
            result.translated_srt,
            result.bilingual_srt if result.bilingual_srt else None,
            result.original_srt,
            result.vtt,
            result.ass,
            result.job_dir / "translated.txt",
            result.job_dir / "metadata.json",
        ]
    )
    return [str(path) for path in files if path and Path(path).exists()]


def _error_summary(exc: Exception) -> str:
    return (
        '<div class="vt-result"><h3>❌ Ошибка</h3>'
        f'<div class="vt-warning"><code>{html.escape(type(exc).__name__)}: {html.escape(str(exc))}</code></div>'
        "<p>Проверьте журнал выше. Если модель скачивается впервые, дождитесь окончания "
        "загрузки и попробуйте снова.</p></div>"
    )


NONE_DICT_LABEL = "— не использовать —"


def _dictionary_choices() -> list[tuple[str, str]]:
    return [(NONE_DICT_LABEL, "")] + glossary_choices(DICTIONARIES_DIR)


def _dictionary_path(identifier: str):
    return DICTIONARIES_DIR / f"{Path(identifier).name}.json"


def _dictionary_note(glossary: Glossary, current_target: str) -> str:
    if glossary.target_lang == ANY_TARGET:
        target_label = "любой язык"
    else:
        target_label = lang_name_ru(glossary.target_lang)
    note = (
        f"Загружен словарь **{glossary.name}**: {len(glossary.entries)} "
        f"{_terms_word(len(glossary.entries))}, "
        f"язык перевода — **{target_label}**."
    )
    if glossary.target_lang != ANY_TARGET and glossary.target_lang != current_target:
        note += (
            f"\n\n> ⚠️ Для текущего перевода выбран язык **{lang_name_ru(current_target)}** — "
            "этот словарь не будет использован. Измените язык словаря или язык перевода."
        )
    return note


def load_dictionary_ui(identifier: str, current_target: str):
    if not identifier:
        return "", AUTO_CODE, current_target or "ru", [], "Словарь не выбран.", None
    path = _dictionary_path(identifier)
    try:
        glossary = load_glossary(path)
    except Exception as exc:
        return "", AUTO_CODE, current_target or "ru", [], f"❌ Не удалось загрузить словарь: {exc}", None
    return (
        glossary.name,
        glossary.source_lang,
        glossary.target_lang,
        glossary.rows(),
        _dictionary_note(glossary, current_target or "ru"),
        str(glossary.path) if glossary.path else None,
    )


def save_dictionary_ui(name: str, source: str, target: str, table):
    name = (name or "").strip()
    if not name:
        return gr.update(), "❌ Укажите название словаря.", None
    entries = parse_rows(table or [])
    if not entries:
        return gr.update(), "❌ Добавьте хотя бы один термин.", None
    if target not in LANGUAGES and target != ANY_TARGET:
        return gr.update(), "❌ Выберите язык перевода словаря.", None
    source = source if source in LANGUAGES else AUTO_CODE
    glossary = Glossary(
        name=name,
        source_lang=source,
        target_lang=target,
        entries=entries,
    )
    try:
        path = save_glossary(glossary, DICTIONARIES_DIR)
    except Exception as exc:
        return gr.update(), f"❌ Не удалось сохранить словарь: {exc}", None
    choices = _dictionary_choices()
    return (
        gr.update(choices=choices, value=path.stem),
        f"✅ Сохранено: `{path.name}` · {len(entries)} {_terms_word(len(entries))}.",
        str(path),
    )


def new_dictionary_ui(current_target: str):
    return (
        "",
        AUTO_CODE,
        current_target if current_target in LANGUAGES else "ru",
        [],
        "Новый словарь. Заполните термины и нажмите «Сохранить».",
        None,
    )


def delete_dictionary_ui(identifier: str, confirm: bool, current_target: str):
    if not identifier:
        return gr.update(), gr.update(value=False), "❌ Словарь не выбран.", "", AUTO_CODE, current_target or "ru", [], None
    if not confirm:
        return (
            gr.update(),
            gr.update(value=False),
            "❌ Поставьте галочку «Подтвердить удаление».",
            gr.update(),
            gr.update(),
            gr.update(),
            gr.update(),
            gr.update(),
        )
    if delete_glossary(identifier, DICTIONARIES_DIR):
        choices = _dictionary_choices()
        return (
            gr.update(choices=choices, value=""),
            gr.update(value=False),
            f"✅ Словарь `{identifier}.json` удалён.",
            "",
            AUTO_CODE,
            current_target if current_target in LANGUAGES else "ru",
            [],
            None,
        )
    return gr.update(), gr.update(value=False), "❌ Файл словаря не найден.", gr.update(), gr.update(), gr.update(), gr.update(), gr.update()


def import_dictionary_ui(file_path: str | None):
    if not file_path:
        return "", AUTO_CODE, "ru", [], "❌ Выберите JSON-файл словаря.", None
    try:
        glossary = load_glossary(file_path)
    except Exception as exc:
        return "", AUTO_CODE, "ru", [], f"❌ Не удалось прочитать словарь: {exc}", None
    return (
        glossary.name,
        glossary.source_lang,
        glossary.target_lang,
        glossary.rows(),
        f"Импортирован словарь **{glossary.name}**. Проверьте данные и нажмите «Сохранить».",
        None,
    )


def dictionary_status_ui(identifier: str, current_target: str) -> str:
    if not identifier:
        return "Словарь не выбран."
    try:
        glossary = load_glossary(_dictionary_path(identifier))
    except Exception as exc:
        return f"❌ Не удалось загрузить словарь: {exc}"
    return _dictionary_note(glossary, current_target or "ru")


def refresh_dictionaries_ui(current: str):
    choices = _dictionary_choices()
    valid = {value for _label, value in choices}
    return gr.update(choices=choices, value=current if current in valid else "")


def glossary_for_job(
    identifier: str,
    name: str,
    source: str,
    target: str,
    table,
) -> Glossary | None:
    if not identifier:
        return None
    entries = parse_rows(table or [])
    if not entries:
        try:
            return load_glossary(_dictionary_path(identifier))
        except Exception:
            return None
    return Glossary(
        name=(name or "").strip() or identifier,
        source_lang=source if source in LANGUAGES else AUTO_CODE,
        target_lang=target if target in LANGUAGES or target == ANY_TARGET else "ru",
        entries=entries,
    )


def run_translation(
    video_file: Optional[str],
    source: str,
    target: str,
    embed: bool,
    bilingual: bool,
    max_chars: float,
    font_size: str,
    dictionary_id: str,
    dictionary_name: str,
    dictionary_source: str,
    dictionary_target: str,
    dictionary_table,
) -> Iterator[tuple]:
    if not video_file:
        yield (
            gr.update(interactive=True),
            _progress_html(0, "Файл не выбран", done=False),
            _log_html(["Выберите видеофайл."]),
            "### Нужен файл\n\nЗагрузите видео или аудио в левой колонке.",
            None,
            [],
        )
        return

    log_lines: list[str] = []
    started = time.monotonic()
    result: Optional[JobResult] = None

    def update_progress(event, *, done: bool = False):
        nonlocal log_lines
        message = event.message
        key = message.split(" · ")[0]
        if log_lines and log_lines[-1].split(" · ")[0] == key:
            log_lines[-1] = message
        else:
            log_lines.append(message)
        return (
            gr.update(interactive=False),
            _progress_html(event.fraction, message, indeterminate=event.indeterminate, done=done),
            _log_html(log_lines),
            "",
            None,
            [],
        )

    yield (
        gr.update(interactive=False),
        _progress_html(0.01, "Подготовка…"),
        _log_html(["Запускаю обработку…"]),
        "",
        None,
        [],
    )

    options = JobOptions(
        input_path=Path(video_file),
        source=source or "auto",
        target=target or "ru",
        embed=bool(embed),
        bilingual=bool(bilingual),
        max_chars=int(max_chars or 42),
        font_size=font_size or "medium",
        glossary=glossary_for_job(
            dictionary_id,
            dictionary_name,
            dictionary_source,
            dictionary_target,
            dictionary_table,
        ),
    )

    try:
        for event in translate_video(options):
            if event.result is not None:
                result = event.result
                log_lines.append(event.message)
                continue
            # Suppress UI updates that only change the elapsed counter, to avoid flicker.
            yield update_progress(event)
    except Exception as exc:
        logger.exception("Ошибка обработки")
        elapsed = time.monotonic() - started
        log_lines.append(f"Ошибка: {type(exc).__name__}: {exc}")
        yield (
            gr.update(interactive=True),
            _progress_html(0, "Обработка остановлена", done=False),
            _log_html(log_lines),
            _error_summary(exc),
            None,
            [],
        )
        return

    if result is None:
        yield (
            gr.update(interactive=True),
            _progress_html(0, "Нет результата"),
            _log_html(log_lines + ["Результат не сформирован."]),
            "### Ошибка\n\nРезультат не сформирован.",
            None,
            [],
        )
        return

    elapsed = time.monotonic() - started
    summary = _summary_html(result, elapsed)
    files = _files_for(result)
    log_lines.append("Готово. Файлы сохранены.")
    yield (
        gr.update(interactive=True),
        _progress_html(1.0, "Готово", done=True),
        _log_html(log_lines),
        summary,
        str(result.video_path) if result.video_path else None,
        files,
    )


def describe_file(video_file: Optional[str]) -> str:
    if not video_file:
        return ""
    path = Path(video_file)
    try:
        size = path.stat().st_size / (1024 * 1024)
        return f"**{path.name}** · {size:.1f} МБ"
    except OSError:
        return f"**{path.name}**"


def build_ui() -> gr.Blocks:
    gpu = _gpu_badge()
    with gr.Blocks(title="Видео-переводчик — GigaAM + GigaChat 4") as demo:
        gr.HTML(
            f"""
            <div id="vt-header">
              <div class="vt-icon">🎬</div>
              <div>
                <h1>Видео-переводчик</h1>
                <p>Субтитры на 21 языке · локально, без облака · GigaAM-Multilingual-v2 + {html.escape(MODEL_LABEL)}</p>
              </div>
              <div class="vt-badges">
                <span>GigaAM-Multilingual-v2</span>
                <span>{html.escape(MODEL_LABEL)}</span>
                <span class="gpu">{html.escape(gpu)}</span>
              </div>
            </div>
            """
        )

        with gr.Row(equal_height=False):
            with gr.Column(scale=5, elem_classes=["vt-card"]):
                gr.Markdown("### 1 · Видео")
                video_input = gr.File(
                    label="Перетащите видео или аудио",
                    file_types=VIDEO_TYPES,
                    file_count="single",
                    type="filepath",
                )
                file_info = gr.Markdown("")
                gr.HTML(
                    '<div class="vt-hint">MP4, MKV, MOV, WEBM, AVI, MP3, WAV и другие · '
                    "рекомендуемый размер до 2 ГБ</div>"
                )

                gr.Markdown("### 2 · Язык")
                with gr.Row():
                    source = gr.Dropdown(
                        choices=source_choices(),
                        value=AUTO_CODE,
                        label="Исходный язык",
                        interactive=True,
                    )
                    target = gr.Dropdown(
                        choices=target_choices(),
                        value="ru",
                        label="Перевести на",
                        interactive=True,
                    )

                gr.Markdown("### 3 · Словарь")
                with gr.Row():
                    dict_select = gr.Dropdown(
                        choices=_dictionary_choices(),
                        value="",
                        label="Словарь терминов",
                        info="Необязательно: подсказки для переводчика.",
                        scale=4,
                    )
                    dict_refresh = gr.Button("Обновить", size="sm", scale=1)
                gr.HTML(
                    '<div class="vt-hint">Можно задать смысл термина и варианты перевода — '
                    "модель учтёт их как рекомендацию, но не обязана использовать дословно.</div>"
                )

                gr.Markdown("### 4 · Субтитры")
                embed = gr.Checkbox(
                    value=True,
                    label="Встроить субтитры в видеофайл",
                    info="Отдельная переключаемая дорожка; картинка не прожигается.",
                )
                bilingual = gr.Checkbox(
                    value=False,
                    label="Двуязычные субтитры",
                    info="Перевод + оригинальная реплика мелким шрифтом.",
                )

                with gr.Accordion("Дополнительные настройки", open=False):
                    max_chars = gr.Slider(
                        minimum=28,
                        maximum=56,
                        step=2,
                        value=42,
                        label="Символов в строке",
                        info="Больше — меньше переносов, но строки длиннее.",
                    )
                    font_size = gr.Dropdown(
                        choices=[
                            ("Маленький", "small"),
                            ("Средний", "medium"),
                            ("Крупный", "large"),
                        ],
                        value="medium",
                        label="Размер шрифта в видео",
                    )

                run_button = gr.Button("Перевести видео", variant="primary", elem_id="vt-run")
                gr.HTML(
                    '<div class="vt-note">Модели работают на вашем компьютере. '
                    f"Первый запуск скачает GigaAM (~1,5 ГБ) и {html.escape(MODEL_LABEL)} "
                    f"(~{MODEL_SIZE_GB:.1f} ГБ) — это может занять время. "
                    "Модель перевода запускается с выгрузкой части весов в RAM.</div>"
                )

            with gr.Column(scale=7, elem_classes=["vt-card"]):
                gr.Markdown("### Результат")
                progress = gr.HTML(
                    _progress_html(0, "Загрузите видео и нажмите «Перевести»", idle=True)
                )
                log_box = gr.HTML(_log_html(["Готов к работе."]))
                summary = gr.HTML("")
                output_video = gr.Video(
                    label="Видео с субтитрами",
                    interactive=False,
                    height=360,
                )
                output_files = gr.File(
                    label="Скачать файлы",
                    file_count="multiple",
                    interactive=False,
                )

        with gr.Accordion("Редактор словаря терминов", open=False):
            gr.Markdown(
                "Создайте словарь для терминов, имён и устойчивых выражений. "
                "**Смысл** помогает переводчику понять контекст, а **варианты перевода** — "
                "это рекомендации, которые модель может использовать или игнорировать. "
                "Разделяйте варианты точкой с запятой."
            )
            with gr.Row():
                dict_name = gr.Textbox(
                    label="Название словаря",
                    placeholder="Например: Медицина EN→RU",
                    scale=3,
                )
                dict_source = gr.Dropdown(
                    choices=source_choices(),
                    value=AUTO_CODE,
                    label="Язык терминов",
                    scale=2,
                )
                dict_target = gr.Dropdown(
                    choices=[("Любой язык", ANY_TARGET)] + target_choices(),
                    value="ru",
                    label="Язык перевода",
                    scale=2,
                )

            dict_table = gr.Dataframe(
                headers=["Термин", "Смысл / объяснение", "Варианты перевода (через ;)"],
                datatype=["str", "str", "str"],
                type="array",
                row_count=5,
                column_count=3,
                column_widths=["25%", "45%", "30%"],
                interactive=True,
                wrap=True,
                max_height=420,
                label="Термины",
            )

            with gr.Row():
                dict_save = gr.Button("Сохранить словарь", variant="primary", size="sm")
                dict_new = gr.Button("Новый словарь", size="sm")
                dict_delete = gr.Button("Удалить", size="sm", variant="stop")
                dict_confirm = gr.Checkbox(label="Подтвердить удаление", scale=1)

            with gr.Row():
                dict_import_file = gr.File(
                    label="Импорт JSON",
                    file_types=[".json"],
                    file_count="single",
                    type="filepath",
                    height=110,
                    scale=3,
                )
                dict_import = gr.Button("Импортировать", size="sm", scale=1)
                dict_download = gr.File(label="Скачать JSON", interactive=False, scale=2)

            dict_status = gr.Markdown(
                "Выберите сохранённый словарь сверху или создайте новый здесь."
            )

        gr.HTML(
            f'<div class="vt-footer">GigaAM-Multilingual-v2 · MIT · '
            f"{html.escape(MODEL_LABEL)} · {html.escape(MODEL_LICENSE)} · "
            f"{html.escape(ENGINE_LABEL)} · всё обрабатывается локально</div>"
        )

        video_input.change(describe_file, inputs=video_input, outputs=file_info)
        dict_select.change(
            load_dictionary_ui,
            inputs=[dict_select, target],
            outputs=[dict_name, dict_source, dict_target, dict_table, dict_status, dict_download],
        )
        target.change(
            dictionary_status_ui,
            inputs=[dict_select, target],
            outputs=dict_status,
        )
        dict_refresh.click(
            refresh_dictionaries_ui,
            inputs=dict_select,
            outputs=dict_select,
        )
        dict_save.click(
            save_dictionary_ui,
            inputs=[dict_name, dict_source, dict_target, dict_table],
            outputs=[dict_select, dict_status, dict_download],
        )
        dict_new.click(
            new_dictionary_ui,
            inputs=target,
            outputs=[dict_name, dict_source, dict_target, dict_table, dict_status, dict_download],
        )
        dict_delete.click(
            delete_dictionary_ui,
            inputs=[dict_select, dict_confirm, target],
            outputs=[
                dict_select,
                dict_confirm,
                dict_status,
                dict_name,
                dict_source,
                dict_target,
                dict_table,
                dict_download,
            ],
        )
        dict_import.click(
            import_dictionary_ui,
            inputs=dict_import_file,
            outputs=[dict_name, dict_source, dict_target, dict_table, dict_status, dict_download],
        )
        run_button.click(
            run_translation,
            inputs=[
                video_input,
                source,
                target,
                embed,
                bilingual,
                max_chars,
                font_size,
                dict_select,
                dict_name,
                dict_source,
                dict_target,
                dict_table,
            ],
            outputs=[run_button, progress, log_box, summary, output_video, output_files],
            show_progress="hidden",
        )
    return demo


def main() -> None:
    parser = argparse.ArgumentParser(description="Локальный видео-переводчик субтитров")
    parser.add_argument("--share", action="store_true", help="Создать публичную ссылку Gradio")
    parser.add_argument("--port", type=int, default=int(os.environ.get("VT_PORT", "7860")))
    args = parser.parse_args()

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    DICTIONARIES_DIR.mkdir(parents=True, exist_ok=True)
    demo = build_ui()
    demo.queue(default_concurrency_limit=1, max_size=8)
    logger.info("Запуск интерфейса: http://127.0.0.1:%s", args.port)
    demo.launch(
        server_name="127.0.0.1",
        server_port=args.port,
        inbrowser=True,
        share=args.share,
        show_error=True,
        allowed_paths=[str(OUTPUTS_DIR)],
        max_file_size="2gb",
        theme=THEME,
        css=CSS,
    )


if __name__ == "__main__":
    main()
