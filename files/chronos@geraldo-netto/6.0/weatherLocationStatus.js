// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

/* global imports */

// The settings dialog runs in another process and cannot ask this one what the
// saved weather location resolved to. The runtime publishes its last settled
// answer -- the query it answered, the place, the error and the reading's fetch
// time -- to one small file; the Weather page reads it and shows it only while
// its query is the saved one. Settings never geocodes anything itself.
const WeatherFormat = require("./weatherFormat");
const IoUtils = require("./ioUtils");

var WEATHER_LOCATION_STATUS_VERSION = 1; // NOSONAR [S3504] -- GJS importer export
// One file per applet instance: the applet may sit on several panels with
// different locations, and each Weather page answers for its own (T1260).
// chronos_settings_weather_status.py names the same file from its settings
// file's stem, which is the instance id.
const INSTANCE_ID = /^[A-Za-z0-9_-]{1,64}$/;

function weatherLocationStatusFile(instanceId) {
    if (typeof instanceId !== "string" && !Number.isInteger(instanceId)) return "";
    const id = String(instanceId);
    return INSTANCE_ID.test(id) ? `weather-location-status-${id}.json` : "";
}

// one display paragraph, the way the popup's card shows the same values
function statusText(value) {
    return WeatherFormat.normalizeWeatherLocation(value).replace(/\s+/g, " ");
}

function statusPlace(place) {
    const name = statusText(place?.name);
    if (!name) return null;
    return { name, timezone: statusText(place.timezone) };
}

// A pending answer is no answer, and with weather off or no saved query there
// is nothing the page could match.
function weatherLocationStatusRecord(state) {
    const query = statusText(state.location);
    if (!state.visible || state.pending || !query) return null;
    return {
        version: WEATHER_LOCATION_STATUS_VERSION,
        query,
        place: statusPlace(state.place),
        error: statusText(state.error),
        freshAt: Number.isFinite(state.freshAt) ? state.freshAt : null
    };
}

class WeatherLocationStatusPublisher {
    constructor(write) {
        this._write = write;
        this._last = "";
    }

    // Unchanged answers are not rewritten: the periodic refresh settles the
    // same place every half hour.
    publish(state) {
        if (!this._write) return;
        const record = weatherLocationStatusRecord(state);
        if (!record) return;
        const text = JSON.stringify(record);
        if (text === this._last) return;
        this._last = text;
        this._write(record);
    }

    destroy() {
        this._write = null;
    }
}

function writeWeatherLocationStatus(record, instanceId) {
    const name = weatherLocationStatusFile(instanceId);
    if (!name) return;
    const GLib = imports.gi.GLib;
    const Gio = imports.gi.Gio;
    const directory = GLib.build_filenamev([GLib.get_user_cache_dir(), "chronos@geraldo-netto"]);
    GLib.mkdir_with_parents(directory, 0o700);
    const file = Gio.File.new_for_path(GLib.build_filenamev([directory, name]));
    IoUtils.writeJsonFileAsync(file, record);
}

if (typeof module !== "undefined") {
    module.exports = { WEATHER_LOCATION_STATUS_VERSION, weatherLocationStatusFile,
        weatherLocationStatusRecord, WeatherLocationStatusPublisher, writeWeatherLocationStatus };
}
