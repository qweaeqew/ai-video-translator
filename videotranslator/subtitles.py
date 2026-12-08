from __future__ import annotations

import math
import re
from typing import Iterable, Optional

from .types import Cue, Segment, Word

_SENTENCE_END = re.compile(r"[.!?…]+[\"'»”’)\]]*$")
_CLAUSE_END = re.compile(r"[,;:—–][\"'»”’)\]]*$")
_NO_SPACE_BEFORE = re.compile(r"^[,.;:!?…%)\]}>»”’]+")
_OPENING = ("(", "«", "“", "‘", "[", "{")
_WS = re.compile(r"\s+")


def _clean_token(text: str) -> str:
    return _WS.sub(" ", str(text).replace("\u200b", " ")).strip()


def join_tokens(tokens: Iterable[str]) -> str:
    """Join ASR tokens without inserting spaces before punctuation."""
    result = ""
    for raw in tokens:
        token = _clean_token(raw)
        if not token:
            continue
        if not result:
            result = token
        elif _NO_SPACE_BEFORE.match(token) or result.endswith(_OPENING):
            result += token
        else:
            result += " " + token
    return result


def _is_sentence_end(token: str) -> bool:
    return bool(_SENTENCE_END.search(token.strip()))


def _is_clause_end(token: str) -> bool:
    return bool(_CLAUSE_END.search(token.strip()))


def build_cues(
    words: Iterable[Word],
    *,
    max_chars: int = 42,
    max_lines: int = 2,
    max_duration: float = 7.0,
    max_gap: float = 0.8,
    min_duration: float = 0.9,
    audio_duration: Optional[float] = None,
) -> list[Cue]:
    """Turn word-level timestamps into subtitle-sized cues.

    Words are grouped into sentences first, then long sentences are packed
    clause-by-clause (at commas/colons/semicolons), so cues almost never cut
    a phrase in the middle. Only punctuation-free speech is split by limits.
    """
    max_chars = max(20, int(max_chars))
    max_duration = max(1.5, float(max_duration))
    max_total = max_chars * max_lines

    cleaned: list[Word] = []
    for w in words:
        text = _clean_token(w.text)
        if not text:
            continue
        start = max(0.0, float(w.start))
        end = max(start, float(w.end))
        if audio_duration:
            start = min(start, audio_duration)
            end = min(end, audio_duration)
        if end <= start:
            end = start + 0.1
        cleaned.append(Word(text=text, start=start, end=end))

    if not cleaned:
        return []

    # 1. Sentence-ish groups: punctuation or a noticeable pause.
    groups: list[list[Word]] = []
    group: list[Word] = []
    for word in cleaned:
        if group:
            previous = group[-1]
            gap = max(0.0, word.start - previous.end)
            group_duration = previous.end - group[0].start
            if _is_sentence_end(previous.text) and group_duration >= 0.35:
                groups.append(group)
                group = []
            elif gap >= max_gap and group_duration >= 0.8:
                groups.append(group)
                group = []
        group.append(word)
    if group:
        groups.append(group)

    def text_of(items: list[Word]) -> str:
        return join_tokens(w.text for w in items)

    def duration_of(items: list[Word]) -> float:
        return max(0.0, max(w.end for w in items) - items[0].start)

    def fits(items: list[Word]) -> bool:
        return len(text_of(items)) <= max_total and duration_of(items) <= max_duration

    def hard_split(items: list[Word]) -> list[list[Word]]:
        pieces: list[list[Word]] = []
        current: list[Word] = []
        for word in items:
            candidate = current + [word]
            if current and (
                len(text_of(candidate)) > max_total
                or duration_of(candidate) > max_duration
            ):
                pieces.append(current)
                current = [word]
            else:
                current = candidate
        if current:
            pieces.append(current)
        return pieces

    def clause_atoms(items: list[Word]) -> list[list[Word]]:
        atoms: list[list[Word]] = []
        current: list[Word] = []
        for word in items:
            current.append(word)
            if _is_clause_end(word.text):
                atoms.append(current)
                current = []
        if current:
            atoms.append(current)
        return atoms

    # 2. Long sentences are packed from clause-sized units.
    cues: list[Cue] = []
    for sentence in groups:
        if fits(sentence):
            cues.append(
                Cue(
                    start=sentence[0].start,
                    end=max(w.end for w in sentence),
                    text=text_of(sentence),
                )
            )
            continue

        units: list[list[Word]] = []
        for atom in clause_atoms(sentence):
            if fits(atom):
                units.append(atom)
            else:
                units.extend(hard_split(atom))

        current: list[Word] = []
        for unit in units:
            candidate = current + unit
            if current and not fits(candidate):
                cues.append(
                    Cue(
                        start=current[0].start,
                        end=max(w.end for w in current),
                        text=text_of(current),
                    )
                )
                current = list(unit)
            else:
                current = candidate
        if current:
            cues.append(
                Cue(
                    start=current[0].start,
                    end=max(w.end for w in current),
                    text=text_of(current),
                )
            )

    # 3. Give very short cues a little more screen time, never overlapping.
    for index, cue in enumerate(cues):
        next_start = cues[index + 1].start if index + 1 < len(cues) else None
        if cue.end - cue.start < min_duration:
            desired_end = cue.start + min_duration
            if next_start is not None:
                desired_end = min(desired_end, next_start - 0.06)
            cue.end = max(cue.end, desired_end)
        if next_start is not None and next_start > cue.start + 0.08:
            cue.end = min(cue.end, next_start - 0.04)
        if audio_duration:
            cue.start = min(cue.start, audio_duration)
            cue.end = min(cue.end, audio_duration)
        if cue.end <= cue.start:
            cue.end = cue.start + 0.25

    return cues


