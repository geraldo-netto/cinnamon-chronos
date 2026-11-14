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
