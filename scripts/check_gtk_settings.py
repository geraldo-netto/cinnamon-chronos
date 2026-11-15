#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""Check native GTK settings boundaries with an in-memory backend and private X."""

import builtins
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import traceback
import tempfile
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_cinnamon_imports import (SessionStalled, private_environment, release_mounts, report_progress,
                                    run_session, verify_isolation)


ROOT = Path(__file__).resolve().parents[1]
APPLET = ROOT / "files/chronos@geraldo-netto"


class MemorySettings:
    def __init__(self, schema, key, value):
        self.schema = schema
        self.values = {key: deepcopy(value)}
        self.listeners = {}
        self.writes = []

    def get_value(self, key):
        return self.values[key] if key in self.values else self.schema[key]["default"]

    def set_value(self, key, value):
        self.values[key] = value
        self.writes.append((key, deepcopy(value)))
        for callback in self.listeners.get(key, []):
            callback(key, value)

    def listen(self, key, callback):
        self.listeners.setdefault(key, []).append(callback)

    def has_property(self, key, name):
        return name in self.schema[key]

    def has_key(self, key):
        return key in self.schema

    def get_property(self, key, name):
        return self.schema[key][name]


def load_widgets():
    # Only called after the child has verified its private display and profile.
    sys.path[:0] = ["/usr/share/cinnamon/cinnamon-settings",
                    "/usr/share/cinnamon/cinnamon-settings/bin", str(APPLET)]
    builtins._ = lambda text: text
    import gi
    gi.require_version("Gtk", "3.0")
    from chronos_settings_widgets_weather import WeatherLocationEntry
    from chronos_settings_widgets_holidays import CountryComboBox
    from chronos_settings_widgets_worldclocks import ClocksList
    return WeatherLocationEntry, CountryComboBox, ClocksList


def check_inline_reason(widget, entry, expected):
    from gi.repository import Atk
    label = widget.error_label
    assert label.get_text() == expected
    assert label.get_visible() == bool(expected)
    assert label.get_line_wrap() and label.get_max_width_chars() == 60
    widget.show_all()
    assert label.get_visible() == bool(expected)
    relation = entry.get_accessible().ref_relation_set().get_relation_by_type(Atk.RelationType.DESCRIBED_BY)
    targets = relation.get_target() if relation is not None else []
    assert (label.get_accessible() in targets) == bool(expected)


def check_option_lifetime(schema, key):
    from chronos_settings_widgets_common import OptionLabelComboBox
    settings = MemorySettings(schema, key, schema[key]["default"])
    widget = OptionLabelComboBox(schema[key], key, settings)
    late = widget._settings_changed_callback
    try:
        widget.destroy()
        assert settings.listeners[key] == [], "T1243: destroyed option retains its listener"
        settings.set_value(key, "unavailable")
        late(key, "unavailable")
        widget.on_my_value_changed(widget.content_widget)
        assert settings.get_value(key) == "unavailable"
        assert settings.writes == [(key, "unavailable")]
    finally:
        widget.destroy()
    check_option_constructor(schema, key, False)
    check_option_constructor(schema, key, True)
    return 3


def check_option_constructor(schema, key, initialize):
    import chronos_settings_widgets_common as common
    settings = MemorySettings(schema, key, schema[key]["default"])
    original = common.ComboBox.__init__
    failure = RuntimeError("T1243: injected native constructor failure")
    admitted, destroyed = [], []

    def fail(widget, *args, **kwargs):
        if initialize:
            original(widget, *args, **kwargs)
            admitted.append(widget)
            widget.connect("destroy", lambda *_args: destroyed.append(True))
        raise failure

    try:
        with mock.patch.object(common.ComboBox, "__init__", fail):
            try:
                common.OptionLabelComboBox(schema[key], key, settings)
            except RuntimeError as caught:
                assert caught is failure and not hasattr(caught, "__notes__")
            else:
                raise AssertionError("T1243: injected failure was swallowed")
        assert settings.listeners.get(key, []) == []
        assert len(destroyed) == int(initialize)
    finally:
        for widget in admitted:
            widget.destroy()


def check_inline_layout(widget_type, schema, key, stored):
    from gi.repository import Gtk
    settings = MemorySettings(schema, key, stored)
    widget = widget_type(schema[key], key, settings)
    window = None
    try:
        window = Gtk.Window()
        window.set_default_size(720, 200)
        window.add(widget)
        entry = getattr(widget, "entry", widget.content_widget)
        if key == "country":
            entry.set_text("W" * 64)
            entry.emit("activate")
        else:
            settings.set_value(key, "W" * 500)
        window.show_all()
        drain_events()
        assert widget.error_label.get_visible()
        assert window.get_allocated_width() <= 960, window.get_allocated_width()
        error_y = widget.error_label.translate_coordinates(window, 0, 0)[1]
        entry_y = entry.translate_coordinates(window, 0, 0)[1]
        assert error_y >= entry_y + entry.get_allocated_height()
        assert not widget.error_label.get_can_focus()
    finally:
        widget.destroy()
        if window is not None:
            window.destroy()


def check_weather(widget_type, schema, case):
    from gi.repository import Gdk
    key, raw = "weather-location", case["input"]
    settings = MemorySettings(schema, key, raw)
    widget = widget_type(schema[key], key, settings)
    try:
        assert widget.content_widget.get_text() == (raw if case["valid"] else "")
        assert settings.get_value(key) == raw and not settings.writes
        settings.set_value(key, "Plzeň")
        settings.set_value(key, raw)
        before = deepcopy(settings.writes)
        widget.content_widget.emit("activate")
        widget.content_widget.emit("focus-out-event", Gdk.Event.new(Gdk.EventType.FOCUS_CHANGE))
        assert settings.get_value(key) == raw and settings.writes == before
        description = widget.content_widget.get_accessible().get_description()
        description.encode("utf-8")
        check_inline_reason(widget, widget.content_widget, description)
        if not case["valid"]:
            assert case.get("refusal", "invalid Unicode") in description
        widget.content_widget.set_text("Genoa 🏙")
        widget.content_widget.emit("activate")
        assert settings.get_value(key) == "Genoa 🏙"
        check_inline_reason(widget, widget.content_widget, "")
    finally:
        widget.destroy()


