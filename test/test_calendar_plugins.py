"""Local-calendar validation, installation, visibility, and settings wiring."""

from contextlib import ExitStack
from datetime import date
import importlib.util
import json
import re
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock


APPLET_DIR = Path(__file__).resolve().parents[1] / "files" / "chronos@geraldo-netto"
DATA_PATH = APPLET_DIR / "chronos_calendar_plugin_data.py"
WIDGET_PATH = APPLET_DIR / "chronos_settings_widgets_calendars.py"


def load_python(path, name, modules=None):
    with mock.patch.dict(sys.modules, modules or {}), \
            mock.patch.object(sys, "path", [str(APPLET_DIR), *sys.path]):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


DATA = load_python(DATA_PATH, "calendar_plugin_data_test")


def manifest(identifier="example.community", start=2025, end=2035):
    return {
        "apiVersion": 1, "id": identifier, "name": "Community calendar",
        "category": "community", "coverage": {"from": start, "through": end},
        "source": {"name": "Community association", "url": "https://example.org/calendar"},
        "events": [{"name": "Annual meeting", "month": 6, "day": 15}],
    }


def write_manifest(directory, value, filename=None):
    path = directory / (filename or value["id"] + ".json")
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def replace_field(value, field, replacement):
    copy = json.loads(json.dumps(value))
    owner = copy
    keys = field.split(".")
    for key in keys[:-1]:
        owner = owner[int(key)] if isinstance(owner, list) else owner[key]
    owner[keys[-1]] = replacement
    return copy


class ManifestValidationTests(unittest.TestCase):
    def test_normalizes_text_and_preserves_multiple_occurrences(self):
        value = manifest()
        value["name"] = "\ufeff Community calendar \ufeff"
        value["source"].update(tradition=" Local ", location=" Town ")
        value["events"] = [
            {"name": "Meeting", "year": 2030, "month": 1, "day": 1, "nonWorking": False},
            {"name": "Meeting", "year": 2030, "month": 12, "day": 31, "nonWorking": True},
            {"name": "Leap day", "month": 2, "day": 29},
        ]
        result = DATA.validate_manifest(value)
        self.assertEqual(result["name"], "Community calendar")
        self.assertEqual(result["source"]["tradition"], "Local")
        self.assertEqual(len(result["events"]), 3)
        self.assertTrue(result["events"][1]["nonWorking"])
        self.assertEqual(value["name"], "\ufeff Community calendar \ufeff")

    def test_declared_coverage_includes_an_empty_year(self):
        value = manifest()
        value["events"] = []
        del value["source"]["url"]
        parsed = DATA.validate_manifest(value)
        self.assertTrue(DATA.available(parsed, 2025))
        self.assertTrue(DATA.available(parsed, 2035))
        for year in (2024, 2036, True, None, 2025.5, float("inf")):
            self.assertFalse(DATA.available(parsed, year))

    def test_invalid_input_boundaries(self):
        cases = [
            ("apiVersion", True), ("apiVersion", 2), ("extra", "bad"),
            ("id", "../../outside"), ("id", "simple"), ("id", "x.prototype"),
            ("id", "x.constructor"), ("id", "x." + "a" * 96),
            ("name", ""), ("name", "x\n"), ("name", "a" * 101),
            ("name", "\ud800"), ("name", "\U0001f600" * 51), ("name", 4),
            ("category", "x" * 65), ("coverage", []),
            ("coverage.from", 2036), ("coverage.from", False),
            ("coverage.from", 0), ("coverage.through", 10000),
            ("source", {}), ("source.url", "http://example.org"),
            ("source.url", "https://name:password@example.org"),
            ("source.url", "https://example.org/\ufeffx"),
            ("source.tradition", ""), ("source.location", "\u202einvalid"),
            ("events", {}), ("events", [None]), ("events", [{}] * 4097),
            ("events.0.month", True), ("events.0.day", 31),
            ("events.0.year", 2024), ("events.0.nonWorking", 1),
            ("events.0.extra", 3),
        ]
        for field, replacement in cases:
            with self.subTest(field=field, replacement=repr(replacement)[:30]):
                with self.assertRaises(ValueError):
                    DATA.validate_manifest(replace_field(manifest(), field, replacement))

    def test_source_ports_match_shared_javascript_boundaries(self):
        cases = json.loads((Path(__file__).parent / "fixtures/calendar_source_ports.json").read_text())
        for case in cases:
            with self.subTest(url=case["url"]):
                raw = replace_field(manifest(), "source.url", case["url"])
                if case["valid"]:
                    self.assertEqual(DATA.validate_manifest(raw)["source"]["url"], case["url"])
                else:
                    with self.assertRaisesRegex(ValueError, "source.url"):
                        DATA.validate_manifest(raw)

    def test_real_gregorian_dates_and_integral_json_numbers(self):
        value = manifest()
        value["apiVersion"] = 1.0
        value["events"][0].update(year=2028.0, month=2.0, day=29.0)
        self.assertEqual(DATA.validate_manifest(value)["events"][0]["year"], 2028)
        for year in (2027, float("inf"), float("nan")):
            value["events"][0]["year"] = year
            with self.assertRaises(ValueError):
                DATA.validate_manifest(value)

    def test_javascript_and_python_agree_on_external_manifests(self):
        rng = random.Random(20260908)
        values = [manifest(), replace_field(manifest(), "name", "\ufeff name \ufeff")]
        urls = ["https://K.example/calendar", "https://İ.example/calendar",
                "https://ı.example/calendar", "httpſ://example.org/calendar",
                "HTTPS://EXAMPLE.ORG/Plzeň/カレンダー", "https://example.org/\u2000calendar"]
        values.extend(replace_field(manifest(), "source.url", url) for url in urls)
        fields = ("name", "id", "coverage.from", "events.0.day", "events.0.nonWorking")
        replacements = [None, False, 0, 1, 29, 31, 2028, "", "x.y", "a\u202e", "\ud800"]
        for _unused in range(100):
            values.append(replace_field(manifest(), rng.choice(fields), rng.choice(replacements)))
        script = """
const fs = require('node:fs');
const {validateCalendarManifest} = require(process.argv[1]);
const values = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(values.map(value => {
    try { return validateCalendarManifest(value); } catch { return null; }
})));
"""
        result = subprocess.run(
            ["node", "-e", script, str(APPLET_DIR / "calendarPluginData.js")],
            input=json.dumps(values), capture_output=True, text=True, check=True,
        )
        expected = json.loads(result.stdout)
        for raw, js_result in zip(values, expected):
            try:
                actual = DATA.validate_manifest(raw)
            except ValueError:
                actual = None
            self.assertEqual(actual, js_result, repr(raw))


class ManifestFilesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.installed = self.root / "calendars"
        self.installed.mkdir()

    def test_user_data_directory_and_fallback(self):
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.root)}):
            self.assertEqual(DATA.plugin_directory(), self.root / "chronos@geraldo-netto" / "calendars")
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "relative"}):
            self.assertEqual(DATA.plugin_directory(), Path.home() / ".local/share/chronos@geraldo-netto/calendars")

    def test_import_refresh_replace_and_remove_round_trip(self):
        source = write_manifest(self.root, manifest())
        imported = DATA.import_plugin(source, self.installed)
        choices, errors = DATA.discover_plugins(self.installed)
        self.assertEqual(errors, [])
        self.assertEqual(choices[0]["manifest"], imported)
        source.write_text(json.dumps(replace_field(manifest(), "name", "Updated")))
        DATA.import_plugin(source, self.installed)
        self.assertEqual(DATA.read_manifest(choices[0]["path"])["name"], "Updated")
        DATA.remove_plugin(imported["id"], self.installed)
        self.assertEqual(DATA.discover_plugins(self.installed), ([], []))
        self.assertTrue(source.exists())

    def test_remove_invalid_regular_file_and_reject_unsafe_paths(self):
        invalid = self.installed / "invalid.json"
        invalid.write_text("not JSON")
        with mock.patch.object(DATA, "plugin_directory", return_value=self.installed):
            DATA.remove_plugin_file(invalid.name)
        self.assertFalse(invalid.exists())
        outside = self.root / "outside.json"
        outside.write_text("keep")
        (self.installed / "link.json").symlink_to(outside)
        (self.installed / "directory.json").mkdir()
        linked_directory = self.root / "linked"
        linked_directory.symlink_to(self.installed, target_is_directory=True)
        for filename in (None, "", "../outside.json", str(outside), "name.txt", "link.json", "directory.json"):
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                DATA.remove_plugin_file(filename, self.installed)
        with self.assertRaises(ValueError):
            DATA.remove_plugin_file("link.json", linked_directory)
        with self.assertRaises(OSError):
            DATA.remove_plugin_file("missing.json", self.installed)
        self.assertEqual(outside.read_text(), "keep")

    def test_default_directory_paths_and_missing_directory(self):
        source = write_manifest(self.root, manifest())
        with mock.patch.object(DATA, "plugin_directory", return_value=self.installed):
            DATA.import_plugin(source)
            self.assertEqual(len(DATA.discover_plugins()[0]), 1)
            DATA.remove_plugin("example.community")
        self.assertEqual(DATA.discover_plugins(self.root / "missing"), ([], []))

    def test_discovery_rejects_bad_names_bad_json_and_symbolic_links(self):
        write_manifest(self.installed, manifest(), "wrong.json")
        (self.installed / "bad.json").write_text("{")
        source = write_manifest(self.root, manifest("example.link"))
        (self.installed / "example.link.json").symlink_to(source)
        (self.installed / "nested.json").mkdir()
        found, errors = DATA.discover_plugins(self.installed)
        self.assertEqual([entry["path"].name for entry in found], ["bad.json", "wrong.json"])
        self.assertTrue(all(entry["manifest"] is None for entry in found))
        self.assertEqual(len(errors), 4)
        self.assertTrue(source.exists())

    def test_deep_json_preserves_valid_neighbors_and_existing_imported_calendar(self):
        original = manifest()
        installed = write_manifest(self.installed, original)
        before = installed.read_bytes()
        nested = "[" * 10000 + "0" + "]" * 10000
        source = self.root / "deep.json"
        source.write_text(nested, encoding="utf-8")
        (self.installed / "example.deep.json").write_text(nested, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "nesting"):
            DATA.import_plugin(source, self.installed)
        self.assertEqual(installed.read_bytes(), before)
        found, errors = DATA.discover_plugins(self.installed)
        self.assertEqual([row["manifest"]["id"] for row in found if row["manifest"]], [original["id"]])
        self.assertEqual(len(errors), 1)
        self.assertIn("nesting", errors[0])
        self.assertFalse(DATA.builtin_available("christianity", metadata_path=source))

    def test_near_limit_import_survives_formatting_and_javascript_round_trip(self):
        value = manifest("example.large")
        value["events"] = [{"name": "界" * 160, "month": 6, "day": 15} for _ in range(1950)]
        compact = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.assertLess(len(compact), DATA.MAX_FILE_BYTES)
        source = self.root / "large.json"
        source.write_bytes(compact)
        DATA.import_plugin(source, self.installed)
        destination = self.installed / "example.large.json"
        self.assertLessEqual(destination.stat().st_size, DATA.MAX_FILE_BYTES)
        script = """
const fs = require('node:fs');
const {validateCalendarManifest} = require(process.argv[1]);
process.stdout.write(JSON.stringify(validateCalendarManifest(JSON.parse(fs.readFileSync(process.argv[2], 'utf8')))));
"""
        result = subprocess.run(
            ["node", "-e", script, str(APPLET_DIR / "calendarPluginData.js"), str(destination)],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout), DATA.read_manifest(destination))
        with mock.patch.object(DATA, "MAX_FILE_BYTES", len(compact)):
            DATA.import_plugin(source, self.installed)
        self.assertEqual(destination.read_bytes(), compact)

    def test_capped_read_rejects_non_json_numbers_invalid_utf8_and_oversize(self):
        path = self.root / "invalid.json"
        for contents in (b'NaN', b'Infinity', b'\xff', b'x' * (DATA.MAX_FILE_BYTES + 1)):
            path.write_bytes(contents)
            with self.assertRaises((ValueError, UnicodeError)):
                DATA.read_manifest(path)
        with self.assertRaises(ValueError):
            DATA.read_manifest(self.installed)

    def test_post_read_limit_catches_a_file_that_grows_after_stat(self):
        source = write_manifest(self.root, manifest())
        original = DATA.os.fstat
        with mock.patch.object(DATA, "MAX_FILE_BYTES", 20), mock.patch.object(
                DATA.os, "fstat", side_effect=lambda fd: types.SimpleNamespace(
                    st_mode=original(fd).st_mode, st_size=1)):
            with self.assertRaisesRegex(ValueError, "larger"):
                DATA.read_manifest(source)

    def test_install_limit_allows_replacement_and_discovery_reports_excess(self):
        first = write_manifest(self.installed, manifest("example.first"))
        write_manifest(self.installed, manifest("example.second"))
        source = write_manifest(self.root, manifest("example.third"))
        with mock.patch.object(DATA, "MAX_PLUGINS", 2):
            with self.assertRaises(ValueError):
                DATA.import_plugin(source, self.installed)
            DATA.import_plugin(first, self.installed)
            write_manifest(self.installed, manifest("example.third"))
            choices, errors = DATA.discover_plugins(self.installed)
        self.assertEqual(len(choices), 2)
        self.assertEqual(len(errors), 1)

    def _unsupported_neighbors(self, kind):
        directory = self.root / kind
        directory.mkdir()
        outside = write_manifest(self.root, manifest("outside.calendar"), kind + ".json")
        target = self.root / "missing.json" if kind == "dangling" else outside
        paths = [directory / f"aaa{index:02}.json" for index in range(DATA.MAX_PLUGINS)]
        for path in paths:
            if kind == "directory":
                path.mkdir()
            else:
                path.symlink_to(target)
        return directory, paths, outside

    def _assert_unsupported_neighbors_untouched(self, kind, paths, outside):
        self.assertEqual(DATA.read_manifest(outside), manifest("outside.calendar"))
        check_type = Path.is_dir if kind == "directory" else Path.is_symlink
        self.assertTrue(all(check_type(path) for path in paths))
        self.assertFalse((self.root / "missing.json").exists())

    def test_T1164_unsupported_neighbors_do_not_hide_calendars_at_quota(self):
        for kind in ("dangling", "symlink", "directory"):
            with self.subTest(kind=kind):
                directory, paths, outside = self._unsupported_neighbors(kind)
                identifiers = [f"example.valid{index:02}" for index in range(DATA.MAX_PLUGINS)]
                for identifier in identifiers:
                    write_manifest(directory, manifest(identifier))
                found, errors = DATA.discover_plugins(directory)
                self.assertEqual([row["manifest"]["id"] for row in found if row["manifest"]], identifiers)
                self.assertTrue(errors, "T1164: unsupported filesystem entries must remain reported")
                self.assertNotIn("Only the first 32 imported calendar files are loaded.", errors)
                self._assert_unsupported_neighbors_untouched(kind, paths, outside)

    def test_T1164_unsupported_neighbors_do_not_consume_import_slots(self):
        for kind in ("dangling", "symlink", "directory"):
            with self.subTest(kind=kind):
                directory, paths, outside = self._unsupported_neighbors(kind)
                for index in range(DATA.MAX_PLUGINS - 1):
                    write_manifest(directory, manifest(f"example.valid{index:02}"))
                source = write_manifest(self.root, manifest("example.imported"))
                self.assertEqual(DATA.import_plugin(source, directory), manifest("example.imported"))
                self.assertEqual(DATA.read_manifest(directory / source.name), manifest("example.imported"))
                excess = write_manifest(self.root, manifest("example.excess"))
                with self.assertRaisesRegex(ValueError, "at most 32"):
                    DATA.import_plugin(excess, directory)
                self._assert_unsupported_neighbors_untouched(kind, paths, outside)

    def test_T1164_unsupported_destination_is_not_a_regular_file_replacement(self):
        for index in range(DATA.MAX_PLUGINS):
            write_manifest(self.installed, manifest(f"example.valid{index:02}"))
        source = write_manifest(self.root, manifest("example.imported"))
        outside = write_manifest(self.root, manifest("outside.calendar"))
        destination = self.installed / source.name
        destination.symlink_to(outside)
        with self.assertRaisesRegex(ValueError, "at most 32"):
            DATA.import_plugin(source, self.installed)
        self.assertTrue(destination.is_symlink())
        self.assertEqual(destination.readlink(), outside)
        self.assertEqual(DATA.read_manifest(outside), manifest("outside.calendar"))

    def test_import_failure_leaves_existing_source_and_cleans_temporary_file(self):
        source = write_manifest(self.root, manifest())
        with mock.patch.object(DATA.os, "replace", side_effect=OSError("disk failed")):
            with self.assertRaises(OSError):
                DATA.import_plugin(source, self.installed)
        self.assertEqual(list(self.installed.iterdir()), [])
        self.assertTrue(source.exists())

    def test_owned_directory_and_identifier_guards(self):
        source = write_manifest(self.root, manifest())
        link = self.root / "linked"
        link.symlink_to(self.installed, target_is_directory=True)
        for operation in (lambda: DATA.import_plugin(source, link),
                          lambda: DATA.discover_plugins(link),
                          lambda: DATA.remove_plugin("example.community", link)):
            with self.assertRaises(ValueError):
                operation()
        write_manifest(self.installed, manifest("other.calendar"), "example.community.json")
        with self.assertRaises(ValueError):
            DATA.remove_plugin("example.community", self.installed)
        with self.assertRaises(ValueError):
            DATA.remove_plugin("../../outside", self.installed)

    def test_builtin_coverage_is_read_lazily_and_fails_closed(self):
        metadata = self.root / "religious-coverage.json"
        metadata.write_text(json.dumps({"bounded": {"from": 2025, "through": 2027}}))
        self.assertTrue(DATA.builtin_available("bounded", 2027, metadata))
        self.assertFalse(DATA.builtin_available("bounded", 2028, metadata))
        self.assertFalse(DATA.builtin_available("missing", 2027, metadata))
        metadata.write_text("not JSON")
        self.assertFalse(DATA.builtin_available("bounded", metadata_path=metadata))
        self.assertFalse(DATA.builtin_available("missing"))


REGISTERED_WIDGET_TYPES = set()


class WidgetNode:
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        # PyGObject registers each subclass permanently, even after instances die.
        REGISTERED_WIDGET_TYPES.add(cls)

    def __init__(self, **properties):
        self.properties = properties
        self.children = []
        self.handlers = {}
        self.parent = None
        self.active = False
        self.selected = None
        self.text = ""
        self.sensitive = True
        self.destroyed = False

    def connect(self, signal, callback, *args):
        self.handlers.setdefault(signal, []).append((callback, args))

    def emit(self, signal, *args):
        for callback, extra in self.handlers.get(signal, []):
            callback(self, *args, *extra)

    def add(self, child):
        self.children.append(child)
        child.parent = self

    def pack_start(self, child, *_args):
        self.add(child)

    def get_children(self):
        return self.children.copy()

    def destroy(self):
        self.destroyed = True
        if self.parent is not None:
            self.parent.children.remove(self)
            if self.parent.selected is self:
                self.parent.select_row(None)
        self.emit("destroy")

    def set_active(self, value):
        changed = self.active != value
        self.active = value
        if changed:
            self.emit("toggled")

    def get_active(self):
        return self.active

    def select_row(self, row):
        self.selected = row
        self.emit("row-selected", row)

    def get_selected_row(self):
        return self.selected

    def set_text(self, value):
        self.text = value

    def set_sensitive(self, value):
        self.sensitive = value

    def get_toplevel(self):
        return self

    def configure(self, *_args):
        pass

    set_orientation = set_spacing = set_no_show_all = configure

    def grab_focus(self):
        self.properties["focused"] = True

    def get_accessible(self):
        return self.properties.setdefault("accessible", mock.Mock())

    def set_visible(self, value):
        self.properties["visible"] = value

    def get_visible(self):
        return self.properties.get("visible", True)
    set_policy = set_min_content_height = set_max_content_height = configure
    set_line_wrap = set_line_wrap_mode = show_all = configure

    def set_max_width_chars(self, value):
        self.properties["max_width_chars"] = value

    def set_ellipsize(self, value):
        self.properties["ellipsize"] = value

    def set_tooltip_text(self, value):
        self.properties["tooltip_text"] = value


class FakeCheckButton(WidgetNode):
    """Gtk.CheckButton owns a separate label whose sizing controls its request."""

    def __init__(self, **properties):
        super().__init__(**properties)
        self.add(WidgetNode(label=properties["label"]))

    def get_child(self):
        return self.children[0]


class FakeSettings:
    def __init__(self, selected=None):
        self.values = {"calendar-plugins": selected or [], "calendar-plugins-revision": 0}
        self.listeners = {}
        self.schema = json.loads((APPLET_DIR / "6.0/settings-schema.json").read_text())

    def has_property(self, key, prop):
        return prop in self.schema[key]

    def has_key(self, key):
        return key in self.schema

    def get_property(self, key, prop):
        return self.schema[key][prop]

    def get_value(self, key):
        return self.values[key]

    def set_value(self, key, value):
        self.values[key] = value
        for callback in self.listeners.get(key, []):
            callback(key, value)

    def listen(self, key, callback):
        self.listeners.setdefault(key, []).append(callback)


class FakeBackend:
    def attach(self):
        self._saving = False
        self.settings.listen(self.key, self._settings_changed_callback)
        self.on_setting_changed()
        self.connect_widget_handlers()

    def _settings_changed_callback(self, *args):
        if not self._saving:
            self.on_setting_changed(*args)

    def get_value(self):
        return self.settings.get_value(self.key)

    def set_value(self, value):
        self._saving = True
        self.settings.set_value(self.key, value)
        self._saving = False


class FakeChooser(WidgetNode):
    response = 0
    filename = None
    latest = None

    def __init__(self, **properties):
        super().__init__(**properties)
        FakeChooser.latest = self

    add_buttons = set_local_only = add_filter = WidgetNode.configure

    def run(self):
        return self.response

    def get_filename(self):
        return self.filename


class FakeDeleteDialog(FakeChooser):
    response = 1
    on_run = None

    def get_message_area(self):
        area = WidgetNode()
        area.add(WidgetNode())
        area.add(WidgetNode())
        return area

    def format_secondary_text(self, text):
        self.secondary_text = text

    def set_default_response(self, response):
        self.default_response = response

    def run(self):
        if type(self).on_run is not None:
            type(self).on_run(self)
        return self.response


class FakeRows(list):
    """Rows addressed the way a Gtk.ListStore is: by an iterator, here the index."""

    def get_path(self, index):
        return types.SimpleNamespace(get_indices=lambda: [index])

    def remove(self, index):
        del self[index]


class FakeCountryList(WidgetNode, FakeBackend):
    def __init__(self, key, settings, info):
        WidgetNode.__init__(self)
        self.key = key
        self.settings = settings
        self.columns = info["columns"]
        self.selected_index = None
        self.content_widget = mock.Mock()
        self.content_widget.get_column.return_value.get_cells.return_value = [mock.Mock()]
        self.content_widget.get_selection.return_value.get_selected.side_effect = \
            lambda: (self.model, self.selected_index)
        self.attach()

    # Cinnamon's List.remove_item: drop the selected row, then save the list
    def remove_item(self, *_args):
        model, tree_iter = self.content_widget.get_selection().get_selected()
        model.remove(tree_iter)
        self.list_changed()

    def connect_widget_handlers(self):
        pass

    def on_setting_changed(self, *_args):
        types_by_column = {"boolean": bool, "string": str}
        self.rows = []
        for row in self.get_value():
            values = [row[column["id"]] for column in self.columns]
            for value, column in zip(values, self.columns):
                if type(value) is not types_by_column[column["type"]]:
                    raise TypeError("Native list received an invalid column value")
            self.rows.append(values)
        self.rows = FakeRows(self.rows)
        self.model = self.rows

    def list_changed(self, *_args):
        self.set_value([{column["id"]: value for column, value in zip(self.columns, row)}
                        for row in self.model])

    def add_item(self):
        row = self.open_add_edit_dialog()
        if row is not None:
            self.model.append(row)
            self.list_changed()


class FakeCountryField(WidgetNode):
    value = None

    def set_widget_value(self, value):
        self.value = value

    def get_widget_value(self):
        return self.value