def words_from_segments(segments: Iterable[Segment]) -> list[Word]:
    """Emergency fallback for backends without word timestamps."""
    words: list[Word] = []
    for segment in segments:
        tokens = _WS.sub(" ", segment.text).strip().split()
        tokens = [t for t in tokens if t]
        if not tokens:
            continue
        weights = [max(1, len(t)) for t in tokens]
        total_weight = sum(weights)
        duration = max(0.1, segment.end - segment.start)
        cursor = segment.start
        for token, weight in zip(tokens, weights):
            part = duration * weight / total_weight
            words.append(Word(text=token, start=cursor, end=min(segment.end, cursor + part)))
            cursor += part
    return words


def wrap_lines(text: str, max_chars: int = 42, max_lines: int = 3) -> list[str]:
    """Word-wrap text into a small number of readable lines."""
    text = _WS.sub(" ", str(text).replace("\n", " ")).strip()
    if not text:
        return [""]
    max_chars = max(12, int(max_chars))
    if len(text) <= max_chars:
        return [text]

    def greedy(limit: int) -> list[str]:
        lines: list[str] = []
        current: list[str] = []
        for word in text.split(" "):
            if not word:
                continue
            if not current:
                current = [word]
            elif len(" ".join(current)) + 1 + len(word) <= limit:
                current.append(word)
            else:
                lines.append(" ".join(current))
                current = [word]
        if current:
            lines.append(" ".join(current))
        return lines

    lines = greedy(max_chars)
    if len(lines) <= max_lines:
        return lines

    # Too many lines: re-wrap a bit wider so the result fits the line budget.
    target = max(max_chars, math.ceil(len(text) / max_lines) + 4)
    wider = greedy(target)
    if len(wider) <= max_lines:
        return wider
    return wider[: max_lines - 1] + [" ".join(wider[max_lines - 1 :])]


def _fmt_time(seconds: float, separator: str) -> str:
    seconds = max(0.0, float(seconds))
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    if separator == ".":
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _fmt_ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    total_cs = int(round(seconds * 100))
    hours, rem = divmod(total_cs, 360_000)
    minutes, rem = divmod(rem, 6000)
    secs, cs = divmod(rem, 100)
    return f"{hours:d}:{minutes:02d}:{secs:02d}.{cs:02d}"


def _srt_escape(text: str) -> str:
    # Keep ampersands literal; only prevent accidental markup from ASR text.
    return text.replace("<", "&lt;").replace(">", "&gt;")


