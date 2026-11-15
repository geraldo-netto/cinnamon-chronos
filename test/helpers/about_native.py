"""T1189: inspect actual About allocations inside the test's private X server."""

import importlib.util
import json
from pathlib import Path
from unittest import mock

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk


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


def settle_layout(window):
    loop = GLib.MainLoop()
    clock = window.get_frame_clock()
    paint = clock.connect("after-paint", lambda *_args: loop.quit())
    closed = 0
    try:
        closed = window.connect("destroy", lambda *_args: loop.quit())
        window.queue_resize()
        clock.request_phase(Gdk.FrameClockPhase.LAYOUT | Gdk.FrameClockPhase.AFTER_PAINT)
        loop.run()
        assert window.get_realized(), "About closed while waiting for layout"
    finally:
        if clock.handler_is_connected(paint):
            clock.disconnect(paint)
        if closed and window.handler_is_connected(closed):
            window.disconnect(closed)


def inspect_keyboard(window, links):
    visited = set()
    for _step in range(len(links) + 4):
        focus = window.get_focus()
        if isinstance(focus, Gtk.LinkButton):
            visited.add(focus)
        window.child_focus(Gtk.DirectionType.TAB_FORWARD)
    assert visited == set(links), (len(visited), len(links))
    return len(visited)


def inspect_link_targets(links):
    activated = []

    def record(link):
        activated.append(link.get_uri())
        return True

    handlers = []
    try:
        for link in links:
            handlers.append((link, link.connect("activate-link", record)))
            link.emit("activate-link")
    finally:
        for link, identity in handlers:
            link.disconnect(identity)
    assert activated == [link.get_uri() for link in links]
    return len(activated)


def inspect_reflow(window, dpi, links):
    if dpi != 96:
        return "large-text profile"
    target = links[2]
    target.grab_focus()
    settings = Gtk.Settings.get_default()
    original = settings.get_property("gtk-font-name")
    try:
        settings.set_property("gtk-font-name", "Sans 20")
        settle_layout(window)
        rows = {child.get_allocation().y for child in window.page.sources.get_children()}
        assert len(rows) == 2, (rows, tuple(window.get_size()), settings.get_property("gtk-font-name"), [child.get_allocated_width() for child in window.page.sources.get_children()])
        assert window.get_focus() is target
        return "focus preserved across two-column to one-column reflow"
    finally:
        settings.set_property("gtk-font-name", original)
        settle_layout(window)


def service_rows(widgets):
    """The link-over-description pairs: each service and its sentence."""
    for row in widgets:
        children = row.get_children() if isinstance(row, Gtk.Box) else []
        kinds = tuple(type(child) for child in children)
        if kinds == (Gtk.LinkButton, Gtk.Label):
            yield children[0].get_child(), children[1]


def text_span(window, widget):
    start = widget.translate_coordinates(window, 0, 0)[0]
    return start, start + widget.get_allocated_width()


def link_insets(window, widgets):
    """How far each service link's text starts from its description's text."""
    rtl = window.page.sources.get_direction() == Gtk.TextDirection.RTL
    insets = []
    for link_text, description in service_rows(widgets):
        link, text = text_span(window, link_text), text_span(window, description)
        insets.append(text[1] - link[1] if rtl else link[0] - text[0])
    return insets


def snapshot(window, dpi):
    monitor = window.get_display().get_monitor_at_window(window.get_window())
    area = monitor.get_workarea()
    widgets = list(descendants(window))
    links = [widget for widget in widgets if isinstance(widget, Gtk.LinkButton)]
    return {
        "dpi": dpi,
        "direction": window.page.sources.get_direction().value_nick,
        "window": list(window.get_size()),
        "workarea": [area.width, area.height],
        "resizable": window.get_resizable(),
        "initialFocus": type(window.get_focus()).__name__,
        "columns": [[child.get_allocation().x, child.get_allocation().y,
                     child.get_allocated_width(), child.get_allocated_height()]
                    for child in window.page.sources.get_children()],
        "creditsBelowSources": window.page.second_divider.get_allocation().y >=
            window.page.sources.get_allocation().y + window.page.sources.get_allocated_height(),
        "links": [widget.get_uri() for widget in links],
        "linkInsets": link_insets(window, widgets),
        "keyboardLinks": inspect_keyboard(window, links),
        "activatedLinks": inspect_link_targets(links),
        "reflow": inspect_reflow(window, dpi, links),
        "labels": [widget.get_text() for widget in widgets
                   if isinstance(widget, Gtk.Label) and widget.get_visible()],
    }


