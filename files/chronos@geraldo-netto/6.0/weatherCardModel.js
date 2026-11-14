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
    if (error) {
        const message = WeatherText.translateWeatherError(error);
        return reading ? _("Last known reading") + " · " + message : message;
    }
    if (state.pending) return _("Loading weather");
    return reading ? "" : _("Weather unavailable");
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
        timezone: displayWeatherText(state.place?.timezone)
    };
}

if (typeof module !== "undefined") {
    module.exports = { weatherAgeText, weatherCardStatus, weatherCardModel };
}
