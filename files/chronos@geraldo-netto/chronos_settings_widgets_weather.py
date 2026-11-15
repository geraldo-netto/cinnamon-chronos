#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""The weather-location settings widget and its city suggestions.

One feature per module: the holiday country combo and the world-clock stack are
siblings. chronos_settings_widgets_common owns their completion matcher and
shared timezone resolver; chronos_settings_i18n owns the translation binding.
"""

from __future__ import annotations

import time
from JsonSettingsWidgets import JSONSettingsBackend
from xapp.SettingsWidgets import SettingsLabel, SettingsWidget
from gi.repository import GLib, Gtk, Pango
from typing import Optional

# the shared halves: one folded-substring matcher and one process-wide
# timezone index, both also used by the world-clock and country widgets
import chronos_settings_widgets_common as common
from chronos_text import trim_text, valid_unicode
from chronos_timezone_data import completion_key, local_city_name
from chronos_settings_i18n import _, ngettext
import chronos_settings_weather_status as weather_status

WEATHER_LOCATION_HINT = _("City or town (e.g. Lisbon)")
WEATHER_LOCATION_TOO_LONG = _("This location is too long to save")
WEATHER_LOCATION_INVALID_UNICODE = _("This location contains invalid Unicode; enter a replacement")
WEATHER_LOCATION_NUL = _("This location contains a null character; enter a replacement")
MAX_WEATHER_LOCATION_LENGTH = 256
# the runtime's canonical error ids, which are also its English msgids
WEATHER_ERROR_TEXT = {
    "Location not found": _("Location not found"),
    "Weather service unavailable": _("Weather service unavailable"),
    "Set a weather location": _("Set a weather location"),
    "No network connection": _("No network connection"),
}


def weather_location_refusal(text) -> str:
    if not isinstance(text, str):
        return ""
    if len(text) > MAX_WEATHER_LOCATION_LENGTH:
        return WEATHER_LOCATION_TOO_LONG
    if not valid_unicode(text):
        return WEATHER_LOCATION_INVALID_UNICODE
    if "\0" in text:
        return WEATHER_LOCATION_NUL
    return ""


def refuses_weather_location(text) -> bool:
    """The same refusal policy drives normalization, commits and diagnostics."""
    return bool(weather_location_refusal(text))


def normalize_weather_location(text) -> str:
    """Trim only a well-formed location within the untrimmed network bound."""
    source = text if isinstance(text, str) else ""
    if refuses_weather_location(source):
        return ""
    return trim_text(source)


def _city_completion_columns(city):
    """the city, and the folded text the matcher searches."""
    return [city, completion_key(city)]


def city_completion_model(cities):
    return common.completion_model(cities, _city_completion_columns)


def attach_city_completion(entry, cities, on_selected=None):
    """Give the weather-location Gtk.Entry city-name suggestions.

    The suggestions come from the timezone database that is already loaded for
    the world clocks — nothing is fetched, so no keystroke reaches the geocoder.
    That database is not a gazetteer: it names only a few hundred cities, so a small town
    will not be suggested. The field stays free text and any name still saves;
    the completion is a shortcut, not a whitelist.
    """
    # the suggestion *is* the value here, so completing inline is safe — unlike
    # the timezone field, where the suggestion is a label and only the identifier
    # behind it may be saved
    return common.attach_suggestions(
        entry, cities, _city_completion_columns, inline_completion=True,
        on_selected=on_selected)



_WEATHER_CITIES: Optional[list[str]] = None


def weather_age_text(fresh_at, now_ms) -> str:
    """The reading's fetch age, in the popup's own words (6.0/weatherCardModel.js)."""
    if fresh_at is None or now_ms < fresh_at:
        return ""
    minutes = int((now_ms - fresh_at) // 60000)
    if minutes < 1:
        return _("Updated just now")
    if minutes < 60:
        return _("Updated %s min ago") % minutes
    if minutes < 24 * 60:
        return _("Updated %s h ago") % (minutes // 60)
    days = minutes // (24 * 60)
    return ngettext("Updated %s day ago", "Updated %s days ago", days) % days


def resolved_location_text(status, saved, now_ms) -> str:
    """The runtime's answer for exactly the saved query, or nothing.

    An answer for another query is stale -- the user saved a new location and
    the panel has not settled it yet -- so it is not shown at all.
    """
    if not status or not saved or status["query"].casefold() != " ".join(saved.split()).casefold():
        return ""
    error = WEATHER_ERROR_TEXT.get(status["error"], WEATHER_ERROR_TEXT["Weather service unavailable"]) \
        if status["error"] else ""
    if status["place"]:
        parts = (status["place"], status["timezone"], weather_age_text(status["fresh_at"], now_ms), error)
        return _("Resolved location: %s") % " · ".join(part for part in parts if part)
    return (_("Saved location: %s") % saved) + " · " + error if error else ""


def weather_cities() -> list[str]:
    """The city names offered under the weather location, built on first use."""
    global _WEATHER_CITIES
    if _WEATHER_CITIES is None:
        _WEATHER_CITIES = common.shared_timezone_resolver().city_names()

    return _WEATHER_CITIES


class WeatherLocationEntry(common.CommitOnEditEnd, SettingsWidget, JSONSettingsBackend):
    """The weather location, typed with city-name suggestions.

    A plain entry against a geocoder is a guessing game: the user types a name,
    saves, and finds out from a warning marker on the panel — minutes later,
    after a network round trip — that nothing matched. Suggesting the names the
    machine already knows turns the common case into a pick.

    The timezone's city is an explicit suggestion in an empty field. It stays unsaved:
    the timezone may name Rome while the user lives in Genoa. The user chooses
    the actual location by typing a city or selecting a completion.

    The field saves when the edit is *finished* — a suggestion picked, Enter
    pressed, focus left — and not on every keystroke, which is what Cinnamon's
    bound entry does. Every write of this key reaches the applet and, 750ms
    later, geocodes whatever the key now holds. Typing "Genoa" with a pause in
    it therefore used to geocode "Gen": a fragment that matches nothing at
    Open-Meteo, so the resolver fell through to Nominatim — whose usage policy is
    one request a second — and cached the failure. Nothing half-typed is a place,
    and no fragment is worth a round trip.
    """

    bind_prop = "text"
    # None: this widget writes the key itself. With a direction, xapp binds the
    # entry's "text" property to the key and every keystroke is a write.
    bind_dir = None

    def __init__(self, info, key, settings):
        common.report_startup_diagnostics()
        self.backend = "json"
        self.key = key
        self.settings = settings
        self._location_revision = 0
        self._suggested_city = ""
        self.completion = None
        self._completion_loaded = False
        self._location_status = None
        self._age_tick = 0

        SettingsWidget.__init__(self)
        try:
            self.start_edit_lifetime()
            self._build_field(info)
            instance = weather_status.settings_instance(settings)
            if instance is not None:
                self._location_status = weather_status.LocationStatusFile(weather_status.status_path(instance))
                self._location_status.watch(self._on_location_status)
                # the applet rewrites the file only when its record changes,
                # so the age it shows is advanced here (T1314)
                self._age_tick = GLib.timeout_add_seconds(60, self._on_age_tick)
            self.attach()
        except BaseException:
            self.abort_edit_lifetime()
            self._close_location_status()
            raise

    def _build_field(self, info):
        self.label = SettingsLabel(info.get("description", ""))
        self.content_widget = Gtk.Entry()
        self.bind_object = self.content_widget
        self.error_label = common.build_inline_field(self, self.label, self.content_widget, expand=True)
        self._build_location_info()
        self.set_tooltip_text(info.get("tooltip", ""))

        if hasattr(self.content_widget, "set_placeholder_text"):
            self.content_widget.set_placeholder_text(WEATHER_LOCATION_HINT)
        if hasattr(self.content_widget, "set_max_length"):
            self.content_widget.set_max_length(MAX_WEATHER_LOCATION_LENGTH)

    def _build_location_info(self):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.pack_start(row, False, False, 0)
        self.location_status = Gtk.Label(xalign=0)
        row.pack_start(self.location_status, True, True, 0)
        self.location_status.set_line_wrap(True)
        self.location_status.set_single_line_mode(True)
        self.location_status.set_max_width_chars(52)
        self.location_status.set_lines(2)
        self.location_status.set_ellipsize(Pango.EllipsizeMode.END)
        self.use_suggested_button = Gtk.Button(label=_("Use suggested city"))
        row.pack_start(self.use_suggested_button, False, False, 0)
        self.use_suggested_button.set_no_show_all(True)
        self.use_suggested_button.connect("clicked", self._use_suggested_city)

    def _refresh_location_info(self):
        if self._edit_closed or self._edit_closing:
            return
        self._location_revision += 1
        revision = self._location_revision
        stored = self.get_value()
        draft = self.content_widget.get_text()
        city = normalize_weather_location(local_city_name()) if not stored and not draft else ""
        self._suggested_city = city
        self.location_status.set_text(self._location_info_text(stored, draft, city))
        if not self._location_info_current(revision):
            return
        self.content_widget.set_placeholder_text(city or WEATHER_LOCATION_HINT)
        if self._location_info_current(revision):
            self.use_suggested_button.set_visible(bool(city))

    def _location_info_current(self, revision):
        return not self._edit_closed and revision == self._location_revision

    def _location_info_text(self, stored, draft, city):
        if city:
            return _("Suggested city: %s") % city
        if refuses_weather_location(stored):
            return ""
        saved = normalize_weather_location(stored)
        if saved:
            return self._resolved_text(saved) or _("Saved location: %s") % saved
        return _("Not saved yet") if draft else _("No saved location")

    def _resolved_text(self, saved):
        status = self._location_status.read() if self._location_status is not None else None
        return resolved_location_text(status, saved, time.time() * 1000)

    def _on_location_status(self):
        if not self._edit_closed and not self._edit_closing:
            self._refresh_location_info()

    def _on_age_tick(self):
        if self._location_status is None:
            return False
        self._on_location_status()
        return True

    def _close_location_status(self):
        source, self._location_status = self._location_status, None
        tick, self._age_tick = self._age_tick, 0
        if tick:
            GLib.source_remove(tick)
        if source is not None:
            source.close()

    def _use_suggested_city(self, *_args):
        if self._edit_closed or self._edit_closing:
            return
        city = self._suggested_city
        if not city or self.get_value() or self.content_widget.get_text():
            return
        self.commit(city)
        if not self._edit_closed:
            self.content_widget.grab_focus()


    def mark_refused(self, text):
        """Mark the field, and say why, when a location will not be saved.

        The entry caps typing at MAX_WEATHER_LOCATION_LENGTH, so the usual way
        in is not the keyboard: it is a key holding an oversized or malformed
        value, written elsewhere, which normalizes to "" on load. The original
        value stays saved until the user enters a valid replacement.
        """
        if self._edit_closed:
            return
        reason = weather_location_refusal(text)
        common.show_inline_error(self, self.content_widget, self.error_label, reason)

    def on_setting_changed(self, *args):
        # The key changed under the dialog, for example in another settings window.
        if self._edit_closed or self._edit_closing:
            return
        stored = self.get_value()
        text = normalize_weather_location(stored)
        if self.content_widget.get_text() != text:
            self.content_widget.set_text(text)
        # Gtk.Entry.set_text() emits "changed". Mark the rejected stored value
        # after that signal so the empty normalization above cannot clear the
        # reason the key itself was refused.
        self.mark_refused(stored)
        self._refresh_location_info()

    def on_entry_edited(self, *args):
        # This changes only the field state. Saving still belongs to commit(), so
        # typing a replacement neither writes the key nor starts geocoding it.
        if not self._edit_closed:
            self.mark_refused(self.content_widget.get_text())
            self._refresh_location_info()

    def connect_widget_handlers(self, *args):
        self.content_widget.connect("focus-in-event", self.ensure_completion)
        # 'changed', 'activate', 'focus-out-event' and 'destroy': the shared
        # edit-end lifecycle, which the holiday country field answers too
        self.connect_edit_end_handlers(self.content_widget)

    def ensure_completion(self, *args) -> bool:  # NOSONAR [S3516] -- False propagates the GTK focus event
        if self._edit_closed or self._edit_closing or self._completion_loaded:
            return False

        self._completion_loaded = True
        completion = attach_city_completion(
            self.content_widget, weather_cities(), on_selected=self.on_suggestion_picked)
        self.completion = completion
        if self._edit_closed or self._edit_closing:
            self._close_completion()
        return False

    def finish_edit_lifetime(self, *args):
        try:
            super().finish_edit_lifetime(*args)
        finally:
            self._close_location_status()
            self._close_completion()

    def _close_completion(self):
        completion = self.completion
        self.completion = None
        if completion is not None:
            self.content_widget.set_completion(None)
            completion.run_dispose()

    def on_suggestion_picked(self, completion, model, tree_iter) -> bool:
        # a picked suggestion is a finished edit: save it without waiting for the
        # user to leave the field
        if self._edit_closed:
            return True
        city = model[tree_iter][0]
        self.content_widget.set_text(city)
        if self._edit_closed:
            return True
        self.content_widget.set_position(-1)
        self.commit(city)
        return True

    def commit_edit(self):
        if not self._edit_closed:
            self.commit(self.content_widget.get_text())

    def commit(self, text) -> str:
        if self._edit_closed:
            return ""
        if refuses_weather_location(text):
            self.mark_refused(text)
            return ""

        location = normalize_weather_location(text)
        # The blank field is a *projection* of a refused stored value,
        # not an edit of it — on_setting_changed puts it there and marks it
        # refused. Every way an edit can end reaches here, including the
        # `destroy` that fires when the settings window closes, so committing
        # that blank meant opening the page and closing it again wrote "" over
        # the key the widget had just finished explaining it could not show.
        # Clearing the field on purpose still works once there is a savable
        # value in it; the sibling CountryComboBox restores rather than writes
        # for the same case.
        if not location and refuses_weather_location(self.get_value()):
            self.mark_refused(self.get_value())
            return ""

        return self._save_location(location)

    def _show_normalized_location(self, location):
        if self.content_widget.get_text() == location:
            return
        self.content_widget.set_text(location)
        if not self._edit_closed:
            self.content_widget.set_position(-1)

    def _save_location(self, location):
        self.mark_refused("")
        if self._edit_closed:
            return ""
        self._show_normalized_location(location)
        # Compared as the runtime reads it: a stored value that only differs by
        # surrounding whitespace is the same location, and rewriting it on close
        # would notify the applet and refetch the weather for nothing (T1273).
        if self._edit_closed or location == normalize_weather_location(self.get_value() or ""):
            return ""
        self.set_value(location)
        self._refresh_location_info()
        return location

    def suggest_from_timezone(self) -> str:
        self._refresh_location_info()
        return "" if self._edit_closed else self._suggested_city