def native_country_field_factory(_column):
    # Match TreeListWidgets.list_edit_factory's resource allocation, not just
    # its returned values: each call declares another native Widget subclass.
    return type("NativeCountryField", (FakeCountryField,), {})()


class CountryControl:
    # a native combo measures its font; its cells are the T1290 wrap's business
    def get_pango_context(self):
        metrics = types.SimpleNamespace(get_approximate_char_width=lambda: 8 * 1024)
        return types.SimpleNamespace(get_metrics=lambda *_args: metrics)

    def get_cells(self):
        return []

    def __init__(self):
        self.properties = {"active": False, "text": ""}
        self.selected = None
        self.model = []
        self.handlers = {}
        self.next_handler = 1
        self.id_column = 0
        self.accessible = mock.Mock()

    def get_accessible(self):
        return self.accessible

    def connect(self, signal, callback):
        identity = self.next_handler
        self.next_handler += 1
        self.handlers[identity] = (signal, callback)
        return identity

    def disconnect(self, identity):
        del self.handlers[identity]

    def set_model(self, model):
        self.model = model
        self.set_active_iter(None)

    def set_id_column(self, column):
        self.id_column = column

    def set_property(self, name, value):
        self.properties[name] = value

    def get_property(self, name):
        return self.properties[name]

    def set_active_iter(self, selected):
        self.selected = selected
        for signal, callback in list(self.handlers.values()):
            if signal == "changed":
                callback(self)

    def get_active_iter(self):
        return self.selected


class CountryPropertyWidget(WidgetNode):
    def __init__(self, **properties):
        super().__init__(**properties)
        self.content_widget = CountryControl()


class CountryEntryWidget(CountryPropertyWidget):
    bind_prop = "text"


class CountrySwitchWidget(CountryPropertyWidget):
    bind_prop = "active"


class CountryComboWidget(CountryPropertyWidget):
    def __init__(self, options, **properties):
        super().__init__(**properties)
        self.option_map = {}
        self.set_options(options)

    def set_options(self, options):
        self.model = options
        self.option_map.update({value: index for index, (value, _label) in enumerate(options)})
        self.content_widget.set_model(self.model)
        self.content_widget.set_id_column(0)


class FakeCountryDialog(FakeChooser):
    responses = []
    on_run = None

    def get_content_area(self):
        return self

    def destroy(self):
        if self.destroyed:
            return
        self.last_status = self.children[-1].text if self.children else ""
        super().destroy()
        for child in self.get_children():
            child.destroy()

    def run(self):
        if type(self).on_run is not None:
            type(self).on_run(self)
        response, values = self.responses.pop(0)
        for field, value in zip(self.children, values):
            field.set_widget_value(value)
        return response


def widget_modules(data):
    gtk = types.SimpleNamespace(
        ListBox=WidgetNode, ListBoxRow=WidgetNode, Box=WidgetNode,
        ScrolledWindow=WidgetNode, Label=WidgetNode, Button=WidgetNode, Expander=WidgetNode,
        CheckButton=FakeCheckButton, FileChooserDialog=FakeChooser,
        Dialog=FakeCountryDialog, MessageDialog=FakeDeleteDialog,
        TreePath=types.SimpleNamespace(new_from_indices=tuple),
        MessageType=types.SimpleNamespace(QUESTION=0),
        FileFilter=lambda: types.SimpleNamespace(set_name=lambda *_args: None,
                                                add_pattern=lambda *_args: None),
        Orientation=types.SimpleNamespace(VERTICAL=1, HORIZONTAL=0),
        SelectionMode=types.SimpleNamespace(SINGLE=1),
        PolicyType=types.SimpleNamespace(NEVER=0, AUTOMATIC=1),
        FileChooserAction=types.SimpleNamespace(OPEN=0),
        ResponseType=types.SimpleNamespace(CANCEL=0, ACCEPT=1, OK=1),
    )
    return {
        "chronos_calendar_plugin_data": data,
        "TreeListWidgets": types.SimpleNamespace(list_edit_factory=native_country_field_factory),
        "JsonSettingsWidgets": types.SimpleNamespace(
            JSONSettingsBackend=FakeBackend,
            JSONSettingsList=FakeCountryList,
            JSONSettingsSwitch=lambda *args: WidgetNode(args=args),
        ),
        "gi": types.ModuleType("gi"),
        "gi.repository": types.SimpleNamespace(
            Gtk=gtk, Atk=types.SimpleNamespace(),
            Pango=types.SimpleNamespace(SCALE=1024, EllipsizeMode=types.SimpleNamespace(END=3),
                                        WrapMode=types.SimpleNamespace(WORD_CHAR=2))),
        "xapp": types.ModuleType("xapp"),
        "xapp.SettingsWidgets": types.SimpleNamespace(
            SettingsWidget=WidgetNode, Entry=CountryEntryWidget,
            Switch=CountrySwitchWidget, ComboBox=CountryComboWidget),
    }