def inspect_size(module, dpi):
    Gtk.Settings.get_default().set_property("gtk-xft-dpi", dpi * 1024)
    window = module.AboutWindow()
    results = []
    failures = []
    pending = 0

    def capture():
        nonlocal pending
        pending = 0
        try:
            results.append(snapshot(window, dpi))
        except Exception as failure:  # propagate native callback failure to parent
            failures.append(str(failure))
        finally:
            window.destroy()
        return False

    try:
        window.show_all()
        pending = GLib.timeout_add(50, capture)
        Gtk.main()
    finally:
        if pending:
            GLib.source_remove(pending)
        window.destroy()
    assert not failures, failures
    return results[0]


def cancel_during_layout(window, _dpi):
    pending = 0

    def close():
        nonlocal pending
        pending = 0
        window.destroy()
        return False

    pending = GLib.idle_add(close, priority=GLib.PRIORITY_HIGH)
    try:
        settle_layout(window)
    finally:
        if pending:
            GLib.source_remove(pending)


def check_capture_failures(module):
    cases = ((RuntimeError("snapshot failed"), "snapshot failed"),
             (cancel_during_layout, "About closed while waiting for layout"))
    for failure, expected in cases:
        with mock.patch.dict(globals(), {"snapshot": mock.Mock(side_effect=failure)}):
            try:
                inspect_size(module, 96)
            except AssertionError as error:
                assert expected in str(error), error
            else:
                raise AssertionError("Native capture failure was not propagated")


def check_constructor_cancellation(module):
    before = set(Gtk.Window.list_toplevels())
    original = module.AboutWindow.connect

    def connect(window, signal, callback):
        identity = original(window, signal, callback)
        if signal == "destroy":
            raise KeyboardInterrupt("cancel after destroy hook")
        return identity

    with mock.patch.object(module.AboutWindow, "connect", connect):
        try:
            module.AboutWindow()
        except KeyboardInterrupt as error:
            assert str(error) == "cancel after destroy hook"
        else:
            raise AssertionError("Constructor cancellation was swallowed")
    assert set(Gtk.Window.list_toplevels()) == before


def expected_links(module):
    # project and licence, the services and their attributions, the calendar
    # references, the author and the two upstream projects
    services = module.WEATHER_SERVICES + module.HOLIDAY_SERVICES
    return (2 + len(services) + sum(1 for service in services if service[4])
            + len(module.CALENDAR_REFERENCES) + 3)


def main():
    # T1190: profiles are applied before About is built, as a session's are
    import os
    if os.environ.get("CHRONOS_DIRECTION") == "rtl":
        Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL)
    module = load_about()
    for dpi in (96, 144, 192):
        result = inspect_size(module, dpi)
        print(json.dumps(result), flush=True)
        assert result["window"][0] <= result["workarea"][0], result
        assert result["window"][1] <= result["workarea"][1], result
        assert result["creditsBelowSources"], result
        assert result["initialFocus"] == "LinkButton", result
        assert result["keyboardLinks"] == result["activatedLinks"] == expected_links(module), result
        assert not result["resizable"], result
        # a link's text lines up with the description under it
        assert result["linkInsets"] and set(result["linkInsets"]) == {0}, result["linkInsets"]
        assert "https://open-meteo.com/" in result["links"], result
        assert module._("Used only when weather is enabled. A place name and the session "
                        "language are sent to a geocoder about once a day, then its coordinates "
                        "are sent to a weather provider about every 30 minutes.") in result["labels"], result
    check_capture_failures(module)
    check_constructor_cancellation(module)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
