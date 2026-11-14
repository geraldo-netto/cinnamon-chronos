#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""Two bounded format drafts. Native rendering and persistence are injected ports."""

from copy import deepcopy
import re
import unicodedata

from chronos_settings_i18n import _


FIELDS = ("panel", "tooltip")
LIMIT = 256
DIRECTIVE = re.compile(r"%[-_0^#]*[EO]?:{0,3}[A-Za-z%]")


def validate_text(text):
    if not isinstance(text, str) or not text.strip() or len(text) > LIMIT:
        raise ValueError(_("Enter between 1 and 256 characters."))
    if any(unicodedata.category(char) in ("Cc", "Cs", "Zl", "Zp") for char in text):
        raise ValueError(_("Use a single line without control characters."))


def validate_format(text):
    validate_text(text)
    position = text.find("%")
    while position >= 0:
        token = DIRECTIVE.match(text, position)
        if token is None:
            raise ValueError(_("Complete the format token after %. Use %% for a literal percent sign."))
        position = text.find("%", token.end())


def editable_fields(value):
    record = value if isinstance(value, dict) else {}
    return {key: record.get(key) if isinstance(record.get(key), str) else "" for key in FIELDS}


def format_entry_text(text):
    """Project bounded, single-line text; the draft retains rejected saved input."""
    try:
        validate_text(text)
    except ValueError:
        return ""
    return text


class FormatDraft:
    """Owned by one settings widget; no subscriptions, timers or I/O of its own."""

    def __init__(self, value, render, persist):
        self.render = render
        self.persist = persist
        self.reset(value)

    def reset(self, value):
        self.baseline = deepcopy(value)
        self.fields = editable_fields(value)
        self.preview = dict.fromkeys(FIELDS, "")
        self.errors = dict.fromkeys(FIELDS, "")
        self.refresh()

    @property
    def dirty(self):
        return self.fields != self.baseline

    @property
    def can_save(self):
        return self.dirty and not any(self.errors.values())

    def edit(self, field, text):
        if field not in FIELDS:
            raise ValueError("Unknown format field")
        self.fields[field] = text
        self._refresh_field(field)

    def _refresh_field(self, field):
        try:
            text = self.fields[field]
            validate_format(text)
            rendered = self.render(field, text)
            validate_text(rendered)
        except (ValueError, TypeError, RuntimeError) as error:
            self.errors[field] = str(error)
            return
        self.preview[field] = rendered
        self.errors[field] = ""

    def refresh(self):
        for field in FIELDS:
            self._refresh_field(field)

    def save(self):
        self.refresh()
        if any(self.errors.values()):
            raise ValueError(_("Correct both formats before saving."))
        if not self.dirty:
            return ""
        candidate = deepcopy(self.fields)
        result = self.persist(deepcopy(candidate), deepcopy(self.baseline))
        self.baseline = candidate
        return result
