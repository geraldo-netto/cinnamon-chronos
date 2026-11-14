const { assert, test, path, APPLET_DIR, CoordinatorModule, WeatherText } = require("./helpers/appletFixture");
const { weatherAgeText, weatherCardModel } = require(path.join(APPLET_DIR, "6.0", "weatherCardModel.js"));
const { WeatherCardView } = require(path.join(APPLET_DIR, "6.0", "weatherCardView.js"));

function cardState(overrides = {}) {
    return { visible: true, location: "Genoa", units: "si", freshAt: 1000,
        reading: { temperatureC: 16, condition: "⛅" }, pending: false, error: "",
        place: { name: "Genoa", timezone: "Europe/Rome" }, ...overrides };
}

test("T1226: weather age is original fetch age with no final period", () => {
    for (const [seconds, expected] of [[0, "Updated just now"], [59, "Updated just now"],
        [60, "Updated 1 min ago"], [300, "Updated 5 min ago"], [3599, "Updated 59 min ago"],
        [3600, "Updated 1 h ago"], [86400, "Updated 1 day ago"], [172800, "Updated 2 days ago"]]) {
        assert.equal(weatherAgeText(1000, 1000 + seconds * 1000), expected);
    }
});

test("T1226: absent, invalid, future and overflowing ages are not fabricated", () => {
    for (const stamp of [null, undefined, NaN, Infinity, -Infinity, "1000", {}, Symbol("stamp")]) {
        assert.equal(weatherAgeText(stamp, 2000), "");
        assert.equal(weatherAgeText(1000, stamp), "");
    }
    assert.equal(weatherAgeText(2000, 1000), "");
    assert.equal(weatherAgeText(-Number.MAX_VALUE, Number.MAX_VALUE), "");
    assert.equal(weatherAgeText(0, 60000), "Updated 1 min ago");
});

test("T1226: local weather combines location, condition, temperature and timezone", () => {
    assert.deepEqual(weatherCardModel(cardState(), 301000), {
        visible: true, title: "Genoa · Today", temperature: "16°C",
        details: "Partly cloudy · Updated 5 min ago", status: "", timezone: "Europe/Rome"
    });
    const model = weatherCardModel(cardState({ units: "imperial" }), 301000);
    assert.equal(model.temperature, "61°F");
    assert.doesNotMatch(JSON.stringify(model), /Open-Meteo|Source:/);
});

test("T1226: weather states distinguish loading, unavailable, stale and disabled", () => {
    const loading = weatherCardModel(cardState({ reading: null, pending: true }), 301000);
    assert.equal(loading.status, "Loading weather");
    assert.equal(loading.details, "");
    assert.equal(loading.temperature, "");
    assert.equal(weatherCardModel(cardState({ reading: null }), 301000).status, "Weather unavailable");
    assert.equal(weatherCardModel(cardState({ error: "No network connection" }), 301000).status,
        "Last known reading · No network connection");
    assert.equal(weatherCardModel(cardState({ reading: null, error: "Location not found" }), 301000).status,
        "Location not found");
    assert.equal(weatherCardModel(cardState({ visible: false }), 301000).visible, false);
});

test("T1226: missing place uses saved query without inventing a timezone", () => {
    const query = weatherCardModel(cardState({ place: null }), 301000);
    assert.equal(query.title, "Genoa · Today");
    assert.equal(query.timezone, "");
    const empty = weatherCardModel({ visible: true }, 0);
    assert.equal(empty.title, "Weather · Today");
    assert.equal(empty.temperature, "");
    assert.equal(empty.status, "Weather unavailable");
});

test("T1226: malformed locations and readings do not cross the native label boundary", () => {
    for (const value of ["x".repeat(257), "bad\0city", "\ud800", null, 42, {}]) {
        const model = weatherCardModel(cardState({ location: value,
            place: { name: value, timezone: value }, reading: { temperatureC: typeof value === "number" ? NaN : value } }), 301000);
        assert.equal(model.title, "Weather · Today");
        assert.equal(model.timezone, "");
        assert.equal(model.temperature, "");
        assert.equal(model.details, "");
    }
});

test("T1226: unknown sky and unavailable age leave no empty separators", () => {
    assert.equal(weatherCardModel(cardState({ reading: { temperatureC: 16, condition: "?" },
        freshAt: null }), 301000).details, "");
    assert.equal(weatherCardModel(cardState({ freshAt: null }), 301000).details, "Partly cloudy");
});

test("T1226: card parents labels and skips unchanged writes", () => {
    const actors = [];
    const view = new WeatherCardView({ add_actor: actor => actors.push(actor) }, { now: () => 301000 });
    assert.equal(actors[0], view.actor);
    assert.ok(view.actor.children.includes(view.astronomyBox));
    view.update(cardState());
    assert.equal(view.details.text, "Partly cloudy · Updated 5 min ago");
    assert.equal(view.temperature.text, "16°C");
    assert.equal(view.status.visible, false);
    for (const label of [view.title, view.temperature, view.details, view.status, view.timezone]) {
        label.set_text = () => assert.fail("unchanged label rewritten");
    }
    view.update(cardState());
    view.destroy();
    view.update(cardState({ reading: null }));
    assert.doesNotThrow(() => view.destroy());
});

