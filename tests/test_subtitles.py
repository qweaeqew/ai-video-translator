from __future__ import annotations

import unittest

from videotranslator.subtitles import (
    build_cues,
    join_tokens,
    to_ass,
    to_srt,
    to_vtt,
    wrap_lines,
)
from videotranslator.types import Cue, Word


def make_words() -> list[Word]:
    # 0.0 ... 12.0, with commas, colon and a sentence end.
    tokens = [
        ("Вечерня", 0.2, 0.7),
        ("отошла", 0.75, 1.2),
        ("давно,", 1.25, 1.9),
        ("Но", 2.0, 2.2),
        ("в", 2.25, 2.4),
        ("кельях", 2.45, 2.9),
        ("тихо", 2.95, 3.4),
        ("и", 3.45, 3.55),
        ("темно:", 3.6, 4.3),
        ("Уже", 4.4, 4.7),
        ("и", 4.75, 4.85),
        ("сам", 4.9, 5.1),
        ("игумен", 5.15, 5.7),
        ("строгий", 5.75, 6.3),
        ("Свои", 6.35, 6.7),
        ("молитвы", 6.75, 7.3),
        ("прекратил", 7.35, 8.0),
        ("И", 8.1, 8.2),
        ("кости", 8.25, 8.7),
        ("ветхие", 8.75, 9.2),
        ("склонил,", 9.25, 9.9),
        ("Перекрестясь,", 10.0, 10.8),
        ("на", 10.85, 11.0),
        ("одр", 11.05, 11.35),
        ("убогий.", 11.4, 12.0),
    ]
    return [Word(text=t, start=s, end=e) for t, s, e in tokens]


class SubtitleTests(unittest.TestCase):
    def test_join_tokens(self):
        self.assertEqual(join_tokens(["Привет", ",", "мир", "!"]), "Привет, мир!")
        self.assertEqual(join_tokens(["«", "Привет", "»"]), "«Привет»")
        self.assertEqual(join_tokens(["word", "—", "word"]), "word — word")

    def test_clause_aligned_split(self):
        cues = build_cues(make_words(), max_chars=42, max_lines=2, max_duration=7.0)
        self.assertGreaterEqual(len(cues), 2)
        self.assertTrue(cues[0].text.endswith("темно:"), cues[0].text)
        self.assertTrue(cues[1].text.startswith("Уже"), cues[1].text)
        # No cue is cut in the middle of a word.
        rebuilt = " ".join(cue.text for cue in cues)
        self.assertIn("Свои молитвы прекратил", rebuilt)
        for cue in cues:
            self.assertLessEqual(len(cue.text), 84)
            self.assertGreaterEqual(cue.end, cue.start)
        for first, second in zip(cues, cues[1:]):
            self.assertLessEqual(first.end, second.start + 0.001)

    def test_long_unpunctuated_text_is_split(self):
        words = [Word(f"слово{i}", i * 0.5, i * 0.5 + 0.45) for i in range(60)]
        cues = build_cues(words, max_chars=30, max_lines=2, max_duration=7.0)
        self.assertGreater(len(cues), 1)
        self.assertTrue(all(cue.text for cue in cues))
        self.assertTrue(all(len(cue.text) <= 60 for cue in cues))

    def test_wrap_lines(self):
        text = "Это довольно длинная строка субтитров, которую нужно красиво перенести"
        lines = wrap_lines(text, 30, 3)
        self.assertLessEqual(len(lines), 3)
        self.assertEqual(" ".join(lines), text)
        self.assertTrue(all(lines))

    def test_srt_and_bilingual_markup(self):
        cues = [Cue(0.0, 2.5, "Привет, мир!", "Hello, world!")]
        srt = to_srt(cues, translated=True, bilingual=True, max_chars=42)
        self.assertIn("Hello, world!", srt)
        self.assertIn("<i>Привет, мир!</i>", srt)
        self.assertNotIn("&lt;i&gt;", srt)
        self.assertIn("00:00:00,000 --> 00:00:02,500", srt)
        vtt = to_vtt(cues, translated=True, bilingual=False)
        self.assertTrue(vtt.startswith("WEBVTT"))
        self.assertIn("00:00:00.000 --> 00:00:02.500", vtt)

    def test_ass(self):
        cues = [Cue(0.0, 2.5, "Привет!", "Hello!")]
        ass = to_ass(cues, width=1280, height=720, bilingual=True)
        self.assertIn("[Script Info]", ass)
        self.assertIn("PlayResY: 720", ass)
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:02.50", ass)
        self.assertIn("{\\i1\\fs", ass)
        self.assertIn("Hello!", ass)

    def test_empty(self):
        self.assertEqual(build_cues([]), [])
        self.assertEqual(to_srt([]), "")


if __name__ == "__main__":
    unittest.main()
