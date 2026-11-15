"""Native settings runner isolation, fixture dispatch, and private GTK regressions."""

import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_gtk_settings.py"
SPEC = importlib.util.spec_from_file_location("native_settings_test", SCRIPT)
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


def country_native_modules(widget, window_factory):
    repository = types.SimpleNamespace(Gtk=types.SimpleNamespace(Window=window_factory))
    widgets = types.SimpleNamespace(SettingsWidget=mock.Mock())
    return {
        "gi": types.SimpleNamespace(repository=repository), "gi.repository": repository,
        "xapp": types.SimpleNamespace(SettingsWidgets=widgets), "xapp.SettingsWidgets": widgets,
        "chronos_settings_widgets_calendars": types.SimpleNamespace(
            AdditionalCountryList=mock.Mock(return_value=widget)),
    }


class NativeSettingsHarnessTests(unittest.TestCase):
    def test_t1235_import_window_failure_releases_widget(self):
        widget = mock.Mock()
        factory = mock.Mock(side_effect=RuntimeError("window failed"))
        modules = country_native_modules(widget, factory)
        modules["gi.repository"].GLib = mock.Mock()
        modules["chronos_settings_widgets_calendars"].CalendarPluginChoices = mock.Mock(return_value=widget)
        modules["chronos_calendar_plugin_data"] = mock.Mock()
        with mock.patch.dict(CHECK.sys.modules, modules):
            with self.assertRaisesRegex(RuntimeError, "window failed"):
                CHECK.check_import_lifetime({"calendar-plugins": {}})
        widget.destroy.assert_called_once()
        modules["gi.repository"].GLib.source_remove.assert_not_called()

    def test_t1235_import_action_failure_cancels_pending_probe(self):
        widget, window = mock.Mock(), mock.Mock()
        widget._on_import.side_effect = RuntimeError("import failed")
        modules = country_native_modules(widget, mock.Mock(return_value=window))
        glib = mock.Mock()
        glib.idle_add.return_value = 17
        modules["gi.repository"].GLib = glib
        modules["chronos_settings_widgets_calendars"].CalendarPluginChoices = mock.Mock(return_value=widget)
        modules["chronos_calendar_plugin_data"] = mock.Mock()
        with mock.patch.dict(CHECK.sys.modules, modules):
            with self.assertRaisesRegex(RuntimeError, "import failed"):
                CHECK.check_import_lifetime({"calendar-plugins": {}})
        glib.source_remove.assert_called_once_with(17)
        widget.destroy.assert_called_once()
        window.destroy.assert_called_once()

    def test_t1235_missing_native_chooser_reports_probe_failure(self):
        window, errors = mock.Mock(), []
        gtk = types.SimpleNamespace(Window=types.SimpleNamespace(list_toplevels=lambda: []))
        with mock.patch.dict(CHECK.sys.modules, {"gi.repository": types.SimpleNamespace(Gtk=gtk)}):
            self.assertFalse(CHECK.close_import_owner(window, errors))
        self.assertEqual(errors, ["T1235: import chooser was not opened"])
        window.destroy.assert_called_once()

    def test_t1235_surviving_native_chooser_is_cancelled_after_failure(self):
        window, chooser, errors = mock.Mock(), mock.Mock(), []
        gtk = types.SimpleNamespace(Window=types.SimpleNamespace(list_toplevels=lambda: [chooser]),
                                    FileChooserDialog=type(chooser),
                                    ResponseType=types.SimpleNamespace(CANCEL=0))
        with mock.patch.dict(CHECK.sys.modules, {"gi.repository": types.SimpleNamespace(Gtk=gtk)}):
            self.assertFalse(CHECK.close_import_owner(window, errors))
        self.assertEqual(errors, ["T1235: import chooser survived parent destruction"])
        chooser.response.assert_called_once_with(0)

    def test_t1223_button_completion_does_not_depend_on_successful_save(self):
        button, context = mock.Mock(), mock.Mock()
        callbacks = []
        button.connect.side_effect = lambda _signal, callback: callbacks.append(callback) or 41
        context.iteration.side_effect = lambda _block: callbacks[0](button)
        glib = types.SimpleNamespace(MainContext=types.SimpleNamespace(default=lambda: context))
        with mock.patch.dict(CHECK.sys.modules, {"gi.repository": types.SimpleNamespace(GLib=glib)}):
            CHECK.activate_button(button)
        context.iteration.assert_called_once_with(True)
        button.disconnect.assert_called_once_with(41)

    def test_t1223_button_cancellation_disconnects_owned_signal(self):
        button, context = mock.Mock(), mock.Mock()
        button.connect.return_value = 42
        context.iteration.side_effect = KeyboardInterrupt()
        glib = types.SimpleNamespace(MainContext=types.SimpleNamespace(default=lambda: context))
        with mock.patch.dict(CHECK.sys.modules, {"gi.repository": types.SimpleNamespace(GLib=glib)}):
            with self.assertRaises(KeyboardInterrupt):
                CHECK.activate_button(button)
        button.disconnect.assert_called_once_with(42)

    def test_t1223_weather_window_failure_releases_widget(self):
        widget = mock.Mock()
        factory = mock.Mock(side_effect=RuntimeError("window failed"))
        modules = country_native_modules(widget, factory)
        modules["chronos_settings_widgets_weather"] = types.SimpleNamespace(local_city_name=mock.Mock())
        with mock.patch.dict(CHECK.sys.modules, modules):
            with self.assertRaisesRegex(RuntimeError, "window failed"):
                CHECK.check_weather_suggestion(mock.Mock(return_value=widget), {"weather-location": {}})
        widget.destroy.assert_called_once()

    def test_t1223_weather_parent_failure_releases_widget_and_window(self):
        widget, window = mock.Mock(), mock.Mock()
        window.add.side_effect = RuntimeError("parent failed")
        modules = country_native_modules(widget, mock.Mock(return_value=window))
        modules["chronos_settings_widgets_weather"] = types.SimpleNamespace(local_city_name=mock.Mock())
        with mock.patch.dict(CHECK.sys.modules, modules):
            with self.assertRaisesRegex(RuntimeError, "parent failed"):
                CHECK.check_weather_suggestion(mock.Mock(return_value=widget), {"weather-location": {}})
        widget.destroy.assert_called_once()
        window.destroy.assert_called_once()

    def test_t1213_unrelated_window_finalization_is_not_a_dialog_leak(self):
        window, stale, widget, field = (mock.Mock() for _index in range(4))
        window_factory = mock.Mock(return_value=window)
        window_factory.list_toplevels.side_effect = [[window, stale], [window]]
        module = types.SimpleNamespace(list_edit_factory=mock.Mock(return_value=field))
        repository = types.SimpleNamespace(Gtk=types.SimpleNamespace(Window=window_factory))
        callbacks = []
        field.connect.side_effect = lambda _signal, callback: callbacks.append(callback)

        def fail_dialog():
            created = module.list_edit_factory({})
            try:
                created.bind_object.connect("changed", mock.Mock())
            finally:
                callbacks[0](created)

        widget.open_add_edit_dialog.side_effect = fail_dialog
        modules = {"gi.repository": repository, "chronos_settings_widgets_worldclocks": module}
        with mock.patch.dict(CHECK.sys.modules, modules):
            CHECK.check_clock_field_failure(mock.Mock(return_value=widget), {"worldclocks": {}})
        window.destroy.assert_called_once()

    def test_t1204_close_probe_reports_and_cleans_surviving_modal(self):
        window, widget = mock.Mock(), mock.Mock()
        gtk = types.SimpleNamespace(Window=types.SimpleNamespace(list_toplevels=lambda: [widget._dialog]))
        failures = []
        with mock.patch.dict(CHECK.sys.modules, {"gi.repository": types.SimpleNamespace(Gtk=gtk)}):
            CHECK.close_clock_owner(window, widget, failures)
        self.assertEqual(failures, ["T1204: modal survived parent closure"])
        widget._dialog.destroy.assert_called_once()

    def test_t1207_plugin_window_failure_releases_widget(self):
        widget = mock.Mock()
        factory = mock.Mock(side_effect=RuntimeError("window failed"))
        modules = country_native_modules(widget, factory)
        calendar_module = modules["chronos_settings_widgets_calendars"]
        calendar_module.CalendarPluginChoices = mock.Mock(return_value=widget)
        calendar_module.LOGGER = mock.Mock()
        with mock.patch.dict(CHECK.sys.modules, modules), \
                mock.patch.object(CHECK, "prepare_filename_plugins", return_value=(Path("/private"), [], None)):
            with self.assertRaisesRegex(RuntimeError, "window failed"):
                CHECK.check_plugin_filenames(Path("/private"), {"calendar-plugins": {}})
        widget.destroy.assert_called_once()

    def test_t1200_window_construction_failure_releases_widget(self):
        widget = mock.Mock()
        factory = mock.Mock(side_effect=RuntimeError("window failed"))
        with mock.patch.dict(CHECK.sys.modules, country_native_modules(widget, factory)):
            with self.assertRaisesRegex(RuntimeError, "window failed"):
                CHECK.check_country_dialog_types({"extra-country-calendars": {}})
        widget.destroy.assert_called_once()

    def test_t1200_parenting_failure_releases_widget_and_window(self):
        widget, window = mock.Mock(), mock.Mock()
        window.add.side_effect = RuntimeError("parent failed")
        factory = mock.Mock(return_value=window)
        with mock.patch.dict(CHECK.sys.modules, country_native_modules(widget, factory)):
            with self.assertRaisesRegex(RuntimeError, "parent failed"):
                CHECK.check_country_dialog_types({"extra-country-calendars": {}})
        widget.destroy.assert_called_once()
        window.destroy.assert_called_once()

    def test_t1200_teardown_probe_window_failure_releases_widget(self):
        widget = mock.Mock()
        factory = mock.Mock(side_effect=RuntimeError("window failed"))
        with mock.patch.dict(CHECK.sys.modules, country_native_modules(widget, factory)):
            with self.assertRaisesRegex(RuntimeError, "window failed"):
                CHECK.check_teardown(mock.Mock(return_value=widget), {"sample": {}}, "sample", {"stored": ""})
        widget.destroy.assert_called_once()

    def test_memory_backend_copies_input_and_notifies_only_the_changed_key(self):
        raw = [{"label": "Paris"}]
        settings = CHECK.MemorySettings({"clocks": {"columns": []}}, "clocks", raw)
        settings.get_value("clocks").append({"label": "Tokyo"})
        self.assertEqual(len(raw), 1)
        changed, other = mock.Mock(), mock.Mock()
        settings.listen("clocks", changed)
        settings.listen("other", other)
        settings.set_value("clocks", [])
        changed.assert_called_once_with("clocks", [])
        other.assert_not_called()
        self.assertEqual(settings.writes, [("clocks", [])])
        self.assertTrue(settings.has_property("clocks", "columns"))
        self.assertFalse(settings.has_property("clocks", "unknown"))
        self.assertTrue(settings.has_key("clocks"))
        self.assertFalse(settings.has_key("unknown"))
        self.assertEqual(settings.get_property("clocks", "columns"), [])

    def test_child_verifies_isolation_before_importing_native_widgets(self):
        with mock.patch.object(CHECK, "verify_isolation", side_effect=RuntimeError("shared display")), \
                mock.patch.object(CHECK, "load_widgets") as load:
            with self.assertRaisesRegex(RuntimeError, "shared display"):
                CHECK.run_isolated(Path("/private"))
        load.assert_not_called()

    @mock.patch.object(CHECK, "check_weather_runtime_status")
    @mock.patch.object(CHECK, "report_progress")
    def test_fixture_dispatch_covers_unicode_weather_country_and_clock_neighbors(self, progress, runtime_status):
        import_lifetime = mock.Mock(return_value=1)
        option_lifetime = mock.Mock(return_value=1)
        country_undo = mock.Mock(return_value=5)
        dialog_wrapping = mock.Mock(return_value=1)
        region_cycling = mock.Mock(return_value=2)
        country_cycling = mock.Mock(return_value=2)
        with mock.patch.object(CHECK, "verify_isolation"), \
                mock.patch.object(CHECK, "load_widgets", return_value=("weather", "country", "clocks")), \
                mock.patch.object(CHECK, "check_inline_layout") as inline_layout, \
                mock.patch.object(CHECK, "check_weather") as weather, \
                mock.patch.object(CHECK, "check_weather_suggestion") as suggestion, \
                mock.patch.object(CHECK, "check_weather_status_bounds") as weather_bounds, \
                mock.patch.object(CHECK, "check_country") as country, \
                mock.patch.object(CHECK, "check_teardown") as teardown, \
                mock.patch.object(CHECK, "check_plugin_filenames", return_value=6) as filenames, \
                mock.patch.multiple(CHECK, check_import_lifetime=import_lifetime,
                                    check_option_lifetime=option_lifetime,
                                    check_country_remove_undo=country_undo,
                                    check_country_dialog_wrapping=dialog_wrapping,
                                    check_country_cycling=country_cycling,
                                    check_region_cycling=region_cycling), \
                mock.patch.object(CHECK, "check_import_status_widths", return_value=2) as import_widths, \
                mock.patch.object(CHECK, "check_country_dialog_types", return_value=21) as country_types, \
                mock.patch.object(CHECK, "check_clock_entry_failure") as entry_failure, \
                mock.patch.object(CHECK, "check_clock_completion_close") as completion_close, \
                mock.patch.object(CHECK, "check_clock_field_failure") as field_failure, \
                mock.patch.object(CHECK, "check_clock_lifetime", return_value=2) as clock_lifetime, \
                mock.patch.object(CHECK, "check_clock_editor", return_value=2) as clock_editor, \
                mock.patch.object(CHECK, "check_clock_preview_formats", return_value=16) as clock_formats, \
                mock.patch.object(CHECK, "check_clocks") as clocks, redirect_stdout(io.StringIO()):
            self.assertEqual(CHECK.run_isolated(Path("/private")), 0)
        stages = [call.args for call in progress.call_args_list]
        self.assertTrue(all(directory == Path("/private") for directory, _stage in stages))
        self.assertEqual(stages[-1][1], "check_region_cycling",
                         "T1193: every settings stage reports progress through the last one")
        names = [stage for _directory, stage in stages]
        self.assertEqual(names.count("teardown case"), teardown.call_count)
        self.assertEqual(names.count("unicode case") + names.count("weather NUL case"), weather.call_count)
        self.assertEqual(inline_layout.call_count, 2)
        suggestion.assert_called_once()
        weather_bounds.assert_called_once()
        runtime_status.assert_called_once()
        self.assertEqual(weather.call_count, 22)
        self.assertEqual(country.call_count, 8)
        self.assertTrue(all(not call.args[2]["valid"] for call in country.call_args_list))
        self.assertEqual(clocks.call_count, 2)
        self.assertIn("\0", clocks.call_args.args[2]["savedClocks"][1]["timezone"])
        self.assertEqual(len(clocks.call_args.args[2]["selectedClocks"]), 5)
        self.assertEqual(teardown.call_count, 17)
        filenames.assert_called_once()
        import_lifetime.assert_called_once()
        self.assertEqual(option_lifetime.call_count, 2)
        import_widths.assert_called_once()
        country_types.assert_called_once()
        country_undo.assert_called_once()
        dialog_wrapping.assert_called_once()
        region_cycling.assert_called_once()
        entry_failure.assert_called_once()
        completion_close.assert_called_once()
        field_failure.assert_called_once()
        clock_lifetime.assert_called_once()
        clock_editor.assert_called_once()
        clock_formats.assert_called_once()

    def test_missing_native_tools_fail_instead_of_skipping(self):
        with mock.patch.object(CHECK.shutil, "which", return_value=None), \
                mock.patch.object(CHECK, "run_session") as run, redirect_stderr(io.StringIO()):
            self.assertEqual(CHECK.main(), 1)
        run.assert_not_called()

    def test_native_diagnostics_fail_even_when_child_exits_successfully(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        def run(directory, environment, script):
            self.assertEqual(environment["G_DEBUG"], "fatal-criticals")
            self.assertEqual(script, SCRIPT)
            (directory / "session.log").write_text("UnicodeEncodeError: swallowed GTK callback\n")
            return 0

        with mock.patch.object(CHECK.shutil, "which", return_value="installed"), \
                mock.patch.object(CHECK.tempfile, "TemporaryDirectory", return_value=temporary), \
                mock.patch.object(CHECK, "run_session", side_effect=run), redirect_stderr(io.StringIO()):
            self.assertEqual(CHECK.main(), 1)
        self.assertFalse(Path(temporary.name).exists())


    def test_T1193_stalled_settings_session_fails_with_its_reason(self):
        def stall(directory, _environment, _script):
            (directory / "session.log").write_text("")
            raise CHECK.SessionStalled("no progress after: check_clocks")

        errors = io.StringIO()
        with mock.patch.object(CHECK.shutil, "which", return_value="installed"), \
                mock.patch.object(CHECK, "run_session", side_effect=stall), redirect_stderr(errors):
            self.assertEqual(CHECK.main(), 1)
        self.assertIn("after: check_clocks", errors.getvalue())


class NativeSettingsRegressionTests(unittest.TestCase):
    def test_t1160_import_status_fits_composed_page_and_preserves_accessible_text(self):
        # T1193: no elapsed-time cap; the shared harness stops a stalled session.
        result = subprocess.run(["/usr/bin/python3", str(SCRIPT)], capture_output=True,
                                text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        reports = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
        widths = next(report["T1160"] for report in reports if "T1160" in report)
        self.assertEqual([result["font"] for result in widths], ["Sans 10", "Sans 14"])
        self.assertTrue(all(result["after"] <= 960 for result in widths), widths)
