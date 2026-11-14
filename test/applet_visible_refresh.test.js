const { assert, test, AppletModule, updateStub } = require("./helpers/appletFixture");

function visibleApplet(t) {
    const timers = new Map();
    let serial = 0;
    let seconds = 0;
    const { stub: applet, calls } = updateStub();
    const clock = {
        get_clock: () => "literal panel",
        get_clock_for_format: () => `10:00:${String(seconds).padStart(2, "0")}`,
        connect: () => 1, disconnect() {}
    };
    t.mock.method(global.imports.mainloop, "timeout_add", (delay, callback) => {
        const id = ++serial;
        timers.set(id, { delay, callback });
        return id;
    });
    t.mock.method(global.imports.mainloop, "source_remove", id => {
        assert.equal(timers.delete(id), true, "each source has one live owner");
    });
    t.mock.method(AppletModule.AppletProviderLifecycle.prototype, "initProviders", function() {
        this.clock = clock;
        return { clock };
    });
    applet.show_worldclocks = false;
    applet.clock_formats = { panel: "literal panel", tooltip: "%H:%M:%S" };
    const events = applet._eventListCoordinator;
    applet._initProviders();
    applet._eventListCoordinator = events;
    t.after(() => applet._providerLifecycle.destroy());
    return { applet, calls, timers, advance: value => { seconds = value; } };
}

test("T1234: visible seconds tooltip advances while panel clock stays literal", t => {
    const { applet, calls, timers, advance } = visibleApplet(t);
    applet._providerLifecycle.connectClockNotify(() => applet._clockNotify());
    applet._providerLifecycle.context.onPanelHover(true);
    assert.equal(calls.tooltip.at(-1), "10:00:00");
    advance(2);
    for (const timer of timers.values()) timer.callback();
    assert.equal(calls.tooltip.at(-1), "10:00:02",
        "visible tooltip has its own refresh even without notify::clock");
});

function attachPopup(t, applet) {
    const original = global.imports.ui.applet.AppletPopupMenu;
    global.imports.ui.applet.AppletPopupMenu = class {
        constructor() { this.handlers = {}; this.isOpen = false; }
        connect(name, callback) { this.handlers[name] = callback; }
        destroy() {}
    };
    t.after(() => { global.imports.ui.applet.AppletPopupMenu = original; });
    applet.menuManager = { addMenu() {}, removeMenu() {} };
    applet._resetCalendar = () => false;
    applet._reflowMenu = () => {};
    applet._calendar.focusSelectedDay = () => {};
    applet._calendar.cancelPendingFocus = () => {};
    applet._initContextMenu();
    return visible => {
        applet.menu.isOpen = visible;
        applet.menu.handlers["open-state-changed"](applet.menu, visible);
    };
}

test("T1234: hover and menu transitions share exactly one visible refresh", t => {
    const { applet, timers } = visibleApplet(t);
    const popup = attachPopup(t, applet);
    assert.equal(timers.size, 0);
    applet._providerLifecycle.context.onPanelHover(true);
    assert.equal(timers.size, 1);
    const hoverTick = [...timers.values()][0].callback;
    popup(true);
    assert.equal(timers.size, 1);
    applet._providerLifecycle.context.onPanelHover(false);
    assert.equal(timers.size, 1, "open popup retains the shared source after pointer leave");
    popup(false);
    assert.equal(timers.size, 0);
    assert.equal(hoverTick(), false);
    popup(true);
    assert.equal(timers.size, 1, "keyboard-opened popup refreshes without hover");
    popup(false);
    assert.equal(timers.size, 0);
});

test("T1234: closing both surfaces stops repeated formatting", t => {
    const { applet, calls, timers, advance } = visibleApplet(t);
    applet._providerLifecycle.context.onPanelHover(true);
    const tick = [...timers.values()][0].callback;
    const updates = calls.tooltip.length;
    applet._providerLifecycle.context.onPanelHover(false);
    advance(5);
    assert.equal(tick(), false);
    assert.equal(timers.size, 0);
    assert.equal(calls.tooltip.length, updates);
});

test("T1234: visible source is retired before actors and late clock callbacks", t => {
    const { applet, calls, timers } = visibleApplet(t);
    attachPopup(t, applet);
    applet._providerLifecycle.context.onPanelHover(true);
    const tick = [...timers.values()][0].callback;
    const updates = calls.tooltip.length;
    let destroyed = 0;
    applet._menuBuilder = { destroy() {
        assert.equal(timers.size, 0, "source cutoff precedes actor teardown");
        assert.equal(tick(), false);
        applet._clockNotify();
        destroyed++;
    } };
    applet._destroy();
    assert.equal(destroyed, 1);
    assert.equal(calls.tooltip.length, updates);
    applet._providerLifecycle.context.onVisibleRefresh();
    applet._syncVisibleRefresh();
    assert.equal(calls.tooltip.length, updates);
    assert.equal(timers.size, 0);
});
