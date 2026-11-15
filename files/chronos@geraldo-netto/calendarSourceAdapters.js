// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

/* global imports */

const IS_NODE = typeof process !== "undefined" &&
    Boolean(process.versions && process.versions.node);
const APPLET_MODULES = IS_NODE ? null :
    imports.ui.appletManager.applets["chronos@geraldo-netto"];
function sibling(name) {
    return APPLET_MODULES ? APPLET_MODULES[name] : require("./" + name);
}
const Constants = sibling("holidayConstants");
const Religious = sibling("religiousHolidays");
const PluginData = sibling("calendarPluginData");
const HolidayRecord = sibling("holidayRecord");
const TextUtils = sibling("textUtils");

function validCountrySelection(row) {
    if (!row || typeof row !== "object" || Array.isArray(row)) return null;
    const enabled = Object.hasOwn(row, "enabled") ? row.enabled : true;
    const rawRegion = Object.hasOwn(row, "region") ? row.region : "global";
    if (typeof enabled !== "boolean" || typeof rawRegion !== "string" ||
        !Constants.SUPPORTED_COUNTRIES.includes(row.country)) return null;
    const region = Constants.listedRegion(row.country, rawRegion);
    if (region === null) return null;
    return { country: row.country, region, enabled };
}

function countrySelections(rows) {
    if (!Array.isArray(rows)) return [];
    const selected = new Map();
    for (const row of rows.slice(0, 64)) {
        const value = validCountrySelection(row);
        if (!value) continue;
        const key = `${value.country}:${value.region}`;
        if (!selected.has(key)) selected.set(key, value);
    }
    return [...selected.values()].filter((value) => value.enabled).slice(0, 16)
        .map(({ country, region }) => ({ country, region }));
}

// A country's cache joins its own same-day names into one entry, so the label
// goes on every line: the registry splits them, and an unlabelled line would
// read as a primary-country holiday (T1262).
// The name makes room for the label, so a long one cannot push the label off
// the line its bound allows (T1306).
function labelledLine(line, label) {
    const suffix = ` (${label})`;
    const room = Math.max(1, HolidayRecord.MAX_HOLIDAY_NAME_LENGTH - Array.from(suffix).length);
    return TextUtils.clampText(line, room) + suffix;
}

function publicMonthMap(map, label) {
    const result = new Map();
    for (const [key, entry] of map) {
        const name = label ?
            entry.name.split("\n").map((line) => labelledLine(line, label)).join("\n") : entry.name;
        result.set(key, Constants.monthHolidayEntry(name, entry.flags));
    }
    return result;
}

function publicCalendar(id, provider, label = "") {
    return {
        id, name: label || "Public holidays", category: "country",
        get enabled() { return provider.active; },
        available: () => true,
        getHolidays(year, month, callback) {
            provider.getHolidays(year, month, (map, error, source) =>
                callback(publicMonthMap(map, label), error, source));
        },
        retryFailed: (onUpdated) => provider.retryFailed(onUpdated),
        destroy: () => provider.destroy()
    };
}

function religiousCalendar(id, translate) {
    return {
        id: `religion:${id}`, name: id, category: "religious", enabled: true,
        available: (year) => Religious.uncoveredReligions(year, [id]).length === 0,
        getHolidays(year, month, callback) {
            callback(Religious.monthMap(year, month, [id], translate), "", "");
        }
    };
}

function manifestCalendar(manifest) {
    return {
        id: `plugin:${manifest.id}`, name: manifest.name, category: manifest.category,
        enabled: true,
        available: (year) => PluginData.manifestAvailable(manifest, year),
        getHolidays(year, month, callback) {
            callback(PluginData.manifestMonthMap(manifest, year, month), "", "");
        }
    };
}

// In the session's message language, with English behind it for a language
// ICU has no region names for (T1264). The locale module is looked up when a
// name is asked for: it reads GLib at load time.
function countryCalendarName(country, region, language = sibling("localeQuery").messageLanguage()) {
    const name = new Intl.DisplayNames([language, "en"], { type: "region" })
        .of(Constants.COUNTRY_TO_ISO2[country]);
    if (region === "global") return name;
    // an OpenHolidays key is no place name (li-li is Lisboa); ISO codes read as
    // their usual abbreviations (T1327)
    const place = Constants.OPEN_HOLIDAYS_SUBDIVISION_NAMES[country]?.[region];
    return `${name} / ${place || region.toUpperCase()}`;
}

if (typeof module !== "undefined") {
    module.exports = { countrySelections, publicCalendar, religiousCalendar,
        manifestCalendar, countryCalendarName };
}
