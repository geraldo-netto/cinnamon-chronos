#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""Native rendering and atomic-file adapters for the format editor."""

import json
import logging

from chronos_format_draft import validate_text
from chronos_clock_format import clock_stamp, select_format
from chronos_text import valid_native_text
from chronos_settings_i18n import _


LOGGER = logging.getLogger("chronos@geraldo-netto.formats")
MAX_SETTINGS_BYTES = 4 * 1024 * 1024


class NativeFormatRenderer:
    def __init__(self):
        import gi
        gi.require_version("CinnamonDesktop", "3.0")
        from gi.repository import CinnamonDesktop, GLib
        self.clock = CinnamonDesktop.WallClock()
        self.now = GLib.DateTime.new_now_local

    def render(self, _field, text):
        try:
            stamp = self.clock.get_clock_for_format(text)
            validate_text(stamp)
            validate_text(self.now().format(text))
        except Exception as error:
            raise ValueError(_("This format cannot be rendered by the panel and world clocks.")) from error
        return stamp

    def close(self):
        if self.clock is not None:
            self.clock.run_dispose()
            self.clock = None


class NativeWorldClockRenderer:
    """One dialog owns this native clock and at most one selected timezone."""

    def __init__(self):
        import gi
        gi.require_version("CinnamonDesktop", "3.0")
        from gi.repository import CinnamonDesktop, GLib
        self.now = GLib.DateTime.new_now_utc
        self.make_zone = GLib.TimeZone.new_identifier
        self.zone = None
        self.zone_id = None
        self.format = "%H:%M"
        self.clock = CinnamonDesktop.WallClock()

    def configure(self, text, use_24h):
        if self.clock is not None:
            self.format = select_format(text, use_24h, self.clock.set_format_string)

    def select_zone(self, identifier):
        if self.clock is None or identifier == self.zone_id:
            return
        self.zone, self.zone_id = None, None
        if identifier is None:
            return
        if not valid_native_text(identifier) or len(identifier) > 256:
            raise ValueError("Invalid timezone")
        zone = self.make_zone(identifier)
        if zone is None:
            raise ValueError("Invalid timezone")
        self.zone, self.zone_id = zone, identifier

    def render(self):
        if self.clock is None or self.zone is None:
            return ""
        return clock_stamp(self.now().to_timezone(self.zone).format(self.format))

    def close(self):
        clock, self.clock = self.clock, None
        self.zone, self.zone_id = None, None
        if clock is not None:
            clock.run_dispose()


class NativeSettingsFile:
    def __init__(self, path):
        from gi.repository import Gio
        self.file = Gio.File.new_for_path(path)
        self.flags = Gio.FileCreateFlags.NONE

    def read(self):
        stream = self.file.read(None)
        try:
            info = stream.query_info("etag::value", None)
            data = self._read_data(stream)
        finally:
            stream.close(None)
        if len(data) > MAX_SETTINGS_BYTES:
            raise ValueError(_("The settings file exceeds the safe size limit."))
        document = json.loads(data)
        if not isinstance(document, dict):
            raise ValueError(_("The settings file is not a settings document."))
        return document, info.get_etag()

    def _read_data(self, stream):
        data = bytearray()
        while len(data) <= MAX_SETTINGS_BYTES:
            chunk = stream.read_bytes(min(65536, MAX_SETTINGS_BYTES + 1 - len(data)), None).get_data()
            if not chunk:
                break
            data.extend(chunk)
        return data

    def replace(self, document, etag):
        data = json.dumps(document, ensure_ascii=False, indent=4).encode("utf-8")
        if len(data) > MAX_SETTINGS_BYTES:
            raise ValueError(_("The settings file exceeds the safe size limit."))
        success, _new_etag = self.file.replace_contents(data, etag, False, self.flags, None)
        if not success:
            raise OSError(_("Could not save the formats."))


class FormatSettingsStore:
    """One editor borrows the native backend; it never owns its monitor."""

    def __init__(self, backend, key, file):
        self.backend = backend
        self.key = key
        self.file = file
        self.notification_pending = False

    def read(self):
        document, _etag = self.file.read()
        return document[self.key]["value"]

    def save(self, value, expected):
        document, etag = self.file.read()
        if document[self.key]["value"] != expected:
            raise ValueError(_("Formats changed in another window. Reload saved formats before saving."))
        document[self.key]["value"] = value
        self.file.replace(document, etag)
        return self._publish(document)

    def _publish(self, document):
        previous = self.backend.settings
        self.backend.settings = document
        self.notification_pending = True
        try:
            self._publish_changes(previous, document)
            return self.notify()
        except Exception:
            LOGGER.exception("Formats saved; settings controls could not refresh")
            return _("Saved; close and reopen settings to refresh the controls.")

    def _publish_changes(self, previous, document):
        for key, entry in document.items():
            if isinstance(entry, dict) and "value" in entry and entry != previous.get(key):
                self.backend.do_key_update(key)

    def notify(self):
        try:
            if self.backend.notify_callback:
                self.backend.notify_callback(self.backend, self.key, self.backend.get_value(self.key))
        except Exception:
            self.notification_pending = True
            LOGGER.exception("Formats saved; applet notification failed")
            return _("Saved; applet refresh pending. Try Refresh applet.")
        self.notification_pending = False
        return ""
