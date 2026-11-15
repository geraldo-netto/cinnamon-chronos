// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

/* global imports */

const GjsImports = typeof imports === "undefined" ? globalThis.imports : imports;
const IS_NODE = typeof process !== "undefined" &&
    Boolean(process.versions && process.versions.node); // NOSONAR [S6582] -- accepted compatible form
const HolidayRecord = IS_NODE ?
    require("./holidayRecord") :
    GjsImports.ui.appletManager.applets["chronos@geraldo-netto"].holidayRecord;
const HolidayConstants = IS_NODE ?
    require("./holidayConstants") :
    GjsImports.ui.appletManager.applets["chronos@geraldo-netto"].holidayConstants;
const ERRORS = HolidayConstants.HOLIDAY_ERRORS;
const SOURCE_GROUPS = new Map([["country", 1], ["religion", 2], ["plugin", 3]]);

const PRIMARY_CALENDAR_ID = "builtin:country";

function sourceGroup(id) {
    return id === PRIMARY_CALENDAR_ID ? 0 : (SOURCE_GROUPS.get(id.split(":")[0]) || 4);
}

function compareAdapters(left, right) {
    const group = sourceGroup(left.id) - sourceGroup(right.id);
    if (group !== 0) return group;
    if (left.id === right.id) return 0;
    return left.id < right.id ? -1 : 1;
}

function enabledAdapter(adapter) {
    try {
        return adapter.enabled === true;
    } catch {
        return false;
    }
}

function validatedAdapterId(adapter) {
    const id = adapter?.id;
    if (typeof id !== "string" || id.length > 128 ||
        !/^[a-z][a-z0-9]*(?:[.:-][a-z0-9]+(?:-[a-z0-9]+)*)+$/.test(id)) {
        throw new Error("Calendar adapter requires a namespaced identifier");
    }
    return id;
}

function validateAdapter(adapter) {
    const id = validatedAdapterId(adapter);
    for (const field of ["name", "category"]) {
        if (!HolidayRecord.nonBlankText(adapter[field]) || adapter[field].length > 160) {
            throw new Error(`Calendar adapter requires bounded ${field} text`);
        }
    }
    if (typeof adapter.enabled !== "boolean" || typeof adapter.available !== "function" ||
        typeof adapter.getHolidays !== "function") {
        throw new Error("Calendar adapter requires enabled, available and getHolidays");
    }
    if (adapter.destroy !== undefined && typeof adapter.destroy !== "function") {
        throw new Error("Calendar adapter destroy must be a function");
    }
    return id;
}

function availableAdapter(adapter, year) {
    try {
        return adapter.available(year) === true;
    } catch {
        return false;
    }
}

function requestState(adapter, year, current) {
    const state = { adapter, answered: false, map: new Map(), error: "", provider: adapter.name };
    try {
        if (!adapter.enabled || !current()) return null;
        return adapter.available(year) === true ? state : null;
    } catch {
        state.answered = true;
        state.error = ERRORS.SERVICE_UNAVAILABLE;
        return state;
    }
}

function validMonthEntry(key, entry, year, month) {
    if (typeof key !== "string" || !new RegExp(`^${month}/(?:[1-9]|[12][0-9]|3[01])$`).test(key)) {
        return false;
    }
    const day = Number(key.split("/")[1]);
    const date = new Date(0);
    date.setUTCFullYear(year, month - 1, day);
    return entry && HolidayRecord.nonBlankText(entry.name) &&
        HolidayRecord.validHolidayFlags(entry.flags) && date.getUTCDate() === day;
}

function copyMonthMap(map, year, month) {
    if (!(map instanceof Map) || map.size > 31) {
        throw new Error("Invalid calendar month map");
    }
    const copy = new Map();
    for (const [key, entry] of map) {
        if (!validMonthEntry(key, entry, year, month)) {
            throw new Error("Invalid calendar month entry");
        }
        // a calendar may hand over a day it has already joined, so the copy is
        // bounded per line and per day, not as one name (T1285)
        copy.set(key, HolidayRecord.holidayCellEntry(entry.name, entry.flags));
    }
    return copy;
}

function acceptAnswer(state, map, error, provider, year, month) {
    state.answered = true;
    state.error = error ? ERRORS.INVALID_RESPONSE : "";
    if (HolidayConstants.isHolidayErrorCode(error)) {
        state.error = error;
    }
    const usableProvider = provider === "" ||
        (HolidayRecord.nonBlankText(provider) && provider.length <= 160);
    state.provider = usableProvider ? provider : state.adapter.name;
    try {
        state.map = copyMonthMap(map, year, month);
    } catch {
        state.map = new Map();
        state.error = ERRORS.INVALID_RESPONSE;
    }
}

// Identity is the calendar, the name and the civil date. A calendar repeating
// itself on one day is one entry; the same text from another calendar is a
// different observance and is never folded into the first. Sources already name
// themselves -- "Christmas Day (Christianity)", "Dinner (Family)" -- so this only
// acts when two calendars render identically, and adds the calendar's id.
function attributedName(owners, key, name, adapter) {
    const owner = owners.get(`${key}\n${name}`);
    if (owner === undefined || owner === adapter.id) {
        owners.set(`${key}\n${name}`, adapter.id);
        return name;
    }
    return `${name} [${adapter.id}]`;
}

// Which calendar failed, with its service: a healthy calendar's service is not
// named in a failure line, and a service shared by two calendars does not say
// which of them is broken (T1263).
// The primary country calendar is the one the month is about, so its service
// alone names it, as it always has. With no service known it is not named at
// all: its own name is an internal English default, and the translated reason
// already says what failed (T1350).
function failingSource(state) {
    const name = state.adapter.name;
    if (state.adapter.id === PRIMARY_CALENDAR_ID) return state.provider;
    return state.provider && state.provider !== name ? `${name} (${state.provider})` : name;
}

