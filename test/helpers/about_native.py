"""T1189: inspect actual About allocations inside the test's private X server."""

import importlib.util
import json
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk


ROOT = Path(__file__).resolve().parents[2]


def load_about():
    path = ROOT / "files/chronos@geraldo-netto/6.0/settings_about.py"
    spec = importlib.util.spec_from_file_location("chronos_native_about", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def descendants(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        for child in widget.get_children():
            yield from descendants(child)


def snapshot(window, dpi):
    monitor = window.get_display().get_monitor_at_window(window.get_window())
    area = monitor.get_workarea()
    widgets = list(descendants(window))
    return {
        "dpi": dpi,
        "window": list(window.get_size()),
        "workarea": [area.width, area.height],
        "resizable": window.get_resizable(),
        "links": [widget.get_uri() for widget in widgets
                  if isinstance(widget, Gtk.LinkButton)],
        "labels": [widget.get_text() for widget in widgets
                   if isinstance(widget, Gtk.Label) and widget.get_visible()],
    }


def inspect_size(module, dpi):
    Gtk.Settings.get_default().set_property("gtk-xft-dpi", dpi * 1024)
    window = module.AboutWindow()
    results = []
    failures = []

    def capture():
        try:
            results.append(snapshot(window, dpi))
        except Exception as failure:  # propagate native callback failure to parent
            failures.append(str(failure))
        finally:
            window.destroy()
        return False

    window.show_all()
    GLib.timeout_add(50, capture)
    Gtk.main()
    assert not failures, failures
    return results[0]


def main():
    module = load_about()
    for dpi in (96, 144, 192):
        result = inspect_size(module, dpi)
        print(json.dumps(result), flush=True)
        assert result["window"][0] <= result["workarea"][0], result
        assert not result["resizable"], result
        assert "https://open-meteo.com/" in result["links"], result
        assert any("coordinates" in text for text in result["labels"]), result
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
