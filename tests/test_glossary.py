from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from videotranslator.glossary import (
    Glossary,
    GlossaryEntry,
    glossary_choices,
    glossary_id,
    load_glossary,
    parse_rows,
    save_glossary,
)
from videotranslator.languages import AUTO_CODE


class GlossaryTests(unittest.TestCase):
    def test_parse_rows(self):
        entries = parse_rows(
            [
                ["hegumen", "настоятель монастыря", "hegumen; abbot"],
                ["", "мусор", ""],
                ["pallet", "", "bed|pallet"],
            ]
        )
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0].term, "hegumen")
        self.assertEqual(entries[0].variants, ["hegumen", "abbot"])
        self.assertEqual(entries[1].variants, ["bed", "pallet"])

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            glossary = Glossary(
                name="Церковные термины",
                target_lang="en",
                source_lang="ru",
                entries=[
                    GlossaryEntry(
                        term="игумен",
                        explanation="настоятель монастыря",
                        variants=["hegumen", "abbot"],
                    )
                ],
            )
            path = save_glossary(glossary, Path(tmp))
            self.assertTrue(path.is_file())
            loaded = load_glossary(path)
            self.assertEqual(loaded.name, "Церковные термины")
            self.assertEqual(loaded.target_lang, "en")
            self.assertEqual(loaded.entries[0].variants, ["hegumen", "abbot"])
            self.assertEqual(glossary_id("Церковные термины"), "Церковные_термины")

    def test_hints_and_target(self):
        glossary = Glossary(
            name="test",
            target_lang="en",
            entries=[
                GlossaryEntry(
                    term="игумен",
                    explanation="настоятель монастыря",
                    variants=["hegumen", "abbot"],
                )
            ],
        )
        hint = glossary.hints_for("Уже и сам игумен строгий...", "en")
        self.assertIn('"игумен"', hint)
        self.assertIn("настоятель монастыря", hint)
        self.assertIn("hegumen", hint)
        self.assertIn("abbot", hint)
        self.assertEqual(glossary.hints_for("Уже и сам игумен строгий...", "ru"), "")

    def test_any_target(self):
        glossary = Glossary(
            name="universal",
            target_lang="any",
            entries=[GlossaryEntry(term="блядь", explanation="грубое ругательство")],
        )
        self.assertTrue(glossary.hints_for("Ну блядь, опять.", "en"))
        self.assertTrue(glossary.hints_for("Ну блядь, опять.", "ru"))
        self.assertTrue(glossary.hints_for("Ну блядь, опять.", "kk"))

    def test_short_term_whole_word(self):
        glossary = Glossary(
            name="test",
            target_lang="en",
            entries=[GlossaryEntry(term="art", variants=["art"])],
        )
        self.assertTrue(glossary.hints_for("This is art.", "en"))
        self.assertFalse(glossary.hints_for("This is article.", "en"))

    def test_choices_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "med.json"
            path.write_text(
                json.dumps(
                    {
                        "name": "Медицина",
                        "source_lang": "en",
                        "target_lang": "ru",
                        "entries": [{"term": "sepsis", "variants": ["сепсис"]}],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            choices = glossary_choices(Path(tmp))
            self.assertEqual(len(choices), 1)
            self.assertIn("Медицина", choices[0][0])
            loaded = load_glossary(path)
            self.assertEqual(loaded.source_lang, "en")
            self.assertEqual(loaded.target_lang, "ru")

    def test_defaults(self):
        glossary = Glossary(name="x", target_lang="en")
        self.assertEqual(glossary.source_lang, AUTO_CODE)
        self.assertEqual(glossary.hints_for("anything", "en"), "")


if __name__ == "__main__":
    unittest.main()
