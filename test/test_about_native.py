"""Permanent native regression for About's large-font work-area bounds."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class NativeAboutTests(unittest.TestCase):
    def test_t1189_large_fonts_fit_workarea_without_unlocking_resize(self):
        with tempfile.TemporaryDirectory(prefix="chronos-about-test-") as temporary:
            environment = os.environ.copy()
            environment.update(
                XDG_CONFIG_HOME=temporary, XDG_DATA_HOME=temporary,
                XDG_CACHE_HOME=temporary, GSETTINGS_BACKEND="memory",
                NO_AT_BRIDGE="1", G_DEBUG="fatal-criticals", LC_ALL="C.UTF-8",
            )
            result = subprocess.run([
                "dbus-run-session", "--", "xvfb-run", "-a", "-s",
                "-screen 0 1024x600x24", "/usr/bin/python3",
                str(ROOT / "test/helpers/about_native.py"),
            ], env=environment, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        reports = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([report["dpi"] for report in reports], [96, 144, 192])
        self.assertTrue(all(report["workarea"] == [1024, 600] for report in reports))
        self.assertEqual(reports[0]["columns"][0][1], reports[0]["columns"][1][1])
        self.assertNotEqual(reports[-1]["columns"][0][1], reports[-1]["columns"][1][1])
        self.assertEqual(reports[0]["reflow"], "focus preserved across two-column to one-column reflow")


if __name__ == "__main__":
    unittest.main()