def check_weather_suggestion(widget_type, schema):
    from gi.repository import Gtk
    import chronos_settings_widgets_weather as weather
    settings = MemorySettings(schema, "weather-location", "")
    with mock.patch.object(weather, "local_city_name", return_value="Rome"):
        widget = widget_type(schema["weather-location"], "weather-location", settings)
    window = None
    try:
        window = Gtk.Window()
        window.add(widget)
        window.show_all()
        drain_events()
        assert not settings.writes
        assert widget.location_status.get_text() == "Suggested city: Rome"
        button = widget.use_suggested_button
        assert button.get_visible() and button.get_can_focus()
        button.grab_focus()
        assert window.get_focus() is button
        activate_button(button)
        assert settings.writes == [("weather-location", "Rome")]
        assert window.get_focus() is widget.content_widget
        window.show_all()
        assert not button.get_visible()
        assert widget.location_status.get_text() == "Saved location: Rome"
        widget.ensure_completion()
        completion = widget.completion
        widget.destroy()
        assert widget.completion is None and completion.get_entry() is None
        assert widget.content_widget.get_completion() is None
        button.emit("clicked")
        assert settings.writes == [("weather-location", "Rome")]
    finally:
        widget.destroy()
        if window is not None:
            window.destroy()


def activate_button(button):
    from gi.repository import GLib
    # Gtk.Button's keyboard activation uses its native release-animation source.
    clicked = []
    handler = button.connect("clicked", lambda *_args: clicked.append(True))
    try:
        button.emit("activate")
        context = GLib.MainContext.default()
        while not clicked:
            context.iteration(True)
    finally:
        button.disconnect(handler)


def check_weather_status_bounds(widget_type, schema):
    from gi.repository import Gtk
    settings = MemorySettings(schema, "weather-location", "W" * 256)
    display = Gtk.Settings.get_default()
    original = display.get_property("gtk-font-name")
    widget = widget_type(schema["weather-location"], "weather-location", settings)
    try:
        for font in ("Sans 10", "Sans 20"):
            display.set_property("gtk-font-name", font)
            widget.show_all()
            label = widget.location_status
            assert not widget.use_suggested_button.get_visible()
            assert label.get_preferred_height_for_width(320).natural_height <= 128
            assert label.get_accessible().get_text(0, -1) == "Saved location: " + "W" * 256
    finally:
        widget.destroy()
        display.set_property("gtk-font-name", original)


def wait_for_label(label, expected, seconds=5):
    import time
    from gi.repository import GLib
    deadline = time.monotonic() + seconds
    context = GLib.MainContext.default()
    while label.get_text() != expected and time.monotonic() < deadline:
        context.iteration(False)
        time.sleep(0.02)
    return label.get_text()


def check_weather_runtime_status(widget_type, schema):
    """T1178: a real file monitor brings the runtime's answer to an open page."""
    from gi.repository import GLib
    status = Path(GLib.get_user_cache_dir()) / "chronos@geraldo-netto" / "weather-location-status-1.json"
    status.parent.mkdir(parents=True, exist_ok=True)
    settings = MemorySettings(schema, "weather-location", "Genoa")
    settings.filepath = str(status.parent / "1.json")
    widget = widget_type(schema["weather-location"], "weather-location", settings)
    try:
        assert widget.location_status.get_text() == "Saved location: Genoa"
        status.write_text(json.dumps({"version": 1, "query": "Genoa", "error": "", "freshAt": None,
                                      "place": {"name": "Genoa, Liguria, Italy", "timezone": "Europe/Rome"}}))
        expected = "Resolved location: Genoa, Liguria, Italy · Europe/Rome"
        shown = wait_for_label(widget.location_status, expected)
        assert shown == expected, shown
        assert widget.location_status.get_accessible().get_text(0, -1) == expected
        assert not settings.writes
    finally:
        widget.destroy()
    assert widget._location_status is None, "T1178: destroy closes the status monitor"
    status.unlink()
    return 1


def check_country(widget_type, schema, case):
    key, raw = "country", case["input"]
    settings = MemorySettings(schema, key, raw)
    widget = widget_type(schema[key], key, settings)
    try:
        message = widget.entry.get_accessible().get_description()
        assert case["diagnostic"] in message
        message.encode("utf-8")
        check_inline_reason(widget, widget.entry, message)
        assert settings.get_value(key) == raw and not settings.writes
        settings.set_value(key, "ita")
        settings.set_value(key, raw)
        widget.entry.get_accessible().get_description().encode("utf-8")
        assert settings.get_value(key) == raw
    finally:
        widget.destroy()


def check_clocks(widget_type, schema, fixture):
    key = "worldclocks"
    settings = MemorySettings(schema, key, fixture["savedClocks"])
    widget = widget_type(schema[key], key, settings)
    try:
        assert settings.get_value(key) == fixture["selectedClocks"]
        settings.set_value(key, deepcopy(fixture["savedClocks"]))
        widget.on_setting_changed()
        assert settings.get_value(key) == fixture["selectedClocks"]
        rows = [dict(zip(widget.entry_serializer.column_ids, row)) for row in widget.model]
        assert rows == fixture["selectedClocks"], rows
        widget.list_changed()
        assert settings.get_value(key) == fixture["selectedClocks"]
    finally:
        widget.destroy()


def check_clock_timezones(widget_type, schema):
    # T1150: native model conversion and a subsequent list save preserve every
    # admitted identifier; a refused suffix must never become a different zone.
    fixture = json.loads((ROOT / "test/fixtures/timezone_nul_cases.json").read_text())
    valid = [{"label": zone, "timezone": zone} for zone in fixture["valid"]]
    invalid = [{"label": "Refused", "timezone": zone} for zone in fixture["invalid"]]
    check_clocks(widget_type, schema, {
        "savedClocks": [valid[0], *invalid, *valid[1:]], "selectedClocks": valid,
    })


