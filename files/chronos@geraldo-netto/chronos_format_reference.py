#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""Bounded format-reference data and insertion contracts, independent of GTK."""

from dataclasses import dataclass

from chronos_format_draft import LIMIT
from chronos_settings_i18n import _


OPTIONS = (
    ("%a", _("Short weekday")), ("%A", _("Full weekday")),
    ("%b", _("Short month")), ("%B", _("Full month")),
    ("%c", _("Date and time in your language")), ("%C", _("Century")),
    ("%d", _("Day with leading zero")), ("%e", _("Day with leading figure space")),
    ("%F", _("ISO date: year-month-day")), ("%f", _("Microseconds; preview refreshes once a second")),
    ("%g", _("Two-digit ISO week-year")), ("%G", _("Full ISO week-year")),
    ("%h", _("Short month; same as %b")), ("%H", _("24-hour hour")),
    ("%I", _("12-hour hour")), ("%j", _("Day of year")),
    ("%k", _("24-hour hour with leading figure space")),
    ("%l", _("12-hour hour with leading figure space")),
    ("%m", _("Month number")), ("%M", _("Minute")),
    ("%p", _("AM/PM in your language")), ("%P", _("Lowercase AM/PM")),
    ("%r", _("12-hour time in your language; may be unavailable")),
    ("%R", _("24-hour time: hour:minute")), ("%s", _("Seconds since the Unix epoch")),
    ("%S", _("Second")), ("%T", _("24-hour time with seconds")),
    ("%u", _("Weekday number: Monday is 1")), ("%V", _("ISO week number; pair with %G")),
    ("%w", _("Weekday number: Sunday is 0")),
    ("%x", _("Date in your language")), ("%X", _("Time in your language")),
    ("%y", _("Two-digit year")), ("%Y", _("Full year")),
    ("%z", _("UTC offset")), ("%Z", _("Timezone name or abbreviation")),
    ("%%", _("Literal percent sign")),
    ("%_d", _("_ modifier: pad with ordinary spaces")),
    ("%-d", _("- modifier: remove padding")), ("%0d", _("0 modifier: pad with zeros")),
    ("%Od", _("O modifier: alternative digits when available")),
    ("%OB", _("Alternative full month form")), ("%Ob", _("Alternative short month form")),
    ("%Oh", _("Alternative short month; same as %Ob")),
    ("%^B", _("^ modifier: uppercase; GLib 2.80 or later")),
    ("%#p", _("# modifier: opposite case; GLib 2.80 or later")),
    ("%Ec", _("Era date and time; GLib 2.80 or later")),
    ("%EC", _("Era name; GLib 2.80 or later")),
    ("%Ex", _("Era date; GLib 2.80 or later")),
    ("%EX", _("Era time; GLib 2.80 or later")),
    ("%Ey", _("Year within the era; GLib 2.80 or later")),
    ("%EY", _("Full era year; GLib 2.80 or later")),
    ("%:z", _("UTC offset with hours and minutes")),
    ("%::z", _("UTC offset with hours, minutes and seconds")),
    ("%:::z", _("UTC offset with only necessary precision")),
    ("%n", _("Newline")), ("%t", _("Tab")),
)
INSERTABLE = frozenset(token for token, _meaning in OPTIONS) - {"%n", "%t"}


@dataclass(frozen=True)
class ReferenceRow:
    token: str
    meaning: str
    example: str
    available: bool


@dataclass(frozen=True)
class Insertion:
    text: str
    position: int


def example_row(render, token, meaning):
    if token not in INSERTABLE:
        return ReferenceRow(token, meaning, _("Not allowed: keep formats on one line"), False)
    try:
        example = render("panel", "x " + token)[2:]
    except ValueError:
        return ReferenceRow(token, meaning, _("Unavailable in this language or formatter version"), False)
    return ReferenceRow(token, meaning, example or _("No text in this language"), True)


def reference_rows(render):
    return [example_row(render, token, meaning) for token, meaning in OPTIONS]


def search_rows(rows, query):
    if not isinstance(query, str) or len(query) > LIMIT:
        raise ValueError("Invalid format search")
    query = query.strip()
    if query.startswith("%"):
        return [row for row in rows if query in row.token]
    return [row for row in rows if query.casefold() in row.meaning.casefold()]


def insert_token(text, start, end, token):
    if not isinstance(text, str) or len(text) > LIMIT:
        raise ValueError(_("The format exceeds the 256-character limit."))
    if type(start) is not int or type(end) is not int or not 0 <= start <= end <= len(text):
        raise ValueError(_("The selected text changed. Open format help again."))
    if not isinstance(token, str) or token not in INSERTABLE:
        raise ValueError(_("Choose an available format token."))
    result = text[:start] + token + text[end:]
    if len(result) > LIMIT:
        raise ValueError(_("The inserted token would exceed 256 characters."))
    return Insertion(result, start + len(token))
