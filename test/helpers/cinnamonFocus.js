// Executed inside the disposable Cinnamon desktop by check_cinnamon_imports.py.
(() => {
    const GLib = imports.gi.GLib;
    const applet = imports.ui.appletManager.get_object_for_uuid(
        "chronos@geraldo-netto", "chronos@geraldo-netto");
    const namespace = imports.ui.appletManager.applets["chronos@geraldo-netto"];
    const versioned = GLib.build_filenamev([
        GLib.get_user_data_dir(), "cinnamon", "applets", "chronos@geraldo-netto", "6.0"]);
    const selectedDayAgenda = imports.misc.fileUtils.requireModule(
        versioned + "/selectedDayAgenda.js", versioned, applet._meta, "applet");
    const list = applet.event_list;
    let revision = 1000;
    const checks = [];

    function assert(condition, message) {
        if (!condition) throw new Error(message);
    }

    function nextTurn() {
        return new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, 80, () => {
            resolve();
            return GLib.SOURCE_REMOVE;
        }));
    }

    function agenda(count) {
        const start = list.selectedDate.to_unix() + 3600;
        const events = Array.from({ length: count }, (_value, index) =>
            new namespace.eventData.EventData({ deep_unpack: () => [
                `native-${index}`, "#123456", `Native event ${index}`, false,
                start, start + 3600, start
            ] }, revision));
        return { timestamp: ++revision, length: events.length, get_event_list: () => events };
    }

    async function settleRows() {
        for (let turn = 0; turn < 40; turn++) {
            await nextTurn();
            if (!list._renderer._build_rows_idle_id) return;
        }
        throw new Error("native row rendering did not settle");
    }

    async function prepare() {
        applet.menu.open(false);
        list._calendar_launcher = { isAvailable: () => true };
        list.set_unavailable(false);
        list.actor.show();
        list.set_events(null, false);
        await nextTurn();
        list.no_events_button.grab_key_focus();
        assert(global.stage.get_key_focus() === list.no_events_button, "empty button receives focus");
        assert(applet.menu.isOpen, "popup starts open");
    }

    async function arrival(name, data, target) {
        await prepare();
        // Delivery happens in a later main-loop turn, as it does for EDS/holidays.
        await nextTurn();
        list.set_events(data(), false);
        await settleRows();
        assert(applet.menu.isOpen, `${name}: popup remains open`);
        assert(global.stage.get_key_focus() === target(), `${name}: focus reaches its destination`);
        checks.push(name);
    }

    async function hideAgenda(name, target, data, preserveExternal = false) {
        await prepare();
        list.set_events(data(), false);
        await settleRows();
        applet._calendar.focusSelectedDay();
        const selectedDay = global.stage.get_key_focus();
        const focused = target(selectedDay);
        focused.grab_key_focus();
        assert(global.stage.get_key_focus() === focused, `${name}: initial focus is assigned`);
        applet._eventListCoordinator.apply(false);
        await nextTurn();
        assert(!list.actor.visible, `${name}: agenda is hidden`);
        assert(applet.menu.isOpen, `${name}: popup remains open`);
        assert(global.stage.get_key_focus() === (preserveExternal ? focused : selectedDay),
            `${name}: focus reaches its destination`);
        checks.push(name);
    }

    async function checkHiding() {
        await hideAgenda("T1162 focused event", () => list.rows[0].actor, () => agenda(1));
        await hideAgenda("T1162 focused heading", () => list.selected_date_label, () => null);
        await hideAgenda("T1162 focused empty button", () => list.no_events_button, () => null);
        await hideAgenda("T1162 external focus", selected =>
            applet._calendar._gridView.dayCells.find(cell => cell.button !== selected).button,
        () => null, true);
    }

    // T1291: the calendar service going away makes the heading and empty-state
    // launcher unfocusable while the agenda stays visible
    async function loseService(name, target, data) {
        await prepare();
        list.set_events(data(), false);
        await settleRows();
        applet._calendar.focusSelectedDay();
        const selectedDay = global.stage.get_key_focus();
        target().grab_key_focus();
        assert(global.stage.get_key_focus() === target(), `${name}: initial focus is assigned`);
        const manager = applet._eventListCoordinator.manager;
        const isActive = manager.is_active;
        manager.is_active = () => false;
        try {
            applet._eventListCoordinator.update(true);
            await nextTurn();
            assert(list.actor.visible, `${name}: agenda stays visible`);
            assert(applet.menu.isOpen, `${name}: popup remains open`);
            assert(global.stage.get_key_focus() === selectedDay, `${name}: focus reaches the selected day`);
        } finally {
            manager.is_active = isActive;
            list.set_unavailable(false);
        }
        checks.push(name);
    }

    async function checkServiceLoss() {
        await loseService("T1291 focused heading", () => list.selected_date_label, () => null);
        await loseService("T1291 focused empty button", () => list.no_events_button, () => null);
        await loseService("T1291 focused event", () => list.rows[0].actor, () => agenda(1));
    }

    async function checkAgendaFocusAfterResize() {
        await prepare();
        list.set_events(agenda(200), false);
        await settleRows();
        const scroll = list.events_scroll_box;
        const style = scroll.get_style();
        try {
            const row = list.rows[199].actor;
            row.grab_key_focus();
            await nextTurn();
            const height = scroll.height;
            scroll.set_style(`max-height: ${Math.floor(height / 2)}px;`);
            await nextTurn();
            const [x, y] = row.get_transformed_position();
            const [left, top] = scroll.get_transformed_position();
            assert(scroll.height < height, "T1361: the agenda viewport shrank around its focused event");
            assert(global.stage.get_key_focus() === row, "T1361: resizing the agenda preserves focus");
            assert(x >= left - 0.01, "T1361: focused row starts inside the agenda");
            assert(x + row.width <= left + scroll.width + 0.01, "T1361: focused row fits the agenda width");
            assert(y >= top - 0.01, "T1361: focused row starts below the viewport top");
            assert(y + row.height <= top + scroll.height + 0.01,
                `T1361: focused row [${y}, ${y + row.height}] must fit agenda [${top}, ${top + scroll.height}]`);
        } finally {
            scroll.set_style(style);
            list.set_events(null, false);
            applet._calendar.focusSelectedDay();
        }
        checks.push("T1361 focused final event follows agenda resize");
    }

    async function checkHeader() {
        applet.menu.open(false);
        await nextTurn();
        const header = applet._headerDate.get_parent().get_children();
        assert(header.length === 3, "T1172: header contains exactly three actors");
        assert(header[0] === applet.go_home_button, "T1172: Today comes first");
        assert(header[0].get_children()[0].text === "Today", "T1172: visible Today label");
        assert(header[1] === applet._headerDate, "T1172: one uniform date label");
        assert(header[2].label === "Chronos Settings", "T1172: exact settings label");
        assert(applet._menuBuilder._menu_items.every(item =>
            item.label.text === "System Date and Time Settings"),
        "T1172: system settings is labelled separately");
        assert(header[0].visible, "T1172: Today remains visible");
        assert(!header[0].reactive, "T1172: Today starts disabled");
        checks.push("T1172 header order");
    }

    async function checkToday(symbol, name) {
        const button = applet.go_home_button;
        const next = namespace.dateMath.addCivilDays(applet._calendar.getSelectedDate(), 1);
        applet._calendar.setDate(next, false);
        await nextTurn();
        button.grab_key_focus();
        assert(global.stage.get_key_focus() === button, "T1172: Today accepts keyboard focus");
        applet._menuBuilder._onHomeButtonKeyPress(button, { get_key_symbol: () => symbol });
        await nextTurn();
        assert(applet._calendar.todaySelected(), "T1172: Today selects current date");
        assert(!button.can_focus, "T1172: Today leaves tab order after activation");
        assert(!button.reactive, "T1172: Today disables after activation");
        assert(applet.menu.isOpen, "T1172: Today preserves open popup");
        assert(global.stage.get_key_focus() !== button, "T1172: focus moves before disabling Today");
        checks.push(name);
    }

    async function checkDayAnnouncement() {
        const calendar = applet._calendar;
        // November 22 and December 22 occupy different table slots in 2026.
        calendar.setDate({ year: 2026, month: 11, day: 22 }, false);
        calendar.focusSelectedDay();
        const outgoing = calendar._gridView.dayCells.find(cell => cell.selected);
        const accessible = outgoing.button.get_accessible();
        const atFocus = [];
        const handler = accessible.connect("notify::accessible-name", () => {
            atFocus.push(global.stage.get_key_focus());
        });
        try {
            calendar._onKeyPress(null, { get_key_symbol: () => imports.gi.Clutter.KEY_Page_Down });
            await nextTurn();
            const destination = calendar._gridView.dayCells.find(cell => cell.selected);
            assert(destination !== outgoing, "T1360: selected actor changed");
            assert(destination.date.month === 12, "T1360: moved to December");
            assert(global.stage.get_key_focus() === destination.button, "T1360: selected day has focus");
            assert(atFocus.length > 0, "T1360: outgoing name changed");
            assert(atFocus.every(button => button === destination.button),
                "T1360: outgoing date name is published only after focus reaches the destination");
        } finally {
            accessible.disconnect(handler);
            calendar._onKeyPress(null, { get_key_symbol: () => imports.gi.Clutter.KEY_Home });
        }
        checks.push("T1360 calendar day announcements");
    }

    async function checkChronosSettings() {
        const configure = applet.configureApplet;
        const button = applet._headerDate.get_parent().get_last_child();
        const calls = [];
        try {
            applet.configureApplet = tab => calls.push({ tab, open: applet.menu.isOpen });
            button.grab_key_focus();
            assert(global.stage.get_key_focus() === button,
                "T1172: Chronos Settings accepts keyboard focus");
            button.emit("clicked", 1);
            await nextTurn();
            assert(calls.length === 1, "T1172: configuration launches once");
            assert(calls[0].tab === 0, "T1172: configuration opens first tab");
            assert(!calls[0].open, "T1172: popup closes before configuration launch");
            checks.push("T1172 Chronos settings routing");
        } finally {
            applet.configureApplet = configure;
        }
    }

    async function run() {
        // These checks own deliberate static snapshots. Dynamic refresh is
        // exercised separately with the real lifecycle in cinnamonVisibleRefresh.
        // WallClock notifications must not overwrite synthetic work-area widths.
        const lifecycle = applet._providerLifecycle;
        const refresh = lifecycle.setVisibleRefresh;
        const clockNotify = applet._clockNotify;
        refresh.call(lifecycle, false);
        lifecycle.setVisibleRefresh = () => {};
        applet._clockNotify = () => {};
        try {
            await arrival("T1161 event arrival", () => agenda(1), () => list.rows[0].actor);
            await arrival("T1161 chunked arrival", () => agenda(65), () => list.rows[0].actor);
            await arrival("T1161 holiday arrival", () =>
                selectedDayAgenda.composeSelectedDayAgenda(null,
                    { name: "Native holiday", flags: ["public_holiday"] }),
            () => list.selected_date_label);
            await prepare();
            applet._calendar.focusSelectedDay();
            const external = global.stage.get_key_focus();
            list.set_events(agenda(1), false);
            await nextTurn();
            assert(applet.menu.isOpen && global.stage.get_key_focus() === external,
                "T1161: incoming events preserve calendar focus");
            checks.push("T1161 external focus");
            await checkHiding();
            await checkServiceLoss();
            await checkAgendaFocusAfterResize();
            await checkHeader();
            await checkToday(imports.gi.Clutter.KEY_Return, "T1172 Today Enter");
            await checkToday(imports.gi.Clutter.KEY_space, "T1172 Today Space");
            await checkDayAnnouncement();
            await checkChronosSettings();
            return checks;
        } finally {
            applet._clockNotify = clockNotify;
            lifecycle.setVisibleRefresh = refresh;
            applet._syncVisibleRefresh();
        }
    }

    global.chronosFocusRegression = null;
    run().then(result => { global.chronosFocusRegression = { checks: result, failures: [] }; })
        .catch(error => { global.chronosFocusRegression = { checks, failures: [String(error)] }; });
    return true;
})()
