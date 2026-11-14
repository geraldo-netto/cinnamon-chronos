"""T1171 native formatter, GTK editing and private-file persistence checks."""

from copy import deepcopy
from pathlib import Path
from unittest import mock
import json
import string

from gi.repository import GLib, Gtk


def find_editor(root):
    pending = [root]
    while pending:
        widget = pending.pop()
        if type(widget).__name__ == "FormatEditor":
            return widget
        if hasattr(widget, "get_children"):
            pending.extend(widget.get_children())
    raise AssertionError("Native settings did not build FormatEditor")


def check_invalid(editor):
    before = Path(editor.settings.filepath).read_bytes()
    preview = editor.previews["panel"].get_text()
    assert preview and editor.previews["tooltip"].get_text()
    editor.entries["panel"].set_text("%Q")
    editor.entries["tooltip"].set_text("Tooltip %A %H:%M")
    assert not editor.save_button.get_sensitive()
    assert editor.previews["panel"].get_text() == preview
    assert "last valid preview" in editor.errors["panel"].get_text()
    assert editor.previews["tooltip"].get_text().startswith("Tooltip ")
    editor._save(None)
    assert Path(editor.settings.filepath).read_bytes() == before
    assert "not saved" in editor.status.get_text()


def check_retry(editor):
    before = Path(editor.settings.filepath).read_bytes()
    baseline = deepcopy(editor.draft.baseline)
    editor.entries["panel"].set_text("%a %d %b %H:%M")
    assert editor.save_button.get_sensitive()
    with mock.patch.object(editor.store.file, "replace", side_effect=OSError("disk full")):
        editor._save(None)
    assert Path(editor.settings.filepath).read_bytes() == before
    assert editor.draft.baseline == baseline
    editor._save(None)
    assert not editor.draft.dirty
    assert editor.store.read() == editor.draft.fields
    assert editor.settings.get_value(editor.key) == editor.draft.fields


def check_external(editor):
    editor.entries["panel"].set_text("unsaved %H:%M")
    value = {"panel": "%Y-%m-%d", "tooltip": "%H:%M"}
    editor.settings.set_value(editor.key, value)
    assert editor.entries["panel"].get_text() == "unsaved %H:%M"
    editor._save(None)
    assert "another window" in editor.status.get_text()
    editor._reload(None)
    assert editor.entries["panel"].get_text() == value["panel"]
    assert not editor.draft.dirty


def check_native_formats(editor):
    for text in ("%a %d", "%_d", "%-d", "%:z", "%O_d", "%E_d", "%EOd", "%%", "literal", "🌙 %H:%M"):
        editor.entries["panel"].set_text(text)
        assert not editor.draft.errors["panel"], (text, editor.draft.errors)
    for text in ("%Q", "%", "", "%n", "%t"):
        editor.entries["panel"].set_text(text)
        assert editor.draft.errors["panel"], text
    editor._reload(None)


def check_reference_inventory(editor):
    from chronos_format_reference import reference_rows
    available = set()
    for letter in string.ascii_letters + "%":
        try:
            editor.renderer.render("panel", "x %" + letter)
        except ValueError:
            continue
        available.add("%" + letter)
    reference = {row.token for row in reference_rows(editor.renderer.render)
                 if len(row.token) == 2 and row.available}
    assert reference == available, (reference, available)


def select_year(editor):
    help_view = editor._help
    help_view.search.set_text("%Y")
    help_view._filter()
    assert len(help_view.model) == 1
    help_view.tree.get_selection().select_path(Gtk.TreePath.new_from_indices([0]))
    assert help_view.dialog.get_widget_for_response(Gtk.ResponseType.OK).get_sensitive()
    help_view.dialog.response(Gtk.ResponseType.OK)


def cancel_unavailable(editor):
    help_view = editor._help
    help_view.search.set_text("%n")
    help_view._filter()
    help_view.tree.get_selection().select_path(Gtk.TreePath.new_from_indices([0]))
    assert not help_view.dialog.get_widget_for_response(Gtk.ResponseType.OK).get_sensitive()
    help_view.dialog.response(Gtk.ResponseType.CANCEL)


def run_help_action(editor, action):
    failures = []
    pending = [True]

    def interact():
        pending[0] = False
        try:
            action(editor)
        except Exception as error:
            failures.append(str(error))
            editor._help.dialog.response(Gtk.ResponseType.CANCEL)
        return False

    source = GLib.idle_add(interact)
    try:
        editor._open_help(None)
    finally:
        if pending[0]:
            GLib.source_remove(source)
    assert not failures, failures
    assert not pending[0], editor.status.get_text()


