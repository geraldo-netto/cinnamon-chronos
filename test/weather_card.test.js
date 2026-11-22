const { assert, test, path, APPLET_DIR, CoordinatorModule, WeatherText } = require("./helpers/appletFixture");
const { weatherAgeText, weatherCardActions, weatherCardModel } = require(path.join(APPLET_DIR, "6.0", "weatherCardModel.js"));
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
        visible: true, title: "Genoa", temperature: "16°C",
        details: "Partly cloudy · Updated 5 min ago", status: "", timezone: "Europe/Rome",
        retry: false, settings: false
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
    assert.equal(query.title, "Genoa");
    assert.equal(query.timezone, "");
    const empty = weatherCardModel({ visible: true }, 0);
    assert.equal(empty.title, "Weather");
    assert.equal(empty.temperature, "");
    assert.equal(empty.status, "Weather unavailable");
});

test("T1226: malformed locations and readings do not cross the native label boundary", () => {
    for (const value of ["x".repeat(257), "bad\0city", "\ud800", null, 42, {}]) {
        const model = weatherCardModel(cardState({ location: value,
            place: { name: value, timezone: value }, reading: { temperatureC: typeof value === "number" ? NaN : value } }), 301000);
        assert.equal(model.title, "Weather");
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
    assert.equal(view.title.text, "Genoa (Europe/Rome)");
    assert.equal(view.timezone, undefined, "the zone is in the heading, not a line of its own");
    for (const label of [view.title, view.temperature, view.details, view.status]) {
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
    assert.deepEqual(coordinator.presentation(), cardState({ retrying: false }));
});


test("T1228: multiline source values become one display paragraph without mutation", () => {
    const name = "Genoa\n" + "X\n".repeat(80);
    const state = cardState({ location: name, place: { name, timezone: "Europe/Rome\n" },
        error: "Service\nunavailable" });
    const before = JSON.stringify(state);
    const model = weatherCardModel(state, 301000);
    assert.equal(model.title, name.trim().replace(/\s+/g, " "));
    assert.equal(model.status, "Last known reading · Service unavailable");
    assert.equal(model.timezone, "Europe/Rome");
    assert.equal(JSON.stringify(state), before);
    const query = weatherCardModel(cardState({ place: null, location: "Genoa\nItaly" }), 301000);
    assert.equal(query.title, "Genoa Italy");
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
    assert.equal(view.title.text, "Genoa", "an unrecognized zone leaves the place on its own");
    view.update(invalid);
    assert.deepEqual(calls, ["Broken/Zone"]);
    view.update(cardState());
    assert.equal(view.title.text, "Genoa (Europe/Rome)");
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
        assert.equal(view.title.text, "Genoa");
        view.update(cardState({ place: null }));
        assert.equal(view.title.text, "Genoa");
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
    assert.equal(view.title.text, "");
});

test("the heading names the place with its zone, and a place carrying %s stays literal", () => {
    const view = new WeatherCardView({ add_actor() {} }, { resolveTimezone: zone => zone });
    view.update(cardState({ place: { name: "100%s Town", timezone: "America/Sao_Paulo" } }));
    assert.equal(view.title.text, "100%s Town (America/Sao_Paulo)");
    assert.equal(view.temperature.text, "16°C");
    view.update(cardState({ place: null, location: "Genoa" }));
    assert.equal(view.title.text, "Genoa", "a saved query with no resolved place has no zone");
    view.destroy();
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


test("T1231: recovery actions follow the failure they recover from", () => {
    const cases = [
        [{}, { retry: false, settings: false }],
        [{ error: "Weather service unavailable" }, { retry: true, settings: true }],
        [{ error: "Weather service unavailable", reading: null }, { retry: true, settings: true }],
        [{ error: "Location not found" }, { retry: false, settings: true }],
        [{ error: "Set a weather location" }, { retry: false, settings: true }],
        [{ error: "No network connection" }, { retry: false, settings: true }],
        [{ error: "Weather service unavailable", retrying: true }, { retry: false, settings: true }],
        [{ reading: null, pending: true }, { retry: false, settings: false }],
        [{ error: "Weather service unavailable", visible: false }, { retry: false, settings: false }]
    ];
    for (const [overrides, expected] of cases) {
        assert.deepEqual(weatherCardActions(cardState(overrides)), expected, JSON.stringify(overrides));
    }
});

test("T1231: a pending retry says loading and keeps the last good age", () => {
    const retrying = weatherCardModel(cardState({ error: "Weather service unavailable", retrying: true }), 301000);
    assert.equal(retrying.status, "Last known reading · Loading weather");
    assert.equal(retrying.details, "Partly cloudy · Updated 5 min ago");
    assert.equal(weatherCardModel(cardState({ reading: null, retrying: true }), 301000).status,
        "Loading weather");
});

function actionCard(focused = null) {
    const calls = [];
    const stage = { focus: focused, get_key_focus() { return this.focus; } };
    const view = new WeatherCardView({ add_actor() {} }, {
        now: () => 301000, focusStage: stage,
        onRetry: () => calls.push("retry"), onSettings: () => calls.push("settings"),
        focusFallback: () => calls.push("fallback")
    });
    for (const button of [view.retryButton, view.settingsButton]) {
        button.grab_key_focus = () => {
            calls.push(["focus", button.label, button.visible]);
            stage.focus = button;
        };
    }
    return { view, calls, stage };
}

test("T1231: card actions are labelled buttons that route their activation", () => {
    const { view, calls } = actionCard();
    assert.equal(view.retryButton.label, "Try again");
    assert.equal(view.settingsButton.label, "Weather settings");
    assert.ok(view.retryButton.can_focus && view.settingsButton.can_focus);
    assert.equal(view.actions.visible, false);
    view.update(cardState({ error: "Weather service unavailable" }));
    assert.ok(view.actions.visible && view.retryButton.visible && view.settingsButton.visible);
    view.retryButton.fire("clicked");
    view.settingsButton.fire("clicked");
    assert.deepEqual(calls, ["retry", "settings"]);
    view.update(cardState());
    assert.equal(view.actions.visible, false);
    assert.equal(view.retryButton.visible, false);
});

test("T1231: hiding a focused action keeps a keyboard target", () => {
    const { view, calls, stage } = actionCard();
    view.update(cardState({ error: "Weather service unavailable" }));
    stage.focus = view.retryButton;
    view.update(cardState({ error: "Weather service unavailable", retrying: true }));
    assert.deepEqual(calls, [["focus", "Weather settings", true]], "focus lands on a visible neighbour");
    assert.equal(view.retryButton.visible, false);
    view.update(cardState());
    assert.deepEqual(calls.at(-1), "fallback", "no action left: focus returns to the calendar");
    assert.equal(view.settingsButton.visible, false);
});

test("T1231: destroyed card actions are inert and released", () => {
    const { view, calls } = actionCard();
    view.update(cardState({ error: "Weather service unavailable" }));
    view.destroy();
    view.retryButton.fire("clicked");
    view.settingsButton.fire("clicked");
    assert.deepEqual(calls, []);
    assert.equal(view._onRetry, null);
    assert.equal(view._onSettings, null);
    assert.equal(view._focusFallback, null);
});

test("T1231: focus fallback that closes the card stops the remaining writes", () => {
    const { view, stage } = actionCard();
    view.update(cardState({ error: "Weather service unavailable" }));
    stage.focus = view.settingsButton;
    view._focusFallback = () => view.destroy();
    view.update(cardState());
    assert.equal(view.settingsButton.visible, true, "a closed card is not written");
});

function retryCoordinator(retryNow) {
    const changes = [];
    const coordinator = new CoordinatorModule.AppletWeatherCoordinator({
        settings: () => ({ showWeather: true, location: "Genoa", units: "si" }),
        weatherProvider: { retryNow, placeFor: () => null, readingTimeFor: () => null },
        onChanged: () => changes.push("changed"),
        guard: (_name, action) => action()
    });
    return { coordinator, changes };
}

test("T1231: the coordinator refuses duplicate clicks until the retry settles", () => {
    const reports = [];
    const { coordinator } = retryCoordinator((settings, report) => {
        reports.push([settings.location, report]);
        return true;
    });
    assert.equal(coordinator.retry(), true);
    assert.equal(coordinator.presentation().retrying, true);
    assert.equal(coordinator.retry(), false, "T1231: duplicate pending click is rejected");
    assert.equal(reports.length, 1);
    reports[0][1](null, "", "", true);
    assert.equal(coordinator.retrying, true, "a pending notice is not the answer");
    reports[0][1]({ temperatureC: 16 }, "", "Open-Meteo", false);
    assert.equal(coordinator.retrying, false);
    coordinator.pending = true;
    assert.equal(coordinator.retry(), false, "no retry beside a first fetch still loading");
});

test("T1231: a refused or raising retry does not leave the card waiting", () => {
    assert.equal(retryCoordinator(() => false).coordinator.retry(), false);
    const { coordinator } = retryCoordinator(() => {
        throw new Error("provider failed");
    });
    assert.throws(() => coordinator.retry(), /provider failed/);
    assert.equal(coordinator.retrying, false);
});

const WeatherLocationStatus = require(path.join(APPLET_DIR, "6.0", "weatherLocationStatus.js"));

test("T1178: only a settled answer for a saved query is published", () => {
    const record = WeatherLocationStatus.weatherLocationStatusRecord;
    assert.equal(record(cardState({ pending: true })), null, "a pending answer is no answer");
    assert.equal(record(cardState({ visible: false })), null);
    assert.equal(record(cardState({ location: "  " })), null);
    assert.deepEqual(record(cardState({ location: " Genoa\n", place: { name: "Genoa\nLiguria", timezone: 7 } })), {
        version: 1, query: "Genoa", place: { name: "Genoa Liguria", timezone: "" }, error: "", freshAt: 1000
    });
    assert.deepEqual(record(cardState({ place: null, error: "Location not found", freshAt: NaN })), {
        version: 1, query: "Genoa", place: null, error: "Location not found", freshAt: null
    });
});

test("T1178: the publisher writes changed answers once and nothing after teardown", () => {
    const writes = [];
    const publisher = new WeatherLocationStatus.WeatherLocationStatusPublisher(record => writes.push(record));
    publisher.publish(cardState());
    publisher.publish(cardState());
    publisher.publish(cardState({ pending: true }));
    assert.equal(writes.length, 1, "the periodic refresh of the same place is not rewritten");
    publisher.publish(cardState({ location: "Lisbon", place: null }));
    assert.equal(writes.at(-1).query, "Lisbon");
    publisher.destroy();
    publisher.publish(cardState({ location: "Oslo" }));
    assert.equal(writes.length, 2, "T1178: a torn-down applet publishes nothing");
});

test("T1178: the coordinator publishes settled statuses, never pending notices", () => {
    const published = [];
    const coordinator = new CoordinatorModule.AppletWeatherCoordinator({
        settings: () => ({ showWeather: true, location: "Genoa", units: "si" }),
        weatherProvider: { placeFor: () => ({ name: "Genoa", timezone: "Europe/Rome" }), readingTimeFor: () => 5 },
        onChanged() {},
        guard: (_name, action) => action(),
        publishStatus: state => published.push(state)
    });
    coordinator.setStatus(null, "", "", true);
    assert.equal(published.length, 0);
    coordinator.setStatus(null, "Location not found", "");
    assert.equal(published.at(-1).error, "Location not found");
    assert.equal(published.at(-1).place.name, "Genoa");
});

test("T1178: the status writer creates a private cache directory", () => {
    const calls = [];
    const { GLib, Gio } = global.imports.gi;
    const originals = { mkdir: GLib.mkdir_with_parents, cache: GLib.get_user_cache_dir,
        File: Gio.File, flags: Gio.FileCreateFlags };
    GLib.mkdir_with_parents = (dir, mode) => calls.push(["mkdir", dir, mode]);
    GLib.get_user_cache_dir = () => "/private/cache";
    Gio.File = { new_for_path: (file) => ({ file, replace_contents_async(bytes) {
        calls.push(["write", this.file, JSON.parse(new TextDecoder().decode(bytes)).query]);
    } }) };
    Gio.FileCreateFlags = { REPLACE_DESTINATION: 1 };
    try {
        WeatherLocationStatus.writeWeatherLocationStatus({ version: 1, query: "Genoa" }, 7);
        for (const unsafe of ["../7", "", "7.json", "a".repeat(65), null]) {
            WeatherLocationStatus.writeWeatherLocationStatus({ version: 1, query: "Genoa" }, unsafe);
        }
    } finally {
        Object.assign(GLib, { mkdir_with_parents: originals.mkdir, get_user_cache_dir: originals.cache });
        Object.assign(Gio, { File: originals.File, FileCreateFlags: originals.flags });
    }
    assert.deepEqual(calls, [["mkdir", "/private/cache/chronos@geraldo-netto", 0o700],
        ["write", "/private/cache/chronos@geraldo-netto/weather-location-status-7.json", "Genoa"]],
    "T1260: one file per instance, and an unsafe instance id writes nothing");
});

// T1349: one ellipsized line cut long zones off the heading that shows them
test("T1349: the place and zone heading wraps instead of cutting the zone", () => {
    const view = new WeatherCardView({ add_actor() {} });
    const text = view.title.get_clutter_text();
    assert.equal(text.line_wrap, true);
    assert.equal(text.line_wrap_mode, global.imports.gi.Pango.WrapMode.WORD_CHAR);
    assert.equal(text.ellipsize, global.imports.gi.Pango.EllipsizeMode.NONE);
    view.destroy();
});

test("T1359: a changed weather label invalidates its unallocated text request", () => {
    const view = new WeatherCardView({ add_actor() {} });
    const text = view.temperature.get_clutter_text();
    let relayouts = 0;
    text.has_allocation = () => false;
    text.queue_relayout = () => { relayouts++; };
    view.update(cardState());
    assert.equal(relayouts, 1, "a hidden reading must discard the cached width");
    view.update(cardState());
    assert.equal(relayouts, 1, "an unchanged reading keeps its measurement");
    text.has_allocation = () => true;
    view.update(cardState({ reading: { temperatureC: -15, condition: "⛅" } }));
    assert.equal(relayouts, 1, "Muffin handles the allocated text change");
    view.destroy();
});
