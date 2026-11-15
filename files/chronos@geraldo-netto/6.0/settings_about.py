#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.


import json
import sys
from pathlib import Path

import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk, Pango


APPLET_DIR = Path(__file__).resolve().parent.parent
if str(APPLET_DIR) not in sys.path:
    sys.path.append(str(APPLET_DIR))

from chronos_settings_i18n import _  # noqa: E402


PROJECT_URL = "https://github.com/geraldo-netto/cinnamon-chronos"
LICENSE_URL = "https://www.gnu.org/licenses/old-licenses/gpl-2.0.html"
AUTHOR_LINK = ("Geraldo Netto", "https://github.com/geraldo-netto")
ORIGINAL_PROJECTS = (
    (
        "calendar@ccprog — Claus Colloseus (ccprog)",
        "https://github.com/linuxmint/cinnamon-spices-applets/tree/master/calendar%40ccprog",
    ),
    (
        "calendar@simonwiles.net — Simon Wiles (simonwiles)",
        "https://github.com/linuxmint/cinnamon-spices-applets/tree/master/calendar%40simonwiles.net",
    ),
)
OPENSTREETMAP_ATTRIBUTION = (
    _("OpenStreetMap contributors"),
    "https://www.openstreetmap.org/copyright",
)

WEATHER_SERVICES = (
    (
        "Open-Meteo",
        "Open-Meteo",
        "https://open-meteo.com/",
        _("Primary place search and weather forecast service."),
        None,
    ),
    (
        "Nominatim",
        "Nominatim",
        "https://nominatim.org/",
        _(
            "Fallback place search using OpenStreetMap data. "
            "Chronos does not download map tiles or other map assets."
        ),
        OPENSTREETMAP_ATTRIBUTION,
    ),
    (
        "Aviation Weather",
        "Aviation Weather Center",
        "https://aviationweather.gov/",
        _("First fallback weather service, using nearby METAR observations."),
        None,
    ),
    (
        "MET Norway",
        "MET Norway",
        "https://www.met.no/en",
        _("Final fallback weather forecast service."),
        None,
    ),
)

HOLIDAY_SERVICES = (
    (
        "Enrico",
        "Enrico",
        "https://kayaposoft.com/enrico/",
        _("Primary public-holiday service."),
        None,
    ),
    (
        "OpenHolidays",
        "OpenHolidays API",
        "https://www.openholidaysapi.org/",
        _("First fallback public-holiday service, and the only one asked for the smaller subdivisions it lists, such as districts, departments, provinces, metropolitan cities, islands and municipalities."),
        None,
    ),
    (
        "Nager.Date",
        "Nager.Date",
        "https://date.nager.at/",
        _("Final fallback public-holiday service, and the first one asked for nationwide holidays in countries Enrico divides into regions."),
        None,
    ),
)


# Every source behind a built-in religious calendar (calendar-catalog.json),
# credited where its dates are used; a test keeps the two from drifting.
PLANNING_GUIDE_DATES = _("Islamic, Hindu, Buddhist, Sikh, Jain and Taoist observance dates for 2025–2027.")
CALENDAR_REFERENCES = (
    ("CWRU", "Case Western Reserve University",
     "https://case.edu/studentlife/dean/interreligious-council-irc/religious-holidays-observances-calendar",
     PLANNING_GUIDE_DATES, None),
    ("Xavier", "Xavier University",
     "https://www.xavier.edu/jesuitresource/online-resources/calendar-religious-holidays-and-observances/"
     "multi-faith-calendar---next-year",
     PLANNING_GUIDE_DATES, None),
    ("Bahá'í World Centre", "Bahá'í World Centre", "https://bahai-library.com/pdf/uhj/uhj_bahai_dates_172-221.pdf",
     _("Bahá'í Holy Day dates through 2064."), None),
    ("JNTO", "Japan National Tourism Organization", "https://www.japan.travel/en/",
     _("Shinto seasonal observance dates."), None),
    ("Calendrical Calculations", "Reingold & Dershowitz", "https://doi.org/10.1017/9781107415058",
     _("Hebrew calendar arithmetic."), None),
    ("Gregorian computus", "Meeus/Jones/Butcher",
     "https://en.wikipedia.org/wiki/Date_of_Easter#Anonymous_Gregorian_algorithm",
     _("Easter date algorithm."), None),
    ("FUCESP", "FUCESP", "https://www.fucesp.com.br/orixas-na-umbanda",
     _("Umbanda observance dates."), None),
    ("TUCTVC", "TUCTVC", "https://tuctvc.com/AUmbanda_OXALA.php",
     _("Oxalá observance date."), None),
)


def read_metadata():
    return json.loads((APPLET_DIR / "metadata.json").read_text(encoding="utf-8"))


def text_label(text, selectable=False, width=72):
    label = Gtk.Label(label=text, xalign=0)
    label.set_line_wrap(True)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_max_width_chars(width)
    label.set_selectable(selectable)
    return label


def content_row(*children):
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    for child in children:
        content.pack_start(child, False, False, 0)
    return content


def horizontal_group(*children):
    group = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    for child in children:
        group.pack_start(child, False, False, 0)

    return group


