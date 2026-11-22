// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

// A hidden popup can be measured between text changes without allocating its
// labels. Muffin only invalidates an allocated ClutterText when its text changes.
// Invalidate the hidden measurement before writing, while the view still owns
// the actor. A synchronous text notification can tear down the view.
function setPopupLabelText(label, text) {
    const clutterText = label.get_clutter_text();
    if (!clutterText.has_allocation()) {
        clutterText.queue_relayout();
    }
    label.set_text(text);
}

if (typeof module !== "undefined") {
    module.exports = { setPopupLabelText };
}
