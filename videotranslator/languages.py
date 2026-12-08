from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    code: str
    ru_name: str
    en_name: str

    @property
    def source_label(self) -> str:
        return f"{self.ru_name} ({self.code})"

    @property
    def target_label(self) -> str:
        return f"{self.ru_name} — {self.code}"


# The 21 languages supported by GigaAM-Multilingual-v2. Hy-MT3 supports all of them.
LANGUAGES: dict[str, Language] = {
    "ru": Language("ru", "Русский", "Russian"),
    "en": Language("en", "Английский", "English"),
    "de": Language("de", "Немецкий", "German"),
    "fr": Language("fr", "Французский", "French"),
    "es": Language("es", "Испанский", "Spanish"),
    "it": Language("it", "Итальянский", "Italian"),
    "nl": Language("nl", "Нидерландский", "Dutch"),
    "pl": Language("pl", "Польский", "Polish"),
    "pt": Language("pt", "Португальский", "Portuguese"),
    "ro": Language("ro", "Румынский", "Romanian"),
    "az": Language("az", "Азербайджанский", "Azerbaijani"),
    "hy": Language("hy", "Армянский", "Armenian"),
    "ka": Language("ka", "Грузинский", "Georgian"),
    "be": Language("be", "Белорусский", "Belarusian"),
    "kk": Language("kk", "Казахский", "Kazakh (Cyrillic)"),
    "ky": Language("ky", "Киргизский", "Kyrgyz"),
    "uz": Language("uz", "Узбекский", "Uzbek"),
    "tg": Language("tg", "Таджикский", "Tajik"),
    "tk": Language("tk", "Туркменский", "Turkmen"),
    "tt": Language("tt", "Татарский", "Tatar"),
    "ba": Language("ba", "Башкирский", "Bashkir"),
}

AUTO_LABEL = "Авто (определить язык)"
AUTO_CODE = "auto"


def source_choices() -> list[tuple[str, str]]:
    return [(AUTO_LABEL, AUTO_CODE)] + [
        (lang.source_label, code) for code, lang in LANGUAGES.items()
    ]


def target_choices() -> list[tuple[str, str]]:
    return [(lang.target_label, code) for code, lang in LANGUAGES.items()]


def lang_name_ru(code: str) -> str:
    if code == AUTO_CODE:
        return "авто"
    lang = LANGUAGES.get(code)
    return lang.ru_name.lower() if lang else code


def lang_name_en(code: str) -> str:
    lang = LANGUAGES.get(code)
    return lang.en_name if lang else code


def is_supported(code: str) -> bool:
    return code in LANGUAGES


def format_duration(seconds: float) -> str:
    seconds = max(0, int(round(seconds)))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"
