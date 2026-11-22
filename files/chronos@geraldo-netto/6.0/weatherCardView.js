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
const { setPopupLabelText } = require("./popupLabel");
const { weatherCardModel } = require("./weatherCardModel");
const WorldclockData = require("./worldclockData");
const LocaleText = require("./localeText");
const TextUtils = require("./textUtils");
const _ = LocaleText.translate;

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
        this._onRetry = params.onRetry || null;
        this._onSettings = params.onSettings || null;
        this._focusFallback = params.focusFallback || null;
        this._focusStage = params.focusStage || global.stage;
        this.actor = new St.BoxLayout({ vertical: true, visible: false,
            x_expand: false, x_align: Clutter.ActorAlign.START,
            style_class: "calendar-weather-card" });
        // The menu owns actors, including partial construction. This view owns
        // synchronous presentation and its own buttons' click handlers, which
        // go inert on destroy — the actors die with the menu, so disconnecting
        // could touch a disposed object. It installs no external callbacks.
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

    // "Place (Zone)" wraps within its cap rather than ellipsizing: one line
    // cut "Indianapolis (America/Indiana/Indianapolis)" before the zone it
    // exists to show (T1349). WORD_CHAR breaks a zone that has no spaces.
    _headingLabel(parent) {
        const label = this._label(parent, "calendar-context-heading");
        const text = label.get_clutter_text();
        text.line_wrap_mode = Pango.WrapMode.WORD_CHAR;
        text.ellipsize = Pango.EllipsizeMode.NONE;
        return label;
    }

    _build() {
        const heading = new St.BoxLayout({ style_class: "calendar-weather-heading" });
        this.actor.add_actor(heading);
        this.title = this._headingLabel(heading);
        this.temperature = this._label(heading, "calendar-weather-temperature", false);
        this.details = this._label(this.actor, "calendar-weather-details");
        this.status = this._label(this.actor, "calendar-weather-status");
        this.actions = new St.BoxLayout({ style_class: "calendar-weather-actions", visible: false });
        this.actor.add_actor(this.actions);
        this.retryButton = this._action(_("Try again"), () => this._onRetry?.());
        this.settingsButton = this._action(_("Weather settings"), () => this._onSettings?.());
        this.astronomyBox = new St.BoxLayout({ vertical: true });
        this.actor.add_actor(this.astronomyBox);
    }

    _action(label, activate) {
        const button = new St.Button({ label, style_class: "calendar-weather-action",
            can_focus: true, reactive: true, track_hover: true, visible: false });
        this.actions.add_actor(button);
        button.connect("clicked", () => {
            if (!this._destroyed) activate();
        });
        return button;
    }

    // Buttons that appear are shown before focus moves and buttons that go
    // are hidden after: Clutter drops the key focus of a hidden actor to the
    // stage, and a keyboard user would land nowhere.
    _updateActions(model) {
        const wanted = new Map([[this.retryButton, model.retry], [this.settingsButton, model.settings]]);
        const focused = this._focusStage.get_key_focus();
        this._showActions(wanted, true);
        if (wanted.get(focused) === false) this._moveFocus(model);
        if (!this._destroyed) this._showActions(wanted, false);
    }

    _showActions(wanted, visible) {
        const any = Array.from(wanted.values()).some(Boolean);
        if (visible && any) this.actions.visible = true;
        for (const [button, show] of wanted) {
            if (show === visible) button.visible = visible;
        }
        if (!visible) this.actions.visible = any;
    }

    _moveFocus(model) {
        if (model.settings) this.settingsButton.grab_key_focus();
        else if (model.retry) this.retryButton.grab_key_focus();
        else this._focusFallback?.();
    }

    _write(label, text) {
        if (this._destroyed) return;
        if (label.text !== text) setPopupLabelText(label, text);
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

    // The place and its timezone are one heading, "Genoa (Europe/Rome)"; a
    // zone this machine does not recognize leaves the place on its own.
    _headingText(model) {
        const zone = this._timezoneText(model.timezone);
        return zone ? TextUtils.fillTemplate(_("%s (%s)"), [model.title, zone]) : model.title;
    }

    refreshTimezone() {
        if (this._destroyed) return;
        this._timezoneCandidate = null;
        this._timezoneLabel = "";
    }

    update(state) {
        if (this._destroyed) return;
        const model = weatherCardModel(state, this._now());
        const heading = this._headingText(model);
        this._write(this.title, heading);
        this._write(this.temperature, model.temperature);
        this._write(this.details, model.details);
        this._write(this.status, model.status);
        if (!this._destroyed) this._updateActions(model);
        if (!this._destroyed) this.actor.visible = model.visible;
    }

    destroy() {
        this._destroyed = true;
        this._onRetry = null;
        this._onSettings = null;
        this._focusFallback = null;
        this._timezoneCandidate = null;
        this._timezoneLabel = "";
        this._resolveTimezone = null;
        this._now = null;
    }
}

if (typeof module !== "undefined") {
    module.exports = { WeatherCardView };
}
