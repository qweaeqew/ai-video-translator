from __future__ import annotations

import os
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = ROOT_DIR / "bin"
OUTPUTS_DIR = ROOT_DIR / "outputs"
MODELS_DIR = ROOT_DIR / "models"
LLAMA_DIR = ROOT_DIR / "llama"
STRATA_DIR = ROOT_DIR / "strata"
LOGS_DIR = ROOT_DIR / "logs"
DICTIONARIES_DIR = ROOT_DIR / "dictionaries"

# Make the bundled ffmpeg visible to gigaam (it calls the `ffmpeg` executable directly).
if BIN_DIR.is_dir():
    os.environ["PATH"] = str(BIN_DIR) + os.pathsep + os.environ.get("PATH", "")

os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

FFMPEG_NAME = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
FFPROBE_NAME = "ffprobe.exe" if os.name == "nt" else "ffprobe"


def find_ffmpeg() -> Path | None:
    local = BIN_DIR / FFMPEG_NAME
    if local.is_file():
        return local
    found = shutil.which("ffmpeg")
    return Path(found) if found else None


def find_ffprobe() -> Path | None:
    local = BIN_DIR / FFPROBE_NAME
    if local.is_file():
        return local
    found = shutil.which("ffprobe")
    return Path(found) if found else None


FFMPEG = find_ffmpeg()
FFPROBE = find_ffprobe()


def require_ffmpeg() -> Path:
    if FFMPEG is None:
        raise RuntimeError(
            "ffmpeg не найден. Положите ffmpeg.exe в папку bin или установите ffmpeg в PATH."
        )
    return FFMPEG


def require_ffprobe() -> Path:
    if FFPROBE is None:
        raise RuntimeError(
            "ffprobe не найден. Положите ffprobe.exe в папку bin или установите ffprobe в PATH."
        )
    return FFPROBE
