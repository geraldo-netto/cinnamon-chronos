# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later

"""Runtime clock-format boundaries, independent of the native formatter."""

from chronos_text import TEXT_WHITESPACE, trim_text, valid_native_text


FORMAT_LIMIT = 256
STAMP_LIMIT = 256


def select_format(text, use_24h, accept):
    if valid_native_text(text) and len(text) <= FORMAT_LIMIT and accept(text):
        return text or "%H:%M"
    return "%H:%M" if use_24h else "%-l:%M %p"


def clock_stamp(value):
    if value is None:
        return ""
    if not valid_native_text(value):
        raise ValueError("The formatter returned invalid native text")
    if len(value) > STAMP_LIMIT:
        value = value[:STAMP_LIMIT - 1].rstrip(TEXT_WHITESPACE) + "…"
    return trim_text(value)
