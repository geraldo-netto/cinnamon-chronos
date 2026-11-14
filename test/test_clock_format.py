"""T1214: runtime format policy and Unicode bounds have independent examples."""

import json
from pathlib import Path
from unittest import mock

from helpers.settings_widgets_fixture import (
    APPLET_DIR, load_gi_free_module, install_stubs, sys, types, unittest,
    tearDownModule as teardown_fixture,
)


def tearDownModule():
    teardown_fixture()


class ClockFormatTests(unittest.TestCase):
    def setUp(self):
        self.module = load_gi_free_module(APPLET_DIR / "chronos_clock_format.py", "clock_format_test")

    def test_t1214_shared_format_examples_and_admission(self):
        fixture = json.loads((Path(__file__).parent / "fixtures/world_clock_preview.json").read_text())
        for case in fixture["cases"]:
            with self.subTest(case=case["name"]):
                self.assertEqual(self.module.select_format(case["input"], case["use24h"],
                                                          lambda text: text != "%Q"), case["format"])

    def test_t1214_invalid_native_inputs_never_reach_formatter(self):
        for value in (None, [], {}, 42, "\0", "\ud800", "🌙" * 257):
            accept = mock.Mock(side_effect=AssertionError("native boundary"))
            self.assertEqual(self.module.select_format(value, True, accept), "%H:%M")
            accept.assert_not_called()

    def test_t1214_output_bounds_trim_scalars_without_splitting_unicode(self):
        for length in range(513):
            value = "🌙" * length
            expected = value if length <= 256 else "🌙" * 255 + "…"
            self.assertEqual(self.module.clock_stamp(value), expected)
        self.assertEqual(self.module.clock_stamp(None), "")
        self.assertEqual(self.module.clock_stamp("\ufeff 08:30\n"), "08:30")
        self.assertEqual(self.module.clock_stamp("x" * 254 + "  suffix"), "x" * 254 + "…")
        for value in (42, {}, "\0", "\udfff"):
            with self.assertRaises(ValueError):
                self.module.clock_stamp(value)


class WorldClockRendererTests(unittest.TestCase):
    def setUp(self):
        install_stubs()
        self.module = load_gi_free_module(APPLET_DIR / "chronos_format_native.py", "world_clock_native_test")
        self.clock, self.zone, self.now = mock.Mock(), mock.Mock(), mock.Mock()
        self.clock.set_format_string.side_effect = lambda text: text != "%Q"
        self.now.to_timezone.return_value.format.return_value = " 08:30 "
        self.make_zone = mock.Mock(return_value=self.zone)
        repository = sys.modules["gi.repository"]
        patches = mock.patch.multiple(repository, create=True,
            CinnamonDesktop=types.SimpleNamespace(WallClock=mock.Mock(return_value=self.clock)),
            GLib=types.SimpleNamespace(DateTime=types.SimpleNamespace(new_now_utc=lambda: self.now),
                                      TimeZone=types.SimpleNamespace(new_identifier=self.make_zone)))
        patches.start()
        self.addCleanup(patches.stop)
        self.renderer = self.module.NativeWorldClockRenderer()
        self.addCleanup(self.renderer.close)

    def test_t1214_native_zone_cache_and_fixed_format(self):
        self.assertEqual(self.renderer.render(), "")
        self.renderer.configure("%H:%M", True)
        self.renderer.select_zone("Asia/Tokyo")
        self.renderer.select_zone("Asia/Tokyo")
        self.make_zone.assert_called_once_with("Asia/Tokyo")
        self.assertEqual(self.renderer.render(), "08:30")
        self.now.to_timezone.assert_called_once_with(self.zone)
        self.now.to_timezone.return_value.format.assert_called_once_with("%H:%M")
        self.renderer.select_zone(None)
        self.assertEqual(self.renderer.render(), "")
        self.renderer.configure("%Q", False)
        self.assertEqual(self.renderer.format, "%-l:%M %p")

    def test_t1214_rejected_zone_clears_previous_time_and_never_uses_local_zone(self):
        self.renderer.select_zone("Asia/Tokyo")
        for invalid in (42, "\0", "\ud800", "x" * 257):
            with self.assertRaises(ValueError):
                self.renderer.select_zone(invalid)
            self.assertEqual(self.renderer.render(), "")
        self.make_zone.return_value = None
        with self.assertRaises(ValueError):
            self.renderer.select_zone("Invalid/Zone")
        self.renderer.select_zone(None)
        self.assertIsNone(self.renderer.zone)

    def test_t1214_native_close_releases_clock_once_and_fences_future_calls(self):
        self.renderer.select_zone("Asia/Tokyo")
        self.renderer.close()
        self.renderer.close()
        self.renderer.configure("%S", True)
        self.renderer.select_zone("America/Sao_Paulo")
        self.assertEqual(self.renderer.render(), "")
        self.assertIsNone(self.renderer.zone)
        self.clock.run_dispose.assert_called_once_with()
        self.clock.set_format_string.assert_not_called()


if __name__ == "__main__":
    unittest.main()
