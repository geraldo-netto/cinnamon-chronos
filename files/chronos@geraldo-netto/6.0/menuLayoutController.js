// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

// Which shape the popup is in, and the decision to change it.
//
// menuLayout.js is the rule — a pure function of the work area, the scales and
// the two columns' natural sizes. This is the half that touches actors: it
// measures them, applies the column direction, and bounds the body viewport.
//
// It lived in AppletMenuBuilder, whose own doc says it "builds the menu
// contents and hands them back" — while this runs on every menu open,
// orientation, text-scale, monitor and work-area changes, long after the
// build returned. Constructed with the three actors it reads, so the reflow
// path can be exercised without building a menu.

const MenuLayout = require("./menuLayout");

const MAIN_BOX_STYLE_CLASS = "calendar-main-box";

class MenuLayoutController {
    constructor(actors = {}) {
        this._mainBox = actors.mainBox || null;
        this._primaryBox = actors.primaryBox || null;
        this._contextBox = actors.contextBox || null;
        this._clocksActor = actors.clocksActor || null;
        this._detailsActor = actors.detailsActor || null;
        this._calbox = actors.calbox || null;
        this._eventListActor = actors.eventListActor || null;
        this._viewport = actors.viewport || null;
        this._layout = MenuLayout.MENU_LAYOUT_HORIZONTAL;
        this._metricsKey = "";
    }

    // The popup's two columns, measured as St would lay them out with no width
    // imposed on them. Cinnamon's own theme puts a 350 px floor under the event
    // column, and the translated strings and the current font size are already
    // in these numbers — which is why the layout rule reads a measurement and
    // not a table of guessed widths.
    _naturalSize(actor) {
        if (!actor || actor.visible === false || typeof actor.get_preferred_width !== "function") {
            return { width: 0, height: 0 };
        }
        const [, width] = actor.get_preferred_width(-1);
        const [, height] = actor.get_preferred_height(-1);
        return { width, height };
    }

    _spacing(actor, scale) {
        return actor && typeof actor.get_theme_node === "function" ?
            actor.get_theme_node().get_length("spacing") / scale : 0;
    }

    // The actors are measured at whatever text size is in effect, and the rule
    // wants them at the default one, so the factor comes back out here. That is
    // the seam: this method is the only thing that touches actors, everything
    // downstream of it is arithmetic.
    layoutMetrics(environment) {
        const environmentMetrics = MenuLayout.menuLayoutMetrics(environment);
        const textScale = environmentMetrics.textScale;
        const calendar = this._naturalSize(this._calbox);
        const events = this._naturalSize(this._eventListActor);
        const clocks = this._naturalSize(this._clocksActor);
        const details = this._naturalSize(this._detailsActor);

        return {
            workAreaWidth: environmentMetrics.workAreaWidth,
            workAreaHeight: environmentMetrics.workAreaHeight,
            uiScale: environmentMetrics.uiScale,
            textScale,
            calendarWidth: calendar.width / textScale,
            calendarHeight: calendar.height / textScale,
            eventsWidth: events.width / textScale,
            eventsHeight: events.height / textScale,
            clocksWidth: clocks.width / textScale,
            clocksHeight: clocks.height / textScale,
            detailsWidth: details.width / textScale,
            detailsHeight: details.height / textScale,
            chromeWidth: this._viewport ? this._viewport.horizontalChrome(this._mainBox) : 0,
            primaryGap: this._spacing(this._primaryBox, textScale),
            outerGap: this._spacing(this._mainBox, textScale),
            contextGap: this._spacing(this._contextBox, textScale)
        };
    }

    get layout() {
        return this._layout;
    }

    // No actor is created, destroyed,
    // reparented or reordered, so the agenda's scroll position survives, the
    // children stay in the order the keyboard walks them in, and the calendar's
    // focused day and the event list's selected date are not even consulted —
    // a reflow cannot lose state it never touches.
    applyLayout(layout, metrics = {}) {
        this._layout = layout;
        const horizontal = layout === MenuLayout.MENU_LAYOUT_HORIZONTAL;
        this._setDirection(this._mainBox, !horizontal);
        this._setDirection(this._primaryBox, MenuLayout.isStackedLayout(layout));
        this._setDirection(this._contextBox, !MenuLayout.menuContextHorizontal(metrics, layout));
        this._setBodyClass(horizontal ? MAIN_BOX_STYLE_CLASS :
            `${MAIN_BOX_STYLE_CLASS} calendar-main-box-${layout}`);
        return this._layout;
    }

    _setDirection(actor, vertical) {
        if (actor && Boolean(actor.vertical) !== vertical) {
            actor.vertical = vertical;
        }
    }

    _setBodyClass(name) {
        const box = this._mainBox;
        if (box && box.style_class !== name && typeof box.set_style_class_name === "function") {
            box.set_style_class_name(name);
        }
    }

    reflow(environment) {
        const metrics = this.layoutMetrics(environment);
        const key = JSON.stringify(metrics);
        if (this._metricsKey === key) {
            return this._layout;
        }
        const layout = this.applyLayout(MenuLayout.menuLayoutFor(metrics), metrics);
        if (this._contextBox) {
            this._contextBox.visible = metrics.clocksWidth > 0 || metrics.detailsWidth > 0;
        }
        if (this._viewport) {
            const minimum = MenuLayout.MENU_STACKED_AGENDA_MIN_HEIGHT * metrics.textScale;
            this._eventListActor.set_style(`min-height: ${minimum}px;`);
            this._viewport.constrain(metrics);
        }
        this._metricsKey = key;
        return layout;
    }
}

if (typeof module !== "undefined") {
    module.exports = { MenuLayoutController };
}
