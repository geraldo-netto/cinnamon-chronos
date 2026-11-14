// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

const WeatherFormat = require("./weatherFormat");
const WeatherText = require("./weatherText");
const LocaleText = require("./localeText");
const TextUtils = require("./textUtils");
const _ = LocaleText.translate;
const ERRORS = WeatherFormat.WEATHER_ERRORS;
// Try again cannot help these: a name the geocoders could not resolve or a
// missing one needs settings, and offline recovers on the network monitor.
const NOT_RETRYABLE = new Set([ERRORS.LOCATION_NOT_FOUND, ERRORS.NO_LOCATION, ERRORS.OFFLINE]);

// Synchronous borrowed snapshot; no timers, requests or retained mutable state.
// Display strings are bounded by the weather-location admission contract.
function weatherAgeText(freshAt, now) {
    if (!Number.isFinite(freshAt) || !Number.isFinite(now)) return "";
    const age = now - freshAt;
    if (!Number.isFinite(age) || age < 0) return "";
    const minutes = Math.floor(age / 60000);
    if (minutes < 1) return _("Updated just now");
    if (minutes < 60) return TextUtils.fillTemplate(_("Updated %s min ago"), [minutes]);
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return TextUtils.fillTemplate(_("Updated %s h ago"), [hours]);
    const days = Math.floor(hours / 24);
    return TextUtils.fillTemplate(LocaleText.translatePlural(
        "Updated %s day ago", "Updated %s days ago", days), [days]);
}

function displayWeatherText(value) {
    return WeatherFormat.normalizeWeatherLocation(value).replace(/\s+/g, " ");
}

function weatherCardStatus(state, reading) {
    const error = displayWeatherText(state.error);
    if (state.retrying) {
        return reading ? _("Last known reading") + " · " + _("Loading weather") : _("Loading weather");
    }
    if (error) {
        const message = WeatherText.translateWeatherError(error);
        return reading ? _("Last known reading") + " · " + message : message;
    }
    if (state.pending) return _("Loading weather");
    return reading ? "" : _("Weather unavailable");
}

// Recovery belongs beside the failure it recovers from, and only while it is
// one: a pending retry offers no second click, a reading with no error none.
// Weather settings stays through a pending retry, so the keyboard focus that
// leaves a hidden Try again has somewhere beside it to land.
function weatherCardActions(state) {
    const error = displayWeatherText(state.error);
    const failed = Boolean(state.visible && error && !state.pending);
    return {
        retry: failed && !state.retrying && !NOT_RETRYABLE.has(error),
        settings: failed || Boolean(state.visible && state.retrying)
    };
}

function weatherCardModel(state, now) {
    const location = displayWeatherText(state.place?.name) ||
        displayWeatherText(state.location) || _("Weather");
    const reading = WeatherFormat.validTemperature(state.reading?.temperatureC) ? state.reading : null;
    const details = reading ? [WeatherText.weatherConditionWords(reading.condition),
        weatherAgeText(state.freshAt, now)].filter(Boolean).join(" · ") : "";
    return {
        visible: Boolean(state.visible),
        title: location + " · " + _("Today"),
        temperature: reading ? WeatherFormat.formatTemperature(reading.temperatureC, state.units) : "",
        details,
        status: weatherCardStatus(state, reading),
        timezone: displayWeatherText(state.place?.timezone),
        ...weatherCardActions(state)
    };
}

if (typeof module !== "undefined") {
    module.exports = { weatherAgeText, weatherCardStatus, weatherCardActions, weatherCardModel };
}