def check_clock_entry_failure():
    import chronos_settings_widgets_worldclocks as clocks
    destroyed = []

    def fail_completion(entry, _completions):
        entry.connect("destroy", lambda widget: destroyed.append(widget))
        raise KeyboardInterrupt("T1203 entry cancellation")

    with mock.patch.object(clocks, "attach_timezone_completion", fail_completion):
        try:
            clocks.ListEditEntry(label="Timezone", completions=[("Tokyo", "Asia/Tokyo")])
        except KeyboardInterrupt as error:
            assert str(error) == "T1203 entry cancellation"
        else:
            raise AssertionError("T1203: entry failure was swallowed")
    assert len(destroyed) == 1, "T1203: failed native entry remains alive"


def check_clock_completion_close():
    import chronos_settings_widgets_worldclocks as clocks
    field = clocks.ListEditEntry(label="Timezone", completions=[("Tokyo", "Asia/Tokyo")])
    entry = field.bind_object
    completion = field.completion
    model = completion.get_model()
    entry.connect("changed", lambda _entry: field.destroy())
    try:
        with mock.patch.object(entry, "set_position", side_effect=AssertionError("T1215: closed caret")):
            assert clocks.timezone_completion_selected(completion, model, model.get_iter_first())
            assert clocks.timezone_completion_selected(completion, None, None)
        assert field.completion is None
    finally:
        field.destroy()


def check_clock_field_failure(widget_type, schema):
    import chronos_settings_widgets_worldclocks as clocks
    from gi.repository import Gtk
    destroyed = []
    created = []
    factory = clocks.list_edit_factory

    def fail_connection(column):
        field = factory(column)
        created.append(field)
        field.connect("destroy", lambda widget: destroyed.append(widget))
        field.bind_object.connect = mock.Mock(side_effect=RuntimeError("T1203 connection failure"))
        return field

    widget = widget_type(schema["worldclocks"], "worldclocks", MemorySettings(schema, "worldclocks", []))
    window = None
    try:
        window = Gtk.Window()
        window.add(widget)
        before = set(Gtk.Window.list_toplevels())
        with mock.patch.object(clocks, "list_edit_factory", fail_connection):
            try:
                widget.open_add_edit_dialog()
            except RuntimeError as error:
                assert str(error) == "T1203 connection failure"
            else:
                raise AssertionError("T1203: connection failure was swallowed")
        assert set(destroyed) == set(created) and len(destroyed) == len(created), "T1203: unparented field remains alive"
        after = set(Gtk.Window.list_toplevels())
        assert window in after, "T1203: failed child construction destroyed its parent"
        assert not after - before, [(type(item).__name__, item.get_title(), item.get_visible(),
                                    [type(child).__name__ for child in item.get_children()])
                                   for item in after - before]
    finally:
        widget.destroy()
        if window is not None:
            window.destroy()


def drain_events():
    from gi.repository import Gtk
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def close_clock_owner(window, widget, failures):
    from gi.repository import Gtk
    dialog = widget._dialog
    window.destroy()
    if dialog in Gtk.Window.list_toplevels():
        failures.append("T1204: modal survived parent closure")
        dialog.destroy()


def check_clock_close_case(widget_type, schema, rows):
    from gi.repository import GLib, Gtk
    key = "worldclocks"
    settings = MemorySettings(schema, key, rows)
    widget = widget_type(schema[key], key, settings)
    callback = settings.listeners[key][0]
    failures = []
    pending = 0
    window = None

    def close():
        nonlocal pending
        pending = 0
        close_clock_owner(window, widget, failures)
        return False

    try:
        window = Gtk.Window()
        window.add(widget)
        window.show_all()
        pending = GLib.idle_add(close)
        assert widget.open_add_edit_dialog() is None
        assert not failures, failures
        assert settings.listeners[key] == [], "T1204: listener retained closed widget"
        callback(key, rows)
        assert settings.get_value(key) == rows
        assert widget.open_add_edit_dialog() is None
    finally:
        if pending:
            GLib.source_remove(pending)
        widget.destroy()
        if window is not None:
            window.destroy()


def check_clock_lifetime(widget_type, schema):
    zones = ("Asia/Tokyo", "Europe/Paris", "America/Chicago", "America/Denver",
             "Asia/Singapore", "Pacific/Auckland", "America/Sao_Paulo", "Africa/Cairo")
    check_clock_close_case(widget_type, schema, [])
    check_clock_close_case(widget_type, schema, [{"label": zone, "timezone": zone} for zone in zones])
    return 2


def inspect_clock_keyboard(dialog, widgets):
    from gi.repository import Gdk, Gtk
    dialog.get_window().focus(Gdk.CURRENT_TIME)
    dialog.get_display().sync()
    drain_events()
    targets = {field.bind_object for field in widgets.values()}
    targets.update(dialog.get_widget_for_response(response)
                   for response in (Gtk.ResponseType.CANCEL, Gtk.ResponseType.OK))
    visited = set()
    for _step in range(10):
        visited.add(dialog.get_focus())
        dialog.child_focus(Gtk.DirectionType.TAB_FORWARD)
    assert targets <= visited, [(type(item).__name__, item.get_accessible().get_name())
                                for item in targets - visited]


def inspect_new_clock(dialog, widgets, presenter):
    from gi.repository import Gtk
    assert dialog.get_title() == "Add clock", dialog.get_title()
    assert dialog.get_focus() is widgets["timezone"].bind_object, ("initial focus", dialog.get_focus())
    assert widgets["timezone"].bind_object.get_accessible().get_name() == "Timezone", "timezone accessible name"
    widgets["timezone"].set_widget_value("Asia/Tokyo")
    assert widgets["label"].get_widget_value() == "Tokyo"
    assert dialog.get_widget_for_response(Gtk.ResponseType.OK).get_sensitive(), (
        presenter.preview_label.get_text(), {key: widget.get_widget_value() for key, widget in widgets.items()})
    inspect_clock_keyboard(dialog, widgets)
    widgets["timezone"].set_widget_value("America/Sao_Paulo")
    assert widgets["label"].get_widget_value() == "Sao Paulo"
    widgets["label"].set_widget_value("Family")
    widgets["timezone"].set_widget_value("Asia/Tokyo")
    assert widgets["label"].get_widget_value() == "Family"
    assert dialog.get_widget_for_response(Gtk.ResponseType.OK).get_label() == "Add clock"
    inspect_clock_time(widgets, presenter)
    return Gtk.ResponseType.OK


