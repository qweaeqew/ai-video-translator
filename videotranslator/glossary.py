from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from .config import DICTIONARIES_DIR
from .languages import AUTO_CODE, LANGUAGES

logger = logging.getLogger(__name__)

_FORMAT_VERSION = 1
_VARIANT_SPLIT = re.compile(r"\s*[;\n|]\s*")
ANY_TARGET = "any"


@dataclass
class GlossaryEntry:
    term: str
    explanation: str = ""
    variants: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "term": self.term,
            "explanation": self.explanation,
            "variants": list(self.variants),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "GlossaryEntry":
        term = str(data.get("term") or data.get("source") or "").strip()
        explanation = str(
            data.get("explanation") or data.get("meaning") or data.get("note") or ""
        ).strip()
        raw_variants = data.get("variants", data.get("translations", []))
        if isinstance(raw_variants, str):
            variants = [part.strip() for part in _VARIANT_SPLIT.split(raw_variants)]
        else:
            variants = [str(part).strip() for part in raw_variants or []]
        return cls(
            term=term,
            explanation=" ".join(explanation.split()),
            variants=[variant for variant in variants if variant],
        )


@dataclass
class Glossary:
    name: str
    target_lang: str = "ru"
    source_lang: str = AUTO_CODE
    entries: list[GlossaryEntry] = field(default_factory=list)
    path: Optional[Path] = None

    def applies_to(self, target_code: str) -> bool:
        return self.target_lang in {"", ANY_TARGET, "*"} or self.target_lang == target_code

    def to_dict(self) -> dict:
        return {
            "version": _FORMAT_VERSION,
            "name": self.name,
            "source_lang": self.source_lang,
            "target_lang": self.target_lang,
            "entries": [entry.to_dict() for entry in self.entries],
        }

    @classmethod
    def from_dict(cls, data: dict, *, path: Optional[Path] = None) -> "Glossary":
        if isinstance(data, list):
            data = {"name": path.stem if path else "Словарь", "entries": data}
        if not isinstance(data, dict):
            raise ValueError("JSON словаря должен быть объектом или списком терминов")
        name = str(data.get("name") or (path.stem if path else "Словарь")).strip()
        target = str(data.get("target_lang") or data.get("target") or "ru").strip()
        source = str(data.get("source_lang") or data.get("source") or AUTO_CODE).strip()
        if target in {"", "*", ANY_TARGET}:
            target = ANY_TARGET
        elif target not in LANGUAGES:
            target = "ru"
        raw_entries = data.get("entries") or data.get("terms") or []
        if not isinstance(raw_entries, list):
            raise ValueError("Поле entries должно быть списком")
        entries = [
            entry
            for entry in (GlossaryEntry.from_dict(item) for item in raw_entries if isinstance(item, dict))
            if entry.term
        ]
        return cls(
            name=name or "Словарь",
            target_lang=target,
            source_lang=source if source in LANGUAGES else AUTO_CODE,
            entries=entries,
            path=path,
        )

    def hints_for(
        self,
        text: str,
        target_code: str,
        *,
        max_entries: int = 6,
        max_chars: int = 700,
    ) -> str:
        """Return an optional glossary block for a subtitle cue, or ''."""
        if not self.entries or not self.applies_to(target_code):
            return ""
        matched: list[tuple[int, int, GlossaryEntry]] = []
        folded = text.casefold()
        for index, entry in enumerate(self.entries):
            term = entry.term.strip()
            if not term:
                continue
            position = _find_term(folded, term.casefold())
            if position >= 0:
                matched.append((position, index, entry))
        matched.sort(key=lambda item: (item[0], item[1]))

        lines: list[str] = []
        used = 0
        for _position, _index, entry in matched[:max_entries]:
            parts = [f'- "{entry.term[:80]}"']
            if entry.explanation:
                explanation = entry.explanation[:240].rstrip(" .")
                parts.append(f"— {explanation}.")
            if entry.variants:
                variants = "; ".join(entry.variants)[:200]
                parts.append("Possible translations: " + variants + ".")
            line = " ".join(parts)
            if used + len(line) + 1 > max_chars and lines:
                break
            lines.append(line)
            used += len(line) + 1
        return "\n".join(lines)

    def rows(self) -> list[list[str]]:
        return [
            [entry.term, entry.explanation, "; ".join(entry.variants)]
            for entry in self.entries
        ]


