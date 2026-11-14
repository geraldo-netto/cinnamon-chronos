// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

const WeatherFormat = require("./weatherFormat");
const LocaleText = require("./localeText");
const _ = LocaleText.translate;

const WEATHER_ERROR_TEXT = {
    [WeatherFormat.WEATHER_ERRORS.LOCATION_NOT_FOUND]: _("Location not found"),
    [WeatherFormat.WEATHER_ERRORS.SERVICE_UNAVAILABLE]: _("Weather service unavailable"),
    [WeatherFormat.WEATHER_ERRORS.NO_LOCATION]: _("Set a weather location"),
    [WeatherFormat.WEATHER_ERRORS.OFFLINE]: _("No network connection")
};

function translateWeatherError(error) {
    if (typeof error !== "string") return "";
    return Object.hasOwn(WEATHER_ERROR_TEXT, error) ? WEATHER_ERROR_TEXT[error] : error;
}

// the panel readout is a glyph and a temperature; these are the words for it
const WEATHER_CONDITION_TEXT = {
    Clear: _("Clear"),
    "Partly cloudy": _("Partly cloudy"),
    Cloudy: _("Cloudy"),
    Rain: _("Rain"),
    Snow: _("Snow"),
    Showers: _("Showers"),
    Thunderstorm: _("Thunderstorm"),
    Fair: _("Fair")
};

function weatherConditionWords(condition) {
    if (typeof condition !== "string") return "";
    const word = Object.hasOwn(WeatherFormat.WEATHER_CONDITIONS, condition) ?
        WeatherFormat.WEATHER_CONDITIONS[condition] : "";
    return Object.hasOwn(WEATHER_CONDITION_TEXT, word) ? WEATHER_CONDITION_TEXT[word] : word;
}

if (typeof module !== "undefined") {
    module.exports = { translateWeatherError, weatherConditionWords,
        WEATHER_ERROR_TEXT, WEATHER_CONDITION_TEXT };
}
