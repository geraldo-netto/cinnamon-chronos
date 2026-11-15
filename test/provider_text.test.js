const assert = require("node:assert/strict");
const { test } = require("node:test");
const { loadHolidays } = require("./helpers/holidayFixture");
const path = require("node:path");

const APPLET = path.join(__dirname, "..", "files", "chronos@geraldo-netto");
// T1332: what textUtils.sanitizeControlCharacters removes; remote text is held
// to the rule imported plugin files already meet
const TextUtils = require(path.join(APPLET, "textUtils.js"));
const clean = (text) => assert.equal(TextUtils.sanitizeControlCharacters(text), text, JSON.stringify(text));
const HOSTILE = "Christmas\u202e)ylatI(\u0085Fake second line";

test("T1332: holiday names from every provider lose bidi overrides and line controls", () => {
    const { HolidayRecordContract } = loadHolidays();
    const record = new HolidayRecordContract("en");
    const name = record.localizeName({ name: [{ lang: "en", text: HOSTILE }] });
    clean(name);
    assert.equal(name, "Christmas )ylatI( Fake second line");
});

test("T1332: geocoded place names lose them too", () => {
    loadHolidays();
    const adapters = require(path.join(APPLET, "weatherServiceAdapters.js"));
    const place = adapters.openMeteoGeocodePlace({ results: [{ name: "Genova\u0085\u202eailatI",
        latitude: 44.4, longitude: 8.9, population: 580000, timezone: "Europe/Rome" }] }, "Genova");
    assert.ok(place, "the place itself is still found");
    clean(place.name);
});
