"""T1181 modal reference selection, filtering and destruction boundaries."""

from types import SimpleNamespace
from unittest import mock
import unittest

from helpers.settings_widgets_fixture import APPLET_DIR, load_module
from helpers.settings_widgets_fixture import tearDownModule as teardown_fixture


def tearDownModule():
    teardown_fixture()


def render(_field, text):
    return text


class FormatHelpTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module(APPLET_DIR / "chronos_settings_format_help.py", "format_help_test")
        self.model = []
        self.dialog = mock.Mock()
        gtk = mock.Mock(ListStore=mock.Mock(return_value=self.model), Dialog=mock.Mock(return_value=self.dialog))
        gtk.SearchEntry.return_value.get_text.return_value = ""
        self.selection = gtk.TreeView.return_value.get_selection.return_value
        self.selection.get_selected.return_value = (self.model, None)
        patches = {
            "Gtk": gtk,
            "GLib": SimpleNamespace(MAJOR_VERSION=2, MINOR_VERSION=80, MICRO_VERSION=0),
            "Pango": SimpleNamespace(WrapMode=SimpleNamespace(WORD_CHAR=0)),
        }
        self.patch = mock.patch.multiple(self.module, **patches)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.help = self.module.FormatHelp(None, "Reference", render)
        self.addCleanup(self.help.close)

    def test_reference_filter_selection_and_insert_response(self):
        self.assertEqual(len(self.model), 57)
        self.help.search.get_text.return_value = "%Y"
        self.help._filter()
        self.assertEqual(self.model[0][0], "%Y")
        self.assertEqual(len(self.model), 1)
        self.selection.get_selected.return_value = (self.model, 0)
        self.help._selection_changed()
        self.dialog.set_response_sensitive.assert_called_with(self.module.Gtk.ResponseType.OK, True)
        self.dialog.run.return_value = self.module.Gtk.ResponseType.OK
        self.assertEqual(self.help.run(), "%Y")

    def test_unavailable_selection_cannot_be_inserted_even_with_forced_response(self):
        self.help.search.get_text.return_value = "%n"
        self.help._filter()
        self.selection.get_selected.return_value = (self.model, 0)
        self.help._selection_changed()
        self.dialog.set_response_sensitive.assert_called_with(self.module.Gtk.ResponseType.OK, False)
        self.dialog.run.side_effect = [self.module.Gtk.ResponseType.OK, self.module.Gtk.ResponseType.CANCEL]
        self.assertIsNone(self.help.run())
        self.assertEqual(self.dialog.run.call_count, 2)

    def test_empty_selection_and_cancel_return_no_token(self):
        self.dialog.run.return_value = self.module.Gtk.ResponseType.CANCEL
        self.assertIsNone(self.help._selected())
        self.assertIsNone(self.help.run())

    def test_close_cuts_off_pending_filter_selection_and_modal_work(self):
        self.help.close()
        before = list(self.model)
        self.help._filter()
        self.help._selection_changed()
        self.assertIsNone(self.help._selected())
        self.assertIsNone(self.help.run())
        self.assertEqual(self.model, before)
        self.help.close()
        self.dialog.destroy.assert_called_once()

    def test_partial_build_failure_destroys_native_dialog(self):
        with mock.patch.object(self.module.FormatHelp, "_build", side_effect=RuntimeError("native failure")):
            with self.assertRaises(RuntimeError):
                self.module.FormatHelp(None, "Reference", render)
        self.dialog.destroy.assert_called_once()
