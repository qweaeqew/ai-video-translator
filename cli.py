from __future__ import annotations

import argparse
import sys
from pathlib import Path

from videotranslator.glossary import load_glossary
from videotranslator.languages import AUTO_CODE, LANGUAGES, format_duration
from videotranslator.llama_backend import ENGINE_LABEL, MODEL_LABEL
from videotranslator.pipeline import translate_video
from videotranslator.types import JobOptions, JobResult


def _print_progress(fraction: float, message: str) -> None:
    percent = max(0, min(100, int(round(fraction * 100))))
    line = f"[{percent:3d}%] {message}"
    sys.stdout.write("\r" + line[:160].ljust(160))
    sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Локальный переводчик видео: GigaAM-Multilingual-v2 + GigaChat 4 / Hy-MT3",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Пример:\n  python cli.py video.mp4 -t en --bilingual\n",
    )
    parser.add_argument("input", nargs="?", help="Видео или аудиофайл")
    parser.add_argument("-t", "--target", default="ru", choices=sorted(LANGUAGES), help="Целевой язык (по умолчанию ru)")
    parser.add_argument(
        "-s",
        "--source",
        default=AUTO_CODE,
        choices=[AUTO_CODE, *sorted(LANGUAGES)],
        help="Исходный язык (по умолчанию auto)",
    )
    parser.add_argument(
        "--no-embed",
        "--no-burn",
        dest="no_embed",
        action="store_true",
        help="Не встраивать дорожку субтитров в видеофайл",
    )
    parser.add_argument(
        "--burn-in",
        action="store_true",
        help="Прожечь субтитры в картинку (не рекомендуется)",
    )
    parser.add_argument("--bilingual", action="store_true", help="Сделать двуязычные субтитры")
    parser.add_argument(
        "-d",
        "--dictionary",
        type=Path,
        default=None,
        help="JSON-словарь терминов (подсказки для перевода)",
    )
    parser.add_argument("--max-chars", type=int, default=42, help="Максимум символов в строке (28–56)")
    parser.add_argument(
        "--font-size",
        choices=["small", "medium", "large"],
        default="medium",
        help="Размер шрифта при вшивании",
    )
    parser.add_argument("-o", "--output-dir", type=Path, default=None, help="Папка для результатов")
    parser.add_argument("--keep-audio", action="store_true", help="Оставить извлечённый WAV")
    parser.add_argument("--list-languages", action="store_true", help="Показать поддерживаемые языки")
    args = parser.parse_args(argv)

    if args.list_languages:
        for code, lang in LANGUAGES.items():
            print(f"{code:>3}  {lang.ru_name:<18} {lang.en_name}")
        return 0

    if not args.input:
        parser.error("Укажите видеофайл (или --list-languages)")

    input_path = Path(args.input)
    if not input_path.is_file():
        print(f"Файл не найден: {input_path}", file=sys.stderr)
        return 2

    glossary = None
    if args.dictionary:
        try:
            glossary = load_glossary(args.dictionary)
        except Exception as exc:
            print(f"Не удалось загрузить словарь: {exc}", file=sys.stderr)
            return 2
        print(f"Словарь: {glossary.name} ({len(glossary.entries)} терминов)")

    options = JobOptions(
        input_path=input_path,
        source=args.source,
        target=args.target,
        embed=not args.no_embed,
        burn_in=args.burn_in,
        bilingual=args.bilingual,
        max_chars=max(24, min(60, args.max_chars)),
        font_size=args.font_size,
        output_dir=args.output_dir,
        keep_audio=args.keep_audio,
        glossary=glossary,
    )

    result: JobResult | None = None
    print("=" * 78)
    print("AI Video Translator")
    print(f"Файл:   {input_path}")
    print(f"Языки:  {args.source} -> {args.target}")
    print(f"Модель: {MODEL_LABEL} ({ENGINE_LABEL})")
    print("=" * 78)
    try:
        for event in translate_video(options):
            if event.result is not None:
                result = event.result
            else:
                _print_progress(event.fraction, event.message)
    except KeyboardInterrupt:
        print("\nПрервано пользователем.")
        return 130
    except Exception as exc:
        print("\nОшибка:", exc, file=sys.stderr)
        return 1

    print()
    if result is None:
        print("Результат не сформирован.", file=sys.stderr)
        return 1

    print("\nГотово!")
    print(f"Длительность: {format_duration(result.duration)}")
    print(f"Реплик:       {len(result.cues)}")
    print(f"Папка:        {result.job_dir}")
    print(f"Субтитры:     {result.translated_srt}")
    if result.bilingual_srt:
        print(f"Двуязычные:   {result.bilingual_srt}")
    if result.video_path:
        print(f"Видео:        {result.video_path}")
    for warning in result.warnings:
        print(f"Внимание:     {warning}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
