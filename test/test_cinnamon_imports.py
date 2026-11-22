"""Native Cinnamon popup regressions, harness isolation, and cleanup."""

import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_cinnamon_imports.py"
SPEC = importlib.util.spec_from_file_location("check_cinnamon_imports_test", SCRIPT)
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


class NativeImportHarnessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def test_private_environment_precedes_session_start_and_keeps_parent_unchanged(self):
        with mock.patch.dict(os.environ, {"DISPLAY": ":0", "XDG_CONFIG_HOME": "/personal/config"}):
            environment = CHECK.private_environment(self.directory)
            self.assertEqual(os.environ["XDG_CONFIG_HOME"], "/personal/config")
        self.assertEqual(environment["CHRONOS_ORIGINAL_DISPLAY"], ":0")
        self.assertEqual(environment["GSETTINGS_BACKEND"], "keyfile")
        for key, name in CHECK.XDG_DIRECTORIES.items():
            self.assertEqual(environment[key], str(self.directory / name))
            self.assertEqual((self.directory / name).stat().st_mode & 0o777, 0o700)
        process = mock.Mock()
        process.wait.return_value = 0
        with mock.patch.object(CHECK.subprocess, "Popen", return_value=process) as start:
            self.assertEqual(CHECK.run_session(self.directory, environment), 0)
        args, kwargs = start.call_args
        self.assertEqual(args[0][:3], ["dbus-run-session", "--", "xvfb-run"])
        self.assertEqual(kwargs["env"], environment)
        self.assertTrue(kwargs["start_new_session"])

    def test_child_refuses_shared_profile_display_or_settings_backend(self):
        environment = CHECK.private_environment(self.directory)
        environment.update(DISPLAY=":105", CHRONOS_ORIGINAL_DISPLAY=":0")
        with mock.patch.dict(os.environ, environment, clear=True):
            CHECK.verify_isolation(self.directory)
        for override in ({"DISPLAY": ":0"}, {"DISPLAY": ""},
                         {"GSETTINGS_BACKEND": "dconf"}, {"XDG_DATA_HOME": "/personal/data"}):
            with self.subTest(override=override), mock.patch.dict(os.environ, environment | override, clear=True):
                with self.assertRaises(RuntimeError):
                    CHECK.verify_isolation(self.directory)

    def test_shared_runner_can_launch_a_native_settings_checker(self):
        child = self.directory / "settings.py"
        process = mock.Mock()
        process.wait.return_value = 0
        with mock.patch.object(CHECK.subprocess, "Popen", return_value=process) as start:
            self.assertEqual(CHECK.run_session(self.directory, {}, child), 0)
        self.assertEqual(start.call_args.args[0][-2], str(child))
        self.assertTrue(start.call_args.kwargs["start_new_session"])

    def test_copy_inventory_and_profile_are_private_and_disable_remote_providers(self):
        project = self.directory / "project"
        source = project / "files" / CHECK.UUID
        (source / "6.0").mkdir(parents=True)
        (source / "__pycache__").mkdir()
        (source / "__pycache__" / "stale.pyc").write_bytes(b"old")
        (source / "old.js~").write_text("backup")
        (source / "module.js").write_text("var value = 1;\n")
        (source / "6.0" / "applet.js").write_text("function main() {}\n")
        defaults = {"show-weather": True, "show-events": True, "country": "ita",
                    "extra-country-calendars": [{"country": "ita"}],
                    "calendar-plugins": ["private.city"]}
        schema = {key: {"default": value} for key, value in defaults.items()}
        (source / "6.0" / "settings-schema.json").write_text(json.dumps(schema))
        audit = self.directory / "audit"
        audit.mkdir()
        CHECK.private_environment(audit)
        copied, inventory = CHECK.prepare_applet(audit, project)
        self.assertEqual(list(inventory), ["module.js", "6.0/applet.js"])
        self.assertEqual(inventory["module.js"], hashlib.sha256((source / "module.js").read_bytes()).hexdigest())
        self.assertFalse((copied / "__pycache__").exists())
        self.assertFalse((copied / "old.js~").exists())
        profile = json.loads((audit / "config" / "cinnamon" / "spices" / CHECK.UUID / "1.json").read_text())
        self.assertEqual(profile["country"]["value"], "none")
        self.assertFalse(profile["show-weather"]["value"])
        self.assertEqual(profile["calendar-plugins"]["value"], [])
        self.assertEqual(json.loads((source / "6.0" / "settings-schema.json").read_text()), schema)

    def test_failed_startup_stops_both_native_processes(self):
        CHECK.private_environment(self.directory)
        processes = [mock.Mock(), mock.Mock()]
        with mock.patch.object(CHECK, "verify_isolation"), \
                mock.patch.object(CHECK.subprocess, "Popen", side_effect=processes), \
                mock.patch.object(CHECK, "evaluator", side_effect=RuntimeError("no bus")), \
                mock.patch.object(CHECK, "stop_process") as stop:
            with self.assertRaisesRegex(RuntimeError, "no bus"):
                CHECK.run_isolated(self.directory)
        self.assertEqual(stop.call_args_list, [mock.call(processes[1]), mock.call(processes[0])])

    def test_enabling_the_applet_waits_for_the_managers_settings_listener(self):
        (self.directory / "inventory.json").write_text("{}")
        readiness_checks = []

        def evaluate(code):
            if "appletsLoaded" in code:
                readiness_checks.append(code)
                return len(readiness_checks) >= 3
            if "set_strv" in code:
                self.assertEqual(len(readiness_checks), 3,
                                 "DBus availability alone precedes the manager's settings listener")
            if "const namespace" in code:
                return {"failures": []}
            return True

        process = mock.Mock()
        process.poll.return_value = None
        with mock.patch.object(CHECK, "verify_isolation"), \
                mock.patch.object(CHECK.subprocess, "Popen", return_value=process), \
                mock.patch.object(CHECK.subprocess, "check_output", return_value="cjs 115.1"), \
                mock.patch.object(CHECK, "evaluator", return_value=evaluate), \
                mock.patch.object(CHECK, "check_focus", return_value={"failures": []}), \
                mock.patch.object(CHECK.time, "sleep"), \
                mock.patch.object(CHECK, "stop_process"), redirect_stdout(io.StringIO()):
            self.assertEqual(CHECK.run_isolated(self.directory), 0)
        self.assertEqual(CHECK.read_progress(self.directory), ["desktop", "applet", "popup", "imports"],
                         "T1193: each completed stage is reported in order")

    def test_native_focus_layout_and_refresh_reports_preserve_every_failure(self):
        focus = {"checks": ["focus"], "failures": ["focus failure"]}
        layout = {"checks": ["layout"], "failures": ["layout failure"],
                  "allocations": [{"workAreaWidth": 700}]}
        evaluate = mock.Mock()
        process = mock.Mock()
        visible = {"checks": ["visible refresh"], "failures": ["refresh failure"]}
        with mock.patch.object(CHECK, "wait_for", side_effect=[focus, layout, visible]) as wait:
            result = CHECK.check_focus(evaluate, process, self.directory)
        self.assertEqual(CHECK.read_progress(self.directory), ["focus", "layout", "visible refresh"])
        self.assertEqual(result, {"checks": ["focus", "layout", "visible refresh"],
                                 "failures": ["focus failure", "layout failure", "refresh failure"],
                                 "allocations": layout["allocations"]})
        self.assertEqual(wait.call_args_list, [
            mock.call(evaluate, "global.chronosFocusRegression", process),
            mock.call(evaluate, "global.chronosLayoutRegression", process),
            mock.call(evaluate, "global.chronosVisibleRefreshRegression", process)])
        self.assertEqual(evaluate.call_count, 3)

    def test_T1161_T1162_native_popup_preserves_focus_on_arrival_and_hiding(self):
        # T1193: no elapsed-time cap; the harness stops a session that stalls.
        result = subprocess.run(["/usr/bin/python3", str(SCRIPT)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["focus"]["failures"], [])
        self.assertEqual(report["focus"]["checks"], [
            "T1161 event arrival", "T1161 chunked arrival", "T1161 holiday arrival",
            "T1161 external focus", "T1162 focused event", "T1162 focused heading",
            "T1162 focused empty button", "T1162 external focus",
            "T1291 focused heading", "T1291 focused empty button", "T1291 focused event",
            "T1361 focused final event follows agenda resize",
            "T1172 header order", "T1172 Today Enter", "T1172 Today Space",
            "T1360 calendar day announcements", "T1172 Chronos settings routing",
            "T1226 compact local weather card",
            "T1228 bounded multiline weather card",
            "T1229 native weather timezone validation",
            "T1349 long zone heading",
            "T1231 native weather recovery actions",
            "T1173 native responsive columns",
            "T1224 paired astronomy at two font sizes",
            "T1173 compact natural width", "T1308 bounded header place",
            "T1344 fixed agenda column width",
            "outlined header buttons",
            "no scrollbar strips around the body",
            "T1174 shared time and day columns",
            "T1358 closed-popup clock text relayout",
            "T1359 closed-popup label requests and allocations",
            "T1234 seconds tooltip with minute panel",
            "T1234 seconds tooltip with literal panel",
            "T1234 literal-panel weather age and event refresh",
            "T1234 native visibility and teardown cutoff"])

    def polling_session(self, polls, on_poll=None):
        process = mock.Mock(pid=987654)
        waits = []

        def wait(timeout=None):
            if timeout is None or len(waits) >= polls:
                return 0
            waits.append(timeout)
            if on_poll is not None:
                on_poll(len(waits))
            raise subprocess.TimeoutExpired("session", timeout)

        process.wait.side_effect = wait
        return process, waits

    def test_T1193_progressing_session_outlives_any_elapsed_budget(self):
        now = [0.0]

        def advance(poll):
            now[0] += CHECK.STALL_SECONDS - 1
            CHECK.report_progress(self.directory, f"stage {poll}")

        process, waits = self.polling_session(20, advance)
        status = CHECK.watch_session(process, self.directory, clock=lambda: now[0])
        self.assertEqual(status, 0)
        self.assertEqual(len(waits), 20)
        self.assertGreater(now[0], 1000, "T1193: progressing work is never abandoned for its duration")

    def test_T1193_stalled_session_reports_its_last_stage(self):
        now = [0.0]
        CHECK.report_progress(self.directory, "popup")

        def advance(_poll):
            now[0] += 10

        process, waits = self.polling_session(1000, advance)
        with self.assertRaisesRegex(CHECK.SessionStalled, "after: popup"):
            CHECK.watch_session(process, self.directory, clock=lambda: now[0])
        self.assertEqual(now[0], CHECK.STALL_SECONDS)
        self.assertGreater(CHECK.STALL_SECONDS, 35 + 5,
                           "T1193: the stall window exceeds one stage's protocol deadline")

    def test_T1193_stall_and_cancellation_terminate_the_whole_session_group(self):
        for failure in (CHECK.SessionStalled("stalled"), KeyboardInterrupt()):
            for ignores_term in (False, True):
                with self.subTest(failure=type(failure), ignores_term=ignores_term):
                    process = mock.Mock(pid=987654)
                    process.wait.side_effect = (
                        [subprocess.TimeoutExpired("session", 5), 0] if ignores_term else [0])
                    with mock.patch.object(CHECK.subprocess, "Popen", return_value=process), \
                            mock.patch.object(CHECK, "watch_session", side_effect=failure), \
                            mock.patch.object(CHECK.os, "killpg") as signal_group:
                        with self.assertRaises(type(failure)):
                            CHECK.run_session(self.directory, {})
                    expected = [mock.call(process.pid, signal.SIGTERM)]
                    if ignores_term:
                        expected.append(mock.call(process.pid, signal.SIGKILL))
                    self.assertEqual(signal_group.call_args_list, expected)

    def test_T1193_main_reports_a_stall_as_a_failed_check(self):
        with mock.patch.object(CHECK.shutil, "which", return_value="/usr/bin/tool"), \
                mock.patch.object(CHECK, "prepare_applet"), \
                mock.patch.object(CHECK, "run_session", side_effect=CHECK.SessionStalled("no progress")), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as errors:
            self.assertEqual(CHECK.main(), 1)
        self.assertIn("no progress", errors.getvalue())

    def test_native_process_that_ignores_termination_is_killed(self):
        process = mock.Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("cinnamon", 5), 0]
        CHECK.stop_process(process)
        process.terminate.assert_called_once()
        process.kill.assert_called_once()

    def test_startup_wait_reports_an_exited_desktop_immediately(self):
        with self.assertRaisesRegex(RuntimeError, "exited"):
            CHECK.wait_for(mock.Mock(), "true", mock.Mock(poll=lambda: 1))


class ReleaseMountsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def mounts(self, *points):
        table = self.directory.parent / (self.directory.name + "-mounts")
        table.write_text("".join(f"portal {point} fuse.portal rw 0 0\n" for point in points))
        self.addCleanup(table.unlink, missing_ok=True)
        return table

    def test_T1281_only_mounts_inside_the_private_directory_are_detached(self):
        root = str(self.directory.resolve())
        table = self.mounts("/run/user/1000/doc", root + "/runtime/doc", root + "/runtime/doc/nested",
                            root + "-sibling/doc", root + "/with\\040space")
        calls = []
        with mock.patch.object(CHECK.shutil, "which", side_effect=lambda name: "/usr/bin/" + name):
            released = CHECK.release_mounts(self.directory, table, lambda args, check: calls.append(args))
        self.assertEqual(released, [root + "/with space", root + "/runtime/doc/nested", root + "/runtime/doc"])
        self.assertEqual([call[-1] for call in calls], released, "T1281: nested first, nothing outside")
        self.assertTrue(all(call[:3] == ["/usr/bin/fusermount3", "-u", "-z"] for call in calls))

    def test_T1281_missing_tools_or_table_detach_nothing(self):
        table = self.mounts(str(self.directory.resolve()) + "/runtime/doc")
        with mock.patch.object(CHECK.shutil, "which", return_value=None):
            CHECK.release_mounts(self.directory, table, lambda *args, **kwargs: self.fail("no tool"))
        self.assertEqual(CHECK.release_mounts(self.directory, self.directory / "absent"), [])

    def test_T1281_main_releases_mounts_even_when_the_session_fails(self):
        released = []
        with mock.patch.object(CHECK.shutil, "which", return_value="/usr/bin/tool"), \
                mock.patch.object(CHECK, "prepare_applet"), \
                mock.patch.object(CHECK, "run_session", side_effect=CHECK.SessionStalled("stalled")), \
                mock.patch.object(CHECK, "release_mounts", side_effect=released.append), \
                mock.patch("sys.stderr", new_callable=io.StringIO):
            self.assertEqual(CHECK.main(), 1)
        self.assertEqual(len(released), 1, "T1281: the directory is settled before it is removed")