def inspect_clock_time(widgets, presenter):
    from gi.repository import GLib
    preview = presenter.time_preview
    assert preview.renderer.zone_id == "Asia/Tokyo"
    assert GLib.MainContext.default().find_source_by_id(preview._tick_id) is not None
    fixed = GLib.DateTime.new_from_iso8601("2026-11-14T23:30:45Z", None)
    preview.renderer.now = lambda: fixed
    preview.settings.set_value("clock-formats", {"panel": "%Y-%m-%d %H:%M", "tooltip": "%A"})
    assert preview.label.get_text() == "Current time: 2026-11-15 08:30"
    preview.renderer.now = lambda: fixed.add_minutes(1)
    preview._tick()
    assert preview.label.get_text() == "Current time: 2026-11-15 08:31"
    widgets["timezone"].set_widget_value("America/Sao_Paulo")
    assert preview.label.get_text() == "Current time: 2026-11-14 20:31"
    widgets["timezone"].set_widget_value("Asia/Tokyo")
    inspect_clock_preview_bounds(preview)


def inspect_clock_preview_bounds(preview):
    from gi.repository import Gtk
    settings = Gtk.Settings.get_default()
    original_font = settings.get_property("gtk-font-name")
    original_format = preview.settings.get_value("clock-formats")
    try:
        preview.settings.set_value("clock-formats", {"panel": "%nX" * 80})
        for font in ("Sans 10", "Sans 20"):
            settings.set_property("gtk-font-name", font)
            drain_events()
            height = preview.label.get_preferred_height_for_width(320).natural_height
            assert height <= 128, (font, height)
            assert preview.label.get_accessible().get_text(0, -1) == preview.label.get_text()
            assert preview.label.get_text().count("X") == 80
    finally:
        settings.set_property("gtk-font-name", original_font)
        preview.settings.set_value("clock-formats", original_format)


def inspect_edit_clock(dialog, widgets, _presenter):
    from gi.repository import Gtk
    assert dialog.get_title() == "Edit clock"
    assert widgets["label"].get_widget_value() == "Family"
    widgets["timezone"].set_widget_value("America/Sao_Paulo")
    assert widgets["label"].get_widget_value() == "Family"
    assert dialog.get_widget_for_response(Gtk.ResponseType.OK).get_label() == "Save changes"
    inspect_clock_keyboard(dialog, widgets)
    return Gtk.ResponseType.CANCEL


def run_clock_editor(widget, info, inspect):
    from gi.repository import GLib, Gtk
    pending = 0
    failures = []
    original = widget._build_dialog_content
    previews = []

    def act(dialog, widgets, presenter):
        nonlocal pending
        pending = 0
        response = Gtk.ResponseType.CANCEL
        try:
            response = inspect(dialog, widgets, presenter)
        except Exception as error:
            failures.append(str(error))
        dialog.response(response)
        return False

    def build(dialog, data):
        nonlocal pending
        widgets, presenter = original(dialog, data)
        previews.append((presenter.time_preview, presenter.time_preview._tick_id))
        pending = GLib.idle_add(act, dialog, widgets, presenter)
        return widgets, presenter

    try:
        with mock.patch.object(widget, "_build_dialog_content", build):
            result = widget.open_add_edit_dialog(info)
        assert not failures, failures
        for preview, source in previews:
            assert preview.closed and preview.renderer is None
            assert GLib.MainContext.default().find_source_by_id(source) is None
        return result
    finally:
        if pending:
            GLib.source_remove(pending)


def check_clock_editor(widget_type, schema):
    from gi.repository import Gtk
    key = "worldclocks"
    settings = MemorySettings(schema, key, [])
    widget = widget_type(schema[key], key, settings)
    window = None
    try:
        window = Gtk.Window()
        window.add(widget)
        window.show_all()
        assert run_clock_editor(widget, None, inspect_new_clock) == ["Family", "Asia/Tokyo"]
        assert run_clock_editor(widget, ["Family", "Asia/Tokyo"], inspect_edit_clock) is None
        check_clock_editor_fault(widget)
        assert all(key != "worldclocks" for key, _value in settings.writes), "T1177: dialog saved its own row"
    finally:
        widget.destroy()
        if window is not None:
            window.destroy()
    return 3


def check_clock_editor_fault(widget):
    inspect = mock.Mock(side_effect=RuntimeError("T1177 inspection failed"))
    try:
        run_clock_editor(widget, None, inspect)
    except AssertionError as error:
        assert "T1177 inspection failed" in str(error)
    else:
        raise AssertionError("T1177: callback failure was swallowed")


def check_clock_preview_formats():
    from gi.repository import GLib
    from chronos_format_native import NativeWorldClockRenderer
    fixture = json.loads((ROOT / "test/fixtures/world_clock_preview.json").read_text())
    renderer = NativeWorldClockRenderer()
    try:
        instant = GLib.DateTime.new_from_iso8601(fixture["instant"], None)
        renderer.now = lambda: instant
        for case in fixture["cases"]:
            renderer.configure(case["input"], case["use24h"])
            renderer.select_zone(case["zone"])
            assert renderer.format == case["format"], case["name"]
            assert renderer.render() == case["expected"], case["name"]
    finally:
        renderer.close()
    return len(fixture["cases"])


def check_teardown(widget_type, schema, key, case):
    from gi.repository import Gtk
    settings = MemorySettings(schema, key, case["stored"])
    widget = widget_type(schema[key], key, settings)
    entry = getattr(widget, "entry", widget.content_widget)
    window = None
    try:
        window = Gtk.Window()
        window.add(widget)
        window.show_all()
        entry.grab_focus()
        drain_events()
        assert window.get_focus() == entry
        for action in case["actions"]:
            if "external" in action:
                settings.set_value(key, action["external"])
            else:
                entry.set_text(action["edit"])
        before = len(settings.writes)
        observed = []
        entry.connect("destroy", lambda child: observed.append(child.get_text()))
        window.destroy()
        drain_events()
        window.destroy()
        assert observed == [""], (key, case["name"], observed)
        assert settings.listeners.get(key) == [], (key, settings.listeners)
        assert settings.get_value(key) == case["expected"], (key, case["name"], settings.values)
        assert settings.writes[before:] == [(key, value) for value in case["writes"]], (
            key, case["name"], settings.writes[before:])
    finally:
        widget.destroy()
        if window is not None:
            window.destroy()