class AdditionalCountrySettingsTests(unittest.TestCase):
    INFO = json.loads((APPLET_DIR / "6.0/settings-schema.json").read_text())["extra-country-calendars"]

    def setUp(self):
        self.module = load_python(WIDGET_PATH, "country_widgets_test", widget_modules(DATA))
        self.settings = FakeSettings()

    def test_malformed_profiles_cannot_reach_the_native_list(self):
        for value in (None, [None], "Italy", {}, 42, [["ita"]]):
            with self.subTest(value=value):
                self.settings.values["extra-country-calendars"] = value
                widget = self.module.AdditionalCountryList(
                    self.INFO, "extra-country-calendars", self.settings)
                self.assertEqual(widget.rows, [])
                self.assertEqual(self.settings.get_value("extra-country-calendars"), [])
                self.settings.set_value("extra-country-calendars", value)
                self.assertEqual(widget.rows, [])
                self.assertEqual(self.settings.get_value("extra-country-calendars"), [])

    def test_valid_neighbors_survive_malformed_rows_and_missing_optional_fields(self):
        value = [None, {"country": "ita"}, {"country": ["cze"]},
                 {"country": "usa", "enabled": False, "region": "ma", "extra": "discard"},
                 {"country": "cze", "region": None}, {"country": "deu", "enabled": "yes"}]
        self.settings.values["extra-country-calendars"] = value
        widget = self.module.AdditionalCountryList(self.INFO, "extra-country-calendars", self.settings)
        self.assertEqual(widget.rows, [[True, "ita", "global"], [False, "usa", "ma"]])
        self.settings.set_value("extra-country-calendars", [{"country": "cze"}, None])
        self.assertEqual(widget.rows, [[True, "cze", "global"]])

    def test_country_row_normalization_is_bounded_and_idempotent(self):
        rng = random.Random(20260908)
        choices = [None, [], {}, "bad", {"country": "ita"},
                   {"country": "usa", "region": "ma", "enabled": False}]
        for _unused in range(100):
            rows = [rng.choice(choices) for _index in range(rng.randrange(150))]
            normalized = self.module.normalize_country_rows(rows)
            self.assertLessEqual(len(normalized), 64)
            self.assertEqual(self.module.normalize_country_rows(normalized), normalized)
        self.assertEqual(len(self.module.normalize_country_rows([{"country": "ita"}] * 65)), 64)

    def create_widget(self, rows):
        self.settings.values["extra-country-calendars"] = rows
        return self.module.AdditionalCountryList(self.INFO, "extra-country-calendars", self.settings)

    def country_dialog_cycle(self, widget, values):
        dialog = FakeCountryDialog()
        fields = widget._dialog_fields(dialog, values)
        self.assertEqual([field.get_widget_value() for field in fields], values)
        for field in fields:
            field.destroy()
        dialog.destroy()

    def stored_pairs(self):
        return [(row["country"], row["region"]) for row in self.settings.get_value("extra-country-calendars")]

    def test_t1185_removed_row_can_be_put_back_where_it_was(self):
        widget = self.create_widget([{"country": "bra"}, {"country": "prt", "region": "li-li"},
                                     {"country": "usa", "region": "ma"}])
        widget.selected_index = 1
        widget.remove_item()
        self.assertEqual(self.stored_pairs(), [("bra", "global"), ("usa", "ma")], "removal saves at once")
        self.assertTrue(widget.undo_bar.get_visible())
        self.assertEqual(widget.undo_label.text, "Removed Portugal, Lisboa (municipality, Lisboa)")

        self.assertTrue(widget.undo_button.properties.get("focused"), "T1289: focus moves to Undo")
        widget.undo_button.get_accessible().set_description.assert_called_with(
            "Removed Portugal, Lisboa (municipality, Lisboa)")

        widget.undo_button.emit("clicked")
        self.assertEqual(self.stored_pairs(), [("bra", "global"), ("prt", "li-li"), ("usa", "ma")])
        self.assertFalse(widget.undo_bar.get_visible(), "an undone removal offers nothing more")
        widget.content_widget.grab_focus.assert_called_once_with()
        widget.content_widget.get_selection.return_value.select_path.assert_called_once_with((1,))

    def test_t1185_the_next_change_withdraws_the_undo(self):
        widget = self.create_widget([{"country": "bra"}, {"country": "aut"}])
        widget.selected_index = 0
        widget.remove_item()
        self.assertEqual(widget.undo_label.text, "Removed Brazil")
        self.settings.set_value("extra-country-calendars", [{"country": "cze"}])
        self.assertFalse(widget.undo_bar.get_visible())
        widget.undo_button.emit("clicked")
        self.assertEqual(self.stored_pairs(), [("cze", "global")], "a withdrawn undo restores nothing")

        widget.selected_index = None
        widget.remove_item()
        self.assertEqual(self.stored_pairs(), [("cze", "global")], "nothing selected, nothing removed")
        widget.selected_index = 0
        widget.remove_item()
        widget.list_changed()
        self.assertFalse(widget.undo_bar.get_visible(), "a later edit of the list withdraws it too")

    def test_t1185_the_dialog_says_when_a_country_has_only_national_holidays(self):
        widget = self.create_widget([])
        dialog = FakeCountryDialog()
        _enabled, country, _region = widget._dialog_fields(dialog, [True, "bra", "global"])
        notes = [child.text for child in dialog.children if isinstance(child, WidgetNode) and child.text]
        self.assertEqual(notes, ["Only nationwide holidays are available for this country."])
        country.set_widget_value("prt")
        notes = [child.text for child in dialog.children if isinstance(child, WidgetNode) and child.text]
        self.assertEqual(notes, ["Regions and cities are offered only where a holiday service lists their holidays."])
        dialog.destroy()

    def test_t1199_dialog_construction_failure_destroys_dialog(self):
        widget = self.create_widget([])
        with mock.patch.object(widget, "_dialog_fields", side_effect=RuntimeError("field failed")):
            with self.assertRaisesRegex(RuntimeError, "field failed"):
                widget.open_add_edit_dialog()
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_t1199_field_is_parented_before_value_initialization(self):
        widget = self.create_widget([])
        dialog = FakeCountryDialog()
        field = FakeCountryField()
        with mock.patch.object(self.module, "country_dialog_field", return_value=field), \
                mock.patch.object(field, "set_widget_value", side_effect=RuntimeError("value failed")):
            with self.assertRaisesRegex(RuntimeError, "value failed"):
                widget._dialog_fields(dialog, None)
        self.assertIs(field.parent, dialog)
        dialog.destroy()

    def test_t1199_unparented_field_is_destroyed_if_parenting_fails(self):
        widget = self.create_widget([])
        dialog = FakeCountryDialog()
        field = FakeCountryField()
        with mock.patch.object(self.module, "country_dialog_field", return_value=field), \
                mock.patch.object(dialog, "pack_start", side_effect=RuntimeError("parent failed")):
            with self.assertRaisesRegex(RuntimeError, "parent failed"):
                widget._dialog_fields(dialog, None)
        self.assertTrue(field.destroyed)

    def test_T1156_repeated_dialogs_reuse_registered_widget_types(self):
        widget = self.create_widget([])
        self.country_dialog_cycle(widget, [True, "ita", "global"])
        warmed_types = REGISTERED_WIDGET_TYPES.copy()
        for _index in range(20):
            self.country_dialog_cycle(widget, [False, "usa", "ma"])
        self.assertEqual(REGISTERED_WIDGET_TYPES, warmed_types,
                         "T1156: dialog destruction cannot release new native widget types")

    def test_t1274_dialog_fields_translate_the_schema_title_once(self):
        info = json.loads(json.dumps(self.INFO))
        schema_titles = [column["title"] for column in info["columns"]]
        for column in info["columns"]:
            column["title"] = "already translated " + column["title"]
        self.settings.values["extra-country-calendars"] = []
        widget = self.module.AdditionalCountryList(info, "extra-country-calendars", self.settings)
        titles = []
        real = self.module.country_dialog_field
        def record(column, title):
            titles.append(title)
            return real(column, title)
        with mock.patch.object(self.module, "country_dialog_field", side_effect=record):
            widget._dialog_fields(FakeCountryDialog(), None)
        self.assertEqual(titles, schema_titles,
                         "T1274: xlet-settings already translated info's titles; the dialog starts from the msgid")

    def test_t1168_region_choices_follow_country_and_discard_stale_iterators(self):
        widget = self.create_widget([])
        dialog = FakeCountryDialog()
        fields = widget._dialog_fields(dialog, [True, "usa", "ma"])
        _enabled, country, region = fields
        self.assertIn("Massachusetts", [row[1] for row in region.model])
        self.assertEqual(region.get_widget_value(), "ma")
        country.set_widget_value("aus")
        self.assertEqual(region.get_widget_value(), "global")
        self.assertNotIn("ma", region.option_map)
        self.assertIn("New South Wales", [row[1] for row in region.model])
        country.set_widget_value("usa")
        self.assertNotIn("nsw", region.option_map)
        country.set_widget_value("irl")
        self.assertEqual(region.model, [("global", "Nationwide only")])
        region.content_widget.accessible.set_name.assert_called_with("Nationwide only")
        dialog.destroy()

    def test_t1168_switching_countries_resets_even_a_shared_region_code(self):
        widget = self.create_widget([])
        widget.regions["aus"]["ma"] = "Different jurisdiction"
        dialog = FakeCountryDialog()
        _enabled, country, region = widget._dialog_fields(dialog, [True, "usa", "ma"])
        country.set_widget_value("aus")
        self.assertEqual(region.get_widget_value(), "global")
        dialog.destroy()

    def test_t1168_region_cell_reads_current_row_and_has_explicit_unknown_fallback(self):
        widget = self.create_widget([])
        renderer = mock.Mock()
        data = (1, 2, widget.regions)
        rows = [[True, "usa", "ma"], [True, "ita", "global"], [True, "usa", "invalid"]]
        for index in range(len(rows)):
            self.module.render_region_cell(None, renderer, rows, index, data)
        self.assertEqual(renderer.set_property.call_args_list, [
            mock.call("text", "Massachusetts"), mock.call("text", "Nationwide only"),
            mock.call("text", "Unavailable region")])

    def test_t1288_country_cells_show_the_translated_name(self):
        german = {"Germany": "Deutschland", "Italy": "Italien"}
        with mock.patch.object(self.module, "_", side_effect=lambda text: german.get(text, text)):
            widget = self.create_widget([])
        renderer = mock.Mock()
        rows = [[True, "deu", "global"], [True, "ita", "li-ge"], [True, "zzz", "global"]]
        for index in range(len(rows)):
            self.module.render_country_cell(None, renderer, rows, index, (1, widget.country_labels))
        self.assertEqual(renderer.set_property.call_args_list, [
            mock.call("text", "Deutschland"), mock.call("text", "Italien"), mock.call("text", "zzz")])
        functions = [call.args[1] for call in
                     widget.content_widget.get_column.return_value.set_cell_data_func.call_args_list]
        self.assertIn(self.module.render_country_cell, functions,
                      "T1288: xlet-settings never translates list options, so Chronos renders the country")

    def test_t1168_dialog_destruction_disconnects_country_change_callback(self):
        widget = self.create_widget([])
        dialog = FakeCountryDialog()
        _enabled, country, region = widget._dialog_fields(dialog, [True, "usa", "ma"])
        self.assertEqual(len(country.content_widget.handlers), 2)
        dialog.destroy()
        self.assertEqual(country.content_widget.handlers, {})
        with mock.patch.object(region, "set_options") as replace:
            country.set_widget_value("aus")
        replace.assert_not_called()

    def test_t1168_closing_during_option_change_stops_selection_update(self):
        widget = self.create_widget([])
        dialog = FakeCountryDialog()
        _enabled, country, region = widget._dialog_fields(dialog, [True, "usa", "ma"])
        with mock.patch.object(region, "set_options", side_effect=lambda _options: dialog.destroy()), \
                mock.patch.object(region, "set_widget_value") as select:
            country.set_widget_value("aus")
        select.assert_not_called()
        self.assertEqual(country.content_widget.handlers, {})

    def test_t1201_destroy_detaches_only_this_country_list_listener(self):
        first = self.create_widget([])
        second = self.create_widget([])
        first.destroy()
        self.assertEqual(self.settings.listeners[first.key], [second._settings_changed_callback])
        self.settings.set_value(first.key, [{"country": "usa", "region": "ma"}])
        self.assertEqual(first.model, [])
        self.assertEqual(second.model, [[True, "usa", "ma"]])
        first.on_setting_changed()
        first.list_changed()
        self.assertEqual(first.model, [])
        second.destroy()

    def test_t1201_setup_failure_destroys_list_and_detaches_listener(self):
        failed = []

        def fail(owner):
            failed.append(owner)
            raise RuntimeError("column failed")

        with mock.patch.object(self.module.AdditionalCountryList, "_configure_place_columns", fail):
            with self.assertRaisesRegex(RuntimeError, "column failed"):
                self.create_widget([])
        self.assertTrue(failed[0].destroyed)
        self.assertEqual(self.settings.listeners[failed[0].key], [])

    def test_t1201_owner_destruction_cancels_active_dialog(self):
        widget = self.create_widget([])
        FakeCountryDialog.responses = [(1, [])]
        FakeCountryDialog.on_run = lambda _dialog: widget.destroy()
        try:
            self.assertIsNone(widget.open_add_edit_dialog())
            self.assertTrue(FakeChooser.latest.destroyed)
            self.assertIsNone(widget._dialog)
            self.assertIsNone(widget.open_add_edit_dialog())
        finally:
            FakeCountryDialog.on_run = None

    def test_t1201_nested_dialog_open_does_not_replace_owner(self):
        widget = self.create_widget([])
        FakeCountryDialog.responses = [(0, [])]
        attempts = []
        FakeCountryDialog.on_run = lambda _dialog: attempts.append(widget.open_add_edit_dialog())
        try:
            self.assertIsNone(widget.open_add_edit_dialog())
            self.assertEqual(attempts, [None])
            self.assertIsNone(widget._dialog)
        finally:
            FakeCountryDialog.on_run = None
            widget.destroy()

    def test_t1201_normalization_callback_destruction_stops_model_refresh(self):
        widget = self.create_widget([])
        self.settings.values[widget.key] = [None]
        self.settings.listen(widget.key, lambda *_args: widget.destroy())
        with mock.patch.object(FakeCountryList, "on_setting_changed") as refresh:
            widget.on_setting_changed()
        refresh.assert_not_called()
        self.assertTrue(widget._closed)

    def test_t1201_normalization_callback_destruction_stops_error_display(self):
        widget = self.create_widget([])
        widget.model.append([True, "unknown", "global"])
        self.settings.values[widget.key] = [None]
        self.settings.listen(widget.key, lambda *_args: widget.destroy())
        with mock.patch.object(widget.status, "set_text") as display:
            widget.list_changed()
        display.assert_not_called()
        self.assertTrue(widget._closed)

    def test_t1201_base_attachment_failure_detaches_listener(self):
        failed = []

        def fail(owner):
            failed.append(owner)
            raise RuntimeError("attach failed")

        with mock.patch.object(FakeCountryList, "connect_widget_handlers", fail):
            with self.assertRaisesRegex(RuntimeError, "attach failed"):
                self.create_widget([])
        self.assertTrue(failed[0].destroyed)
        self.assertEqual(self.settings.listeners[failed[0].key], [])

    def test_t1201_close_during_fields_setup_never_runs_dialog(self):
        widget = self.create_widget([])
        with mock.patch.object(widget, "_dialog_fields", side_effect=lambda *_args: widget.destroy()), \
                mock.patch.object(FakeCountryDialog, "run") as run:
            self.assertIsNone(widget.open_add_edit_dialog())
        run.assert_not_called()
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_t1202_failed_field_subscription_destroys_field(self):
        failed = []
        original = CountryComboWidget.__init__

        def construct(owner, **properties):
            original(owner, **properties)
            failed.append(owner)

        with mock.patch.object(CountryComboWidget, "__init__", construct), \
                mock.patch.object(CountryControl, "connect", side_effect=RuntimeError("handler failed")):
            with self.assertRaisesRegex(RuntimeError, "handler failed"):
                self.module.country_dialog_field(self.INFO["columns"][1], self.INFO["columns"][1]["title"])
        self.assertTrue(failed[0].destroyed)

    def runtime_selections(self, rows):
        script = """
const fs = require('node:fs');
const {countrySelections} = require(process.argv[1]);
process.stdout.write(JSON.stringify(countrySelections(JSON.parse(fs.readFileSync(0, 'utf8')))));
"""
        result = subprocess.run(["node", "-e", script, str(APPLET_DIR / "calendarSourceAdapters.js")],
                                input=json.dumps(rows), capture_output=True, text=True, check=True)
        return json.loads(result.stdout)

    def test_schema_countries_and_regions_match_runtime_constants(self):
        widget = self.create_widget([])
        script = """
const {SUPPORTED_COUNTRIES, REGION_TO_SUBDIVISION} = require(process.argv[1]);
process.stdout.write(JSON.stringify(Object.fromEntries(SUPPORTED_COUNTRIES.map(country =>
    [country, [...new Set(['global', ...Object.keys(REGION_TO_SUBDIVISION[country] || {})])].sort()]))));
"""
        result = subprocess.run(["node", "-e", script, str(APPLET_DIR / "holidayConstants.js")],
                                capture_output=True, text=True, check=True)
        self.assertEqual({key: sorted(values) for key, values in widget.regions.items()}, json.loads(result.stdout))

    def test_shared_country_fixtures_preserve_effective_selections(self):
        fixtures = Path(__file__).parent / "fixtures/country_selection_cases.json"
        for case in json.loads(fixtures.read_text()):
            with self.subTest(case=case["name"]):
                widget = self.create_widget(case["input"])
                self.assertEqual(self.settings.get_value(widget.key), case["normalized"])
                self.assertEqual(widget._normalized_rows(case["input"]), case["normalized"])
                self.assertEqual(self.runtime_selections(case["input"]), case["enabled"])
                self.assertEqual(self.runtime_selections(case["normalized"]), case["enabled"])
                self.settings.set_value(widget.key, case["input"])
                self.assertEqual(self.settings.get_value(widget.key), case["normalized"])

    def test_scan_limit_includes_invalid_rows_and_preserves_disabled_slots(self):
        widget = self.create_widget([])
        rows = [{"enabled": False, "country": country, "region": region}
                for country, regions in widget.regions.items() for region in sorted(regions)]
        normalized = widget._normalized_rows(rows[:65])
        self.assertEqual(normalized, rows[:64])
        self.assertEqual(self.runtime_selections(rows[:65]), [])
        invalid_prefix = [None] * 64 + [{"country": "ita"}]
        self.assertEqual(widget._normalized_rows(invalid_prefix), [])
        self.assertEqual(self.runtime_selections(invalid_prefix), [])

    def test_nationwide_country_never_queries_a_missing_region_key(self):
        self.assertFalse(self.settings.has_key("region_irl"))
        with self.assertRaises(KeyError):
            self.settings.has_property("region_irl", "options")
        widget = self.create_widget([{"country": "irl"}])
        self.assertEqual(widget.model, [[True, "irl", "global"]])
        self.assertEqual(widget.regions["irl"], {"global": "Nationwide only"})

    def test_t1184_extra_countries_offer_openholidays_subdivisions(self):
        widget = self.create_widget([{"country": "ita", "region": "li-ge"}])
        self.assertEqual(widget.model, [[True, "ita", "li-ge"]])
        self.assertEqual(widget.regions["ita"]["li-ge"], "Genova (metropolitan city, Liguria)")
        self.assertEqual(widget.regions["prt"]["li-li"], "Lisboa (municipality, Lisboa)")

    def test_imported_selections_are_valid_unique_and_visibly_bounded(self):
        countries = list(self.create_widget([]).regions)
        rows = [{"country": country} for country in countries[:17]]
        rows += [{"country": "ita"}, {"country": "ita", "region": "genoa"},
                 {"country": "zzz"}, {"country": "usa", "region": "\ufeff MA \n"}]
        widget = self.create_widget(rows)
        stored = self.settings.get_value(widget.key)
        active = [{"country": row["country"], "region": row["region"]}
                  for row in stored if row["enabled"]]
        self.assertEqual(len(active), 16)
        self.assertEqual(active, self.runtime_selections(rows))
        self.assertEqual(active, self.runtime_selections(stored))
        self.assertEqual(stored[-1], {"enabled": False, "country": "usa", "region": "ma"})
        self.assertNotIn("genoa", str(stored))
        self.assertEqual(widget._normalized_rows(stored), stored)

    def test_add_dialog_keeps_invalid_and_duplicate_selections_open(self):
        widget = self.create_widget([{"country": "ita"}])
        FakeCountryDialog.responses = [(1, [True, None, "global"]),
                                       (1, [True, "ita", "genoa"]),
                                       (1, [True, "ita", "global"]),
                                       (1, [True, "usa", "ma"])]
        widget.add_item()
        self.assertEqual(widget.model[-1], [True, "usa", "ma"])
        self.assertTrue(FakeChooser.latest.destroyed)
        self.assertIn("already listed", FakeChooser.latest.last_status)
        self.assertEqual(len(self.runtime_selections(self.settings.get_value(widget.key))), 2)

    def test_edit_existing_pair_and_cancel_invalid_region(self):
        widget = self.create_widget([{"country": "usa", "region": "ma"}])
        FakeCountryDialog.responses = [(1, [False, "usa", "ma"])]
        edited = widget.open_add_edit_dialog(widget.model[0])
        self.assertEqual(edited, [False, "usa", "ma"])
        widget.model[0] = edited
        widget.list_changed()
        self.assertEqual(self.runtime_selections(self.settings.get_value(widget.key)), [])
        FakeCountryDialog.responses = [(1, [True, "usa", "invalid"]), (0, [])]
        self.assertIsNone(widget.open_add_edit_dialog(widget.model[0]))
        self.assertIn("supported", FakeChooser.latest.last_status)
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_enable_limit_applies_to_dialog_and_inline_toggle(self):
        countries = list(self.create_widget([]).regions)
        widget = self.create_widget([{"country": country} for country in countries[:16]])
        FakeCountryDialog.responses = [(1, [True, countries[16], "global"]),
                                       (1, [False, countries[16], "global"])]
        widget.add_item()
        self.assertIn("At most 16", FakeChooser.latest.last_status)
        stored = self.settings.get_value(widget.key)
        widget.model[-1][0] = True
        widget.list_changed()
        self.assertFalse(widget.model[-1][0])
        self.assertEqual(self.settings.get_value(widget.key), stored)
        self.assertIn("At most 16", widget.status.text)
        widget.model[0][0] = False
        widget.list_changed()
        widget.model[-1][0] = True
        widget.list_changed()
        self.assertEqual(len(self.runtime_selections(self.settings.get_value(widget.key))), 16)

    def test_total_row_limit_rejects_addition_without_discarding_rows(self):
        widget = self.create_widget([])
        rows = [{"enabled": False, "country": country, "region": region}
                for country, regions in widget.regions.items() for region in sorted(regions)]
        widget = self.create_widget(rows[:64])
        candidate = rows[64]
        FakeCountryDialog.responses = [(1, [candidate[column["id"]] for column in widget.columns]), (0, [])]
        widget.add_item()
        self.assertEqual(len(widget.model), 64)
        self.assertIn("At most 64", FakeChooser.latest.last_status)

    def test_external_reset_cancels_edit_without_resurrecting_the_removed_row(self):
        widget = self.create_widget([{"country": "ita"}])
        original = widget.model[0]
        FakeCountryDialog.responses = [(1, [True, "ita", "global"])]
        with mock.patch.object(FakeCountryDialog, "on_run",
                               lambda _dialog: self.settings.set_value(widget.key, [])):
            self.assertIsNone(widget.open_add_edit_dialog(original))
        self.assertEqual(widget.model, [])
        self.assertEqual(self.settings.get_value(widget.key), [])
        self.assertIn("changed while", widget.status.text)
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_rebuilt_identical_profile_still_cancels_the_stale_native_iterator(self):
        widget = self.create_widget([{"country": "ita"}])
        original = widget.model[0]
        stored = self.settings.get_value(widget.key)
        FakeCountryDialog.responses = [(1, [False, "ita", "global"])]

        def replace_and_restore(_dialog):
            self.settings.set_value(widget.key, [])
            self.settings.set_value(widget.key, stored)

        with mock.patch.object(FakeCountryDialog, "on_run", replace_and_restore):
            self.assertIsNone(widget.open_add_edit_dialog(original))
        self.assertEqual(self.settings.get_value(widget.key), stored)
        self.assertEqual(widget.model, [[True, "ita", "global"]])

    def test_external_import_cancels_add_without_overwriting_imported_choices(self):
        widget = self.create_widget([])
        FakeCountryDialog.responses = [(1, [True, "ita", "global"])]
        incoming = [{"enabled": True, "country": "usa", "region": "ma"}]
        with mock.patch.object(FakeCountryDialog, "on_run",
                               lambda _dialog: self.settings.set_value(widget.key, incoming)):
            widget.add_item()
        self.assertEqual(self.settings.get_value(widget.key), incoming)
        self.assertEqual(widget.model, [[True, "usa", "ma"]])


class CalendarChoicesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.installed = self.root / "calendars"
        self.installed.mkdir()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(mock.patch.object(DATA, "plugin_directory", return_value=self.installed))
        self.widget_module = load_python(WIDGET_PATH, "calendar_plugin_widgets_test", widget_modules(DATA))
        self.settings = FakeSettings(["example.expired"])
        self.current = date.today().year
        write_manifest(self.installed, manifest("example.expired", self.current - 2, self.current - 1))
        write_manifest(self.installed, manifest("example.current", self.current, self.current + 1))
        self.widget = self.widget_module.CalendarPluginChoices({}, "calendar-plugins", self.settings)
        FakeDeleteDialog.response = 1
        FakeDeleteDialog.on_run = None
        self.addCleanup(self.widget.destroy)

    def test_T1153_available_labels_are_bounded_without_losing_identity(self):
        for name in ("W" * 100, "界" * 100, "\U0001f600" * 50):
            with self.subTest(name=name):
                value = manifest("example.current", self.current, self.current + 1)
                value["name"] = name
                write_manifest(self.installed, value)
                self.widget._on_refresh()
                row = self.widget.listbox.get_children()[0]
                checkbox = row.checkbox
                label = checkbox.get_child().properties
                self.assertEqual(label.get("ellipsize"), 3,
                                 "T1153: constrain the child label, not its containing row")
                self.assertGreater(label["max_width_chars"], 0)
                self.assertLessEqual(label["max_width_chars"], 60)
                self.assertEqual(label["label"], name,
                                 "ellipsizing must retain the full accessible label text")
                self.assertIn(name, checkbox.properties["tooltip_text"])
                self.assertIn(value["source"]["name"], checkbox.properties["tooltip_text"])
                checkbox.set_active(True)
                self.assertIn("example.current", self.settings.get_value("calendar-plugins"))

    def test_only_available_choices_are_shown_and_hidden_selections_survive(self):
        rows = self.widget.listbox.get_children()
        self.assertEqual([row.calendar_id for row in rows], ["example.current"])
        rows[0].checkbox.set_active(True)
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.expired", "example.current"])
        self.widget.listbox.get_children()[0].checkbox.set_active(False)
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.expired"])
        self.settings.set_value("calendar-plugins", ["example.current"])
        self.assertTrue(self.widget.listbox.get_children()[0].checkbox.active)

    def test_refresh_reloads_modified_files_and_notifies_runtime(self):
        write_manifest(self.installed, manifest("example.current", self.current - 2, self.current - 1))
        self.widget._on_refresh()
        self.assertEqual(self.widget.listbox.get_children(), [])
        self.assertIn("No imported calendars", self.widget.status.text)
        self.assertEqual(self.settings.values["calendar-plugins-revision"], 1)
        for revision in ("bad", -1, 2147483647, True):
            self.settings.values["calendar-plugins-revision"] = revision
            self.widget._on_refresh()
            self.assertEqual(self.settings.values["calendar-plugins-revision"], 1)

    def test_selection_capacity_does_not_discard_hidden_selections(self):
        chosen = [f"example.hidden{index}" for index in range(DATA.MAX_PLUGINS)]
        self.settings.set_value("calendar-plugins", chosen)
        checkbox = self.widget.listbox.get_children()[0].checkbox
        checkbox.set_active(True)
        self.assertFalse(checkbox.active)
        self.assertEqual(self.settings.values["calendar-plugins"], chosen)
        self.assertIn("At most 32", self.widget.status.text)

    def test_hidden_selections_can_free_capacity_without_removing_files(self):
        chosen = [f"example.hidden{index}" for index in range(DATA.MAX_PLUGINS)]
        self.settings.set_value("calendar-plugins", chosen)
        checkbox = self.widget.listbox.get_children()[0].checkbox
        checkbox.set_active(True)
        self.assertFalse(checkbox.active)
        row = next(row for row in self.widget.unavailable_list.get_children()
                   if row.calendar_id == chosen[0])
        self.assertIsNone(row.remove_button)
        row.clear_button.emit("clicked")
        self.widget.listbox.get_children()[0].checkbox.set_active(True)
        self.assertEqual(self.settings.values["calendar-plugins"], chosen[1:] + ["example.current"])
        expired = self.widget.unavailable_list.get_children()[0]
        self.assertIsNone(expired.clear_button)
        self.assertTrue((self.installed / "example.expired.json").exists())

    def test_expired_files_can_free_install_capacity_and_preserve_neighbors(self):
        for path in self.installed.iterdir():
            path.unlink()
        chosen = [f"example.expired{index:02}" for index in range(DATA.MAX_PLUGINS)]
        for identifier in chosen:
            write_manifest(self.installed, manifest(identifier, self.current - 2, self.current - 1))
        self.settings.set_value("calendar-plugins", chosen)
        self.assertEqual(self.widget.listbox.get_children(), [])
        source = write_manifest(self.root, manifest("example.new", self.current, self.current + 1))
        with mock.patch.object(self.widget, "_choose_import", return_value=str(source)):
            self.widget._on_import()
            self.assertIn("could not be imported", self.widget.status.text)
            self.widget.unavailable_list.get_children()[0].remove_button.emit("clicked")
            self.widget._on_import()
        self.assertEqual(self.settings.values["calendar-plugins"], chosen[1:])
        self.assertEqual([row.calendar_id for row in self.widget.listbox.get_children()], ["example.new"])
        self.assertEqual(len(list(self.installed.iterdir())), DATA.MAX_PLUGINS)
        self.assertTrue(source.exists())
        self.assertFalse((self.installed / (chosen[0] + ".json")).exists())
        for identifier in chosen[1:]:
            self.assertTrue((self.installed / (identifier + ".json")).exists())

    def test_invalid_files_use_filename_identity_for_removal(self):
        write_manifest(self.installed, manifest("example.current"), "example.mismatch.json")
        (self.installed / "invalid.json").write_text("not JSON")
        self.settings.set_value("calendar-plugins", ["example.current", "example.mismatch"])
        for filename in ("example.mismatch.json", "invalid.json"):
            row = next(row for row in self.widget.unavailable_list.get_children()
                       if row.calendar_filename == filename)
            row.remove_button.emit("clicked")
            self.assertFalse((self.installed / filename).exists())
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.current"])
        self.assertTrue((self.installed / "example.current.json").exists())

    def test_failed_unavailable_removal_preserves_file_and_selection(self):
        row = self.widget.unavailable_list.get_children()[0]
        with mock.patch.object(DATA, "remove_plugin_file", side_effect=OSError("denied")):
            row.remove_button.emit("clicked")
        self.assertIn("could not be removed", self.widget.status.text)
        self.assertTrue((self.installed / "example.expired.json").exists())
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.expired"])
        self.assertEqual(self.settings.values["calendar-plugins-revision"], 0)

    def test_opaque_filenames_have_safe_bounded_labels_and_exact_removal(self):
        cases = json.loads((Path(__file__).parent / "fixtures/calendar_filename_cases.json").read_text())
        for case in cases:
            (self.installed / case["filename"]).write_bytes(b"not JSON")
        self.widget.on_setting_changed()
        remaining = {case["filename"] for case in cases}
        for case in cases:
            with self.subTest(filename=case["filename"]):
                row = next(row for row in self.widget.unavailable_list.get_children()
                           if row.calendar_filename == case["filename"])
                label = row.children[0].properties
                self.assertEqual(label["label"], case["display"] + " · Invalid calendar file")
                label["label"].encode("utf-8")
                self.assertEqual(label["max_width_chars"], 60)
                self.assertEqual(label["ellipsize"], 3)
                row.remove_button.emit("clicked")
                remaining.remove(case["filename"])
                self.assertFalse((self.installed / case["filename"]).exists())
                self.assertTrue(all((self.installed / name).exists() for name in remaining))
                self.assertEqual([item.calendar_id for item in self.widget.listbox.get_children()],
                                 ["example.current"])

    def test_clear_selection_preserves_new_settings_and_updated_coverage_restores_choice(self):
        row = self.widget.unavailable_list.get_children()[0]
        self.settings.values["calendar-plugins"].append("example.current")
        row.clear_button.emit("clicked")
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.current"])
        self.assertTrue((self.installed / "example.expired.json").exists())
        self.settings.set_value("calendar-plugins", ["example.expired", "example.current"])
        write_manifest(self.installed, manifest("example.expired", self.current, self.current + 1))
        self.widget._on_refresh()
        self.assertEqual(self.widget.unavailable_list.get_children(), [])
        self.assertTrue(all(row.checkbox.active for row in self.widget.listbox.get_children()))

    def test_javascript_selection_and_checkbox_state_agree_for_corrupt_settings(self):
        values = [None, "example.current", {}, [], [" example.current "],
                  ["example.current\n"], ["example.current\u2028"],
                  [None] * 32 + ["example.current"],
                  ["example.hidden"] * 40 + ["example.current"],
                  ["x.prototype", "x.constructor", "example.current"],
                  [False, 1, [], {}, "../bad", "EXAMPLE.current", "example.current"],
                  ["example." + "a" * 88, "example." + "a" * 89, "example.current"],
                  [f"example.hidden{index}" for index in range(32)] + ["example.current"]]
        script = """
const fs = require('node:fs');
const {selectedPluginIds} = require(process.argv[1]);
process.stdout.write(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map(selectedPluginIds)));
"""
        result = subprocess.run(
            ["node", "-e", script, str(APPLET_DIR / "calendarPluginLoader.js")],
            input=json.dumps(values), capture_output=True, text=True, check=True,
        )
        for raw, runtime_ids in zip(values, json.loads(result.stdout)):
            with self.subTest(raw=raw):
                self.assertEqual(self.widget_module.selected_ids(raw), runtime_ids)
                self.settings.set_value("calendar-plugins", raw)
                checkbox = self.widget.listbox.get_children()[0].checkbox
                self.assertEqual(checkbox.active, "example.current" in runtime_ids)

    def test_repeated_toggle_notifications_keep_selections_unique(self):
        row = self.widget.listbox.get_children()[0]
        checkbox = row.checkbox
        checkbox.set_active(True)
        self.widget._on_toggled(checkbox, row)
        self.assertEqual(self.settings.values["calendar-plugins"].count("example.current"), 1)
        checkbox.set_active(False)
        self.widget._on_toggled(checkbox, row)
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.expired"])

    def test_import_current_and_expired_manifests_and_cancel(self):
        source = write_manifest(self.root, manifest("example.imported", self.current - 1, self.current + 1))
        with mock.patch.object(self.widget, "_choose_import", return_value=str(source)):
            self.widget._on_import()
        self.assertEqual(len(self.widget.listbox.get_children()), 2)
        self.assertIn("Imported", self.widget.status.text)
        source = write_manifest(self.root, manifest("example.old", self.current - 2, self.current - 1))
        with mock.patch.object(self.widget, "_choose_import", return_value=str(source)):
            self.widget._on_import()
        self.assertEqual(len(self.widget.listbox.get_children()), 2)
        self.assertTrue((self.installed / "example.old.json").exists())
        revision = self.settings.values["calendar-plugins-revision"]
        with mock.patch.object(self.widget, "_choose_import", return_value=None):
            self.widget._on_import()
        self.assertEqual(self.settings.values["calendar-plugins-revision"], revision)

    def test_import_errors_do_not_change_files_or_selection(self):
        source = self.root / "bad.json"
        source.write_text("not JSON")
        with mock.patch.object(self.widget, "_choose_import", return_value=str(source)):
            self.widget._on_import()
        self.assertIn("could not be imported", self.widget.status.text)
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.expired"])
        self.assertEqual(self.settings.values["calendar-plugins-revision"], 0)

    def delete_calendar(self, available):
        if available:
            self.widget.listbox.select_row(self.widget.listbox.get_children()[0])
            self.widget._on_remove()
        else:
            self.widget.unavailable_list.get_children()[0].remove_button.emit("clicked")

    def test_t1170_cancelling_deletion_preserves_files_and_selection(self):
        FakeDeleteDialog.response = 0
        before = dict(self.settings.values)
        for available in (True, False):
            with self.subTest(available=available):
                self.delete_calendar(available)
                self.assertEqual(self.settings.values, before)
                self.assertTrue((self.installed / "example.current.json").exists())
                self.assertTrue((self.installed / "example.expired.json").exists())

    def test_t1170_confirmation_names_file_and_defaults_to_cancel(self):
        FakeDeleteDialog.response = 0
        self.delete_calendar(True)
        dialog = FakeChooser.latest
        self.assertIn("example.current.json", dialog.secondary_text)
        self.assertIn("Community calendar", dialog.properties["text"])
        self.assertEqual(dialog.default_response, 0)
        self.assertTrue(dialog.destroyed)

    def test_t1205_destroy_cancels_pending_deletion_and_detaches_listener(self):
        FakeDeleteDialog.on_run = lambda _dialog: self.widget.destroy()
        self.delete_calendar(True)
        self.assertTrue((self.installed / "example.current.json").exists())
        self.assertTrue(FakeChooser.latest.destroyed)
        self.assertEqual(self.settings.listeners["calendar-plugins"], [])
        self.assertIsNone(self.widget._confirmation)

    def test_t1205_destroy_preserves_other_settings_listeners(self):
        other = mock.Mock()
        self.settings.listen("calendar-plugins", other)
        self.widget.destroy()
        self.assertEqual(self.settings.listeners["calendar-plugins"], [other])
        self.settings.set_value("calendar-plugins", [])
        other.assert_called_once()

    def test_t1170_confirmation_preserves_full_unambiguous_filename(self):
        FakeDeleteDialog.response = 0
        names = ["a" * 240 + ".json", "bad-\udcff.json", "bad-\udcfe.json", "line\nbreak.json", "Plzeň 🏙.json"]
        rendered = []
        for filename in names:
            self.assertFalse(self.widget._confirm_deletion("Calendar", filename))
            text = FakeChooser.latest.secondary_text
            self.assertIn(repr(filename), text)
            text.encode("utf-8")
            rendered.append(text)
        self.assertEqual(len(set(rendered)), len(names))

    def test_t1205_destroyed_selection_callback_does_not_touch_controls(self):
        self.widget.destroy()
        with mock.patch.object(self.widget.remove_button, "set_sensitive") as update:
            self.widget._on_row_selected(None, None)
        update.assert_not_called()

    def test_t1205_container_failure_leaves_no_unparented_subscriber(self):
        controls = []

        def listbox(**properties):
            control = WidgetNode(**properties)
            controls.append(control)
            return control

        with mock.patch.object(self.widget_module.Gtk, "ListBox", listbox), \
                mock.patch.object(self.widget_module.Gtk, "ScrolledWindow", side_effect=RuntimeError("scroll failed")):
            with self.assertRaisesRegex(RuntimeError, "scroll failed"):
                self.widget_module.CalendarPluginChoices({}, "calendar-plugins", self.settings)
        self.assertTrue(all(control.destroyed for control in controls))

    def test_t1205_constructor_attachment_failure_releases_widget(self):
        failed = []

        def fail(owner):
            failed.append(owner)
            raise RuntimeError("attach failed")

        with mock.patch.object(self.widget_module.CalendarPluginChoices, "connect_widget_handlers", fail):
            with self.assertRaisesRegex(RuntimeError, "attach failed"):
                self.widget_module.CalendarPluginChoices({}, "calendar-plugins", self.settings)
        self.assertTrue(failed[0].destroyed)
        self.assertEqual(self.settings.listeners["calendar-plugins"], [self.widget._settings_changed_callback])

    def test_t1205_close_during_confirmation_setup_never_runs_dialog(self):
        with mock.patch.object(FakeDeleteDialog, "format_secondary_text", side_effect=lambda *_args: self.widget.destroy()), \
                mock.patch.object(FakeDeleteDialog, "run") as run:
            self.delete_calendar(True)
        run.assert_not_called()
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_t1205_close_during_removal_failure_never_writes_status(self):
        def fail():
            self.widget.destroy()
            raise OSError("deleted owner")

        with mock.patch.object(self.widget.status, "set_text") as display:
            self.widget._remove_calendar(fail, "example.current")
        display.assert_not_called()

    def failing_save(self, key, before=None):
        # Cinnamon's JSONSettingsHandler.set_value stores the value in memory,
        # then save_settings raises: memory runs ahead of the settings file.
        original = self.settings.set_value
        calls = []

        def save(name, value):
            if name != key or calls:
                return original(name, value)
            calls.append(value)
            self.settings.values[name] = value
            if before is not None:
                before()
            raise OSError("settings file not writable")

        return mock.patch.object(self.settings, "set_value", side_effect=save)

    def test_t1253_removal_reports_deleted_file_when_selection_save_fails(self):
        self.settings.set_value("calendar-plugins", ["example.expired", "example.current"])
        with self.failing_save("calendar-plugins"):
            self.delete_calendar(True)
        self.assertFalse((self.installed / "example.current.json").exists())
        self.assertIn("file was deleted", self.widget.status.text)
        self.assertIn("could not be saved", self.widget.status.text)
        self.assertEqual(self.widget.listbox.get_children(), [],
                         "T1253: the refreshed list reflects the deleted file")
        self.assertFalse(self.widget._saving,
                         "T1253: a failed save must not stop external change delivery")
        self.settings.set_value("calendar-plugins", [])
        self.assertEqual(self.widget.unavailable_list.get_children()[0].calendar_id, "example.expired")
        self.assertIsNone(self.widget.unavailable_list.get_children()[0].clear_button)

    def test_t1253_removal_reports_deleted_file_when_revision_save_fails(self):
        with self.failing_save("calendar-plugins-revision"):
            self.delete_calendar(True)
        self.assertFalse((self.installed / "example.current.json").exists())
        self.assertIn("file was deleted", self.widget.status.text)
        self.assertEqual(self.widget.listbox.get_children(), [])
        self.widget._on_refresh()
        self.assertEqual(self.settings.values["calendar-plugins-revision"], 2,
                         "T1253: Refresh retries the reload notice")
        self.assertNotIn("could not be saved", self.widget.status.text)

    def test_t1253_owner_loss_during_failed_save_writes_nothing(self):
        for key in ("calendar-plugins", "calendar-plugins-revision"):
            with self.subTest(key=key):
                self.setUp()
                self.settings.set_value("calendar-plugins", ["example.current"])
                late = []
                widget = self.widget
                with self.failing_save(key, before=widget.destroy), \
                        mock.patch.object(widget.status, "set_text",
                                          side_effect=lambda _text: late.append(widget._destroyed)):
                    widget._remove_calendar(
                        lambda: (self.installed / "example.current.json").unlink(), "example.current")
                self.assertNotIn(True, late, "T1253: no status write after owner loss")
                self.assertFalse((self.installed / "example.current.json").exists())

    def test_t1253_selection_and_clear_save_failures_are_reported(self):
        with self.failing_save("calendar-plugins"):
            self.widget.listbox.get_children()[0].checkbox.set_active(True)
        self.assertIn("could not be saved", self.widget.status.text)
        self.assertFalse(self.widget._saving)
        with self.failing_save("calendar-plugins"):
            self.widget._on_clear_selection(None, "example.expired")
        self.assertIn("could not be saved", self.widget.status.text)
        self.assertFalse(self.widget._saving)

    def test_t1253_import_does_not_claim_settings_it_could_not_save(self):
        source = write_manifest(self.root, manifest("example.new", self.current, self.current + 1))
        with mock.patch.object(self.widget, "_choose_import", return_value=str(source)), \
                self.failing_save("calendar-plugins-revision"):
            self.widget._on_import()
        self.assertTrue((self.installed / "example.new.json").exists())
        self.assertIn("Imported", self.widget.status.text)
        self.assertIn("could not be saved", self.widget.status.text)

    def import_file(self, value):
        source = write_manifest(self.root, value)
        with mock.patch.object(self.widget, "_choose_import", return_value=str(source)):
            self.widget._on_import()

    def test_t1179_rows_show_source_coverage_and_enabled_state(self):
        row = self.widget.listbox.get_children()[0]
        self.assertEqual(row.summary.properties["label"],
                         f"Available, not enabled · community · Community association · "
                         f"Coverage: {self.current}–{self.current + 1}")
        row.checkbox.set_active(True)
        self.assertTrue(row.summary.text.startswith("Enabled · community"),
                        "T1179: enabling changes the visible state, not only the checkbox")
        unavailable = self.widget.unavailable_list.get_children()[0]
        self.assertEqual(unavailable.children[0].text,
                         f"Community calendar · Coverage: {self.current - 2}–{self.current - 1} · Enabled, but not loaded")

    def test_t1179_import_offers_an_explicit_enable(self):
        self.import_file(manifest("example.new", self.current, self.current + 1))
        self.assertEqual(self.widget.status.text, "Imported Community calendar. It is available but not enabled.")
        self.assertNotIn("example.new", self.settings.values["calendar-plugins"], "importing never enables")
        self.assertTrue(self.widget.enable_button.get_visible())
        self.widget.enable_button.emit("clicked")
        self.widget.enable_button.emit("clicked")
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.expired", "example.new"])
        self.assertFalse(self.widget.enable_button.get_visible())
        self.assertEqual(self.widget.status.text, "The imported calendar is enabled.")
        row = next(row for row in self.widget.listbox.get_children() if row.calendar_id == "example.new")
        self.assertTrue(row.checkbox.active)

    def test_t1179_out_of_range_and_already_enabled_imports_say_so(self):
        self.import_file(manifest("example.old", self.current - 5, self.current - 3))
        self.assertIn(f"It has no dates for this year (Coverage: {self.current - 5}–{self.current - 3})",
                      self.widget.status.text)
        self.assertFalse(self.widget.enable_button.get_visible())
        self.assertIn("example.old", [row.calendar_id for row in self.widget.unavailable_list.get_children()])
        self.settings.values["calendar-plugins"] = ["example.again"]
        self.import_file(manifest("example.again", self.current, self.current))
        self.assertEqual(self.widget.status.text, "Imported Community calendar. It is enabled.")
        self.assertFalse(self.widget.enable_button.get_visible())

    def test_t1357_a_failed_import_says_why(self):
        # one sentence for every failure asked for fewer than 32 files even
        # when the file was only malformed, and never said what was wrong
        bad_name = manifest("example.badname", self.current, self.current)
        bad_name["events"][0]["name"] = ""
        cases = {
            "not JSON": "not a valid calendar: Expecting value: line 1 column 1",
            json.dumps(bad_name): "not a valid calendar: event.name: invalid text length",
        }
        for text, expected in cases.items():
            source = self.root / "candidate.json"
            source.write_text(text)
            with mock.patch.object(self.widget, "_choose_import", return_value=str(source)):
                self.widget._on_import()
            self.assertIn(expected, self.widget.status.text)
            self.assertNotIn("32", self.widget.status.text, "the cap is not blamed for a bad file")
        with mock.patch.object(self.widget, "_choose_import", return_value=str(self.root / "missing.json")):
            self.widget._on_import()
        self.assertIn("could not be read or copied (No such file or directory)", self.widget.status.text)
        self.assertEqual(self.widget_module.import_failure_text(ValueError("Calendar plugin directory: at most 32 calendars "
                                                               "can be installed")),
                         "The calendar could not be imported: 32 calendars are already installed. "
                         "Unavailable calendars lets you remove old files.")
        self.assertEqual(self.widget_module.import_failure_text(ValueError("x\u2028" + "y" * 300)),
                         "The calendar could not be imported because the file is not a valid calendar: x "
                         + "y" * 198 + ".", "bounded and free of line controls")

    def test_t1179_malformed_import_offers_nothing(self):
        source = self.root / "broken.json"
        source.write_text("not JSON")
        with mock.patch.object(self.widget, "_choose_import", return_value=str(source)):
            self.widget._on_import()
        self.assertIn("could not be imported", self.widget.status.text)
        self.assertFalse(self.widget.enable_button.get_visible())

    def test_t1179_stale_enable_offers_withdraw(self):
        self.import_file(manifest("example.new", self.current, self.current + 1))
        row = next(row for row in self.widget.listbox.get_children() if row.calendar_id == "example.new")
        row.checkbox.set_active(True)
        self.widget.on_setting_changed()
        self.assertFalse(self.widget.enable_button.get_visible(), "T1179: enabled by hand, the offer is moot")
        self.import_file(manifest("example.gone", self.current, self.current + 1))
        (self.installed / "example.gone.json").unlink()
        self.widget._on_refresh()
        self.assertFalse(self.widget.enable_button.get_visible(), "T1179: no offer for a removed file")
        before = list(self.settings.values["calendar-plugins"])
        self.widget._on_enable_imported()
        self.assertEqual(self.settings.values["calendar-plugins"], before)

    def test_t1179_enable_respects_capacity_and_owner_loss(self):
        self.import_file(manifest("example.new", self.current, self.current + 1))
        full = [f"example.full{index:02}" for index in range(DATA.MAX_PLUGINS)]
        self.settings.values["calendar-plugins"] = full
        self.widget._on_enable_imported()
        self.assertEqual(self.settings.values["calendar-plugins"], full)
        self.assertIn("At most 32 calendars", self.widget.status.text)
        self.settings.values["calendar-plugins"] = []
        self.widget._offer_enable(manifest("example.new"))
        self.widget.destroy()
        self.widget._offer_enable(manifest("example.new"))
        self.widget._on_enable_imported()
        self.assertEqual(self.settings.values["calendar-plugins"], [])

    def test_t1170_refresh_during_confirmation_keeps_named_target(self):
        FakeDeleteDialog.on_run = lambda _dialog: self.widget.on_setting_changed()
        self.delete_calendar(True)
        self.assertFalse((self.installed / "example.current.json").exists())
        self.assertTrue((self.installed / "example.expired.json").exists())

    def test_t1170_confirmation_failure_destroys_dialog(self):
        with mock.patch.object(FakeDeleteDialog, "format_secondary_text", side_effect=RuntimeError("setup failed")):
            with self.assertRaisesRegex(RuntimeError, "setup failed"):
                self.delete_calendar(True)
        self.assertTrue(FakeChooser.latest.destroyed)
        self.assertIsNone(self.widget._confirmation)
        self.assertTrue((self.installed / "example.current.json").exists())

    def test_t1170_nested_confirmation_is_rejected(self):
        results = []
        FakeDeleteDialog.on_run = lambda _dialog: results.append(self.widget._confirm_deletion("Other", "other.json"))
        self.delete_calendar(True)
        self.assertEqual(results, [False])
        self.widget.destroy()
        self.assertFalse(self.widget._confirm_deletion("Other", "other.json"))
        self.widget._on_remove()
        remove = mock.Mock()
        self.widget._remove_calendar(remove, "example.current")
        remove.assert_not_called()

    def test_removal_affects_only_selected_installed_calendar(self):
        self.widget._on_remove()
        row = self.widget.listbox.get_children()[0]
        row.checkbox.set_active(True)
        self.assertTrue(self.widget.remove_button.sensitive)
        self.widget._on_remove()
        self.assertFalse((self.installed / "example.current.json").exists())
        self.assertTrue((self.installed / "example.expired.json").exists())
        self.assertEqual(self.settings.values["calendar-plugins"], ["example.expired"])
        self.assertFalse(self.widget.remove_button.sensitive)

    def test_removal_and_discovery_errors_stay_visible(self):
        self.widget.listbox.select_row(self.widget.listbox.get_children()[0])
        with mock.patch.object(DATA, "remove_plugin", side_effect=OSError("denied")):
            self.widget._on_remove()
        self.assertIn("could not be removed", self.widget.status.text)
        with mock.patch.object(DATA, "discover_plugins", side_effect=OSError("denied")):
            self.widget._on_refresh()
        self.assertIn("could not be loaded", self.widget.status.text)
        self.assertEqual(self.widget.listbox.get_children(), [])

    def test_destroyed_widget_ignores_settings_notifications(self):
        self.widget.destroy()
        with mock.patch.object(DATA, "discover_plugins") as discover:
            self.settings.set_value("calendar-plugins", [])
        discover.assert_not_called()

    def test_file_chooser_returns_local_file_and_always_destroys_dialog(self):
        FakeChooser.response = 0
        self.assertIsNone(self.widget._choose_import())
        self.assertTrue(FakeChooser.latest.destroyed)
        FakeChooser.response = 1
        FakeChooser.filename = "/tmp/test-calendar.json"
        self.assertEqual(self.widget._choose_import(), FakeChooser.filename)
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_t1235_owner_close_rejects_late_import_acceptance(self):
        source = write_manifest(self.root, manifest("example.closed"))
        FakeChooser.filename = str(source)
        before = dict(self.settings.values)

        def close_then_accept():
            self.widget.destroy()
            return 1

        with mock.patch.object(FakeChooser, "run", side_effect=close_then_accept), \
                mock.patch.object(self.widget.status, "set_text") as display:
            self.widget._on_import()
        self.assertTrue(FakeChooser.latest.destroyed)
        self.assertFalse((self.installed / source.name).exists())
        self.assertEqual(self.settings.values, before)
        display.assert_not_called()
        self.assertIsNone(self.widget._import_dialog)

    def test_t1235_import_setup_failure_releases_chooser(self):
        for method in ("add_buttons", "set_local_only", "add_filter"):
            for failure in (RuntimeError("setup failed"), KeyboardInterrupt("cancel")):
                with self.subTest(method=method, failure=type(failure)), \
                        mock.patch.object(FakeChooser, method, side_effect=failure):
                    with self.assertRaises(type(failure)):
                        self.widget._choose_import()
                    self.assertTrue(FakeChooser.latest.destroyed)
                    self.assertIsNone(self.widget._import_dialog)

    def test_t1235_import_setup_owner_loss_stops_native_access(self):
        with mock.patch.object(FakeChooser, "add_buttons", side_effect=lambda *_args: self.widget.destroy()), \
                mock.patch.object(FakeChooser, "set_local_only") as configure, \
                mock.patch.object(FakeChooser, "run") as run:
            self.assertIsNone(self.widget._choose_import())
        configure.assert_not_called()
        run.assert_not_called()
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_t1235_nested_chooser_is_rejected(self):
        nested = []

        def nested_open():
            with mock.patch.object(FakeChooser, "run", return_value=0):
                nested.append(self.widget._choose_import())
            return 0

        with mock.patch.object(self.widget_module.Gtk, "FileChooserDialog", wraps=FakeChooser) as create, \
                mock.patch.object(FakeChooser, "run", side_effect=nested_open):
            self.assertIsNone(self.widget._choose_import())
        self.assertEqual(nested, [None])
        self.assertEqual(create.call_count, 1)
        self.assertIsNone(self.widget._import_dialog)

    def test_t1235_closed_import_callback_does_not_open_chooser(self):
        self.widget.destroy()
        with mock.patch.object(self.widget, "_choose_import") as choose:
            self.widget._on_import()
        choose.assert_not_called()

    def test_t1235_filename_callback_owner_loss_rejects_result(self):
        def close_then_return():
            self.widget.destroy()
            return "fixture.json"

        with mock.patch.object(FakeChooser, "run", return_value=1), \
                mock.patch.object(FakeChooser, "get_filename", side_effect=close_then_return):
            self.assertIsNone(self.widget._choose_import())
        self.assertTrue(FakeChooser.latest.destroyed)

    def test_t1235_constructor_owner_loss_releases_returned_chooser(self):
        chooser = FakeChooser()

        def close_then_create(**_properties):
            self.widget.destroy()
            return chooser

        with mock.patch.object(self.widget_module.Gtk, "FileChooserDialog", side_effect=close_then_create), \
                mock.patch.object(chooser, "add_buttons") as configure:
            self.assertIsNone(self.widget._choose_import())
        configure.assert_not_called()
        self.assertTrue(chooser.destroyed)

    def test_t1235_confirmation_cleanup_failure_still_closes_import(self):
        chooser = FakeChooser()
        self.widget._import_dialog = chooser
        self.widget._confirmation = mock.Mock()
        self.widget._confirmation.destroy.side_effect = RuntimeError("confirmation failed")
        with self.assertRaisesRegex(RuntimeError, "confirmation failed"):
            self.widget.destroy()
        self.assertTrue(chooser.destroyed)
        self.assertIsNone(self.widget._import_dialog)
        self.assertIsNone(self.widget._confirmation)

    def test_t1235_import_completion_after_close_never_publishes(self):
        def import_then_close(_filename):
            self.widget.destroy()
            return manifest()

        with mock.patch.object(self.widget, "_choose_import", return_value="fixture.json"), \
                mock.patch.object(DATA, "import_plugin", side_effect=import_then_close), \
                mock.patch.object(self.widget, "_on_refresh") as refresh, \
                mock.patch.object(self.widget.status, "set_text") as display:
            self.widget._on_import()
        refresh.assert_not_called()
        display.assert_not_called()

    def test_t1235_import_failure_after_close_never_writes_status(self):
        def fail_after_close(_filename):
            self.widget.destroy()
            raise OSError("owner closed")

        with mock.patch.object(self.widget, "_choose_import", return_value="fixture.json"), \
                mock.patch.object(DATA, "import_plugin", side_effect=fail_after_close), \
                mock.patch.object(self.widget.status, "set_text") as display:
            self.widget._on_import()
        display.assert_not_called()

    def test_t1235_refresh_owner_loss_does_not_write_revision(self):
        with mock.patch.object(self.widget, "on_setting_changed", side_effect=self.widget.destroy):
            self.widget._on_refresh()
        self.assertEqual(self.settings.values["calendar-plugins-revision"], 0)

    def test_t1235_revision_notification_owner_loss_stops_import_status(self):
        with mock.patch.object(self.widget, "_choose_import", return_value="fixture.json"), \
                mock.patch.object(DATA, "import_plugin", return_value=manifest()), \
                mock.patch.object(self.widget, "_bump_revision", side_effect=self.widget.destroy), \
                mock.patch.object(self.widget.status, "set_text") as display:
            self.widget._on_import()
        self.assertFalse(any(call.args[0].startswith("Imported ") for call in display.call_args_list))

    def test_available_builtin_factory_and_selection_validation(self):
        self.settings.values["religion-islam"] = False
        with mock.patch.object(DATA, "builtin_available", return_value=False), \
                mock.patch.object(DATA, "builtin_coverage", return_value={"from": 2025, "through": 2027}):
            notice = self.widget_module.AvailableReligionSwitch({"description": "Islam"}, "religion-islam", self.settings)
            self.assertTrue(notice.label.properties["label"].startswith("Islam · Unavailable this year · "),
                            "T1179: an unavailable built-in is said, not hidden")
            self.assertIn("Coverage: 2025–2027", notice.label.properties["label"])
            self.settings.values["religion-islam"] = True
            notice = self.widget_module.AvailableReligionSwitch({"description": "Islam"}, "religion-islam", self.settings)
            self.assertTrue(notice.label.properties["label"].startswith(
                "Islam · Enabled, but unavailable this year · "))
            self.assertEqual(self.settings.values["religion-islam"], True, "T1179: the choice is kept")
        with mock.patch.object(DATA, "builtin_available", return_value=False), \
                mock.patch.object(DATA, "builtin_coverage", return_value=None):
            notice = self.widget_module.AvailableReligionSwitch({}, "religion-islam", self.settings)
            self.assertIn("Coverage unknown", notice.label.properties["label"])
        with mock.patch.object(DATA, "builtin_available", return_value=True):
            widget = self.widget_module.AvailableReligionSwitch({}, "religion-islam", self.settings)
        self.assertEqual(widget.switch.properties["args"], ("religion-islam", self.settings, {}))
        self.assertIn("Dates from institutional planning guides", widget.summary.properties["label"])
        self.assertEqual(self.widget_module.selected_ids("bad"), [])
        self.assertEqual(self.widget_module.selected_ids(["example.ok", None, "../bad", "example.ok"]), ["example.ok"])


