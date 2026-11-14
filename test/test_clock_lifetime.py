"""T1204: backend and modal ownership end when their clock list closes."""

from unittest import mock

from helpers.settings_widgets_fixture import (
    WORLDCLOCKS_PATH, DialogSettings, FakeSettings, GtkDialog, GtkLabel,
    GtkMessageDialog, JSONSettingsList, Model, load_module,
    tearDownModule as teardown_fixture, unittest,
)


def tearDownModule():
    teardown_fixture()


class ClockLifetimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module(WORLDCLOCKS_PATH, "clock_lifetime_test")

    def setUp(self):
        GtkDialog.on_run = None
        GtkMessageDialog.instances.clear()
        self.settings = FakeSettings({"worldclocks": []})
        self.settings.get_property = DialogSettings().get_property
        self.clocks = self.module.ClocksList({"value": []}, "worldclocks", self.settings)
        self.addCleanup(self.clocks.destroy)
        self.addCleanup(setattr, GtkDialog, "on_run", None)

    def test_t1204_destroy_detaches_only_owned_listener_and_fences_callbacks(self):
        other = mock.Mock()
        self.settings.listen("worldclocks", other)
        callback = self.settings.listeners["worldclocks"][0]
        self.clocks.destroy()
        self.clocks.destroy()
        self.assertEqual(self.settings.listeners["worldclocks"], [other])
        self.settings.set_value("worldclocks", [{"label": "Tokyo", "timezone": "Asia/Tokyo"}])
        callback()
        self.assertEqual(self.clocks.model.rows, [])
        other.assert_called_once()
        with mock.patch.object(self.clocks.model, "iter_n_children", side_effect=AssertionError("closed model")):
            self.clocks.update_button_sensitivity()
            self.assertIsNone(self.clocks.open_add_edit_dialog())
        self.clocks.list_changed()
        self.assertEqual(len(self.settings.writes), 1)

    def test_t1204_close_during_normalization_stops_native_repopulation(self):
        self.settings.values["worldclocks"] = [{"label": "Built-in duplicate", "timezone": "UTC"}]
        with mock.patch.object(self.settings, "set_value", side_effect=lambda *_args: self.clocks.destroy()), \
                mock.patch.object(JSONSettingsList, "on_setting_changed") as populate:
            self.clocks.on_setting_changed()
        populate.assert_not_called()

    def test_t1204_cancelled_constructor_detaches_admitted_listener(self):
        original = JSONSettingsList.__init__
        failed = []

        def cancel(owner, *args):
            original(owner, *args)
            failed.append(owner)
            raise KeyboardInterrupt("cancel clock setup")

        with mock.patch.object(JSONSettingsList, "__init__", cancel):
            with self.assertRaisesRegex(KeyboardInterrupt, "cancel clock setup"):
                self.module.ClocksList({"value": []}, "worldclocks", self.settings)
        self.assertNotIn(failed[0]._settings_changed_callback, self.settings.listeners["worldclocks"])
        self.assertIn(self.clocks._settings_changed_callback, self.settings.listeners["worldclocks"])

    def test_t1204_parent_close_cancels_modal_even_when_it_returns_ok(self):
        dialogs = []

        def close(dialog):
            dialogs.append(dialog)
            self.clocks.destroy()
            return 1 if len(dialogs) == 1 else 0

        GtkDialog.on_run = close
        self.assertIsNone(self.clocks.open_add_edit_dialog())
        self.assertEqual(len(dialogs), 1, "a closed owner cannot reenter the modal")
        self.assertTrue(dialogs[0].destroyed)
        self.assertEqual(self.settings.writes, [])

    def test_t1204_reentrant_open_cannot_admit_second_modal(self):
        def reopen(_dialog):
            with mock.patch.object(self.module.Gtk, "Dialog", side_effect=AssertionError("second modal")):
                self.assertIsNone(self.clocks.open_add_edit_dialog())
            return 0

        GtkDialog.on_run = reopen
        self.assertIsNone(self.clocks.open_add_edit_dialog())

    def test_t1204_capacity_dialog_failure_releases_window(self):
        self.clocks.model = Model(self.module.MAX_CLOCKS)
        with mock.patch.object(GtkMessageDialog, "run", side_effect=RuntimeError("modal failed")):
            with self.assertRaisesRegex(RuntimeError, "modal failed"):
                self.clocks.open_add_edit_dialog()
        self.assertTrue(GtkMessageDialog.instances[-1].destroyed)

    def test_t1204_parent_close_releases_capacity_dialog_during_run(self):
        self.clocks.model = Model(self.module.MAX_CLOCKS)

        def close(dialog):
            self.clocks.destroy()
            self.assertTrue(dialog.destroyed)

        with mock.patch.object(GtkMessageDialog, "run", close):
            self.assertIsNone(self.clocks.open_add_edit_dialog())

    def test_t1204_dialog_close_fences_entry_callbacks(self):
        dialog = GtkDialog()
        presenter = self.module.ClockDialogStatePresenter(self.clocks, dialog, GtkLabel())
        dialog.destroy()
        with mock.patch.object(presenter, "values_from_widgets", side_effect=AssertionError("closed entries")):
            presenter.update({})

    def test_t1204_status_notification_closes_before_model_access(self):
        with mock.patch.object(self.clocks.status, "set_text", side_effect=lambda _text: self.clocks.destroy()), \
                mock.patch.object(self.clocks.model, "iter_n_children", side_effect=AssertionError("closed model")):
            self.assertIsNone(self.clocks.open_add_edit_dialog())

    def test_t1204_button_notification_closes_before_tooltip_access(self):
        with mock.patch.object(self.clocks.add_button, "set_sensitive", side_effect=lambda _value: self.clocks.destroy()), \
                mock.patch.object(self.clocks.add_button, "set_tooltip_text", side_effect=AssertionError("closed button")):
            self.clocks.update_button_sensitivity()

    def test_t1204_seed_notification_closes_before_next_field_and_footer(self):
        dialog = GtkDialog()
        builder = self.clocks.dialog_builder
        original = builder._attach_field

        def attach(content, column):
            self.assertFalse(dialog.destroyed, "cannot attach after closure")
            field = original(content, column)
            field.set_widget_value = mock.Mock(side_effect=lambda _value: dialog.destroy())
            return field

        self.clocks._dialog = dialog
        dialog.connect("destroy", lambda _dialog: self.clocks.destroy())
        with mock.patch.object(builder, "_attach_field", attach), \
                mock.patch.object(builder, "_add_footer", side_effect=AssertionError("closed footer")):
            builder.build_content(dialog, {"label": "Tokyo", "timezone": "Asia/Tokyo"})

    def test_t1204_closed_report_and_preview_notifications_stop_widget_access(self):
        dialog, label = GtkDialog(), GtkLabel()
        presenter = self.module.ClockDialogStatePresenter(self.clocks, dialog, label)
        with mock.patch.object(label, "set_text", side_effect=lambda _text: dialog.destroy()), \
                mock.patch.object(self.module, "set_error_state", side_effect=AssertionError("closed label")):
            presenter._report({}, "Changed")
            presenter._report({}, "Late")

    def test_t1204_closure_while_marking_field_stops_remaining_descriptions(self):
        dialog = GtkDialog()
        presenter = self.module.ClockDialogStatePresenter(self.clocks, dialog, GtkLabel())
        fields = {"label": mock.Mock(), "timezone": mock.Mock()}
        with mock.patch.object(self.module, "set_invalid", side_effect=lambda *_args: dialog.destroy()), \
                mock.patch.object(self.module, "describe_widget") as describe:
            presenter._report(fields, "Invalid", "label")
        describe.assert_not_called()

    def test_t1204_open_list_change_still_saves(self):
        rows = [{"label": "Tokyo", "timezone": "Asia/Tokyo"}]
        self.clocks.model.rows = rows
        self.clocks.list_changed()
        self.assertEqual(self.settings.get_value("worldclocks"), rows)


if __name__ == "__main__":
    unittest.main()
