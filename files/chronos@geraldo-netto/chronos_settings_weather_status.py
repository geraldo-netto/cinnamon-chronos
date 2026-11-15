#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""What the running applet resolved the saved weather location to.

The applet publishes its last settled answer to one small file in its cache
directory (6.0/weatherLocationStatus.js). This reads it, refuses anything
malformed, oversized or of another version, and watches it, so the Weather page
can show the runtime's place without ever geocoding a keystroke itself.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import stat
from typing import Callable, Optional

from chronos_text import sanitize_control_characters, valid_unicode

INSTANCE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
STATUS_VERSION = 1
MAX_STATUS_BYTES = 4096
MAX_STATUS_TEXT = 256


def _status_text(value) -> str:
    if not isinstance(value, str) or "\0" in value or not valid_unicode(value):
        return ""
    # the applet already sanitized it; the file is still another process's (T1332)
    text = " ".join(sanitize_control_characters(value).split())
    return text if len(text) <= MAX_STATUS_TEXT else ""


def _fresh_at(value) -> Optional[float]:
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    return value


def parse_location_status(raw: bytes) -> Optional[dict]:
    if len(raw) > MAX_STATUS_BYTES:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("version") != STATUS_VERSION:
        return None
    query = _status_text(data.get("query"))
    if not query:
        return None
    place = data.get("place") if isinstance(data.get("place"), dict) else {}
    name = _status_text(place.get("name"))
    return {"query": query, "place": name,
            "timezone": _status_text(place.get("timezone")) if name else "",
            "error": _status_text(data.get("error")),
            "fresh_at": _fresh_at(data.get("freshAt"))}


def settings_instance(settings) -> Optional[str]:
    """The applet instance a settings handler belongs to: its file is <instance>.json."""
    stem = Path(str(getattr(settings, "filepath", "") or "")).stem
    return stem if INSTANCE_ID.fullmatch(stem) else None


def status_path(instance: str) -> Path:
    """One status file per applet instance, named as 6.0/weatherLocationStatus.js names it."""
    from gi.repository import GLib
    return Path(GLib.get_user_cache_dir()) / "chronos@geraldo-netto" / f"weather-location-status-{instance}.json"


class LocationStatusFile:
    """The status file and its monitor; closing it stops every notification."""

    def __init__(self, path: Path):
        self.path = path
        self._monitor = None
        self._handler = 0
        self._callback: Optional[Callable[[], None]] = None

    # Read from GTK callbacks, so it must not block or be redirected: a FIFO
    # or a symlink planted at the path is refused, as the plugin reader does
    # (T1333).
    def read(self) -> Optional[dict]:
        try:
            descriptor = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            return None
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                return None
            with os.fdopen(descriptor, "rb", closefd=False) as status:
                raw = status.read(MAX_STATUS_BYTES + 1)
        except OSError:
            return None
        finally:
            os.close(descriptor)
        return parse_location_status(raw)

    def watch(self, callback: Callable[[], None]) -> bool:
        from gi.repository import Gio, GLib
        try:
            monitor = Gio.File.new_for_path(str(self.path)).monitor_file(Gio.FileMonitorFlags.NONE, None)
        except GLib.Error:
            return False
        self._callback = callback
        self._monitor = monitor
        self._handler = monitor.connect("changed", self._changed)
        return True

    def _changed(self, *_args):
        if self._callback is not None:
            self._callback()

    def close(self):
        monitor, self._monitor = self._monitor, None
        self._callback = None
        if monitor is not None:
            monitor.disconnect(self._handler)
            monitor.cancel()
