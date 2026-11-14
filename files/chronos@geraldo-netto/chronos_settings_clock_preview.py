# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""A dialog-local preview borrows settings and owns native subscriptions."""

from gi.repository import GLib

from chronos_format_native import NativeWorldClockRenderer
from chronos_settings_i18n import _


class ClockTimePreview:
    def __init__(self, dialog, label, settings):
        from gi.repository import Gio
        self.closed = False
        self.label = label
        self.settings = settings
        self.renderer = None
        self.desktop = None
        self._tick_id = 0
        self._desktop_handler = 0
        self._text = None
        self._zone_error = False
        dialog.connect("destroy", self.close)
        try:
            self.renderer = NativeWorldClockRenderer()
            self.desktop = Gio.Settings.new("org.cinnamon.desktop.interface")
            self._desktop_handler = self.desktop.connect("changed::clock-use-24h", self._formats_changed)
            settings.listen("clock-formats", self._formats_changed)
            self._formats_changed()
            if not self.closed:
                self._tick_id = GLib.timeout_add_seconds(1, self._tick)
        except BaseException:
            self.close()
            raise

    def _formats_changed(self, *_args):
        if self.closed:
            return
        value = self.settings.get_value("clock-formats")
        text = value.get("panel") if isinstance(value, dict) else None
        self.renderer.configure(text, self._use_24h())
        self._render()

    def _use_24h(self):
        if self.desktop.get_property("settings-schema").has_key("clock-use-24h"):
            return self.desktop.get_boolean("clock-use-24h")
        return True

    def select_timezone(self, identifier):
        if self.closed:
            return
        try:
            self.renderer.select_zone(identifier)
        except (ValueError, TypeError, RuntimeError, GLib.Error):
            self._zone_error = True
        else:
            self._zone_error = False
        self._render()

    def _render(self):
        if self.closed:
            return
        if self._zone_error:
            self._show(_("Preview unavailable"))
            return
        try:
            stamp = self.renderer.render()
            text = _("Current time: %s") % (stamp or "—")
        except (ValueError, TypeError, RuntimeError, GLib.Error):
            text = _("Preview unavailable")
        self._show(text)

    def _show(self, text):
        if not self.closed and text != self._text:
            self._text = text
            self.label.set_text(text)

    def _tick(self):
        if not self.closed and self.label.get_mapped():
            self._render()
        return not self.closed

    def close(self, *_args):
        self.closed = True
        listeners = self.settings.listeners.get("clock-formats", [])
        if self._formats_changed in listeners:
            listeners.remove(self._formats_changed)
        tick, self._tick_id = self._tick_id, 0
        if tick:
            GLib.source_remove(tick)
        self._close_native()
        self.label = None

    def _close_native(self):
        handler, self._desktop_handler = self._desktop_handler, 0
        desktop, self.desktop = self.desktop, None
        renderer, self.renderer = self.renderer, None
        if handler:
            desktop.disconnect(handler)
        if renderer is not None:
            renderer.close()
        if desktop is not None:
            desktop.run_dispose()
