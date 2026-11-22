// Runs only in the disposable Cinnamon profile, after static geometry checks.
(() => {
    const GLib = imports.gi.GLib;
    const applet = imports.ui.appletManager.get_object_for_uuid(
        "chronos@geraldo-netto", "chronos@geraldo-netto");
    const lifecycle = applet._providerLifecycle;
    const checks = [];

    function assert(condition, message) {
        if (!condition) throw new Error(message);
    }

    function pause(milliseconds) {
        return new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, milliseconds, () => {
            resolve();
            return GLib.SOURCE_REMOVE;
        }));
    }

    function pointOutside() {
        global.set_pointer(Math.floor(global.screen_width / 2), Math.floor(global.screen_height / 2));
    }

    function pointAtApplet() {
        const [x, y] = applet.actor.get_transformed_position();
        global.set_pointer(Math.floor(x + applet.actor.width / 2), Math.floor(y + applet.actor.height / 2));
    }

    function sourceId() {
        const id = lifecycle._visibleRefresh._source?.id;
        assert(id > 0, "T1234: visible surface owns a native refresh source");
        return id;
    }

    async function tooltipPrecision(panel, name) {
        applet.menu.close(false);
        pointOutside();
        await pause(100);
        applet.clock_formats = { panel, tooltip: "%H:%M:%S" };
        applet.show_worldclocks = false;
        applet._updateFormatString();
        await pause(100);
        pointAtApplet();
        await pause(100);
        assert(applet._panel_hovered, "T1234: real pointer entry reaches hover state");
        sourceId();
        const before = applet._applet_tooltip._tooltip.get_text();
        const panelBefore = applet.clock.get_clock();
        await pause(1250);
        const after = applet._applet_tooltip._tooltip.get_text();
        assert(after !== before, "T1234: continuously hovered seconds tooltip advances");
        assert(applet._applet_tooltip._tooltip.visible, "T1234: actual native tooltip is visible");
        if (panel === "Chronos") {
            assert(applet.clock.get_clock() === panelBefore, "T1234: literal panel stays unchanged");
        }
        checks.push(name);
    }

    async function weatherAge() {
        pointOutside();
        await pause(100);
        let now = 60000;
        const presentation = applet._weatherCoordinator.presentation;
        const clock = applet._weatherCard._now;
        const events = applet._eventListCoordinator.tick;
        let eventTicks = 0;
        try {
            // Deterministic retained snapshot and civil-clock boundary; no HTTP.
            applet._weatherCoordinator.presentation = () => ({
                visible: true, location: "Genoa", units: "si", freshAt: 1000,
                reading: { temperatureC: 16, condition: "⛅" },
                place: { name: "Genoa", timezone: "Europe/Rome", latitude: 44.4056, longitude: 8.9463 }
            });
            applet._weatherCard._now = () => now;
            applet._eventListCoordinator.tick = function() { eventTicks++; events.call(this); };
            applet.menu.open(false);
            assert(!applet._panel_hovered, "T1234: popup refresh does not depend on hover");
            sourceId();
            assert(applet._weatherCard.details.text === "Partly cloudy · Updated just now",
                "T1234: original fetch stamp starts below the minute boundary");
            const before = eventTicks;
            const focused = global.stage.get_key_focus();
            assert(focused !== null, "T1234: open calendar owns keyboard focus");
            now = 62000;
            await pause(1250);
            assert(applet._weatherCard.details.text === "Partly cloudy · Updated 1 min ago",
                "T1234: open weather card advances age with a literal panel");
            assert(eventTicks > before, "T1234: visible refresh reaches event relative-time updates");
            assert(global.stage.get_key_focus() === focused,
                "T1234: dynamic weather/event refresh preserves calendar keyboard focus");
            checks.push("T1234 literal-panel weather age and event refresh");
        } finally {
            applet._weatherCoordinator.presentation = presentation;
            applet._weatherCard._now = clock;
            applet._eventListCoordinator.tick = events;
        }
    }

    async function watchHiddenWindow() {
        // T1258: the panel's WallClock can legitimately notify while the popup
        // and tooltip are hidden. Isolate that signal without masking timer calls.
        const id = lifecycle._clock_notify_id;
        imports.gi.GObject.signal_handler_block(applet.clock, id);
        try {
            applet.clock.notify("clock");
            await pause(1250);
        } finally {
            imports.gi.GObject.signal_handler_unblock(applet.clock, id);
        }
    }

    async function hiddenAndDestroyed() {
        const id = sourceId();
        applet.menu.close(false);
        pointOutside();
        await pause(100);
        assert(lifecycle._visibleRefresh._source === null, "T1234: hidden surfaces own no refresh");
        assert(GLib.MainContext.default().find_source_by_id(id) === null,
            "T1234: closing removes the actual native source");
        const update = applet._updateClockAndDate;
        let updates = 0;
        applet._updateClockAndDate = function(...args) {
            updates++;
            return update.apply(this, args);
        };
        try {
            await watchHiddenWindow();
            assert(updates === 0, "T1234: hidden surfaces receive no repeated formatting from the visibility timer");
            applet.clock.notify("clock");
            assert(updates === 1, "T1258: the hidden panel still receives WallClock notifications");
            applet.menu.open(false);
            sourceId();
            assertRetirementBeforeActors();
            const before = updates;
            applet._clockNotify();
            assert(updates === before, "T1234: late clock delivery cannot touch destroyed actors");
            checks.push("T1234 native visibility and teardown cutoff");
        } finally {
            applet._updateClockAndDate = update;
        }
    }

    function assertRetirementBeforeActors() {
        const builder = applet._menuBuilder;
        const destroy = builder.destroy;
        let checked = false;
        builder.destroy = function() {
            assert(lifecycle._visibleRefresh._source === null,
                "T1234: timer cutoff precedes native actor teardown");
            checked = true;
            destroy.call(this);
        };
        try {
            applet._destroy();
            assert(checked, "T1234: actor teardown verified source retirement");
            assert(lifecycle._visibleRefresh._callback === null, "T1234: teardown releases renderer callback");
        } finally {
            builder.destroy = destroy;
        }
    }

    async function run() {
        const formats = applet.clock_formats;
        const clocks = applet.show_worldclocks;
        try {
            await tooltipPrecision("%H:%M", "T1234 seconds tooltip with minute panel");
            await tooltipPrecision("Chronos", "T1234 seconds tooltip with literal panel");
            await weatherAge();
            await hiddenAndDestroyed();
            return { checks, failures: [] };
        } finally {
            pointOutside();
            applet.clock_formats = formats;
            applet.show_worldclocks = clocks;
            if (!applet._destroyed) applet._destroy();
        }
    }

    global.chronosVisibleRefreshRegression = null;
    run().then(result => { global.chronosVisibleRefreshRegression = result; })
        .catch(error => { global.chronosVisibleRefreshRegression = { checks, failures: [String(error)] }; });
    return true;
})()
