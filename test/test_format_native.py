"""T1171 persistence settlement and pinned native adapter boundaries."""

from copy import deepcopy
import json
from types import SimpleNamespace
from unittest import mock
import unittest

from helpers.settings_widgets_fixture import APPLET_DIR, load_gi_free_module, install_stubs
from helpers.settings_widgets_fixture import tearDownModule as teardown_fixture


def tearDownModule():
    teardown_fixture()


class FormatStoreTests(unittest.TestCase):
    def setUp(self):
        self.module = load_gi_free_module(APPLET_DIR / "chronos_format_native.py", "format_native_test")
        self.old = {"panel": "%H:%M", "tooltip": "%A"}
        self.new = {"panel": "%d", "tooltip": "%B"}
        self.document = {"formats": {"value": self.old, "default": {}}, "other": {"value": 1}}
        self.file = mock.Mock()
        self.file.read.side_effect = lambda: (deepcopy(self.document), "revision")
        self.backend = mock.Mock(settings=deepcopy(self.document), notify_callback=mock.Mock())
        self.backend.get_value.side_effect = lambda key: self.backend.settings[key]["value"]
        self.store = self.module.FormatSettingsStore(self.backend, "formats", self.file)

    def test_t1171_failed_replace_preserves_backend_then_identical_retry_succeeds(self):
        self.file.replace.side_effect = OSError("disk full")
        with self.assertRaises(OSError):
            self.store.save(self.new, self.old)
        self.assertEqual(self.backend.settings, self.document)
        self.backend.notify_callback.assert_not_called()
        self.file.replace.side_effect = None
        self.assertEqual(self.store.save(self.new, self.old), "")
        self.assertEqual(self.backend.get_value("formats"), self.new)
        self.backend.do_key_update.assert_called_once_with("formats")
        self.assertEqual(self.file.replace.call_args.args[1], "revision")

    def test_t1171_merge_preserves_unrelated_changes_and_publishes_them(self):
        self.document["other"]["value"] = 2
        self.document["layout"] = {"pages": []}
        self.store.save(self.new, self.old)
        written = self.file.replace.call_args.args[0]
        self.assertEqual(written["other"]["value"], 2)
        self.assertEqual(written["formats"]["default"], {})
        self.assertEqual(self.backend.do_key_update.call_args_list, [mock.call("formats"), mock.call("other")])

    def test_t1171_external_format_change_rejects_stale_baseline(self):
        self.document["formats"]["value"] = self.new
        with self.assertRaisesRegex(ValueError, "another window"):
            self.store.save(self.new, self.old)
        self.file.replace.assert_not_called()
        self.assertEqual(self.store.read(), self.new)

    def test_t1171_notification_failure_is_saved_and_retry_does_not_rewrite(self):
        self.backend.notify_callback.side_effect = RuntimeError("D-Bus unavailable")
        with self.assertLogs(self.module.LOGGER):
            result = self.store.save(self.new, self.old)
        self.assertIn("Saved; applet refresh pending", result)
        self.assertEqual(self.backend.get_value("formats"), self.new)
        self.backend.notify_callback.side_effect = None
        self.assertEqual(self.store.notify(), "")
        self.file.replace.assert_called_once()
        self.backend.notify_callback = None
        self.assertEqual(self.store.notify(), "")

    def test_t1171_failed_control_publication_does_not_undo_durable_save(self):
        self.backend.do_key_update.side_effect = RuntimeError("destroyed control")
        with self.assertLogs(self.module.LOGGER):
            result = self.store.save(self.new, self.old)
        self.assertIn("Saved; close and reopen", result)
        self.assertEqual(self.backend.get_value("formats"), self.new)


class NativeFormatAdapterTests(unittest.TestCase):
    def setUp(self):
        install_stubs()
        import gi.repository
        self.repository = gi.repository
        self.module = load_gi_free_module(APPLET_DIR / "chronos_format_native.py", "native_adapters_test")

    def test_native_renderer_checks_both_engines_and_disposes_exactly_once(self):
        clock = mock.Mock()
        clock.get_clock_for_format.return_value = "18:24"
        date = mock.Mock()
        date.format.return_value = "18:24"
        desktop = SimpleNamespace(WallClock=mock.Mock(return_value=clock))
        glib = SimpleNamespace(DateTime=SimpleNamespace(new_now_local=mock.Mock(return_value=date)))
        with mock.patch.object(self.repository, "CinnamonDesktop", desktop, create=True), \
                mock.patch.object(self.repository, "GLib", glib):
            renderer = self.module.NativeFormatRenderer()
            self.assertEqual(renderer.render("panel", "%H:%M"), "18:24")
            date.format.return_value = None
            with self.assertRaisesRegex(ValueError, "cannot be rendered"):
                renderer.render("tooltip", "%Q")
            renderer.close()
            renderer.close()
        clock.run_dispose.assert_called_once()

    def native_file(self, data):
        file = mock.Mock()
        stream = file.read.return_value
        chunks = iter((data, b""))
        stream.read_bytes.side_effect = lambda *_args: SimpleNamespace(get_data=lambda: next(chunks))
        stream.query_info.return_value.get_etag.return_value = "etag"
        gio = SimpleNamespace(File=SimpleNamespace(new_for_path=mock.Mock(return_value=file)),
                              FileCreateFlags=SimpleNamespace(NONE=0))
        with mock.patch.object(self.repository, "Gio", gio, create=True):
            adapter = self.module.NativeSettingsFile("private.json")
        return adapter, file, stream

    def test_native_file_bounded_read_replace_and_stream_cleanup(self):
        adapter, file, stream = self.native_file(b'{"formats": {"value": {}}}')
        document, etag = adapter.read()
        self.assertEqual(etag, "etag")
        stream.close.assert_called_once_with(None)
        file.replace_contents.return_value = (True, "next")
        adapter.replace(document, etag)
        args = file.replace_contents.call_args.args
        self.assertEqual(json.loads(args[0]), document)
        self.assertEqual(args[1:], ("etag", False, 0, None))
        file.replace_contents.return_value = (False, None)
        with self.assertRaises(OSError):
            adapter.replace(document, etag)
        stream.read_bytes.side_effect = OSError("read failed")
        with self.assertRaises(OSError):
            adapter.read()
        self.assertEqual(stream.close.call_count, 2)

    def test_native_file_rejects_oversize_and_non_document_values(self):
        for data in [b"[]", b"null", b"{" , b"x" * (self.module.MAX_SETTINGS_BYTES + 1)]:
            adapter, _file, stream = self.native_file(data)
            with self.assertRaises(ValueError):
                adapter.read()
            stream.close.assert_called_once()
        adapter, file, _stream = self.native_file(b"{}")
        with self.assertRaises(ValueError):
            adapter.replace({"huge": "x" * self.module.MAX_SETTINGS_BYTES}, "etag")
        file.replace_contents.assert_not_called()
