const { assert, test, AppletModule, Proto, St } = require("./helpers/appletFixture");

test("T1172: Today precedes the uniform date and Chronos Settings ends the header", () => {
    const actions = [];
    const builder = new AppletModule.AppletMenuBuilder({
        onLaunchChronosSettings: () => actions.push("chronos")
    });
    const parent = new St.BoxLayout();
    const header = builder._buildHeader(parent);
    assert.deepEqual(parent.children[0].children,
        [header.button, header.date, header.settings]);
    assert.equal(header.button.children[0].text, "Today");
    assert.equal(header.date.style_class, "calendar-header-date");
    assert.equal(header.settings.label, "Chronos Settings");
    header.settings.fire("clicked");
    assert.deepEqual(actions, ["chronos"]);
});

test("T1172: Chronos configuration closes popup before routing to its own settings", () => {
    const calls = [];
    const applet = Object.assign(Object.create(Proto), {
        menu: { close: () => calls.push("close") },
        configureApplet: (tab) => calls.push(["chronos", tab]),
        _guarded: (_source, action) => action()
    });
    applet._onLaunchChronosSettings();
    assert.deepEqual(calls, ["close", ["chronos", 0]]);
});


test("T1231: Weather settings closes the popup and opens the Weather page", () => {
    const calls = [];
    const applet = Object.assign(Object.create(Proto), {
        menu: { close: () => calls.push("close") },
        configureApplet: (tab) => calls.push(["settings", tab]),
        _guarded: (_source, action) => action()
    });
    applet._onLaunchWeatherSettings();
    assert.deepEqual(calls, ["close", ["settings", 3]]);
    const schema = require("node:path").join(__dirname, "..", "files", "chronos@geraldo-netto", "6.0", "settings-schema.json");
    const layout = JSON.parse(require("node:fs").readFileSync(schema, "utf8")).layout;
    assert.equal(layout.pages[3], "page3", "T1231: tab 3 is the schema's Weather page");
    assert.equal(layout.page3.title, "Weather");
});

test("T1231: Try again repaints only when a retry started", () => {
    const calls = [];
    let started = true;
    const applet = Object.assign(Object.create(Proto), {
        _weatherCoordinator: { retry: () => started },
        _updateWeatherDetails: (force) => calls.push(force),
        _guarded: (_source, action) => action()
    });
    applet._onRetryWeather();
    started = false;
    applet._onRetryWeather();
    assert.deepEqual(calls, [true]);
});
