"""T1171: independent drafts, native formatter refusal and save atomicity."""

from copy import deepcopy
import random
import unittest

from helpers.settings_widgets_fixture import APPLET_DIR, load_gi_free_module


class FormatDraftTests(unittest.TestCase):
    def setUp(self):
        self.module = load_gi_free_module(APPLET_DIR / "chronos_format_draft.py", "format_draft_test")
        self.saved = {"panel": "%H:%M", "tooltip": "%A"}
        self.writes = []
        self.draft = self.module.FormatDraft(self.saved, self.render, self.persist)

    def render(self, field, value):
        if "%Q" in value:
            raise ValueError("Unsupported format")
        return field + ":" + value.replace("%H:%M", "18:24").replace("%A", "Saturday")

    def persist(self, value, expected):
        self.assertEqual(expected, self.saved)
        self.writes.append(deepcopy(value))

    def test_t1171_typing_keeps_committed_pair_and_two_independent_previews(self):
        self.draft.edit("panel", "%Q")
        self.draft.edit("tooltip", "date %A")
        self.assertEqual(self.draft.preview["panel"], "panel:18:24")
        self.assertEqual(self.draft.preview["tooltip"], "tooltip:date Saturday")
        self.assertIn("Unsupported", self.draft.errors["panel"])
        self.assertEqual(self.draft.errors["tooltip"], "")
        self.assertFalse(self.draft.can_save)
        self.assertEqual(self.saved, {"panel": "%H:%M", "tooltip": "%A"})
        self.assertEqual(self.writes, [])
        with self.assertRaises(ValueError):
            self.draft.save()
        self.assertEqual(self.writes, [])

    def test_t1171_save_revalidates_both_fields_and_writes_once(self):
        self.draft.edit("panel", "clock %H:%M")
        self.assertTrue(self.draft.can_save)
        self.draft.save()
        self.assertEqual(self.writes, [{"panel": "clock %H:%M", "tooltip": "%A"}])
        self.assertFalse(self.draft.can_save)
        self.assertFalse(self.draft.dirty)
        self.draft.save()
        self.assertEqual(len(self.writes), 1)

    def test_t1171_save_does_not_trust_prior_preview(self):
        self.draft.edit("panel", "new")
        self.draft.render = lambda field, text: None
        with self.assertRaises(ValueError):
            self.draft.save()
        self.assertEqual(self.writes, [])
        self.assertEqual(self.draft.baseline, self.saved)

    def test_t1171_failed_write_keeps_draft_and_baseline_for_retry(self):
        self.draft.edit("panel", "new")
        self.draft.persist = lambda *_args: (_ for _ in ()).throw(OSError("disk full"))
        with self.assertRaises(OSError):
            self.draft.save()
        self.assertTrue(self.draft.dirty)
        self.assertEqual(self.draft.baseline, self.saved)
        self.draft.persist = self.persist
        self.draft.save()
        self.assertEqual(self.writes[0]["panel"], "new")

    def test_t1194_publication_edit_remains_unsaved_after_snapshot_commit(self):
        self.draft.edit("panel", "committed")

        def publish(value, expected):
            self.persist(value, expected)
            self.draft.edit("panel", "later")

        self.draft.persist = publish
        self.draft.save()
        self.assertEqual(self.writes[0]["panel"], "committed")
        self.assertEqual(self.draft.baseline["panel"], "committed")
        self.assertEqual(self.draft.fields["panel"], "later")
        self.assertTrue(self.draft.dirty)

    def test_t1171_explicit_discard_resets_errors_and_draft(self):
        self.draft.edit("panel", "%Q")
        self.draft.reset(self.saved)
        self.assertFalse(self.draft.dirty)
        self.assertEqual(self.draft.errors, {"panel": "", "tooltip": ""})

    def test_t1171_corrupt_saved_record_stays_visible_and_cannot_save(self):
        for bad in [None, [], "bad", {"panel": 3, "tooltip": None}]:
            draft = self.module.FormatDraft(bad, self.render, self.persist)
            self.assertFalse(draft.can_save)
            self.assertTrue(all(draft.errors.values()))
            self.assertEqual(draft.baseline, bad)
            self.assertEqual(draft.preview, {"panel": "", "tooltip": ""})

    def test_t1171_output_is_bounded_and_native_failures_are_contained(self):
        for bad in [None, "", "x" * 257, "bad\ntext", "a\u2028b", "a\u2029b", "\ud800"]:
            self.draft.render = lambda *_args: bad
            self.draft.refresh()
            self.assertTrue(all(self.draft.errors.values()))
            self.assertEqual(self.draft.preview["panel"], "panel:18:24")
        self.draft.render = lambda *_args: "🌙" * 256
        self.draft.refresh()
        self.assertFalse(any(self.draft.errors.values()))

    def test_t1171_format_admission_boundaries_and_modifiers(self):
        for text in ["%a %d", "%_d", "%-d", "%:z", "%O_d", "%E_d", "%EOd", "%%", "🌙" * 256, "literal"]:
            self.module.validate_format(text)
        for text in ["", " ", None, 3, "x" * 257, "%", "%_", "%:", "\0", "\t", "\n", "a\u2028b", "a\u2029b", "\ud800"]:
            with self.subTest(text=repr(text)), self.assertRaises(ValueError):
                self.module.validate_format(text)

    def test_unknown_field_cannot_create_unbounded_draft_slots(self):
        with self.assertRaises(ValueError):
            self.draft.edit("other", "text")
        self.assertEqual(set(self.draft.fields), {"panel", "tooltip"})

    def test_t1246_entry_projection_rejects_unsafe_saved_input_without_truncation(self):
        for value in (None, 3, "", " ", "x" * 257, "🌙" * 257, "\ud800", "a\0b", "a\nb", "a\u2028b"):
            with self.subTest(value=repr(value)):
                self.assertEqual(self.module.format_entry_text(value), "")
        for value in ("x" * 256, "🌙" * 256, "%Q", "%", " %H:%M "):
            self.assertEqual(self.module.format_entry_text(value), value)

    def test_t1246_entry_projection_has_bounded_native_safe_outputs(self):
        randomizer = random.Random(1246)
        for _index in range(300):
            raw = "".join(randomizer.choice("ab%🌙\0\n\t\ud800\u2028")
                          for _char in range(randomizer.randrange(280)))
            projected = self.module.format_entry_text(raw)
            self.assertLessEqual(len(projected), 256)
            self.assertIn(projected, ("", raw))
            self.assertFalse(any(char in projected for char in "\0\n\t\ud800\u2028"))
            projected.encode("utf-8")

    def test_t1171_bounded_invalid_input_fuzz(self):
        randomizer = random.Random(1171)
        for _index in range(300):
            text = "".join(randomizer.choice("ab%_:-0\n\0🌙") for _ in range(randomizer.randrange(280)))
            self.draft.edit("panel", text)
            self.assertLessEqual(len(self.draft.preview["panel"]), 256)
            self.assertEqual(self.writes, [])
            if self.draft.errors["panel"]:
                self.assertFalse(self.draft.can_save)
