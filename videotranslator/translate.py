from __future__ import annotations

import logging
import re
from typing import Iterator, Optional

from .glossary import Glossary
from .languages import LANGUAGES, lang_name_en
from .llama_backend import MODEL_LABEL, active_profile, chat, ensure_model, start_server

logger = logging.getLogger(__name__)

_PROMPT = (
    "Translate the following text into {lang}. Note that you should only output "
    "the translated result without any additional explanation:\n\n{text}"
)
_PROMPT_WITH_GLOSSARY = (
    "Translate the following text into {lang}. Note that you should only output "
    "the translated result without any additional explanation.\n\n"
    "Optional glossary hints — use them only when they fit the context; "
    "they are suggestions, not mandatory:\n{hints}\n\n"
    "Text:\n{text}"
)
_STRICT_PROMPT = (
    "Translate the following subtitle into {lang}. Output only the translation, "
    "without quotes or comments:\n\n{text}"
)
_STRICT_PROMPT_WITH_GLOSSARY = (
    "Translate the following subtitle into {lang}. Output only the translation, "
    "without quotes or comments. Glossary hints are optional suggestions:\n"
    "{hints}\n\nText:\n{text}"
)
_CHAT_SYSTEM = (
    "You are a professional subtitle translator. Translate accurately and naturally, "
    "preserving meaning, names, numbers, tone and punctuation. Output only the translation. "
    "Never add explanations, notes, comments, quotes, markdown, or the original text."
)
_CHAT_PROMPT = (
    "Translate the following subtitle from {source} into {target}.\n"
    "Return only the translated text.\n{glossary}\nSubtitle:\n{text}"
)
_CHAT_STRICT = (
    "Translate from {source} into {target}. Output only the translation, "
    "without quotes, comments or explanations.\n{glossary}\nText:\n{text}"
)
_PREFIX_RE = re.compile(
    r"^(?:(?:sure[,!.]?\s*)?(?:here(?:'s| is)\s+)?(?:the\s+)?"
    r"(?:translation|перевод|译文)|(?:translation|перевод|译文))"
    r"\s*[:\-—]\s*",
    re.IGNORECASE,
)
_WS_RE = re.compile(r"[ \t\u00a0]+")


class HyMTTranslator:
    """GigaChat 4 / Hy-MT3 via a persistent llama.cpp server."""

    def load(self) -> None:
        ensure_model()
        start_server()

    def warmup(self, target_code: str) -> None:
        try:
            self._translate_one("Hello, this is a warm-up.", "en", target_code)
        except Exception as exc:
            logger.warning("Прогрев модели перевода не удался: %s", exc)

    def _clean_output(self, text: str, source: str) -> str:
        text = (text or "").strip()
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
        text = _PREFIX_RE.sub("", text).strip()
        text = re.sub(
            r"^(?:the\s+)?translation\s+is\s*[:\-—]\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        text = text.strip("`").strip()
        if len(text) >= 2 and (text[0], text[-1]) in {('"', '"'), ("«", "»"), ("“", "”")}:
            text = text[1:-1].strip()
        text = _WS_RE.sub(" ", text).replace("\r", " ").replace("\n", " ").strip()
        text = re.sub(r"\s+([,.;:!?»…)])", r"\1", text)
        text = re.sub(r"([«(])\s+", r"\1", text)
        text = re.sub(r"\s{2,}", " ", text).strip()
        if text.lower().startswith(("translate the following", "output only the translation")):
            return ""
        if len(text) > max(200, len(source) * 7 + 160):
            return ""
        return text

    def _translate_one(
        self,
        text: str,
        source_code: str,
        target_code: str,
        glossary: Optional[Glossary] = None,
    ) -> str:
        profile = active_profile()
        lang = lang_name_en(target_code)
        hints = glossary.hints_for(text, target_code) if glossary else ""
        max_tokens = min(512, max(96, int(len(text) * 1.35) + 48))

        if profile.prompt_style == "chat":
            source_name = (
                lang_name_en(source_code) if source_code in LANGUAGES else "the source language"
            )
            glossary_block = (
                "Optional glossary hints (use only if they fit; not mandatory):\n"
                f"{hints}\n\n"
                if hints
                else ""
            )
            prompt = _CHAT_PROMPT.format(
                source=source_name,
                target=lang,
                glossary=glossary_block,
                text=text,
            )
            strict = _CHAT_STRICT.format(
                source=source_name,
                target=lang,
                glossary=glossary_block,
                text=text,
            )
            system = _CHAT_SYSTEM
        else:
            prompt = (
                _PROMPT_WITH_GLOSSARY.format(lang=lang, hints=hints, text=text)
                if hints
                else _PROMPT.format(lang=lang, text=text)
            )
            strict = (
                _STRICT_PROMPT_WITH_GLOSSARY.format(lang=lang, hints=hints, text=text)
                if hints
                else _STRICT_PROMPT.format(lang=lang, text=text)
            )
            system = None

        try:
            raw = chat(prompt, max_tokens=max_tokens, system=system)
        except Exception as exc:
            logger.warning("Перевод реплики не удался: %s", exc)
            raw = ""
        cleaned = self._clean_output(raw, text)
        if cleaned:
            return cleaned

        try:
            raw = chat(strict, max_tokens=max_tokens, temperature=0.3, system=system)
        except Exception as exc:
            logger.warning("Повторный перевод не удался: %s", exc)
            raw = ""
        cleaned = self._clean_output(raw, text)
        return cleaned or text

    def iter_translate(
        self,
        texts: list[str],
        target_code: str,
        *,
        batch_size: int | None = None,
        glossary: Optional[Glossary] = None,
        source_code: str = "auto",
    ) -> Iterator[tuple[int, list[str]]]:
        """Translate cues sequentially; yield one result per cue for smooth progress."""
        for index, text in enumerate(texts):
            yield index, [self._translate_one(text, source_code, target_code, glossary)]

    def translate(
        self,
        texts: list[str],
        target_code: str,
        *,
        glossary: Optional[Glossary] = None,
        source_code: str = "auto",
    ) -> list[str]:
        return [
            self._translate_one(text, source_code, target_code, glossary)
            for text in texts
        ]
