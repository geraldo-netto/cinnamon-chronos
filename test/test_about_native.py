"""Permanent native regression for About's large-font work-area bounds."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


PO_DIR = ROOT / "files/chronos@geraldo-netto/po"


def translated(catalog, msgid):
    lines = (PO_DIR / catalog).read_text(encoding="utf-8").splitlines()
    index = lines.index(f"msgid {json.dumps(msgid, ensure_ascii=False)}")
    return json.loads(lines[index + 1].removeprefix("msgstr "))


class NativeAboutTests(unittest.TestCase):
    def native_about(self, **profile):
        """Every profile runs the helper's own bounds, focus, link and resize checks."""
        with tempfile.TemporaryDirectory(prefix="chronos-about-test-") as temporary:
            environment = os.environ.copy()
            environment.update(
                XDG_CONFIG_HOME=temporary, XDG_DATA_HOME=temporary,
                XDG_CACHE_HOME=temporary, GSETTINGS_BACKEND="memory",
                NO_AT_BRIDGE="1", G_DEBUG="fatal-criticals", LC_ALL="C.UTF-8",
                MESA_SHADER_CACHE_DISABLE="true",  # T1284: Xvfb outlives the directory
            )
            if profile.get("language"):
                locale = Path(temporary) / "home/.local/share/locale" / profile["language"] / "LC_MESSAGES"
                locale.mkdir(parents=True)
                subprocess.run(["msgfmt", "-o", str(locale / "chronos@geraldo-netto.mo"),
                                str(PO_DIR / (profile["language"] + ".po"))], check=True)
                environment.update(HOME=str(Path(temporary) / "home"), LANGUAGE=profile["language"])
            if profile.get("direction"):
                environment["CHRONOS_DIRECTION"] = profile["direction"]
            result = subprocess.run([
                "dbus-run-session", "--", "xvfb-run", "-a", "-s",
                "-screen 0 1024x600x24", "/usr/bin/python3",
                str(ROOT / "test/helpers/about_native.py"),
            ], env=environment, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_t1190_rtl_mirrors_the_columns_within_the_work_area(self):
        reports = self.native_about(direction="rtl")
        self.assertEqual([report["direction"] for report in reports], ["rtl"] * 3)
        first, second = reports[0]["columns"][:2]
        self.assertEqual(first[1], second[1], "two columns at 96 DPI")
        self.assertGreater(first[0], second[0], "T1190: the first source column sits on the right")
        self.assertEqual(reports[0]["reflow"], "focus preserved across two-column to one-column reflow")

    def test_t1190_translated_large_text_fits_the_work_area(self):
        reports = self.native_about(language="de")
        expected = translated("de.po", "Project website and source code")
        self.assertTrue(expected)
        for report in reports:
            with self.subTest(dpi=report["dpi"]):
                self.assertIn(expected, report["labels"], "T1190: the German catalog reached About")
                self.assertLessEqual(report["window"][0], report["workarea"][0])
                self.assertLessEqual(report["window"][1], report["workarea"][1])

    def test_t1189_large_fonts_fit_workarea_without_unlocking_resize(self):
        reports = self.native_about()
        self.assertEqual([report["dpi"] for report in reports], [96, 144, 192])
        self.assertTrue(all(report["workarea"] == [1024, 600] for report in reports))
        self.assertEqual(reports[0]["columns"][0][1], reports[0]["columns"][1][1])
        self.assertNotEqual(reports[-1]["columns"][0][1], reports[-1]["columns"][1][1])
        self.assertEqual(reports[0]["reflow"], "focus preserved across two-column to one-column reflow")


if __name__ == "__main__":
    unittest.main()
