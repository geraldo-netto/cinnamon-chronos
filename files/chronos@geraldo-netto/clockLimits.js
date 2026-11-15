// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

// User-configurable clocks; built-in UTC and local rows come on top. City
// weather uses the same cap because there can be one weather lookup per clock.
var MAX_CLOCKS = 8; // NOSONAR [S3504] -- GJS importer export
// Saved rows examined, which is not rows kept: a hand-edited list of rejected
// rows never fills MAX_CLOCKS. The settings page has examined this many since
// T844 (chronos_settings_widgets_worldclocks.MAX_SAVED_CLOCK_ROWS); the panel
// examines the same rows, so a clock past them is on neither side (T1272).
var MAX_SAVED_CLOCK_ROWS = MAX_CLOCKS * 8; // NOSONAR [S3504] -- GJS importer export

if (typeof module !== "undefined") {
    module.exports = { MAX_CLOCKS, MAX_SAVED_CLOCK_ROWS };
}