def check_help(editor):
    check_reference_inventory(editor)
    entry = editor.entries["tooltip"]
    entry.set_text("%A 🌙 %H:%M")
    entry.grab_focus_without_selecting()
    entry.select_region(0, 2)
    editor._focus_field(entry, None, "tooltip")
    before = Path(editor.settings.filepath).read_bytes()
    run_help_action(editor, select_year)
    assert entry.get_text() == "%Y 🌙 %H:%M"
    assert entry.get_position() == 2
    assert editor.get_toplevel().get_focus() is entry
    assert editor.draft.fields["tooltip"] == entry.get_text()
    assert Path(editor.settings.filepath).read_bytes() == before
    entry.select_region(0, 2)
    run_help_action(editor, cancel_unavailable)
    assert entry.get_selection_bounds() == (0, 2)
    assert editor._help is None


def inspect_editor(stack):
    stack.set_visible_child_name("appearance")
    editor = find_editor(stack)
    check_invalid(editor)
    check_retry(editor)
    check_external(editor)
    check_native_formats(editor)
    check_help(editor)
    assert editor._tick_id > 0
    editor.destroy()
    assert editor._closed and editor._tick_id == 0
    assert editor.renderer.clock is None
    assert editor._listener not in editor.settings.listeners[editor.key]
    check_saved_format_inputs(editor.settings, editor.key)
    return ["independent-preview", "invalid-save", "write-retry", "external-conflict", "native-formats",
            "format-reference", "help-insertion-focus", "teardown", "saved-format-boundaries"]


def write_saved_format(settings, key, value):
    # Simulate an externally edited JSON file; Cinnamon's own writer refuses
    # lone surrogates before they reach the settings reader or the widget.
    document = deepcopy(settings.settings)
    document[key]["value"] = value
    Path(settings.filepath).write_text(json.dumps(document), encoding="utf-8")
    settings.check_settings()


def load_saved_format_case(editor, value, route):
    if route == "external":
        write_saved_format(editor.settings, editor.key, value)
    elif route == "reload":
        editor.entries["panel"].set_text("unsaved")
        write_saved_format(editor.settings, editor.key, value)
        editor._reload(None)


def check_rejected_saved_format(editor, field, value):
    before = Path(editor.settings.filepath).read_bytes()
    assert editor.entries[field].get_text() == ""
    assert editor.draft.fields[field] == value[field]
    assert editor.draft.baseline == value
    assert "replacement" in editor.errors[field].get_text()
    assert not editor.save_button.get_sensitive()
    editor._save(None)
    assert Path(editor.settings.filepath).read_bytes() == before
    editor.entries[field].set_text("Corrected %H:%M")
    editor._save(None)
    assert editor.settings.get_value(editor.key) == {**value, field: "Corrected %H:%M"}


def check_saved_format_case(settings, key, field, raw, route):
    from chronos_settings_widgets_formats import FormatEditor
    baseline = {"panel": "%H:%M", "tooltip": "%A"}
    value = {**baseline, field: raw}
    write_saved_format(settings, key, value if route == "initial" else baseline)
    editor = FormatEditor({}, key, settings)
    try:
        load_saved_format_case(editor, value, route)
        check_rejected_saved_format(editor, field, value)
    finally:
        editor.destroy()


def check_saved_format_inputs(settings, key):
    """T1246: startup, external reload and correction preserve rejected raw values."""
    cases = ("\ud800", "ok\0suffix", "x" * 257, "🌙" * 257, "line\nbreak", "a\u2028b")
    for field in ("panel", "tooltip"):
        for raw in cases:
            for route in ("initial", "external", "reload"):
                check_saved_format_case(settings, key, field, raw, route)
        for raw in ("x" * 256, "🌙" * 256):
            check_saved_format_boundary(settings, key, field, raw)


def check_saved_format_boundary(settings, key, field, raw):
    from chronos_settings_widgets_formats import FormatEditor
    value = {"panel": "%H:%M", "tooltip": "%A", field: raw}
    write_saved_format(settings, key, value)
    editor = FormatEditor({}, key, settings)
    try:
        assert editor.entries[field].get_text() == raw
        assert editor.draft.baseline == value
        assert not editor.errors[field].get_text()
    finally:
        editor.destroy()