def check_delete_response(widget, action, response):
    from gi.repository import GLib, Gtk
    pending, errors = [0], []

    def respond():
        pending[0] = 0
        dialog = widget._confirmation
        try:
            assert isinstance(dialog, Gtk.MessageDialog), type(dialog)
            assert dialog.get_allocated_width() <= 960, dialog.get_allocated_width()
            assert dialog.get_default_widget().get_label() == "Cancel", dialog.get_default_widget().get_label()
            assert ".json" in dialog.get_property("secondary-text"), dialog.get_property("secondary-text")
            assert dialog.get_transient_for() == widget.get_toplevel(), (dialog.get_transient_for(), widget.get_toplevel())
        except Exception as error:
            errors.append(error)
        finally:
            dialog.response(response)
        return False

    pending[0] = GLib.idle_add(respond)
    try:
        action()
        assert not errors, errors
        assert pending[0] == 0 and widget._confirmation is None
    finally:
        if pending[0]:
            GLib.source_remove(pending[0])


def check_filename_removal(widget, directory, case, remaining):
    row = next(row for row in widget.unavailable_list.get_children()
               if row.calendar_filename == case["filename"])
    label = row.get_children()[0]
    assert label.get_text() == case["display"] + " · Invalid calendar file"
    label.get_text().encode("utf-8")
    assert label.get_max_width_chars() == 60
    from gi.repository import Gtk
    check_delete_response(widget, lambda: row.remove_button.emit("clicked"), Gtk.ResponseType.ACCEPT)
    remaining.remove(case["filename"])
    assert not (directory / case["filename"]).exists()
    assert all((directory / name).exists() for name in remaining)
    assert [item.calendar_id for item in widget.listbox.get_children()] == ["example.native"]


def prepare_filename_plugins(directory):
    import chronos_calendar_plugin_data as data
    installed = data.plugin_directory()
    assert installed.resolve().is_relative_to(directory.resolve())
    installed.mkdir(parents=True)
    cases = json.loads((ROOT / "test/fixtures/calendar_filename_cases.json").read_text())
    for case in cases:
        (installed / case["filename"]).write_bytes(b"not JSON")
    manifest = {"apiVersion": 1, "id": "example.native", "name": "Native test calendar",
                "category": "civic", "coverage": {"from": 1, "through": 9999},
                "source": {"name": "Native regression fixture"}, "events": []}
    neighbor = installed / "example.native.json"
    neighbor.write_text(json.dumps(manifest))
    return installed, cases, neighbor


def check_delete_cancellation(widget, installed, filename):
    from gi.repository import Gtk
    row = widget.listbox.get_children()[0]
    widget.listbox.select_row(row)
    before = list(widget.get_value())
    check_delete_response(widget, widget._on_remove, Gtk.ResponseType.CANCEL)
    assert (installed / (row.calendar_id + ".json")).exists()
    unavailable = next(row for row in widget.unavailable_list.get_children()
                       if row.calendar_filename == filename)
    check_delete_response(widget, lambda: unavailable.remove_button.emit("clicked"), Gtk.ResponseType.CANCEL)
    assert (installed / filename).exists() and widget.get_value() == before


def check_plugin_filenames(directory, schema):
    from gi.repository import Gtk
    import chronos_settings_widgets_calendars as calendars
    installed, cases, neighbor = prepare_filename_plugins(directory)
    key = "calendar-plugins"
    settings = MemorySettings(schema, key, ["example.native"])
    settings.values["calendar-plugins-revision"] = 0
    with mock.patch.object(calendars.LOGGER, "warning"):
        widget = calendars.CalendarPluginChoices(schema[key], key, settings)
        window = None
        try:
            window = Gtk.Window()
            window.set_default_size(640, 480)
            window.add(widget)
            expander = next(child for child in widget.get_children() if isinstance(child, Gtk.Expander))
            expander.set_expanded(True)
            window.show_all()
            drain_events()
            assert window.get_allocated_width() <= 960, window.get_allocated_width()
            remaining = {case["filename"] for case in cases}
            check_delete_cancellation(widget, installed, cases[0]["filename"])
            for case in cases:
                check_filename_removal(widget, installed, case, remaining)
            assert neighbor.exists()
            assert settings.get_value(key) == ["example.native"]
        finally:
            widget.destroy()
            if window is not None:
                window.destroy()
    return len(cases) + 2


def close_import_owner(window, errors):
    from gi.repository import Gtk
    chooser = next((item for item in Gtk.Window.list_toplevels()
                    if isinstance(item, Gtk.FileChooserDialog)), None)
    window.destroy()
    if chooser is None:
        errors.append("T1235: import chooser was not opened")
    elif chooser in Gtk.Window.list_toplevels():
        errors.append("T1235: import chooser survived parent destruction")
        # Settle the faulty control too, so a failing regression cannot hang.
        chooser.response(Gtk.ResponseType.CANCEL)
    return False


def check_import_lifetime(schema):
    from gi.repository import GLib, Gtk
    import chronos_settings_widgets_calendars as calendars
    import chronos_calendar_plugin_data as plugin_data
    key = "calendar-plugins"
    settings = MemorySettings(schema, key, [])
    widget = calendars.CalendarPluginChoices(schema[key], key, settings)
    window, pending, errors = None, [0], []
    try:
        window = Gtk.Window()
        window.add(widget)
        window.show_all()

        def close():
            pending[0] = 0
            return close_import_owner(window, errors)

        pending[0] = GLib.idle_add(close)
        with mock.patch.object(plugin_data, "import_plugin") as install:
            widget._on_import()
        assert not errors, errors
        assert not install.called and settings.writes == []
        assert pending[0] == 0 and widget._import_dialog is None
    finally:
        if pending[0]:
            GLib.source_remove(pending[0])
        widget.destroy()
        if window is not None:
            window.destroy()
    return 1


