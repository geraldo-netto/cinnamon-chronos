"""T1171 native formatter, GTK editing and private-file persistence checks."""

from copy import deepcopy
from pathlib import Path
from unittest import mock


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


def inspect_editor(stack):
    editor = find_editor(stack)
    check_invalid(editor)
    check_retry(editor)
    check_external(editor)
    check_native_formats(editor)
    assert editor._tick_id > 0
    editor.destroy()
    assert editor._closed and editor._tick_id == 0
    assert editor.renderer.clock is None
    assert editor._listener not in editor.settings.listeners[editor.key]
    return ["independent-preview", "invalid-save", "write-retry", "external-conflict", "native-formats", "teardown"]