CATALOG = json.loads((APPLET_DIR / "calendar-catalog.json").read_text(encoding="utf-8"))
REVIEWED_URLS = re.compile(r"https://[^\s\"]+")


class CalendarTranslationTests(unittest.TestCase):
    """T1268: the calendar widgets' text reaches translators' catalogs."""

    def test_t1282_catalog_descriptions_are_msgids_and_translated(self):
        module = load_python(WIDGET_PATH, "calendar_catalog_msgids_test", widget_modules(DATA))
        displayed = {entry[field] for entry in CATALOG["religious"].values()
                     for field in ("scope", "basis", "caveat") if field in entry}
        self.assertEqual(set(module.catalog_msgids()), displayed,
                         "T1282: every displayed catalog string is listed for extraction, and nothing else")
        tagged = types.SimpleNamespace(_=lambda text: "«" + text + "»", ngettext=None,
                                       report_pending_warnings=lambda: 0, LOGGER=None)
        translated = load_python(WIDGET_PATH, "calendar_catalog_translated_test",
                                 dict(widget_modules(DATA), chronos_settings_i18n=tagged))
        summary = translated.religious_summary("jainism", {"from": 2025, "through": 2027})
        jainism = CATALOG["religious"]["jainism"]
        for field in ("scope", "basis", "caveat"):
            self.assertIn("«" + jainism[field] + "»", summary)

    def test_t1268_status_and_summaries_go_through_the_catalog(self):
        tagged = types.SimpleNamespace(_=lambda text: "«" + text + "»", ngettext=None,
                                       report_pending_warnings=lambda: 0, LOGGER=None)
        modules = dict(widget_modules(DATA), chronos_settings_i18n=tagged)
        module = load_python(WIDGET_PATH, "calendar_translation_test", modules)
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(DATA, "plugin_directory", return_value=Path(temporary)):
            widget = module.CalendarPluginChoices({}, "calendar-plugins", FakeSettings([]))
            self.addCleanup(widget.destroy)
            self.assertTrue(widget.status.text.startswith("«No imported calendars"), widget.status.text)
        self.assertEqual(module.coverage_text(None), "«Coverage unknown»")
        self.assertEqual(module.REVIEW_TEXT["computed"], "«Computed by Chronos»")
        self.assertEqual(module.SETTINGS_NOT_SAVED[:1], "«")