def check_import_status_width(directory, schema, font):
    # T1160: importing the maximum allowed name must fit a composed settings
    # page, including its margins, while assistive technology retains the name.
    from gi.repository import GLib, Gtk
    from xapp.SettingsWidgets import SettingsPage
    import chronos_calendar_plugin_data as data
    import chronos_settings_widgets_calendars as calendars
    key = "calendar-plugins"
    settings = MemorySettings(schema, key, [])
    settings.values["calendar-plugins-revision"] = 0
    manifest = {"apiVersion": 1, "id": "example.long-name", "name": "W" * 100,
                "category": "civic", "coverage": {"from": 1, "through": 9999},
                "source": {"name": "Native regression fixture"}, "events": []}
    source = directory / "long-name.json"
    source.write_text(json.dumps(manifest))
    gtk_settings = Gtk.Settings.get_default()
    previous_font = gtk_settings.get_property("gtk-font-name")
    gtk_settings.set_property("gtk-font-name", font)
    widget = calendars.CalendarPluginChoices(schema[key], key, settings)
    page = SettingsPage()
    page.add_section("Calendar plugins").add_row(widget)
    window = Gtk.Window()
    window.set_default_size(720, 480)
    window.add(page)
    try:
        window.show_all()
        drain_events()
        before = window.get_allocated_width()
        with mock.patch.object(widget, "_choose_import", return_value=str(source)):
            widget._on_import()
        loop = GLib.MainLoop()
        GLib.timeout_add(100, loop.quit)
        loop.run()
        after = window.get_allocated_width()
        expected = f'Imported {manifest["name"]}. It is available but not enabled.'
        assert widget.status.get_text() == expected
        assert widget.status.get_accessible().get_text(0, -1) == expected
        assert [row.calendar_id for row in widget.listbox.get_children()].count(manifest["id"]) == 1
        assert settings.get_value("calendar-plugins-revision") == 1
        # T1179: the explicit Enable calendar action, through a real button
        assert widget.enable_button.get_visible()
        widget.enable_button.clicked()
        drain_events()
        assert manifest["id"] in settings.get_value("calendar-plugins")
        assert not widget.enable_button.get_visible()
        row = next(row for row in widget.listbox.get_children() if row.calendar_id == manifest["id"])
        assert row.checkbox.get_active() and row.summary.get_text().startswith("Enabled · civic")
        return {"font": font, "before": before, "after": after,
                "minimum": window.get_preferred_width().minimum_width}
    finally:
        window.destroy()
        data.remove_plugin(manifest["id"])
        gtk_settings.set_property("gtk-font-name", previous_font)


def check_import_status_widths(directory, schema):
    from gi.repository import Gdk
    display_width = Gdk.Display.get_default().get_monitor(0).get_geometry().width
    assert display_width == 1366, display_width
    widths = [check_import_status_width(directory, schema, font) for font in ("Sans 10", "Sans 14")]
    print(json.dumps({"T1160": widths, "displayWidth": display_width}), flush=True)
    assert all(result["after"] <= 960 and result["minimum"] <= 960 for result in widths), widths
    return len(widths)


def widget_type_names(parent):
    from gi.repository import GObject
    names = set()
    for child in GObject.type_children(parent):
        names.add(child.name)
        names.update(widget_type_names(child))
    return names


def country_dialog_cycle(widget):
    from gi.repository import Gtk
    dialog = Gtk.Dialog()
    try:
        fields = widget._dialog_fields(dialog, None)
        assert [field.get_widget_value() for field in fields] == [True, None, "global"]
        enabled, country, region = fields
        enabled.content_widget.set_active(False)
        country.content_widget.set_active_iter(country.option_map["usa"])
        assert region.get_widget_value() == "global"
        region.set_widget_value("ma")
        assert region.content_widget.get_accessible().get_name() == "Massachusetts"
        country.set_widget_value("aus")
        assert region.get_widget_value() == "global" and "ma" not in region.option_map
        region.content_widget.emit("move-active", Gtk.ScrollType.STEP_DOWN)
        assert region.get_widget_value() == "act", "T1168: keyboard selection did not choose named region"
        assert region.content_widget.get_accessible().get_name() == "Australian Capital Territory"
        country.set_widget_value("irl")
        assert region.get_widget_value() == "global" and set(region.option_map) == {"global"}
        country.set_widget_value("ita")
        assert "li-ge" in region.option_map, "T1184: Italy offers its OpenHolidays subdivisions"
        country.set_widget_value("usa")
        assert "act" not in region.option_map
        region.set_widget_value("ma")
        assert widget._dialog_candidate(fields, None) == (
            {"enabled": False, "country": "usa", "region": "ma"}, "")
    finally:
        dialog.destroy()
        drain_events()


def check_country_region_cells(widget):
    column = widget.content_widget.get_column(2)
    renderer = column.get_cells()[0]
    cases = (("usa", "ma", "Massachusetts"), ("ita", "global", "Nationwide only"))
    try:
        for country, region, label in cases:
            row = widget.model.append([False, country, region])
            column.cell_set_cell_data(widget.model, row, False, False)
            assert renderer.get_property("text") == label
    finally:
        widget.model.clear()


def check_country_dialog_failure(widget):
    from gi.repository import Gtk
    before = set(Gtk.Window.list_toplevels())
    with mock.patch.object(widget, "_dialog_fields", side_effect=RuntimeError("T1199 field failure")):
        try:
            widget.open_add_edit_dialog()
        except RuntimeError as error:
            assert str(error) == "T1199 field failure"
        else:
            raise AssertionError("T1199: injected construction failure was not raised")
    assert set(Gtk.Window.list_toplevels()) == before, "T1199: failed dialog remains alive"