def _find_term(folded_text: str, folded_term: str) -> int:
    if not folded_term:
        return -1
    # For longer terms allow common suffixes ("игумен" -> "игумена",
    # "abbot" -> "abbots"); short terms must match as whole words.
    if len(folded_term) >= 4:
        pattern = r"(?<!\w)" + re.escape(folded_term)
    else:
        pattern = r"(?<!\w)" + re.escape(folded_term) + r"(?!\w)"
    match = re.search(pattern, folded_text, flags=re.UNICODE)
    return match.start() if match else -1


def parse_rows(rows: Iterable[Iterable[object]]) -> list[GlossaryEntry]:
    entries: list[GlossaryEntry] = []
    for row in rows or []:
        values = list(row)
        if not values:
            continue
        term = str(values[0] or "").strip()
        if not term:
            continue
        explanation = str(values[1] or "").strip() if len(values) > 1 else ""
        raw_variants = values[2] if len(values) > 2 else ""
        if isinstance(raw_variants, str):
            variants = [part.strip() for part in _VARIANT_SPLIT.split(raw_variants)]
        else:
            variants = [str(part).strip() for part in raw_variants or []]
        entries.append(
            GlossaryEntry(
                term=term,
                explanation=" ".join(explanation.split()),
                variants=[variant for variant in variants if variant],
            )
        )
    return entries


def parse_variants(text: str) -> list[str]:
    return [part.strip() for part in _VARIANT_SPLIT.split(text or "") if part.strip()]


def glossary_id(name: str) -> str:
    slug = re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")
    return (slug[:60] or "dictionary").strip("_") or "dictionary"


def load_glossary(path: str | Path) -> Glossary:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FileNotFoundError(f"Словарь не найден: {path}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"Некорректный JSON словаря {path.name}: {exc}") from exc
    return Glossary.from_dict(data, path=path)


def save_glossary(glossary: Glossary, directory: Path | None = None) -> Path:
    directory = Path(directory) if directory else DICTIONARIES_DIR
    directory.mkdir(parents=True, exist_ok=True)
    filename = glossary_id(glossary.name) + ".json"
    path = directory / filename
    path.write_text(
        json.dumps(glossary.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    glossary.path = path
    return path


def list_glossaries(directory: Path | None = None) -> list[Glossary]:
    directory = Path(directory) if directory else DICTIONARIES_DIR
    if not directory.is_dir():
        return []
    result: list[Glossary] = []
    for path in sorted(directory.glob("*.json")):
        try:
            result.append(load_glossary(path))
        except Exception as exc:
            logger.warning("Пропускаю словарь %s: %s", path.name, exc)
    return result


def glossary_choices(directory: Path | None = None) -> list[tuple[str, str]]:
    choices: list[tuple[str, str]] = []
    for glossary in list_glossaries(directory):
        target = LANGUAGES.get(glossary.target_lang)
        if glossary.target_lang == ANY_TARGET:
            suffix = " → любой язык"
        else:
            suffix = f" → {target.ru_name}" if target else ""
        choices.append((f"{glossary.name}{suffix}", glossary.path.stem if glossary.path else glossary.name))
    return choices


def delete_glossary(identifier: str, directory: Path | None = None) -> bool:
    directory = Path(directory) if directory else DICTIONARIES_DIR
    identifier = Path(identifier).name
    path = directory / f"{identifier}.json"
    if path.is_file():
        path.unlink()
        return True
    return False
