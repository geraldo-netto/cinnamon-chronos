// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

/* global imports */
/* eslint camelcase: "off" */

// The calendar-facing provider contract and its source registry. The facade
// narrows HolidayService to place selection and month retrieval; the aggregate
// composes country, religious and installed calendar adapters through that same
// contract. File access and HTTP remain in the injected loader and providers.

const IS_NODE = typeof process !== "undefined" &&
    Boolean(process.versions && process.versions.node); // NOSONAR [S6582] -- accepted compatible form
const APPLET_MODULES = IS_NODE ?
    null : imports.ui.appletManager.applets["chronos@geraldo-netto"];

function sibling(name) {
    return APPLET_MODULES ? APPLET_MODULES[name] : require("./" + name); // NOSONAR [S7773] -- the Node guard is APPLET_MODULES
}

const HolidayConstants = sibling("holidayConstants");
const ReligiousHolidays = sibling("religiousHolidays");
const CalendarRegistry = sibling("calendarRegistry").CalendarRegistry;
const CalendarAdapters = sibling("calendarSourceAdapters");
const TextUtils = sibling("textUtils");
const Diagnostics = sibling("diagnostics");

const GLOBAL_REGION = HolidayConstants.GLOBAL_REGION;

var HolidayProviderFacade = class HolidayProviderFacade { // NOSONAR [S3504] -- GJS importer export
    constructor(provider) {
        this._provider = provider;
    }

    get country() {
        return this._provider.country;
    }

    // whether this provider has anything to annotate: the calendar gates on
    // this, never on country-truthiness
    get active() {
        return Boolean(this._provider.country);
    }

    destroy() {
        this._provider.destroy();
    }

    clearPlace() {
        this._provider.clearPlace();
    }

    setPlace(country, region = GLOBAL_REGION, onUpdated) { // NOSONAR [S1788] -- accepted compatible form
        this._provider.setPlace(country, region, onUpdated);
    }

    getHolidays(year, month, callback) {
        this._provider.getHolidays(year, month, callback);
    }

    retryFailed(onUpdated) {
        this._provider.retryFailed(onUpdated);
    }
};