def check_country_remove_undo(schema):
    # T1185: a real TreeView selection and ListStore, as Cinnamon's List removes
    from gi.repository import Gtk
    from chronos_settings_widgets_calendars import AdditionalCountryList
    key = "extra-country-calendars"
    rows = [{"enabled": True, "country": "bra", "region": "global"},
            {"enabled": True, "country": "prt", "region": "li-li"},
            {"enabled": False, "country": "usa", "region": "ma"}]
    settings = MemorySettings(schema, key, rows)
    widget = AdditionalCountryList(schema[key], key, settings)
    window = Gtk.Window()
    try:
        window.add(widget)
        window.show_all()
        widget.content_widget.get_selection().select_path(Gtk.TreePath.new_from_indices([1]))
        widget.remove_button.grab_focus()
        widget.remove_item()
        assert settings.get_value(key) == [rows[0], rows[2]], "T1185: removal saves at once"
        assert widget.undo_bar.get_visible() and widget.undo_button.get_visible()
        assert widget.undo_label.get_text() == "Removed Portugal, Lisboa (municipality, Lisboa)"
        assert window.get_focus() is widget.undo_button, "T1289: focus moves to Undo after Remove"
        assert widget.undo_button.get_accessible().get_description() == widget.undo_label.get_text(), \
            "T1289: Undo announces what was removed"
        widget.undo_button.clicked()
        assert settings.get_value(key) == rows, "T1185: undo restores the row in its place"
        assert not widget.undo_bar.get_visible()
        _model, restored = widget.content_widget.get_selection().get_selected()
        assert window.get_focus() is widget.content_widget, "T1289: focus returns to the list"
        assert restored is not None and widget.model.get_path(restored).get_indices() == [1]
    finally:
        window.destroy()
    return 9


def check_country_dialog_wrapping(schema):
    # T1290: the dialog's region combo wraps the long OpenHolidays labels as the page does
    from gi.repository import Gtk
    from chronos_settings_widgets_calendars import AdditionalCountryList
    from chronos_settings_widgets_common import OptionLabelComboBox
    key = "extra-country-calendars"
    widget = AdditionalCountryList(schema[key], key, MemorySettings(schema, key, []))
    page = OptionLabelComboBox(schema["region_prt"], "region_prt", MemorySettings(schema, "region_prt", "global"))
    dialog, window = Gtk.Dialog(), Gtk.Window()
    try:
        window.add(page)
        _enabled, country, region = widget._dialog_fields(dialog, None)
        country.set_widget_value("prt")
        dialog.show_all()
        window.show_all()
        dialog_width = region.content_widget.get_preferred_width()[1]
        page_width = page.content_widget.get_preferred_width()[1]
        assert dialog_width <= page_width, f"T1290: dialog region combo {dialog_width}px, page {page_width}px"
    finally:
        dialog.destroy()
        window.destroy()
        widget.destroy()
    return 1


def deliver_key(widget, keyval):
    # through Gtk.main_do_event to the focused widget, as a real press arrives;
    # emitting key-press-event on the combo never moves it, fixed or not
    from gi.repository import Gdk, Gtk
    display = Gdk.Display.get_default()
    found, keys = Gdk.Keymap.get_for_display(display).get_entries_for_keyval(keyval)
    for kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
        event = Gdk.Event.new(kind)
        event.key.window = widget.get_toplevel().get_window()
        event.key.keyval = keyval
        event.key.hardware_keycode = keys[0].keycode if found else 0
        event.key.set_device(display.get_default_seat().get_keyboard())
        Gtk.main_do_event(event)


def region_scroll_event(combo, direction=None):
    from gi.repository import Gdk
    event = Gdk.Event.new(Gdk.EventType.SCROLL)
    event.scroll.direction = Gdk.ScrollDirection.DOWN if direction is None else direction
    event.scroll.window = combo.get_window()
    event.scroll.set_device(Gdk.Display.get_default().get_default_seat().get_pointer())
    return combo.emit("scroll-event", event)


CYCLING_KEYS = ("Down", "End", "Page_Down", "Up", "Home", "KP_Down", "KP_End", "KP_Page_Down",
                "KP_Up", "KP_Home", "KP_Page_Up", "Page_Up")


def check_country_cycling(schema):
    # T1347: the country field is a closed list behind an entry; arrow keys and
    # the wheel stepped it and saved each country they passed
    from gi.repository import Gdk, Gtk
    from chronos_settings_widgets_holidays import CountryComboBox
    settings = MemorySettings(schema, "country", "ita")
    widget = CountryComboBox(schema["country"], "country", settings)
    window = Gtk.Window()
    try:
        window.add(widget)
        window.show_all()
        for name in CYCLING_KEYS:
            widget.entry.grab_focus()
            deliver_key(widget.entry, Gdk.keyval_from_name(name))
        for direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.UP):
            region_scroll_event(widget.content_widget, direction)
        assert settings.writes == [], f"T1347: cycling the country field saved {settings.writes[:3]}"
        widget.content_widget.set_active_iter(widget.option_map["prt"])
        assert settings.get_value("country") == "prt", "T1347: an explicit choice still saves"
    finally:
        window.destroy()
    return 2


def check_region_cycling(schema):
    # T1321/T1329: a closed region dropdown saves only a region the user chose
    from gi.repository import Gdk, Gtk
    from chronos_settings_widgets_common import OptionLabelComboBox
    # T1351: mid-list, where the upward keys would move it as well
    settings = MemorySettings(schema, "region_prt", "li-li")
    widget = OptionLabelComboBox(schema["region_prt"], "region_prt", settings)
    control = Gtk.ComboBoxText()
    for index in range(8):
        control.append_text(f"row {index}")
    control.set_active(3)
    windows = [Gtk.Window(), Gtk.Window()]
    try:
        windows[0].add(widget)
        windows[1].add(control)
        for window in windows:
            window.show_all()
        moved = []
        for name in CYCLING_KEYS:
            control.set_active(3)
            control.grab_focus()
            before = control.get_active()
            deliver_key(control, Gdk.keyval_from_name(name))
            moved.append(control.get_active() != before)
            widget.content_widget.grab_focus()
            deliver_key(widget.content_widget, Gdk.keyval_from_name(name))
            assert settings.get_value("region_prt") == "li-li", f"T1351: {name} moved the region list"
        assert all(moved), f"T1329: the delivery itself moves a plain combo {moved}"
        for direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.UP):
            region_scroll_event(widget.content_widget, direction)
        assert settings.writes == [], f"T1329: cycling a closed region list saved {settings.writes[:3]}"
        widget.content_widget.set_active_iter(widget.option_map["sa-ab"])
        assert settings.get_value("region_prt") == "sa-ab", "T1321: an explicit choice still saves"
    finally:
        for window in windows:
            window.destroy()
    return 3