def _cue_text(cue: Cue, translated: bool) -> str:
    return cue.translation.strip() if translated and cue.translation else cue.text.strip()


def to_srt(
    cues: Iterable[Cue],
    *,
    translated: bool = True,
    bilingual: bool = False,
    max_chars: int = 42,
    max_lines: int = 3,
) -> str:
    blocks: list[str] = []
    for index, cue in enumerate(cues, start=1):
        text = _cue_text(cue, translated)
        text_lines = wrap_lines(text, max_chars, 2 if bilingual else max_lines)
        body_lines = [_srt_escape(line) for line in text_lines]
        if bilingual and translated and cue.translation and cue.text.strip() != cue.translation.strip():
            source_lines = wrap_lines(cue.text, max_chars, 2)
            body_lines.extend(f"<i>{_srt_escape(line)}</i>" for line in source_lines)
        body = "\n".join(body_lines)
        blocks.append(
            f"{index}\n{_fmt_time(cue.start, ',')} --> {_fmt_time(cue.end, ',')}\n{body}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def to_vtt(
    cues: Iterable[Cue],
    *,
    translated: bool = True,
    bilingual: bool = False,
    max_chars: int = 42,
    max_lines: int = 3,
) -> str:
    blocks = ["WEBVTT"]
    for index, cue in enumerate(cues, start=1):
        text = _cue_text(cue, translated)
        text_lines = wrap_lines(text, max_chars, 2 if bilingual else max_lines)
        body_lines = [_srt_escape(line) for line in text_lines]
        if bilingual and translated and cue.translation and cue.text.strip() != cue.translation.strip():
            source_lines = wrap_lines(cue.text, max_chars, 2)
            body_lines.extend(f"<i>{_srt_escape(line)}</i>" for line in source_lines)
        body = "\n".join(body_lines)
        blocks.append(
            f"{index}\n{_fmt_time(cue.start, '.')} --> {_fmt_time(cue.end, '.')}\n{body}"
        )
    return "\n\n".join(blocks) + "\n"


def _ass_escape(text: str) -> str:
    text = text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
    return text.replace("\n", "\\N")


def to_ass(
    cues: Iterable[Cue],
    *,
    width: int = 1920,
    height: int = 1080,
    font_size: str = "medium",
    bilingual: bool = False,
    max_chars: int = 42,
    max_lines: int = 3,
) -> str:
    width = int(width) if width and width > 0 else 1920
    height = int(height) if height and height > 0 else 1080
    base = min(width, height)
    factors = {"small": 0.040, "medium": 0.048, "large": 0.057}
    fontsize = max(20, round(base * factors.get(font_size, factors["medium"])))
    margin_v = max(18, round(base * 0.045))
    margin_lr = max(24, round(width * 0.03))
    outline = max(1.5, round(base * 0.0022, 1))
    shadow = max(0.8, round(base * 0.0012, 1))
    small_font = max(16, round(fontsize * 0.78))

    header = f"""[Script Info]
; Generated by AI Video Translator
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{fontsize},&H00FFFFFF,&H000000FF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,{outline},{shadow},2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    for cue in cues:
        text = _cue_text(cue, True)
        if not text:
            continue
        lines = wrap_lines(text, max_chars, 2 if bilingual else max_lines)
        ass_text = "\\N".join(_ass_escape(line) for line in lines)
        if bilingual and cue.translation and cue.text.strip() != cue.translation.strip():
            source_lines = wrap_lines(cue.text, max_chars, 2)
            source_text = "\\N".join(_ass_escape(line) for line in source_lines)
            ass_text += f"\\N{{\\i1\\fs{small_font}}}{source_text}"
        events.append(
            f"Dialogue: 0,{_fmt_ass_time(cue.start)},{_fmt_ass_time(cue.end)},Default,,0,0,0,,{ass_text}"
        )
    return header + "\n".join(events) + ("\n" if events else "")


def to_plain_text(cues: Iterable[Cue], *, translated: bool = True) -> str:
    return "\n".join(_cue_text(cue, translated) for cue in cues) + "\n"
