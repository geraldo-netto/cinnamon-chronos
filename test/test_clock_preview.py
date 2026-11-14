"""T1214: live preview owns its timer and subscriptions, not its settings."""

from unittest import mock

from helpers.settings_widgets_fixture import (
    APPLET_DIR, FakeSettings, GtkDialog, load_module, sys, types, unittest,
    tearDownModule as teardown_fixture,
)


def tearDownModule():
    teardown_fixture()


class ClockPreviewTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module(APPLET_DIR / "chronos_settings_clock_preview.py", "clock_preview_test")
        self.dialog = GtkDialog()
        self.label = mock.Mock()
        self.renderer, self.desktop = mock.Mock(), mock.Mock()
        self.renderer.render.return_value = "08:30"
        self.desktop.connect.return_value = 7
        self.desktop.get_boolean.return_value = True
        self.desktop.get_property.return_value.has_key.return_value = True
        self.settings = FakeSettings({"clock-formats": {"panel": "%H:%M", "tooltip": "%A"}})
        self.source = mock.Mock(timeout_add_seconds=mock.Mock(return_value=42), Error=RuntimeError)
        patches = mock.patch.multiple(self.module, GLib=self.source,
                                      NativeWorldClockRenderer=mock.Mock(return_value=self.renderer))
        patches.start()
        self.addCleanup(patches.stop)
        gio = types.SimpleNamespace(Settings=types.SimpleNamespace(new=mock.Mock(return_value=self.desktop)))
        native = mock.patch.object(sys.modules["gi.repository"], "Gio", gio, create=True)
        native.start()
        self.addCleanup(native.stop)
        self.preview = self.module.ClockTimePreview(self.dialog, self.label, self.settings)
        self.addCleanup(self.dialog.destroy)

    def test_t1214_saved_panel_and_desktop_changes_refresh_the_selected_clock(self):
        self.renderer.configure.assert_called_with("%H:%M", True)
        self.preview.select_timezone("Asia/Tokyo")
        self.renderer.select_zone.assert_called_with("Asia/Tokyo")
        self.label.set_text.assert_called_with("Current time: 08:30")
        self.settings.set_value("clock-formats", {"panel": "%S", "tooltip": "ignored"})
        self.renderer.configure.assert_called_with("%S", True)
        self.desktop.get_boolean.return_value = False
        self.preview._formats_changed()
        self.renderer.configure.assert_called_with("%S", False)
        self.desktop.get_property.return_value.has_key.return_value = False
        self.settings.set_value("clock-formats", None)
        self.renderer.configure.assert_called_with(None, True)

    def test_t1214_ticks_only_write_changed_visible_text(self):
        self.label.set_text.reset_mock()
        self.preview._tick()
        self.label.set_text.assert_not_called()
        self.renderer.render.return_value = "08:31"
        self.assertTrue(self.preview._tick())
        self.label.set_text.assert_called_once_with("Current time: 08:31")
        self.label.get_mapped.return_value = False
        self.renderer.render.reset_mock()
        self.preview._tick()
        self.renderer.render.assert_not_called()

    def test_t1214_invalid_zone_and_renderer_failure_remain_visible(self):
        self.renderer.select_zone.side_effect = ValueError("invalid zone")
        self.preview.select_timezone("Invalid/Zone")
        self.label.set_text.assert_called_with("Preview unavailable")
        self.preview._tick()
        self.label.set_text.assert_called_with("Preview unavailable")
        self.renderer.select_zone.side_effect = None
        self.renderer.render.side_effect = RuntimeError("native failure")
        self.preview.select_timezone("Asia/Tokyo")
        self.label.set_text.assert_called_with("Preview unavailable")
        self.renderer.render.side_effect = None
        self.renderer.render.return_value = ""
        self.preview.select_timezone(None)
        self.label.set_text.assert_called_with("Current time: —")

    def test_t1214_close_detaches_only_owned_handles_and_fences_late_callbacks(self):
        other = mock.Mock()
        self.settings.listen("clock-formats", other)
        self.dialog.destroy()
        self.preview.close()
        self.source.source_remove.assert_called_once_with(42)
        self.desktop.disconnect.assert_called_once_with(7)
        self.desktop.run_dispose.assert_called_once_with()
        self.renderer.close.assert_called_once_with()
        self.assertEqual(self.settings.listeners["clock-formats"], [other])
        self.preview._formats_changed()
        self.preview.select_timezone("Asia/Tokyo")
        self.preview._render()
        self.assertFalse(self.preview._tick())
        self.assertIsNone(self.preview.label)

    def test_t1214_owner_loss_during_render_stops_label_access(self):
        self.renderer.render.side_effect = lambda: self.dialog.destroy()
        self.label.set_text.reset_mock()
        self.assertFalse(self.preview._tick())
        self.label.set_text.assert_not_called()

    def test_t1214_cancelled_initialization_releases_partial_native_owner(self):
        dialog, label = GtkDialog(), mock.Mock()
        renderer, desktop = mock.Mock(), mock.Mock()
        desktop.connect.side_effect = KeyboardInterrupt("cancel preview")
        gio = sys.modules["gi.repository"].Gio
        with mock.patch.object(self.module, "NativeWorldClockRenderer", return_value=renderer), \
                mock.patch.object(gio.Settings, "new", return_value=desktop):
            with self.assertRaisesRegex(KeyboardInterrupt, "cancel preview"):
                self.module.ClockTimePreview(dialog, label, self.settings)
        renderer.close.assert_called_once_with()
        desktop.run_dispose.assert_called_once_with()
        self.assertEqual(self.settings.listeners["clock-formats"], [self.preview._formats_changed])
        dialog.destroy()

    def test_t1214_subscription_failure_releases_every_admitted_handle(self):
        dialog, renderer, desktop = GtkDialog(), mock.Mock(), mock.Mock()
        desktop.connect.return_value = 23
        original = self.settings.listen

        def fail(key, callback):
            original(key, callback)
            raise RuntimeError("listener failed")

        gio = sys.modules["gi.repository"].Gio
        with mock.patch.object(self.module, "NativeWorldClockRenderer", return_value=renderer), \
                mock.patch.object(gio.Settings, "new", return_value=desktop), \
                mock.patch.object(self.settings, "listen", fail):
            with self.assertRaisesRegex(RuntimeError, "listener failed"):
                self.module.ClockTimePreview(dialog, mock.Mock(), self.settings)
        self.assertEqual(self.settings.listeners["clock-formats"], [self.preview._formats_changed])
        desktop.disconnect.assert_called_once_with(23)
        desktop.run_dispose.assert_called_once_with()
        renderer.close.assert_called_once_with()
        dialog.destroy()

    def test_t1214_closure_during_initial_label_write_admits_no_timer(self):
        dialog, label, renderer, desktop = GtkDialog(), mock.Mock(), mock.Mock(), mock.Mock()
        renderer.render.return_value = "08:30"
        desktop.connect.return_value = 23
        label.set_text.side_effect = lambda _text: dialog.destroy()
        gio = sys.modules["gi.repository"].Gio
        self.source.timeout_add_seconds.reset_mock()
        with mock.patch.object(self.module, "NativeWorldClockRenderer", return_value=renderer), \
                mock.patch.object(gio.Settings, "new", return_value=desktop):
            preview = self.module.ClockTimePreview(dialog, label, self.settings)
        self.assertTrue(preview.closed)
        self.source.timeout_add_seconds.assert_not_called()
        desktop.disconnect.assert_called_once_with(23)
        renderer.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