function joinStateEntries(map, owners, state) {
    for (const [key, entry] of state.map) {
        for (const name of entry.name.split("\n")) {
            map.set(key, HolidayRecord.joinHolidayEntry(map.get(key),
                attributedName(owners, key, name, state.adapter), entry.flags));
        }
    }
}

function combinedAnswer(states) {
    const map = new Map();
    const owners = new Map();
    const providers = new Set();
    const failing = new Set();
    let error = "";
    for (const state of states) {
        error = error || state.error;
        const source = state.error ? failingSource(state) : "";
        if (source) failing.add(source);
        if (state.provider) providers.add(state.provider);
        joinStateEntries(map, owners, state);
    }
    return { map, error, provider: Array.from(error ? failing : providers).join(", ") };
}

var CalendarRegistry = class CalendarRegistry { // NOSONAR [S3504] -- GJS importer export
    constructor() {
        this._adapters = new Map();
        this._generation = 0;
        this._destroyed = false;
    }

    register(adapter) {
        if (this._destroyed) {
            throw new Error("Calendar registry has been destroyed");
        }
        const generation = this._generation;
        const id = validateAdapter(adapter);
        if (this._destroyed || generation !== this._generation) {
            throw new Error("Calendar registry changed during registration");
        }
        if (this._adapters.has(id)) {
            throw new Error("Calendar adapter identifier is already registered");
        }
        if (this._adapters.size >= 64) {
            throw new Error("Calendar registry supports at most 64 adapters");
        }
        this._adapters.set(id, adapter);
        this._generation++;
    }

    unregister(id) {
        const adapter = this._adapters.get(id);
        if (!adapter) {
            return false;
        }
        this._adapters.delete(id);
        this._generation++;
        this._destroyAdapter(adapter);
        return true;
    }

    // Atomic ownership transfer: validate against a separate bounded map, then
    // install it without calling providers. The caller owns the removed adapters
    // on return and must dispose them after publishing its new selection state.
    replace(previous, adapters) {
        const generation = this._generation;
        const next = new Map(this._adapters);
        const removed = [...new Set(previous.map((id) => next.get(id)).filter(Boolean))];
        previous.forEach((id) => next.delete(id));
        for (const adapter of adapters) {
            const id = validateAdapter(adapter);
            if (next.has(id)) {
                throw new Error("Calendar adapter identifier is already registered");
            }
            next.set(id, adapter);
        }
        if (next.size > 64) {
            throw new Error("Calendar registry supports at most 64 adapters");
        }
        if (this._destroyed || generation !== this._generation) {
            throw new Error("Calendar registry changed during replacement");
        }
        this._adapters = next;
        this._generation++;
        const retained = new Set(next.values());
        return removed.filter((adapter) => !retained.has(adapter));
    }

    list(year) {
        const request = { generation: this._generation };
        const available = this._orderedAdapters().filter((adapter) =>
            this._current(request) && availableAdapter(adapter, year));
        return this._current(request) ? available : [];
    }

    get active() {
        const request = { generation: this._generation };
        const active = Array.from(this._adapters.values()).some((adapter) =>
            this._current(request) && enabledAdapter(adapter));
        return this._current(request) && active;
    }

    _orderedAdapters() {
        return Array.from(this._adapters.values()).sort(compareAdapters);
    }

    _current(request) {
        return !this._destroyed && request.generation === this._generation;
    }

    _emit(request) {
        if (!this._current(request) || request.dispatching ||
            request.states.some((state) => !state.answered)) {
            return;
        }
        const result = combinedAnswer(request.states);
        request.callback(result.map, result.error, result.provider);
    }

    _receive(request, state, map, error, provider) {
        if (this._current(request)) {
            acceptAnswer(state, map, error, provider, request.year, request.month);
            this._emit(request);
        }
    }

    _dispatch(request, state) {
        if (state.answered || !this._current(request)) {
            return;
        }
        try {
            state.adapter.getHolidays(request.year, request.month, (map, error, provider) =>
                this._receive(request, state, map, error, provider));
        } catch {
            this._receive(request, state, new Map(), ERRORS.SERVICE_UNAVAILABLE, state.adapter.name);
        }
    }

    _requestStates(request) {
        const states = [];
        const current = () => this._current(request);
        for (const adapter of this._orderedAdapters()) {
            if (!current()) return [];
            const state = requestState(adapter, request.year, current);
            if (!current()) return [];
            if (state) states.push(state);
        }
        return states;
    }

    getHolidays(year, month, callback) {
        if (this._destroyed) {
            return;
        }
        if (!Number.isInteger(year) || year < 1 || year > 9999 ||
            !Number.isInteger(month) || month < 1 || month > 12) {
            callback(new Map(), ERRORS.INVALID_RESPONSE, "");
            return;
        }
        const request = {
            year, month, callback, generation: this._generation, dispatching: true,
            states: []
        };
        request.states = this._requestStates(request);
        for (const state of request.states) {
            this._dispatch(request, state);
        }
        request.dispatching = false;
        this._emit(request);
    }

    _destroyAdapter(adapter) {
        if (typeof adapter.destroy !== "function") {
            return;
        }
        try {
            adapter.destroy();
        } catch {
            // A broken cleanup must not retain the other providers or revive callbacks.
        }
    }

    destroy() {
        if (this._destroyed) {
            return;
        }
        this._destroyed = true;
        this._generation++;
        const adapters = Array.from(this._adapters.values());
        this._adapters.clear();
        for (const adapter of adapters) {
            this._destroyAdapter(adapter);
        }
    }
};

if (typeof module !== "undefined") {
    module.exports = { CalendarRegistry };
}