class CalendarCatalogTests(unittest.TestCase):
    """T1182: every offered built-in calendar has reviewed scope, basis and provenance."""

    def test_t1182_catalog_names_exactly_the_shipped_religious_calendars(self):
        source = (APPLET_DIR / "religiousCatalog.js").read_text(encoding="utf-8")
        shipped = re.findall(r'\{ id: "([a-z]+)"', source)
        coverage = json.loads((APPLET_DIR / "religious-coverage.json").read_text(encoding="utf-8"))
        schema = json.loads((APPLET_DIR / "6.0/settings-schema.json").read_text(encoding="utf-8"))
        offered = [key.removeprefix("religion-") for key in schema["layout"]["section6"]["keys"]]
        self.assertEqual(sorted(CATALOG["religious"]), sorted(shipped))
        self.assertEqual(sorted(coverage), sorted(shipped))
        self.assertEqual(offered, shipped)

    def test_t1182_every_entry_has_a_review_status_and_https_sources(self):
        for identifier, entry in CATALOG["religious"].items():
            with self.subTest(identifier=identifier):
                self.assertIn(entry["review"], DATA.CATALOG_REVIEWS)
                self.assertTrue(entry["sources"])
                for source in entry["sources"]:
                    self.assertTrue(source["name"])
                    self.assertRegex(source["url"], r"^https://")
                self.assertEqual(DATA.builtin_catalog_entry(identifier)["review"], entry["review"])

    def test_t1182_review_document_links_every_catalog_source(self):
        review = (APPLET_DIR.parents[1] / "docs/calendar-catalog.md").read_text(encoding="utf-8")
        linked = set(REVIEWED_URLS.findall(review.replace(")", " ")))
        for identifier, entry in CATALOG["religious"].items():
            for source in entry["sources"]:
                with self.subTest(identifier=identifier, url=source["url"]):
                    self.assertIn(source["url"], linked)

    def test_t1182_deferred_entries_keep_their_recorded_dispositions(self):
        ledger = (APPLET_DIR.parents[1] / "TODO.md").read_text(encoding="utf-8")
        for entry in CATALOG["deferred"]:
            with self.subTest(todo=entry["todo"]):
                self.assertIn(f"| {entry['todo']} |", ledger)
                self.assertTrue(entry["reason"])

    def test_t1182_malformed_catalog_entries_fail_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.json"
            for document in ({"religious": {"islam": {"scope": "x", "basis": "y", "review": "trusted"}}},
                             {"religious": {"islam": {"scope": "", "basis": "y", "review": "computed"}}},
                             {"religious": {}}, []):
                with self.subTest(document=document):
                    path.write_text(json.dumps(document))
                    self.assertIsNone(DATA.builtin_catalog_entry("islam", path))
            self.assertIsNone(DATA.builtin_catalog_entry("islam", Path(temporary) / "missing.json"))

    def test_t1277_display_text_carries_no_ledger_ids(self):
        for identifier, entry in CATALOG["religious"].items():
            for field in ("scope", "basis", "caveat"):
                with self.subTest(identifier=identifier, field=field):
                    self.assertNotRegex(entry.get(field, ""), r"\bT\d{3,4}\b",
                                        "T1277: ledger ids belong in docs/calendar-catalog.md, not the settings page")

    def test_t1186_no_separate_omer_selection_or_unverified_sunset_claim(self):
        schema = json.loads((APPLET_DIR / "6.0/settings-schema.json").read_text(encoding="utf-8"))
        self.assertFalse([key for key in schema if "omer" in key.lower()], "T1186: no separate Omer selection")
        text = json.dumps(schema) + json.dumps(CATALOG)
        for proposal in ("Includes Sefirat HaOmer", "Chronos Hebrew calendar", "Your requested examples"):
            self.assertNotIn(proposal, text)
        basis = CATALOG["religious"]["judaism"]["basis"]
        self.assertIn("without sunset rollover", basis, "T1186: the civil-date behaviour is stated, not overclaimed")
        self.assertIn("Sefirat HaOmer", basis)
        for entry in CATALOG["religious"].values():
            self.assertNotIn("default", entry, "T1186: religious calendars stay opt-in")
        defaults = {key: schema[key]["default"] for key in schema["layout"]["section6"]["keys"]}
        self.assertEqual(set(defaults.values()), {False}, "T1186: every religious calendar starts off")

    def test_t1182_caveats_and_missing_metadata_reach_the_summary(self):
        module = load_python(WIDGET_PATH, "calendar_catalog_summary_test", widget_modules(DATA))
        self.assertIn("one Jain tradition", module.religious_summary("jainism", {"from": 2025, "through": 2027}))
        with mock.patch.object(DATA, "builtin_catalog_entry", return_value=None):
            self.assertEqual(module.religious_summary("islam", None), "Coverage unknown")


if __name__ == "__main__":
    unittest.main()
