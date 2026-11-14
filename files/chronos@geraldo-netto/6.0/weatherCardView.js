// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

/* global imports */
const St = imports.gi.St;
const Clutter = imports.gi.Clutter;
const Pango = imports.gi.Pango;
const { weatherCardModel } = require("./weatherCardModel");
const WorldclockData = require("./worldclockData");

function resolvedTimezoneName(candidate) {
    if (!candidate) return "";
    return WorldclockData.timezoneIdentity(WorldclockData.timezoneFromIdentifier(candidate)) || "";
}

class WeatherCardView {
    constructor(box, params = {}) {
        this._now = params.now || (() => Date.now());
        this._destroyed = false;
        this._resolveTimezone = params.resolveTimezone || resolvedTimezoneName;
        this._timezoneCandidate = null;
        this._timezoneLabel = "";
        this.actor = new St.BoxLayout({ vertical: true, visible: false,
            x_expand: false, x_align: Clutter.ActorAlign.START,
            style_class: "calendar-weather-card" });
        // The menu owns actors, including partial construction. This view owns
        // only synchronous presentation and installs no external callbacks.
        box.add_actor(this.actor);
        this._build();
    }

    _label(parent, styleClass, wrap = true) {
        const label = new St.Label({ style_class: styleClass });
        parent.add_actor(label);
        const text = label.get_clutter_text();
        text.line_wrap = wrap;
        text.ellipsize = Pango.EllipsizeMode.END;
        return label;
    }

    _build() {
        const heading = new St.BoxLayout({ style_class: "calendar-weather-heading" });
        this.actor.add_actor(heading);
        this.title = this._label(heading, "calendar-context-heading", false);
        this.temperature = this._label(heading, "calendar-weather-temperature", false);
        this.details = this._label(this.actor, "calendar-weather-details");
        this.status = this._label(this.actor, "calendar-weather-status");
        this.astronomyBox = new St.BoxLayout({ vertical: true });
        this.actor.add_actor(this.astronomyBox);
        this.timezone = this._label(this.actor, "calendar-weather-zone");
    }

    _write(label, text) {
        if (this._destroyed) return;
        if (label.text !== text) label.set_text(text);
        if (!this._destroyed) label.visible = Boolean(text);
    }

    _timezoneText(candidate) {
        if (candidate !== this._timezoneCandidate) {
            const text = this._resolveTimezone(candidate);
            if (this._destroyed) return "";
            this._timezoneCandidate = candidate;
            this._timezoneLabel = text;
        }
        return this._timezoneLabel;
    }

    refreshTimezone() {
        if (this._destroyed) return;
        this._timezoneCandidate = null;
        this._timezoneLabel = "";
    }

    update(state) {
        if (this._destroyed) return;
        const model = weatherCardModel(state, this._now());
        this._write(this.title, model.title);
        this._write(this.temperature, model.temperature);
        this._write(this.details, model.details);
        this._write(this.status, model.status);
        if (!this._destroyed) this._write(this.timezone, this._timezoneText(model.timezone));
        if (!this._destroyed) this.actor.visible = model.visible;
    }

    destroy() {
        this._destroyed = true;
        this._timezoneCandidate = null;
        this._timezoneLabel = "";
        this._resolveTimezone = null;
        this._now = null;
    }
}

if (typeof module !== "undefined") {
    module.exports = { WeatherCardView };
}
