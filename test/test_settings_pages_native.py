"""Permanent native page-navigation acceptance for T1176."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class NativeSettingsPagesTests(unittest.TestCase):
    def test_t1176_all_five_pages_build_and_switch_in_native_gtk(self):
        script = Path(__file__).resolve().parent / "helpers/settings_pages_native.py"
        with tempfile.TemporaryDirectory(prefix="chronos-pages-test-") as temporary:
            environment = os.environ.copy()
            environment.update(XDG_CONFIG_HOME=temporary, XDG_DATA_HOME=temporary,
                               XDG_CACHE_HOME=temporary, GSETTINGS_BACKEND="memory",
                               NO_AT_BRIDGE="1", G_DEBUG="fatal-criticals", LC_ALL="C.UTF-8")
            result = subprocess.run(["dbus-run-session", "--", "xvfb-run", "-a",
                                     "/usr/bin/python3", str(script)],
                                    env=environment, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout.splitlines()[-1])
        self.assertEqual(report["titles"], ["Appearance", "Calendar", "World clocks",
                                            "Weather", "Calendars & holidays"])
        self.assertEqual(report["textSize"], "100% theme default; 80%–160%")
        self.assertEqual(report["formats"], ["independent-preview", "invalid-save", "write-retry",
                                            "external-conflict", "native-formats", "format-reference",
                                            "help-insertion-focus", "teardown", "saved-format-boundaries"])

    def test_t1181_reference_availability_in_three_native_locales(self):
        script = Path(__file__).resolve().parent / "helpers/format_reference_native.py"
        for language in ("C", "en_US.utf8", "it_IT.utf8"):
            with self.subTest(language=language):
                environment = os.environ.copy()
                environment.update(LC_ALL=language, GSETTINGS_BACKEND="memory", NO_AT_BRIDGE="1")
                result = subprocess.run(["/usr/bin/python3", str(script)], env=environment,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["%r"]["available"], language != "it_IT.utf8")
                self.assertTrue(report["%p"]["available"])
                self.assertFalse(report["%n"]["available"])
                self.assertFalse(report["%t"]["available"])
                self.assertTrue(report["%EC"]["available"])
                self.assertTrue(report["%^B"]["available"])
