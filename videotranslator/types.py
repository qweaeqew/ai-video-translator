from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .glossary import Glossary


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Segment:
    text: str
    start: float
    end: float


@dataclass
class ASRResult:
    text: str
    words: list[Word] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)


@dataclass
class Cue:
    start: float
    end: float
    text: str
    translation: Optional[str] = None

    @property
    def display_text(self) -> str:
        return (self.translation or self.text).strip()


@dataclass
class MediaInfo:
    path: Path
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    has_video: bool = False
    has_audio: bool = False
    format_name: str = ""


@dataclass
class JobOptions:
    input_path: Path
    source: str = "auto"
    target: str = "ru"
    embed: bool = True
    burn_in: bool = False
    bilingual: bool = False
    max_chars: int = 42
    font_size: str = "medium"
    output_dir: Optional[Path] = None
    keep_audio: bool = False
    glossary: Optional["Glossary"] = None


@dataclass
class JobResult:
    job_dir: Path
    translated_srt: Path
    original_srt: Path
    vtt: Path
    ass: Path
    bilingual_srt: Optional[Path]
    video_path: Optional[Path]
    cues: list[Cue]
    metadata: dict
    duration: float
    detected_language: Optional[str]
    warnings: list[str]


@dataclass
class ProgressEvent:
    fraction: float
    message: str
    indeterminate: bool = False
    result: Optional[JobResult] = None
