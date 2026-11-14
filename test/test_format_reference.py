"""T1181: complete bounded reference, locale-aware examples and safe insertion."""

import random
import unittest

from helpers.settings_widgets_fixture import APPLET_DIR, load_gi_free_module


class FormatReferenceTests(unittest.TestCase):
    def setUp(self):
        self.module = load_gi_free_module(APPLET_DIR / "chronos_format_reference.py", "format_reference_test")

    def render(self, _field, text):
        if "%r" in text:
            raise ValueError("locale unavailable")
        return text.replace("%p", "").replace("%Y", "2026")

    def test_t1181_complete_base_tokens_and_meaningful_modifiers(self):
        tokens = {row.token for row in self.module.reference_rows(self.render)}
        base = set("aAbBcCdeFfgGhHIjklmMpPrRsSTuVwxXyYzZ%nt")
        self.assertEqual({token for token in tokens if len(token) == 2}, {"%" + char for char in base})
        for token in ("%_d", "%-d", "%0d", "%Od", "%OB", "%Ob", "%Oh", "%^B", "%#p",
                      "%Ec", "%EC", "%Ex", "%EX", "%Ey", "%EY", "%:z", "%::z", "%:::z"):
            self.assertIn(token, tokens)

    def test_t1181_empty_locale_output_is_insertable_but_control_tokens_are_not(self):
        rows = {row.token: row for row in self.module.reference_rows(self.render)}
        self.assertTrue(rows["%p"].available)
        self.assertEqual(rows["%p"].example, "No text in this language")
        self.assertFalse(rows["%r"].available)
        self.assertFalse(rows["%n"].available)
        self.assertFalse(rows["%t"].available)
        self.assertEqual(rows["%Y"].example, "2026")

    def test_t1181_search_matches_meaning_and_preserves_token_case(self):
        rows = self.module.reference_rows(self.render)
        self.assertEqual(self.module.search_rows(rows, ""), rows)
        self.assertEqual([row.token for row in self.module.search_rows(rows, "%A")], ["%A"])
        self.assertIn("%A", [row.token for row in self.module.search_rows(rows, "WEEKDAY")])
        self.assertEqual(self.module.search_rows(rows, "does not exist"), [])
        for query in (None, 3, "x" * 257):
            with self.assertRaises(ValueError):
                self.module.search_rows(rows, query)

    def test_t1181_insert_replaces_selection_and_returns_unicode_caret(self):
        result = self.module.insert_token("🌙 old time", 2, 5, "%H")
        self.assertEqual((result.text, result.position), ("🌙 %H time", 4))
        result = self.module.insert_token("x" * 254, 254, 254, "%d")
        self.assertEqual(len(result.text), 256)
        self.assertEqual(result.position, 256)

    def test_t1181_invalid_insert_does_not_truncate_or_admit_unknown_tokens(self):
        cases = [("x" * 255, 0, 0, "%d"), ("a", -1, 0, "%d"), ("a", 1, 0, "%d"),
                 ("a", 0, 2, "%d"), ("a", True, 1, "%d"), (None, 0, 0, "%d"),
                 ("x" * 257, 0, 1, "%d"), ("a", 0, 0, "%Q"), ("a", 0, 0, "%n"),
                 ("a", 0, 0, None)]
        for args in cases:
            with self.subTest(args=repr(args)), self.assertRaises(ValueError):
                self.module.insert_token(*args)

    def test_t1181_bounded_selection_fuzz_preserves_surrounding_text(self):
        randomizer = random.Random(1181)
        for _case in range(300):
            text = "🌙" * randomizer.randrange(257)
            start = randomizer.randrange(-2, len(text) + 3)
            end = randomizer.randrange(-2, len(text) + 3)
            valid = 0 <= start <= end <= len(text) and len(text) - (end - start) + 2 <= 256
            if not valid:
                with self.assertRaises(ValueError):
                    self.module.insert_token(text, start, end, "%Y")
                continue
            result = self.module.insert_token(text, start, end, "%Y")
            self.assertEqual(result.text, text[:start] + "%Y" + text[end:])
            self.assertEqual(result.position, start + 2)