// Keeps the existing provider entry point while aggregating every selected
// source. Registry ordering preserves the primary country's names first;
// each adapter owns its coverage and attribution. Religious catalogue memos
// remain shared across instances and are released at teardown.
var ReligiousHolidayProvider = class ReligiousHolidayProvider { // NOSONAR [S3504] -- GJS importer export
    constructor(provider, enabledIds = [], translateName = (text) => text, options = {}) {
        this._base = provider;
        this._translateName = translateName;
        this._registry = new CalendarRegistry();
        this._registry.register(CalendarAdapters.publicCalendar("builtin:country", provider));
        this._religionAdapters = [];
        this._countryAdapters = [];
        this._pluginAdapters = [];
        this._countries = [];
        this._region = GLOBAL_REGION;
        this._createCountry = options.createCountry;
        this._pluginLoader = options.pluginLoader;
        this._destroyed = false;
        this._placeGeneration = 0;
        this._countriesGeneration = 0;
        // Preparation identity is separate from the committed sources' notifier:
        // a failed replacement must leave their asynchronous updates usable.
        this._activeCountriesGeneration = 0;
        this.setEnabledIds(enabledIds);
    }

    get country() {
        return this._base.country;
    }

    get active() {
        return this._registry.active;
    }

    setEnabledIds(enabledIds) {
        if (this._destroyed) return;
        this._enabledIds = ReligiousHolidays.enabledReligionIds(enabledIds);
        const adapters = this._enabledIds.map((id) =>
            CalendarAdapters.religiousCalendar(id, this._translateName));
        this._religionAdapters = this._replaceAdapters(this._religionAdapters, adapters);
    }

    destroy() {
        if (this._destroyed) return;
        this._destroyed = true;
        this._pluginLoader?.destroy();
        this._registry.destroy();
        // The catalogue's memos are module scope and shared by every applet
        // instance, so nothing else would ever drop them: without this they
        // outlive the last applet for the rest of the login session.
        ReligiousHolidays.releaseMemos();
    }

    clearPlace() {
        if (this._destroyed) return;
        this._placedCountry = "";
        this._placeGeneration++;
        this._base.clearPlace();
        this._region = GLOBAL_REGION;
        this._rebuildCountries();
    }

    setPlace(country, stored, onUpdated) {
        if (this._destroyed) return;
        // A stored region the tables do not list would reach Enrico verbatim and
        // come back as a national answer cached under it (T1287).
        const listed = stored === undefined ? GLOBAL_REGION : HolidayConstants.listedRegion(country, stored);
        if (listed === null) {
            Diagnostics.logSafely("log", `holiday region for ${country} is not listed; using nationwide holidays`);
        }
        const region = listed || GLOBAL_REGION;
        // the additional countries depend on the primary place only through
        // the pair they skip; the same place rebuilding them dropped their
        // requests and failure status (T1323)
        const samePlace = Boolean(country) && country === this._placedCountry && region === this._region;
        this._placedCountry = country;
        const generation = ++this._placeGeneration;
        const update = this._deferredUpdate(onUpdated, () => generation === this._placeGeneration);
        this._base.setPlace(country, region, update.notify);
        this._region = region;
        if (!samePlace) this._rebuildCountries(update.notify, false);
        update.publish(false);
    }

    // Synchronous cache answers must not expose a registry still being rebuilt.
    // Later asynchronous answers use the same notifier until their selection ends.
    _deferredUpdate(onUpdated = () => {}, current) {
        let published = false;
        let requested = false;
        const notify = () => {
            if (!published) {
                requested = true;
                return;
            }
            if (!this._destroyed && current()) onUpdated();
        };
        return { notify, publish(force) {
            published = true;
            if (force || requested) notify();
        } };
    }

    _replaceAdapters(previous, adapters) {
        previous.forEach((id) => this._registry.unregister(id));
        adapters.forEach((adapter) => this._registry.register(adapter));
        return adapters.map((adapter) => adapter.id);
    }

    // the main country and every additional one ask again for the years that
    // failed, once the network is back (T1320)
    retryFailed(onUpdated = () => {}) {
        if (this._destroyed) return;
        this._base.retryFailed(onUpdated);
        for (const calendar of this._countryCalendars || []) calendar.retryFailed(onUpdated);
    }

    setCountries(rows, onUpdated) {
        if (this._destroyed) return;
        this._countries = CalendarAdapters.countrySelections(rows);
        this._rebuildCountries(onUpdated);
    }

    _rebuildCountries(onUpdated = () => {}, forceUpdate = true) {
        if (this._destroyed) return;
        const generation = ++this._countriesGeneration;
        const update = this._deferredUpdate(onUpdated, () => generation === this._activeCountriesGeneration);
        const changed = this._createCountry ? this._registerCountries(update.notify, generation) : false;
        if (!this._createCountry) this._activeCountriesGeneration = generation;
        update.publish(forceUpdate || changed);
    }

    _countriesCurrent(generation) {
        return !this._destroyed && generation === this._countriesGeneration;
    }

    _registerCountries(onUpdated, generation) {
        // Preparation owns every child immediately after its factory returns.
        // The registry owns them only after replacement succeeds. Old adapters
        // stay registered until that transfer, including all preparation faults.
        const provisional = [];
        try {
            const adapters = this._prepareCountries(onUpdated, generation, provisional);
            if (!this._countriesCurrent(generation)) return false;
            const removed = this._registry.replace(this._countryAdapters, adapters);
            provisional.length = 0;
            this._countryAdapters = adapters.map((adapter) => adapter.id);
            this._countryCalendars = adapters;
            this._activeCountriesGeneration = generation;
            const changed = removed.length > 0 || adapters.length > 0;
            this._releaseCountries(removed);
            return changed;
        } finally {
            this._releaseCountries(provisional);
        }
    }

    _prepareCountries(onUpdated, generation, provisional) {
        const rows = this._countries.filter(({ country, region }) =>
            country !== this.country || region !== this._region);
        const adapters = [];
        for (const row of rows) {
            const adapter = this._countryAdapter(row, onUpdated, generation, provisional);
            if (!this._countriesCurrent(generation)) break;
            adapters.push(adapter);
        }
        return adapters;
    }

    _countryAdapter({ country, region }, onUpdated, generation, provisional) {
        const provider = this._createCountry(country, region);
        provisional.push(provider);
        if (!this._countriesCurrent(generation)) return null;
        provider.setPlace(country, region, onUpdated);
        if (!this._countriesCurrent(generation)) return null;
        return CalendarAdapters.publicCalendar(`country:${country}:${region}`, provider,
            CalendarAdapters.countryCalendarName(country, region));
    }

    _releaseCountries(providers) {
        // Remove local ownership before cleanup can reenter selection or throw.
        for (const provider of providers.splice(0)) {
            try {
                provider.destroy();
            } catch (error) {
                Diagnostics.logSafely("logError", error);
            }
        }
    }

    setPluginIds(ids, onUpdated = () => {}) {
        if (this._destroyed) return;
        this._pluginAdapters = this._replaceAdapters(this._pluginAdapters, []);
        if (!this._pluginLoader) return;
        this._pluginLoader.load(ids, (manifests) => {
            if (this._destroyed) return;
            this._pluginAdapters = this._replaceAdapters(this._pluginAdapters,
                manifests.map(CalendarAdapters.manifestCalendar));
            onUpdated();
        });
    }

    getHolidays(year, month, callback) {
        this._registry.getHolidays(TextUtils.numericInput(year), TextUtils.numericInput(month), callback);
    }
};

if (typeof module !== "undefined") {
    module.exports = { HolidayProviderFacade, ReligiousHolidayProvider };
}