def identity_row(metadata):
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    icon = Gtk.Image.new_from_file(str(APPLET_DIR / "icon.png"))
    icon.set_valign(Gtk.Align.START)
    details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    identity = "\n".join(
        (
            "%s (%s)" % (_(metadata["name"]), metadata["uuid"]),
            _("Version %s") % metadata["version"],
            _(metadata["description"]),
        )
    )
    details.pack_start(text_label(identity, selectable=True), False, False, 0)
    row.primary_link = link_button(_("Project website and source code"), PROJECT_URL)
    details.pack_start(
        horizontal_group(
            row.primary_link,
            link_button(_("License: GPL 2.0 or later"), LICENSE_URL),
        ),
        False,
        False,
        0,
    )
    row.pack_start(icon, False, False, 0)
    row.pack_start(details, True, True, 0)
    return row


# A link button keeps the theme's button padding and border at its sides, so
# its text started inset from the description beneath it (17 px in Adwaita).
# Only the horizontal sides go; the height and focus ring are the theme's.
FLUSH_LINK_CSS = (
    b"button.link, button.link > label { padding-left: 0; padding-right: 0;"
    b" margin-left: 0; margin-right: 0; border-left-width: 0; border-right-width: 0; }"
)
_flush_link_provider = None


def flush_link_provider():
    global _flush_link_provider
    if _flush_link_provider is None:
        _flush_link_provider = Gtk.CssProvider()
        _flush_link_provider.load_from_data(FLUSH_LINK_CSS)
    return _flush_link_provider


def link_button(label, uri):
    link = Gtk.LinkButton.new_with_label(uri, label)
    link.set_halign(Gtk.Align.START)
    child = link.get_child()
    for widget in (link, child):
        widget.get_style_context().add_provider(
            flush_link_provider(), Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    child.set_line_wrap(True)
    child.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    child.set_max_width_chars(32)
    return link


def service_row(name, uri, description):
    summary = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    summary.pack_start(link_button(name, uri), False, False, 0)
    summary.pack_start(text_label(description, width=36), False, False, 0)
    return summary


def source_column(title, subtitle, services):
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    heading = text_label(title, width=36)
    heading.get_style_context().add_class("heading")
    column.pack_start(heading, False, False, 0)
    column.pack_start(text_label(subtitle, width=36), False, False, 0)
    for _runtime_name, name, uri, description, attribution in services:
        column.pack_start(service_row(name, uri, description), False, False, 0)
        if attribution:
            column.pack_start(link_button(*attribution), False, False, 0)
    return column


def flow_columns(*columns):
    flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
                       min_children_per_line=1, max_children_per_line=2,
                       column_spacing=24, row_spacing=20, can_focus=False)
    for column in columns:
        flow.add(column)
        column.get_parent().set_can_focus(False)
    return flow


class AboutPage(Gtk.Box):
    def __init__(self, _info, _settings):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, border_width=20)
        try:
            self.identity = identity_row(read_metadata())
            self.pack_start(self.identity, False, False, 0)
            self.first_divider = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            self.pack_start(self.first_divider, False, False, 0)
            self.sources = self._source_columns()
            self.pack_start(self.sources, False, False, 0)
            self.second_divider = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
            self.pack_start(self.second_divider, False, False, 0)
            self.credits = self._implementation_credits()
            self.pack_start(self.credits, False, False, 0)
        except BaseException:
            self.destroy()
            raise

    def _source_columns(self):
        weather = source_column(
            _("Weather and location services"),
            _("Used only when weather is enabled. A place name and the session "
              "language are sent to a geocoder about once a day, then its coordinates "
              "are sent to a weather provider about every 30 minutes."),
            WEATHER_SERVICES)
        calendars = source_column(
            _("Calendar and holiday sources"),
            _("Used only when holidays are enabled. The selected country, "
              "region, requested year, and session language may be sent to "
              "public-holiday providers. "
              "Built-in religious calendars are stored locally and make no network requests."),
            HOLIDAY_SERVICES + CALENDAR_REFERENCES)
        return flow_columns(weather, calendars)

    def _implementation_credits(self):
        author = content_row(text_label(_("Chronos author and maintainer"), width=36),
                             link_button(*AUTHOR_LINK))
        upstream = content_row(text_label(_("Based on"), width=36),
                               *(link_button(name, uri) for name, uri in ORIGINAL_PROJECTS))
        return flow_columns(author, upstream)


def about_window_size(width, height):
    return min(960, max(1, width - 48)), min(760, max(1, height - 48))


class AboutWindow(Gtk.Window):
    def __init__(self):
        metadata = read_metadata()
        super().__init__(title=_(metadata["name"]))
        try:
            self._configure_window()
            self.scroller = Gtk.ScrolledWindow()
            self.add(self.scroller)
            self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            self.scroller.set_propagate_natural_height(False)
            self.page = AboutPage({}, None)
            self.scroller.add(self.page)
            self.set_focus(self.page.identity.primary_link)
            self.connect("realize", self._on_realize)
            self.connect("destroy", self._on_destroy)
        except BaseException:
            self.destroy()
            raise

    def _configure_window(self):
        display = self.get_display()
        monitor = display.get_primary_monitor() or display.get_monitor(0)
        area = monitor.get_workarea()
        self.set_default_size(*about_window_size(area.width, area.height))
        self.set_resizable(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_from_file(str(APPLET_DIR / "icon.png"))

    def _on_realize(self, _widget):
        self.get_window().set_functions(
            Gdk.WMFunction.MOVE | Gdk.WMFunction.MINIMIZE | Gdk.WMFunction.CLOSE
        )

    def _on_destroy(self, _widget):
        if Gtk.main_level() > 0:
            Gtk.main_quit()


def show_about_window():
    window = AboutWindow()
    window.show_all()
    Gtk.main()
    return window


if __name__ == "__main__":
    show_about_window()