def check_country_dialog_types(schema):
    # T1156: GTypes survive destruction; repeat actual native field construction
    # after lazy GTK initialization has completed, with no real settings writes.
    from xapp.SettingsWidgets import SettingsWidget
    from gi.repository import Gtk
    from chronos_settings_widgets_calendars import AdditionalCountryList
    key = "extra-country-calendars"
    settings = MemorySettings(schema, key, [])
    widget = AdditionalCountryList(schema[key], key, settings)
    window = None
    try:
        window = Gtk.Window()
        window.add(widget)
        country_dialog_cycle(widget)
        baseline = widget_type_names(SettingsWidget.__gtype__)
        for _index in range(20):
            country_dialog_cycle(widget)
        assert widget_type_names(SettingsWidget.__gtype__) == baseline, "T1156: native widget types grew"
        assert settings.get_value(key) == [] and settings.writes == []
        check_country_region_cells(widget)
        check_country_dialog_failure(widget)
    finally:
        widget.destroy()
        if window is not None:
            window.destroy()
    return 23


def record_callback_errors():
    # PyGObject reports an exception raised in a GTK callback through
    # sys.excepthook and carries on, so a broken handler used to pass (T1329)
    errors = []
    previous = sys.excepthook

    def record(kind, value, trace):
        errors.append("".join(traceback.format_exception(kind, value, trace)))
        previous(kind, value, trace)

    sys.excepthook = record
    return errors, previous


def run_isolated(directory):
    verify_isolation(directory)
    callback_errors, previous_hook = record_callback_errors()
    try:
        return run_checks(directory, callback_errors)
    finally:
        sys.excepthook = previous_hook


def run_checks(directory, callback_errors):
    weather, country, clocks = load_widgets()
    schema = json.loads((APPLET / "6.0/settings-schema.json").read_text())
    fixture = json.loads((ROOT / "test/fixtures/settings_unicode_cases.json").read_text())
    check_inline_layout(weather, schema, "weather-location", "Genoa")
    report_progress(directory, "check_inline_layout")
    check_inline_layout(country, schema, "country", "ita")
    report_progress(directory, "check_inline_layout")
    check_weather_suggestion(weather, schema)
    report_progress(directory, "check_weather_suggestion")
    check_weather_status_bounds(weather, schema)
    report_progress(directory, "check_weather_status_bounds")
    check_weather_runtime_status(weather, schema)
    report_progress(directory, "check_weather_runtime_status")
    checks = 5
    for case in fixture["text"]:
        check_weather(weather, schema, case)
        checks += 1
        if not case["valid"]:
            check_country(country, schema, case)
            checks += 1
        report_progress(directory, "unicode case")
    check_clocks(clocks, schema, fixture)
    report_progress(directory, "check_clocks")
    check_clock_timezones(clocks, schema)
    report_progress(directory, "check_clock_timezones")
    check_clock_entry_failure()
    report_progress(directory, "check_clock_entry_failure")
    check_clock_completion_close()
    report_progress(directory, "check_clock_completion_close")
    check_clock_field_failure(clocks, schema)
    report_progress(directory, "check_clock_field_failure")
    checks += 3
    checks += check_clock_lifetime(clocks, schema)
    report_progress(directory, "check_clock_lifetime")
    checks += check_clock_editor(clocks, schema)
    report_progress(directory, "check_clock_editor")
    checks += check_clock_preview_formats()
    report_progress(directory, "check_clock_preview_formats")
    for case in fixture["weatherNul"]:
        check_weather(weather, schema, case)
        checks += 1
        report_progress(directory, "weather NUL case")
    teardown = json.loads((ROOT / "test/fixtures/settings_teardown_cases.json").read_text())
    for key, widget in (("weather-location", weather), ("country", country)):
        for case in teardown[key]:
            check_teardown(widget, schema, key, case)
            checks += 1
            report_progress(directory, "teardown case")
    checks += check_plugin_filenames(directory, schema)
    report_progress(directory, "check_plugin_filenames")
    checks += check_import_lifetime(schema)
    report_progress(directory, "check_import_lifetime")
    checks += check_option_lifetime(schema, "weather-units")
    report_progress(directory, "check_option_lifetime")
    checks += check_option_lifetime(schema, "region_usa")
    report_progress(directory, "check_option_lifetime")
    checks += check_import_status_widths(directory, schema)
    report_progress(directory, "check_import_status_widths")
    checks += check_country_dialog_types(schema)
    report_progress(directory, "check_country_dialog_types")
    checks += check_country_remove_undo(schema)
    report_progress(directory, "check_country_remove_undo")
    checks += check_country_dialog_wrapping(schema)
    report_progress(directory, "check_country_dialog_wrapping")
    checks += check_country_cycling(schema)
    report_progress(directory, "check_country_cycling")
    checks += check_region_cycling(schema)
    report_progress(directory, "check_region_cycling")
    if callback_errors:
        print(json.dumps({"checks": checks + 2, "failures": callback_errors}), flush=True)
        return 1
    print(json.dumps({"checks": checks + 2, "failures": []}), flush=True)
    return 0


def main():
    missing = [name for name in ("dbus-run-session", "xvfb-run") if shutil.which(name) is None]
    if missing:
        print("Missing native-check tools: " + ", ".join(missing), file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="chronos-native-settings-") as temporary:
        directory = Path(temporary)
        environment = private_environment(directory)
        environment.update(G_DEBUG="fatal-criticals", TZ="Antarctica/Troll", LC_ALL="C.UTF-8",
                           GVFS_REMOTE_VOLUME_MONITOR_IGNORE="1")
        try:
            status = run_session(directory, environment, Path(__file__).resolve())
        except SessionStalled as error:
            print(error, file=sys.stderr)
            status = 1
        except KeyboardInterrupt:
            status = 1
        finally:
            release_mounts(directory)
        diagnostic = (directory / "session.log").read_text(errors="replace")
        if diagnostic:
            print(diagnostic[-8000:], file=sys.stderr)
        return int(bool(status or diagnostic))


if __name__ == "__main__":
    raise SystemExit(main())
