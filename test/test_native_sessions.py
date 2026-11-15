"""T1284: private display sessions leave nothing behind in their directories."""

import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import test_about_native
import test_settings_pages_native

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_cinnamon_imports.py"
SPEC = importlib.util.spec_from_file_location("check_cinnamon_imports_sessions", SCRIPT)
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


def launched_environment(run_case):
    """The environment a test runner hands xvfb-run, without starting a display."""
    answer = subprocess.CompletedProcess([], 0, stdout='{"pages": []}\n', stderr="")
    with mock.patch.object(subprocess, "run", return_value=answer) as run:
        run_case()
    return run.call_args.kwargs["env"]


class PrivateSessionTests(unittest.TestCase):
    # xvfb-run stops Xvfb without waiting, and Xvfb inherits XDG_CACHE_HOME: a
    # Mesa shader cache would be written after the directory is removed.
    def test_t1284_private_displays_write_no_shader_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            self.assertEqual(CHECK.private_environment(Path(temporary))["MESA_SHADER_CACHE_DISABLE"], "true")
        about = test_about_native.NativeAboutTests("test_t1190_rtl_mirrors_the_columns_within_the_work_area")
        pages = test_settings_pages_native.NativeSettingsPagesTests(
            "test_t1176_all_five_pages_build_and_switch_in_native_gtk")
        for name, run_case in (("about", about.native_about), ("pages", lambda: pages.native_pages("Sans 10"))):
            with self.subTest(runner=name):
                self.assertEqual(launched_environment(run_case)["MESA_SHADER_CACHE_DISABLE"], "true")


if __name__ == "__main__":
    unittest.main()
