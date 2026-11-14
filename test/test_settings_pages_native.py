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
        self.assertEqual(report["formats"], ["independent-preview", "invalid-save", "write-retry",
                                            "external-conflict", "native-formats", "teardown"])
