"""T1177: city-first clock editing without changing persisted row order."""

from unittest import mock

from helpers.settings_widgets_fixture import (
    WORLDCLOCKS_PATH, BaseWidget, DialogSettings, FakeSettings, GtkDialog, load_module,
    tearDownModule as teardown_fixture, types, unittest,
)


def tearDownModule():
    teardown_fixture()


class ClockEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module(WORLDCLOCKS_PATH, "clock_editor_test")

    def setUp(self):
        zones = types.SimpleNamespace(all_timezones=["Asia/Tokyo", "America/Sao_Paulo"],
                                      common_timezones=["Asia/Tokyo", "America/Sao_Paulo"])
        resolver = self.module.common.TimezoneResolver(zones, None, local_timezone="Europe/Rome")
        self.settings = FakeSettings({"worldclocks": []})
        self.settings.get_property = DialogSettings().get_property
        self.clocks = self.module.ClocksList({"value": []}, "worldclocks", self.settings, resolver)
        self.addCleanup(self.clocks.destroy)

    def editor(self, data=None):
        dialog = GtkDialog()
        self.addCleanup(dialog.destroy)
        widgets, presenter = self.clocks._build_dialog_content(
            dialog, data or {"label": None, "timezone": None})
        return dialog, widgets, presenter

    def change(self, widgets, key, text):
        widgets[key].set_widget_value(text)
        widgets[key].bind_object.emit_changed()

    def test_t1177_city_first_order_keeps_serializer_and_accessible_names(self):
        _dialog, widgets, _presenter = self.editor()
        self.assertEqual(list(widgets), ["timezone", "label"])
        self.assertEqual(self.clocks.entry_serializer.serialize("Tokyo", "Asia/Tokyo"),
                         ["Tokyo", "Asia/Tokyo"])
        self.assertEqual(widgets["timezone"].bind_object.get_accessible().name, "Timezone")
        self.assertEqual(widgets["label"].bind_object.get_accessible().name, "Display name")

    def test_t1177_suggested_name_follows_selected_city_until_manually_edited(self):
        dialog, widgets, _presenter = self.editor()
        self.change(widgets, "timezone", "Tokyo")
        self.assertEqual(widgets["label"].get_widget_value(), "Tokyo")
        self.assertTrue(dialog.sensitivity[-1][1])
        self.change(widgets, "timezone", "America/Sao_Paulo")
        self.assertEqual(widgets["label"].get_widget_value(), "Sao Paulo")
        self.change(widgets, "label", "Family")
        self.change(widgets, "timezone", "Asia/Tokyo")
        self.assertEqual(widgets["label"].get_widget_value(), "Family")

    def test_t1177_edit_preserves_custom_name_and_deliberately_empty_name(self):
        dialog, widgets, _presenter = self.editor({"label": "Work", "timezone": "Asia/Tokyo"})
        self.change(widgets, "timezone", "America/Sao_Paulo")
        self.assertEqual(widgets["label"].get_widget_value(), "Work")
        self.change(widgets, "label", "")
        self.change(widgets, "timezone", "Asia/Tokyo")
        self.assertEqual(widgets["label"].get_widget_value(), "")
        self.assertFalse(dialog.sensitivity[-1][1])

    def test_t1177_invalid_or_reserved_zone_never_suggests_a_saveable_clock(self):
        dialog, widgets, _presenter = self.editor()
        for zone in ("Nowhere/Atlantis", "UTC", "Europe/Rome", ""):
            self.change(widgets, "timezone", zone)
            self.assertFalse(dialog.sensitivity[-1][1])
            self.assertIsNone(widgets["label"].get_widget_value())

    def test_t1177_capacity_updates_on_external_settings_changes(self):
        self.assertEqual(self.clocks.capacity.text, "2 built-in clocks · 0 of 8 additional clocks")
        self.settings.set_value("worldclocks", [{"label": "Tokyo", "timezone": "Asia/Tokyo"}])
        self.assertEqual(self.clocks.capacity.text, "2 built-in clocks · 1 of 8 additional clocks")
        self.settings.set_value("worldclocks", [])
        self.assertEqual(self.clocks.capacity.text, "2 built-in clocks · 0 of 8 additional clocks")

    def test_t1215_destroy_detaches_and_disposes_owned_completion_once(self):
        entry = self.module.ListEditEntry(label="Timezone", completions=[("Tokyo", "Asia/Tokyo")])
        completion = entry.completion
        with mock.patch.object(completion, "run_dispose", create=True) as dispose:
            entry.destroy()
            entry.destroy()
        self.assertIsNone(entry.bind_object.completion)
        self.assertIsNone(entry.completion)
        dispose.assert_called_once_with()

    def test_t1215_selection_stops_when_text_change_closes_entry(self):
        entry = self.module.ListEditEntry(label="Timezone", completions=[("Tokyo", "Asia/Tokyo")])
        completion = entry.completion
        with mock.patch.object(entry.bind_object, "set_text", side_effect=lambda _text: entry.destroy()), \
                mock.patch.object(entry.bind_object, "set_position", side_effect=AssertionError("closed caret")):
            self.assertTrue(self.module.timezone_completion_selected(completion, [["Tokyo", "Asia/Tokyo"]], 0))
            self.assertTrue(self.module.timezone_completion_selected(completion, [], 0))

    def test_t1177_connection_stops_when_first_field_closes_dialog(self):
        dialog, widgets, presenter = self.editor()
        with mock.patch.object(widgets["timezone"].bind_object, "connect", side_effect=lambda *_args: dialog.destroy()), \
                mock.patch.object(widgets["label"].bind_object, "connect", side_effect=AssertionError("closed field")):
            self.clocks.dialog_builder._connect_fields(widgets, mock.Mock(), presenter.available)

    def test_t1215_completion_returned_after_close_is_settled(self):
        original = self.module.attach_timezone_completion
        created = []

        def attach(entry, rows):
            completion = original(entry, rows)
            created.append(completion)
            BaseWidget.instances[-1].destroy()
            return completion

        with mock.patch.object(self.module, "attach_timezone_completion", attach):
            widget = self.module.ListEditEntry(label="Timezone", completions=[("Tokyo", "Asia/Tokyo")])
        self.assertIsNone(widget.completion)
        self.assertIsNone(created[0].model)


if __name__ == "__main__":
    unittest.main()
