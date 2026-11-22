"""T1176: construct Chronos pages through Cinnamon's real GTK page builder."""

import importlib.util
import json
import os
from pathlib import Path
import sys
from unittest import mock
from format_editor_native import inspect_editor

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk


ROOT = Path(__file__).resolve().parents[2]
APPLET = ROOT / "files/chronos@geraldo-netto"


def load_builder():
    directory = Path("/usr/share/cinnamon/cinnamon-settings")
    sys.path[:0] = [str(directory), str(directory / "bin")]
    spec = importlib.util.spec_from_file_location("native_xlet_settings", directory / "xlet-settings.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    import KeybindingTable
    KeybindingTable.SETTINGS_DIR = Path(os.environ["XDG_CONFIG_HOME"]) / "cinnamon/spices"
    return module


def startup_rows():
    return {
        "country": (None, ""),
        "region_deu": (" BY ", "by"),
        "worldclocks": ([{"label": " Tokyo ", "timezone": " Asia/Tokyo "}],
                        [{"label": "Tokyo", "timezone": "Asia/Tokyo"}]),
        "extra-country-calendars": ([{"country": "ita", "region": "", "enabled": True}],
                                    [{"country": "ita", "region": "global", "enabled": True}]),
    }


def settings_backend(module):
    schema = json.loads((APPLET / "6.0/settings-schema.json").read_text())
    for entry in schema.values():
        if isinstance(entry, dict) and "default" in entry:
            entry["value"] = entry["default"]
    path = Path(os.environ["XDG_CONFIG_HOME"]) / "cinnamon/spices/chronos@geraldo-netto/1.json"
    path.parent.mkdir(parents=True)
    if os.environ.get("CHRONOS_STARTUP_ROWS"):
        for key, (value, _expected) in startup_rows().items():
            schema[key]["value"] = value
    path.write_text(json.dumps(schema))
    module.Gio.Settings.new("org.cinnamon").set_strv("enabled-applets", [
        "panel1:right:0:chronos@geraldo-netto:1"])
    metadata = Path.home() / ".local/share/cinnamon/applets/chronos@geraldo-netto/metadata.json"
    metadata.parent.mkdir(parents=True)
    metadata.write_bytes((APPLET / "metadata.json").read_bytes())
    return module.JSONSettingsHandler(str(path), "chronos@geraldo-netto", "1"), schema


def construct(module, backend, schema):
    owner = module.MainWindow.__new__(module.MainWindow)
    owner.uuid = "chronos@geraldo-netto"
    owner.xlet_dir = str(APPLET)
    owner.custom_modules = {}
    owner.stack_switcher = Gtk.StackSwitcher()
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    content.pack_start(owner.stack_switcher, False, False, 0)
    info = {"settings": backend, "id": "1"}
    window = Gtk.Window(title="Chronos native settings test")
    window.set_default_size(1000, 700)
    window.add(content)
    try:
        owner.build_with_layout(schema, info, content, schema["layout"])
        owner.stack_switcher.set_stack(info["stack"])
    except BaseException:
        window.destroy()
        raise
    return window, owner, info["stack"]


def inspect_text_size(root):
    pending = [root]
    while pending:
        widget = pending.pop()
        if getattr(widget, "key", None) == "panel-text-size":
            scale = widget.content_widget
            assert scale.get_value() == 100
            assert scale.get_adjustment().get_lower() == 80
            assert scale.get_adjustment().get_upper() == 160
            assert scale.emit("format-value", 100) == "100%"
            assert scale.emit("format-value", 125) == "125%"
            return "100% theme default; 80%–160%"
        if hasattr(widget, "get_children"):
            pending.extend(widget.get_children())
    raise AssertionError("Native settings did not build panel text size")


WORK_AREA_WIDTH = 1024


def inspect_page_sizes(stack):
    """T1176: each page's minimum width and its height at the work-area width."""
    sizes = {}
    for page in stack.get_children():
        name = stack.child_get_property(page, "name")
        stack.set_visible_child_name(name)
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        sizes[name] = [page.get_preferred_width().minimum_width,
                       page.get_preferred_height_for_width(WORK_AREA_WIDTH).natural_height]
    return sizes


def inspect_pages(stack):
    names = []
    titles = []
    for page in stack.get_children():
        name = stack.child_get_property(page, "name")
        names.append(name)
        titles.append(stack.child_get_property(page, "title"))
        stack.set_visible_child_name(name)
        assert stack.get_visible_child() is page
    return {"pages": names, "titles": titles, "formats": inspect_editor(stack),
            "textSize": inspect_text_size(stack)}


def inspect_window(window, stack):
    results, failures = [], []
    pending = 0

    def capture():
        nonlocal pending
        pending = 0
        try:
            result = inspect_pages(stack)
            result["sizes"] = inspect_page_sizes(stack)
            results.append(result)
        except Exception as error:
            failures.append(str(error))
        finally:
            Gtk.main_quit()
        return False

    window.show_all()
    pending = GLib.timeout_add(50, capture)
    try:
        Gtk.main()
    finally:
        if pending:
            GLib.source_remove(pending)
    assert not failures, failures
    return results[0]


def main():
    # the text-size profile is applied before anything is built, as a user's
    # font setting is when cinnamon-settings starts
    if os.environ.get("CHRONOS_FONT"):
        Gtk.Settings.get_default().set_property("gtk-font-name", os.environ["CHRONOS_FONT"])
    module = load_builder()
    backend, schema = settings_backend(module)
    if os.environ.get("CHRONOS_STARTUP_ROWS"):
        backend.notify_callback = module.MainWindow.notify_dbus.__get__(object())
    window = None
    try:
        window, owner, stack = construct(module, backend, schema)
        if os.environ.get("CHRONOS_STARTUP_ROWS"):
            saved = json.loads(Path(backend.filepath).read_text())
            for key, (_initial, expected) in startup_rows().items():
                assert saved[key]["value"] == expected, (key, saved[key]["value"], expected)
                assert backend.get_value(key) == expected
            print(json.dumps({"built": len(stack.get_children())}))
            return 0
        result = inspect_window(window, stack)
        assert result["pages"] == schema["layout"]["pages"]
        print(json.dumps(result))
        owner.custom_modules.clear()
    finally:
        backend.pause_monitor()
        backend.file_monitor.cancel()
        if window:
            window.destroy()
        backend.listeners.clear()
        backend.bindings.clear()
    return 0


if __name__ == "__main__":
    # Cinnamon's keybinding inventory still reads Path.home instead of XDG.
    # Redirect that read inside this private child; never touch the user's tree.
    with mock.patch.object(Path, "home", return_value=Path(os.environ["XDG_DATA_HOME"]) / "home"):
        raise SystemExit(main())
