from __future__ import annotations

import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Iterator

from .config import require_ffmpeg, require_ffprobe
from .languages import LANGUAGES
from .types import MediaInfo

_ISO3 = {
    "ru": "rus",
    "en": "eng",
    "de": "deu",
    "fr": "fra",
    "es": "spa",
    "it": "ita",
    "nl": "nld",
    "pl": "pol",
    "pt": "por",
    "ro": "ron",
    "az": "aze",
    "hy": "arm",
    "ka": "geo",
    "be": "bel",
    "kk": "kaz",
    "ky": "kir",
    "uz": "uzb",
    "tg": "tgk",
    "tk": "tuk",
    "tt": "tat",
    "ba": "bak",
}


def _parse_fps(value: str | None) -> float:
    if not value or value in {"0/0", "N/A"}:
        return 0.0
    try:
        if "/" in value:
            num, den = value.split("/", 1)
            return float(num) / float(den) if float(den) else 0.0
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0


def probe_media(path: str | Path) -> MediaInfo:
    ffprobe = require_ffprobe()
    cmd = [
        str(ffprobe),
        "-v",
        "error",
        "-show_entries",
        "format=duration,format_name:stream=codec_type,width,height,avg_frame_rate,r_frame_rate,duration:stream_disposition=attached_pic:stream_side_data=rotation:stream_tags=rotate",
        "-of",
        "json",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Не удалось прочитать медиафайл:\n{proc.stderr.strip()[-1500:]}")
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = 0.0
    try:
        duration = float(data.get("format", {}).get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    if not duration:
        for stream in streams:
            try:
                duration = max(duration, float(stream.get("duration") or 0.0))
            except (TypeError, ValueError):
                pass
    width = int(video.get("width") or 0) if video else 0
    height = int(video.get("height") or 0) if video else 0
    rotation = 0
    if video:
        for side_data in video.get("side_data_list") or []:
            if "rotation" in side_data:
                try:
                    rotation = abs(int(float(side_data["rotation"]))) % 360
                except (TypeError, ValueError):
                    rotation = 0
        if not rotation:
            try:
                rotation = abs(int(float((video.get("tags") or {}).get("rotate", 0)))) % 360
            except (TypeError, ValueError):
                rotation = 0
        if rotation in (90, 270):
            width, height = height, width
    return MediaInfo(
        path=Path(path),
        duration=duration,
        width=width,
        height=height,
        fps=_parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate")) if video else 0.0,
        has_video=video is not None,
        has_audio=audio is not None,
        format_name=str(data.get("format", {}).get("format_name") or ""),
    )


def extract_audio(input_path: str | Path, output_wav: str | Path) -> None:
    ffmpeg = require_ffmpeg()
    cmd = [
        str(ffmpeg),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(input_path),
        "-vn",
        "-map",
        "0:a:0?",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not Path(output_wav).is_file():
        raise RuntimeError(f"Не удалось извлечь аудиодорожку:\n{proc.stderr.strip()[-1500:]}")


def embed_subtitles(
    video: str | Path,
    subtitle: str | Path,
    output_dir: str | Path,
    *,
    basename: str = "translated",
    language_code: str = "und",
) -> Path:
    """Mux an SRT into the video as a soft, selectable subtitle track.

    MP4/mov_text is tried first; if the source codecs are not MP4-compatible,
    an MKV/srt file is produced instead. Video and audio are stream-copied.
    """
    ffmpeg = require_ffmpeg()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    iso3 = _ISO3.get(language_code, "und")
    title = LANGUAGES.get(language_code).ru_name if language_code in LANGUAGES else "Subtitles"

    candidates = [
        (output_dir / f"{basename}.mp4", "mov_text", True),
        (output_dir / f"{basename}.mkv", "srt", False),
    ]
    errors: list[str] = []
    for output, codec, mp4 in candidates:
        output.unlink(missing_ok=True)
        cmd = [
            str(ffmpeg),
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(video),
            "-i",
            str(subtitle),
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-map",
            "1:0",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-c:s",
            codec,
            "-metadata:s:s:0",
            f"language={iso3}",
            "-metadata:s:s:0",
            f"title={title}",
            "-disposition:s:0",
            "default",
            "-max_muxing_queue_size",
            "4096",
        ]
        if mp4:
            cmd.extend(["-movflags", "+faststart"])
        cmd.append(str(output))
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0 and output.is_file() and output.stat().st_size > 0:
            return output
        output.unlink(missing_ok=True)
        errors.append(f"{output.suffix}: {proc.stderr.strip()[-800:]}")

    raise RuntimeError(
        "Не удалось встроить дорожку субтитров без перекодирования видео. "
        "Попробуйте MKV или проверьте кодеки исходника.\n" + "\n".join(errors)
    )


@lru_cache(maxsize=1)
def h264_encoder_available() -> bool:
    try:
        ffmpeg = require_ffmpeg()
        proc = subprocess.run(
            [str(ffmpeg), "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        return "h264_nvenc" in (proc.stdout or "")
    except Exception:
        return False


_TIME_RE = re.compile(r"out_time_(?:us|ms)=(\d+)")


def _burn_once(
    video: str | Path,
    ass_path: Path,
    output: str | Path,
    *,
    encoder: str,
    duration: float,
) -> Iterator[tuple[float, str]]:
    ffmpeg = require_ffmpeg()
    if encoder == "nvenc":
        codec = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "20", "-b:v", "0"]
    else:
        codec = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]
    cmd = [
        str(ffmpeg),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(Path(video).resolve()),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-vf",
        f"ass={ass_path.name}",
        *codec,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-sn",
        "-dn",
        "-movflags",
        "+faststart",
        "-progress",
        "pipe:1",
        "-nostats",
        str(Path(output).resolve()),
    ]
    proc = subprocess.Popen(
        cmd,
        cwd=str(ass_path.parent),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    assert proc.stdout is not None
    tail: list[str] = []
    last_fraction = -1.0
    for raw in proc.stdout:
        line = raw.strip()
        if not line:
            continue
        if not line.startswith(("frame=", "fps=", "stream_", "bitrate=", "total_size=", "out_time", "dup_frames=", "drop_frames=", "speed=", "progress=")):
            tail.append(line)
            tail = tail[-40:]
        match = _TIME_RE.search(line)
        if match and duration > 0:
            seconds = int(match.group(1)) / 1_000_000
            fraction = min(0.999, max(0.0, seconds / duration))
            if fraction > last_fraction + 0.001:
                last_fraction = fraction
                yield fraction, f"Вшивание субтитров… {int(fraction * 100)}%"
    returncode = proc.wait()
    if returncode != 0:
        raise RuntimeError("ffmpeg завершился с ошибкой:\n" + "\n".join(tail[-20:]))
    yield 1.0, "Субтитры вшиты"


def iter_burn_subtitles(
    video: str | Path,
    ass_path: str | Path,
    output: str | Path,
    *,
    duration: float = 0.0,
) -> Iterator[tuple[float, str]]:
    """Burn an ASS file into a video, yielding (fraction, status)."""
    require_ffmpeg()
    ass_path = Path(ass_path).resolve()
    output = Path(output)
    if output.exists():
        output.unlink()
    encoder = "nvenc" if h264_encoder_available() else "x264"
    try:
        yield from _burn_once(
            video,
            ass_path,
            output,
            encoder=encoder,
            duration=duration,
        )
        return
    except RuntimeError:
        if encoder != "nvenc":
            raise
        if output.exists():
            output.unlink()
        yield 0.0, "NVENC недоступен, переключаюсь на libx264…"
    yield from _burn_once(video, ass_path, output, encoder="x264", duration=duration)
