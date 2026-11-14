"""T1171 widget draft, save and teardown boundaries; native GTK checks run separately."""

from copy import deepcopy
from unittest import mock
import unittest

from helpers.settings_widgets_fixture import APPLET_DIR, load_module
from helpers.settings_widgets_fixture import tearDownModule as teardown_fixture


def tearDownModule():
    teardown_fixture()


def text_control(*_args, **kwargs):
    control = mock.Mock()
    text = [kwargs.get("text", kwargs.get("label", ""))]
    control.set_text.side_effect = lambda value: text.__setitem__(0, value)
    control.get_text.side_effect = lambda: text[0]
    return control


def render(_field, value):
    if "%Q" in value:
        raise ValueError("Unsupported token")
    return value.replace("%H:%M", "18:24")


class FormatEditorTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module(APPLET_DIR / "chronos_settings_widgets_formats.py", "format_editor_test")
        self.value = {"panel": "%H:%M", "tooltip": "%A"}
        self.backend = mock.Mock(filepath="private.json", listeners={})
        self.backend.get_value.return_value = deepcopy(self.value)
        self.backend.listen.side_effect = self.listen
        self.renderer = mock.Mock()
        self.renderer.render.side_effect = render
        self.store = mock.Mock(notification_pending=False)
        self.store.save.return_value = ""
        self.store.read.return_value = deepcopy(self.value)
        self.store.notify.return_value = ""
        gtk = mock.Mock(Entry=mock.Mock(side_effect=text_control), Label=mock.Mock(side_effect=text_control))
        patches = {
            "Gtk": gtk,
            "GLib": mock.Mock(timeout_add_seconds=mock.Mock(return_value=42)),
            "NativeFormatRenderer": mock.Mock(return_value=self.renderer),
            "NativeSettingsFile": mock.Mock(),
            "FormatSettingsStore": mock.Mock(return_value=self.store),
        }
        self.patch = mock.patch.multiple(self.module, **patches)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.editor = self.module.FormatEditor({}, "formats", self.backend)
        self.editor.get_mapped = mock.Mock(return_value=True)
        self.editor.get_toplevel = mock.Mock(return_value=None)
        self.addCleanup(self.editor.destroy)

    def listen(self, key, callback):
        self.backend.listeners.setdefault(key, []).append(callback)

    def test_t1246_initial_saved_text_is_projected_without_changing_raw_draft(self):
        for field in ("panel", "tooltip"):
            for raw in ("\ud800", "ok\0suffix", "x" * 257, "🌙" * 257, "a\nb"):
                value = {**self.value, field: raw}
                self.backend.get_value.return_value = value
                editor = self.module.FormatEditor({}, "formats", self.backend)
                try:
                    self.assertEqual(editor.entries[field].get_text(), "")
                    self.assertEqual(editor.draft.fields[field], raw)
                    self.assertEqual(editor.draft.baseline, value)
                    self.assertIn("replacement", editor.errors[field].get_text())
                    editor._save(None)
                    self.store.save.assert_not_called()
                finally:
                    editor.destroy()

    def test_t1246_external_and_reload_keep_rejected_value_until_explicit_correction(self):
        for field in ("panel", "tooltip"):
            value = {**self.value, field: "ok\0hidden"}
            self.editor._external("formats", value)
            self.assertEqual(self.editor.entries[field].get_text(), "")
            self.assertEqual(self.editor.draft.baseline, value)
            self.assertFalse(self.editor.draft.can_save)
            self.store.read.return_value = value
            self.editor._reload(None)
            self.assertEqual(self.editor.entries[field].get_text(), "")
            self.edit(field, "corrected")
            self.editor._save(None)
            self.store.save.assert_called_with({**self.value, field: "corrected"}, value)
            self.editor._set_saved(self.value)

    def edit(self, field, value):
        entry = self.editor.entries[field]
        entry.set_text(value)
        self.editor._edited(entry, field)

    def test_two_fields_preview_without_writes_and_save_boundary_refuses_invalid(self):
        self.assertEqual(len(self.editor.entries), 2)
        self.edit("panel", "%Q")
        self.edit("tooltip", "Tooltip %H:%M")
        self.assertEqual(self.editor.previews["panel"].get_text(), "18:24")
        self.assertEqual(self.editor.previews["tooltip"].get_text(), "Tooltip 18:24")
        self.assertIn("last valid preview", self.editor.errors["panel"].get_text())
        self.editor.save_button.set_sensitive.assert_called_with(False)
        self.editor._save(None)
        self.store.save.assert_not_called()
        self.assertIn("not saved", self.editor.status.get_text())
        self.edit("panel", "clock %H:%M")
        self.editor._save(None)
        self.store.save.assert_called_once_with({"panel": "clock %H:%M", "tooltip": "Tooltip %H:%M"}, self.value)
        self.assertFalse(self.editor.draft.dirty)
        self.assertEqual(self.editor.status.get_text(), "Formats saved")

    def test_visible_ticks_refresh_and_hidden_ticks_do_no_rendering(self):
        self.renderer.render.reset_mock()
        self.editor._tick()
        self.assertEqual(self.renderer.render.call_count, 2)
        self.editor.get_mapped.return_value = False
        self.renderer.render.reset_mock()
        self.assertTrue(self.editor._tick())
        self.renderer.render.assert_not_called()

    def test_write_error_preserves_draft_and_supports_retry(self):
        self.edit("panel", "new")
        self.store.save.side_effect = OSError("disk full")
        self.editor._save(None)
        self.assertEqual(self.editor.draft.baseline, self.value)
        self.assertTrue(self.editor.draft.can_save)
        self.assertIn("disk full", self.editor.status.get_text())
        self.store.save.side_effect = None
        self.store.save.return_value = "Saved; applet refresh pending"
        self.editor._save(None)
        self.assertFalse(self.editor.draft.dirty)
        self.assertIn("refresh pending", self.editor.status.get_text())
        self.editor._notify(None)
        self.assertEqual(self.editor.status.get_text(), "Applet refreshed")

    def test_external_changes_update_clean_fields_but_preserve_dirty_input(self):
        changed = {"panel": "%Y", "tooltip": "%B"}
        self.editor._external("formats", changed)
        self.assertEqual(self.editor.entries["panel"].get_text(), "%Y")
        self.edit("panel", "draft")
        self.editor._external("formats", self.value)
        self.assertEqual(self.editor.entries["panel"].get_text(), "draft")
        self.assertIn("discard your draft", self.editor.status.get_text())
        self.editor._reload(None)
        self.assertEqual(self.editor.draft.fields, self.value)
        self.store.read.side_effect = OSError("missing")
        self.editor._reload(None)
        self.assertIn("Could not reload", self.editor.status.get_text())

    def test_save_publication_and_reload_signals_do_not_replace_inflight_draft(self):
        self.edit("panel", "draft")
        self.editor._saving = True
        self.editor._external("formats", {"panel": "other", "tooltip": "other"})
        self.assertEqual(self.editor.draft.fields["panel"], "draft")
        self.editor._saving = False
        self.editor._loading = True
        self.edit("panel", "ignore during programmatic update")
        self.assertEqual(self.editor.draft.fields["panel"], "draft")
        self.editor._loading = False

    def test_destruction_cuts_off_timer_listener_save_and_edit(self):
        self.editor.destroy()
        self.module.GLib.source_remove.assert_called_once_with(42)
        self.renderer.close.assert_called_once()
        self.assertEqual(self.backend.listeners["formats"], [])
        self.editor._close()
        self.assertFalse(self.editor._tick())
        self.edit("panel", "ignored after destruction")
        self.editor._save(None)
        self.editor._reload(None)
        self.editor._notify(None)
        self.editor._external("formats", None)
        self.assertEqual(self.editor.draft.fields, self.value)
        self.store.save.assert_not_called()
        self.store.read.assert_not_called()
        self.store.notify.assert_not_called()

    def test_partial_construction_disposes_renderer_before_reraising(self):
        self.module.NativeSettingsFile.side_effect = OSError("bad path")
        with self.assertRaises(OSError):
            self.module.FormatEditor({}, "formats", self.backend)
        self.renderer.close.assert_called_once()
        self.module.NativeFormatRenderer.side_effect = RuntimeError("native unavailable")
        with self.assertRaises(RuntimeError):
            self.module.FormatEditor({}, "formats", self.backend)

    def test_t1195_publication_destroy_stops_post_save_control_access(self):
        self.edit("panel", "new")
        self.store.save.side_effect = self.close_during_save
        self.editor.status.set_text.reset_mock()
        self.editor.save_button.set_sensitive.reset_mock()
        self.editor._save(None)
        self.editor.status.set_text.assert_not_called()
        self.editor.save_button.set_sensitive.assert_not_called()

    def close_during_save(self, *_args):
        self.editor.destroy()
        return ""

    def test_t1195_publication_destroy_then_error_stops_control_access(self):
        self.edit("panel", "new")
        self.store.save.side_effect = self.close_then_fail
        self.editor.status.set_text.reset_mock()
        self.editor.save_button.set_sensitive.reset_mock()
        self.editor._save(None)
        self.editor.status.set_text.assert_not_called()
        self.editor.save_button.set_sensitive.assert_not_called()

    def close_then_fail(self, *_args):
        self.editor.destroy()
        raise OSError("closed during save")

    def open_help(self, token, field="panel", selection=(), position=0):
        entry = self.editor.entries[field]
        entry.get_selection_bounds.return_value = selection
        cursor = [position]
        entry.get_position.side_effect = lambda: cursor[0]
        entry.set_position.side_effect = lambda value: cursor.__setitem__(0, value)
        self.editor._focus_field(entry, None, field)
        help_dialog = mock.Mock()
        help_dialog.run.return_value = token
        with mock.patch.object(self.module, "FormatHelp", return_value=help_dialog):
            self.editor._open_help(None)
        return entry, help_dialog

    def test_t1181_help_replaces_tooltip_selection_without_saving(self):
        self.edit("tooltip", "old %A")
        entry, help_dialog = self.open_help("%Y", "tooltip", (0, 3), 3)
        self.assertEqual(entry.get_text(), "%Y %A")
        entry.set_position.assert_any_call(2)
        self.assertEqual(entry.get_position(), 2)
        entry.grab_focus_without_selecting.assert_called_once()
        help_dialog.close.assert_called_once()
        self.store.save.assert_not_called()

    def test_t1181_cancel_restores_original_selection_and_text(self):
        entry, _help_dialog = self.open_help(None, selection=(0, 2), position=2)
        self.assertEqual(entry.get_text(), "%H:%M")
        entry.select_region.assert_called_once_with(0, 2)
        self.assertEqual(self.editor._focused_field_title(), "Panel and world clocks")

    def test_t1181_overflow_is_visible_and_does_not_truncate(self):
        self.edit("panel", "x" * 256)
        entry, _dialog = self.open_help("%d", position=256)
        self.assertEqual(entry.get_text(), "x" * 256)
        self.assertIn("exceed 256", self.editor.status.get_text())

    def test_t1181_external_change_during_help_preserves_new_text(self):
        entry = self.editor.entries["panel"]
        target = (entry, "old", (0, 3))
        with self.assertRaisesRegex(ValueError, "changed while help"):
            self.editor._insert_help_token(target, "%Y")
        self.assertEqual(entry.get_text(), "%H:%M")

    def test_t1181_destroy_during_help_closes_dialog_and_never_restores_focus(self):
        entry = self.editor.entries["panel"]
        entry.get_selection_bounds.return_value = ()
        entry.get_position.return_value = 0
        help_dialog = mock.Mock()
        help_dialog.run.side_effect = self.close_during_save
        with mock.patch.object(self.module, "FormatHelp", return_value=help_dialog):
            self.editor._open_help(None)
        help_dialog.close.assert_called_once()
        entry.grab_focus_without_selecting.assert_not_called()
        self.editor._focus_field(entry, None, "tooltip")
        self.assertEqual(self.editor._focused_field, "panel")
        self.editor._open_help(None)

    def test_t1181_help_construction_failure_preserves_draft_and_focus(self):
        entry = self.editor.entries["panel"]
        entry.get_selection_bounds.return_value = (0, 2)
        entry.get_position.return_value = 2
        with mock.patch.object(self.module, "FormatHelp", side_effect=RuntimeError("native failed")):
            self.editor._open_help(None)
        self.assertIn("native failed", self.editor.status.get_text())
        entry.grab_focus_without_selecting.assert_called_once()

    def test_t1198_insertion_change_callback_destroy_prevents_caret_access(self):
        entry = self.editor.entries["panel"]
        target = (entry, entry.get_text(), (0, 2))
        entry.set_text.side_effect = self.close_during_save
        self.editor._insert_help_token(target, "%Y")
        entry.set_position.assert_not_called()

    def test_t1198_focus_callback_destroy_prevents_selection_access(self):
        entry = self.editor.entries["panel"]
        target = (entry, entry.get_text(), (0, 2))
        entry.get_position.return_value = 2
        entry.grab_focus_without_selecting.side_effect = self.close_during_save
        self.editor._restore_help_focus(target)
        entry.select_region.assert_not_called()
        entry.set_position.assert_not_called()

    def test_t1198_closing_during_help_construction_prevents_modal_run(self):
        entry = self.editor.entries["panel"]
        entry.get_selection_bounds.return_value = ()
        entry.get_position.return_value = 0
        help_dialog = mock.Mock()

        def construct(*_args):
            self.editor.destroy()
            return help_dialog

        with mock.patch.object(self.module, "FormatHelp", side_effect=construct):
            self.editor._open_help(None)
        help_dialog.run.assert_not_called()
        help_dialog.close.assert_called_once()