test("T1226: close during label notification fences remaining writes", () => {
    const view = new WeatherCardView({ add_actor() {} });
    view.title.set_text = () => view.destroy();
    view.temperature.set_text = () => assert.fail("closed label written");
    view.update(cardState());
    assert.equal(view.actor.visible, false);
});

test("T1226: coordinator borrows the timestamp for the exact displayed reading", () => {
    const reading = { temperatureC: 16, condition: "⛅" };
    const place = { name: "Genoa", timezone: "Europe/Rome" };
    const coordinator = new CoordinatorModule.AppletWeatherCoordinator({
        settings: () => ({ showWeather: true, location: "Genoa", units: "si" }),
        weatherProvider: {
            placeFor: () => place,
            readingTimeFor(query, current) {
                assert.equal(query, "Genoa");
                assert.equal(current, reading);
                return 1000;
            }
        }
    });
    coordinator.reading = reading;
    assert.deepEqual(coordinator.presentation(), cardState());
});


test("T1228: multiline source values become one display paragraph without mutation", () => {
    const name = "Genoa\n" + "X\n".repeat(80);
    const state = cardState({ location: name, place: { name, timezone: "Europe/Rome\n" },
        error: "Service\nunavailable" });
    const before = JSON.stringify(state);
    const model = weatherCardModel(state, 301000);
    assert.equal(model.title, name.trim().replace(/\s+/g, " ") + " · Today");
    assert.equal(model.status, "Last known reading · Service unavailable");
    assert.equal(model.timezone, "Europe/Rome");
    assert.equal(JSON.stringify(state), before);
    const query = weatherCardModel(cardState({ place: null, location: "Genoa\nItaly" }), 301000);
    assert.equal(query.title, "Genoa Italy · Today");
});


test("T1229: unknown timezone is hidden and native resolution is cached", () => {
    const calls = [];
    const view = new WeatherCardView({ add_actor() {} }, {
        resolveTimezone(candidate) {
            calls.push(candidate);
            return candidate === "Europe/Rome" ? candidate : "";
        }
    });
    const invalid = cardState({ place: { name: "Genoa", timezone: "Broken/Zone" } });
    view.update(invalid);
    assert.equal(view.timezone.text, "");
    assert.equal(view.timezone.visible, false);
    view.update(invalid);
    assert.deepEqual(calls, ["Broken/Zone"]);
    view.update(cardState());
    assert.equal(view.timezone.text, "Europe/Rome");
    view.refreshTimezone();
    view.update(cardState());
    assert.deepEqual(calls, ["Broken/Zone", "Europe/Rome", "Europe/Rome"]);
    view.destroy();
    view.refreshTimezone();
    assert.equal(view._timezoneCandidate, null);
    assert.equal(view._timezoneLabel, "");
});


test("T1230: inherited translation-map keys remain plain unknown input", () => {
    for (const key of ["constructor", "toString", "__proto__", "hasOwnProperty"]) {
        assert.equal(WeatherText.translateWeatherError(key), key);
        assert.equal(WeatherText.weatherConditionWords(key), "");
        const model = weatherCardModel(cardState({ reading: null, error: key }), 301000);
        assert.equal(model.status, key);
        assert.equal(typeof model.status, "string");
    }
});


test("T1229: native resolver rejection leaves no timezone label", () => {
    const native = global.imports.gi.GLib.TimeZone;
    const resolve = native.new_identifier;
    try {
        native.new_identifier = () => null;
        const view = new WeatherCardView({ add_actor() {} });
        view.update(cardState());
        assert.equal(view.timezone.text, "");
        assert.equal(view.timezone.visible, false);
        view.update(cardState({ place: null }));
        assert.equal(view.timezone.text, "");
        view.destroy();
    } finally {
        native.new_identifier = resolve;
    }
});

test("T1229: closure during timezone resolution does not retain its result", () => {
    const view = new WeatherCardView({ add_actor() {} }, { resolveTimezone() {
        view.destroy();
        return "Europe/Rome";
    } });
    view.update(cardState());
    assert.equal(view._timezoneCandidate, null);
    assert.equal(view._timezoneLabel, "");
    assert.equal(view.timezone.text, "");
});


test("T1230: malformed condition objects cannot run property-key coercion", () => {
    for (const condition of [null, undefined, 42, Symbol("sky"), ["☀"],
        JSON.parse('{"toString":null,"valueOf":null}')]) {
        assert.equal(WeatherText.weatherConditionWords(condition), "");
        assert.equal(WeatherText.translateWeatherError(condition), "");
        const model = weatherCardModel(cardState({ reading: { temperatureC: 16, condition } }), 301000);
        assert.equal(model.details, "Updated 5 min ago");
    }
});
