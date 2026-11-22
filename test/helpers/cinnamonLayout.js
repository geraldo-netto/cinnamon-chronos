// Runs only in the disposable native Cinnamon profile.
{
    const GLib = imports.gi.GLib;
    const applet = imports.ui.appletManager.get_object_for_uuid(
        "chronos@geraldo-netto", "chronos@geraldo-netto");
    const layout = applet._menuLayout;
    const checks = [];
    const allocations = [];

    function assert(condition, message) {
        if (!condition) throw new Error(message);
    }

    function settle() {
        return new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, 80, () => {
            resolve();
            return GLib.SOURCE_REMOVE;
        }));
    }

    function weatherFixture() {
        return { visible: true, location: "Genoa", units: "si",
            reading: { temperatureC: 16, condition: "⛅" }, freshAt: Date.now() - 300000,
            place: { name: "Genoa", timezone: "Europe/Rome", latitude: 44.4056, longitude: 8.9463 } };
    }

    async function prepare() {
        applet.menu.open(false);
        applet.event_list.actor.show();
        applet._worldclocks.setVisible(true);
        applet._weatherCard.update(weatherFixture());
        applet._astronomy.update({ visible: true, use24h: true,
            place: weatherFixture().place });
        applet._calendar.focusSelectedDay();
        await settle();
        assert(layout._primaryBox.get_children()[0] === layout._calbox,
            "T1173: calendar occupies first primary column");
        assert(layout._primaryBox.get_children()[1] === applet.event_list.actor,
            "T1173: agenda occupies second primary column");
    }

    function checkWeatherCard() {
        const card = applet._weatherCard;
        assert(card.actor.visible, "T1226: local weather card is visible");
        assert(card.title.text === "Genoa (Europe/Rome)", "T1226: card names the resolved city and its zone");
        assert(card.temperature.height === card.title.height,
            "the reading is set at the heading's own size");
        assert(card.temperature.text === "16°C", "T1226: card shows local temperature");
        assert(card.details.text === "Partly cloudy · Updated 5 min ago",
            "T1226: card shows original-fetch age without a period");
        assert(!card.status.visible, "T1226: successful reading has no error row");
        assert(applet._astronomy.actor.get_parent() === card.astronomyBox,
            "T1226: sky rows belong to the local weather card");
        checks.push("T1226 compact local weather card");
    }

    async function checkWeatherCardBounds() {
        const card = applet._weatherCard;
        const style = card.actor.get_style();
        try {
            const name = "Genoa\n" + "X\n".repeat(80);
            card.actor.set_style("font-size: 20pt;");
            card.update({ ...weatherFixture(), reading: null, error: name,
                place: { name, timezone: "Europe/Rome" } });
            layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
            await settle();
            assert(!card.title.text.includes("\n"), "T1228: title has one display paragraph");
            assert(!card.status.text.includes("\n"), "T1228: status has one display paragraph");
            assert(card.status.get_preferred_height(320)[1] <= 400,
                "T1228: multiline source cannot create eighty display lines");
            assert(card.actor.width <= layout._contextBox.width,
                "T1228: large text stays within context width");
        } finally {
            card.actor.set_style(style);
            card.update(weatherFixture());
        }
        checks.push("T1228 bounded multiline weather card");
    }

    function checkWeatherTimezone() {
        const card = applet._weatherCard;
        const invalid = weatherFixture();
        invalid.place.timezone = "Broken/Zone";
        try {
            card.update(invalid);
            applet._astronomy.update({ visible: true, use24h: true, place: invalid.place });
            assert(card.title.text === "Genoa",
                "T1229: unrecognized provider timezone is not displayed as valid");
            assert(applet._astronomy.zoneLabel.visible,
                "T1229: astronomy explicitly names its computer-zone fallback");
        } finally {
            card.update(weatherFixture());
            applet._astronomy.update({ visible: true, use24h: true, place: weatherFixture().place });
        }
        checks.push("T1229 native weather timezone validation");
    }

    // T1349: one ellipsized line cut a long place's zone short
    async function checkLongHeading() {
        const card = applet._weatherCard;
        try {
            card.update({ ...weatherFixture(), place: { name: "Ciudad Autónoma de Buenos Aires",
                timezone: "America/Argentina/Buenos_Aires" } });
            layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
            await settle();
            const layoutText = card.title.get_clutter_text().get_layout();
            assert(card.title.text === "Ciudad Autónoma de Buenos Aires (America/Argentina/Buenos_Aires)",
                "T1349: the heading names the long zone");
            assert(!layoutText.is_ellipsized(), "T1349: the zone is not cut off");
        } finally {
            card.update(weatherFixture());
        }
        checks.push("T1349 long zone heading");
    }

    function failedWeather(overrides = {}) {
        return { ...weatherFixture(), error: "Weather service unavailable", ...overrides };
    }

    async function checkWeatherActionFocus(card) {
        card.update(failedWeather());
        await settle();
        assert(card.retryButton.mapped, "T1231: Try again is shown beside the failure");
        assert(card.settingsButton.mapped, "T1231: Weather settings is shown beside the failure");
        card.retryButton.grab_key_focus();
        card.update(failedWeather({ retrying: true }));
        await settle();
        assert(!card.retryButton.visible, "T1231: a pending retry offers no second click");
        assert(global.stage.get_key_focus() === card.settingsButton,
            "T1231: focus leaving the hidden retry lands on Weather settings");
        card.update(weatherFixture());
        await settle();
        const focused = global.stage.get_key_focus();
        assert(applet._calendar._gridView.dayCells.some(cell => cell.button === focused),
            "T1231: focus returns to the calendar when no action remains");
    }

    async function checkWeatherActionActivation(card) {
        const coordinator = applet._weatherCoordinator;
        const provider = coordinator.weatherProvider;
        const retryNow = provider.retryNow;
        const configure = applet.configureApplet;
        const requests = [];
        provider.retryNow = () => {
            requests.push("retry");
            return true;
        };
        applet.configureApplet = tab => requests.push(["settings", tab]);
        try {
            card.update(failedWeather());
            card.retryButton.emit("clicked", 1);
            card.retryButton.emit("clicked", 1);
            assert(requests.length === 1, "T1231: native Try again rejects the duplicate click");
            assert(coordinator.retrying, "T1231: native Try again starts the retry");
            card.update(failedWeather());
            card.settingsButton.emit("clicked", 1);
            await settle();
            assert(!applet.menu.isOpen, "T1231: Weather settings closes the popup");
            assert(JSON.stringify(requests[1]) === JSON.stringify(["settings", 3]),
                "T1231: Weather settings opens the Weather page");
        } finally {
            provider.retryNow = retryNow;
            applet.configureApplet = configure;
            coordinator.retrying = false;
            applet.menu.open(false);
            await settle();
        }
    }

    async function checkWeatherActions() {
        const card = applet._weatherCard;
        try {
            await checkWeatherActionFocus(card);
            await checkWeatherActionActivation(card);
        } finally {
            card.update(weatherFixture());
            applet._calendar.focusSelectedDay();
            await settle();
        }
        checks.push("T1231 native weather recovery actions");
    }

    async function checkWidths() {
        const focus = global.stage.get_key_focus();
        const modes = new Set();
        for (const width of [1600, 1200, 1000, 900, 800, 700, 500, 320]) {
            const mode = layout.reflow({ workAreaWidth: width, workAreaHeight: 720 });
            applet.clock.notify("clock");
            assert(layout.layout === mode,
                "T1234: native clock notification cannot replace a static layout profile");
            await settle();
            modes.add(mode);
            assert(global.stage.get_key_focus() === focus, "T1173: reflow preserves focused day");
            assert(applet.menu.isOpen, "T1173: reflow preserves open popup");
            assert(layout._viewport.actor.width <= width * 0.9 + 1,
                "T1173: viewport respects work-area width");
            allocations.push({ workAreaWidth: width, mode,
                body: layout._mainBox.width, context: layout._contextBox.width,
                viewport: layout._viewport.actor.width });
        }
        assert(modes.has("horizontal"), "T1173: wide mode exercised");
        assert(modes.has("wrapped"), "T1173: wrapped mode exercised");
        assert(modes.has("stacked"), "T1173: stacked mode exercised");
        checks.push("T1173 native responsive columns");
    }

    function checkAstronomyCells(cells) {
        assert(cells.length === 8, "T1224: four events have eight aligned cells");
        const positions = cells.map(cell => cell.get_transformed_position());
        assert(positions[0][1] === positions[2][1], "T1224: sunrise and sunset share a row");
        assert(positions[4][1] === positions[6][1], "T1224: moonrise and moonset share a row");
        assert(positions[4][1] > positions[0][1], "T1224: moon row follows sun row");
        for (const column of [1, 3]) {
            assert(positions[column][0] + cells[column].width ===
                positions[column + 4][0] + cells[column + 4].width,
            "T1224: rise and set times share aligned column ends");
        }
    }

    async function checkAstronomyPairs() {
        const view = applet._astronomy;
        const style = view.actor.get_style();
        try {
            for (const points of [10, 20]) {
                view.actor.set_style(`font-size: ${points}pt;`);
                layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
                await settle();
                checkAstronomyCells(view.grid.get_children());
                assert(view.actor.width <= layout._contextBox.width,
                    "T1224: compact astronomy stays inside context width");
            }
        } finally {
            view.actor.set_style(style);
        }
        checks.push("T1224 paired astronomy at two font sizes");
    }

    async function checkNaturalWidth() {
        layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
        await settle();
        const width = layout._contextBox.width;
        layout.reflow({ workAreaWidth: 2560, workAreaHeight: 1440 });
        await settle();
        assert(layout._contextBox.width === width,
            "T1173: wider work area does not spread current-context columns");
        applet._worldclocks.setVisible(false);
        applet._weatherCard.actor.hide();
        layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
        await settle();
        assert(!layout._contextBox.visible, "T1173: disabled context leaves no empty column");
        checks.push("T1173 compact natural width");
    }

    // T1308: a 256-character weather place cannot widen the popup past what a
    // place at the header's own bound does
    async function checkHeaderPlace() {
        const coordinator = applet._weatherCoordinator;
        const currentPlace = coordinator.currentPlace;
        const widthWith = async (name) => {
            coordinator.currentPlace = () => ({ name, timezone: "Europe/Rome" });
            applet._updateClockAndDate(true);
            await settle();
            return applet.menu.actor.get_preferred_width(-1)[1];
        };
        try {
            const bounded = await widthWith("W".repeat(40));
            assert(await widthWith("W".repeat(256)) === bounded,
                "T1308: a long weather place cannot widen the popup");
        } finally {
            coordinator.currentPlace = currentPlace;
            applet._updateClockAndDate(true);
        }
        checks.push("T1308 bounded header place");
    }

    // T1344: the agenda column sized itself to its longest title between its
    // 16em floor and 22em cap, so the popup grew and shrank from day to day
    function agendaOf(titles) {
        const namespace = imports.ui.appletManager.applets["chronos@geraldo-netto"];
        const start = applet.event_list.selectedDate.to_unix() + 3600;
        const events = titles.map((title, index) => new namespace.eventData.EventData({ deep_unpack: () => [
            `native-width-${index}`, "#123456", title, false, start, start + 3600, start] }, 1));
        return { timestamp: Date.now(), length: events.length, get_event_list: () => events };
    }

    // one row builds in the idle that the first settle lets run
    async function agendaWidth(titles) {
        applet.event_list.set_events(agendaOf(titles), false);
        await settle();
        layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
        await settle();
        return { column: applet.event_list.actor.width, popup: applet.menu.actor.width };
    }

    async function checkAgendaWidth() {
        try {
            const widths = [await agendaWidth([]), await agendaWidth(["Gym"]),
                await agendaWidth(["Quarterly planning review with the regional operations team"])];
            assert(widths.every(width => width.column === widths[0].column),
                `T1344: agenda column keeps one width whatever its titles (${JSON.stringify(widths)})`);
            assert(widths.every(width => width.popup === widths[0].popup),
                `T1344: popup keeps one width whatever the agenda titles (${JSON.stringify(widths)})`);
        } finally {
            applet.event_list.set_events(null, false);
            await settle();
        }
        checks.push("T1344 fixed agenda column width");
    }

    function outlined(actor) {
        const node = actor.get_theme_node();
        const side = imports.gi.St.Side.TOP;
        return Math.min(node.get_border_width(side), node.get_border_color(side).alpha) > 0;
    }

    // Today and Chronos Settings drew as bare text beside the header date
    function checkHeaderButtons() {
        const home = applet.go_home_button;
        const settings = applet._headerDate.get_parent().get_last_child();
        const style = home.get_style_class_name();
        const today = ["calendar-today-home-button", "calendar-today-home-button-enabled"].map(name => {
            home.set_style_class_name(name);
            return outlined(home);
        });
        home.set_style_class_name(style);
        assert(outlined(settings), "Chronos Settings is drawn as a button");
        assert(today.every(Boolean), `Today is drawn as a button, disabled and enabled (${today})`);
        checks.push("outlined header buttons");
    }

    // St reserved the breadth of both AUTOMATIC scrollbars although nothing
    // scrolled: an empty strip above the footer and another beside the columns
    async function checkNoScrollbarStrip() {
        layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
        await settle();
        const viewport = layout._viewport.actor;
        const strip = viewport.height - viewport.get_child().height;
        const side = viewport.width - viewport.get_child().width;
        assert(Math.max(strip, side) <= 0, `no empty strip under or beside the popup body (${strip}, ${side}px)`);
        checks.push("no scrollbar strips around the body");
    }

    async function checkClockAlignment() {
        const clocks = applet._worldclocks;
        assert(clocks.actor.get_accessible_name() === "World clocks",
            "T1225: world-clock accessible group name excludes provider credits");
        clocks.buildClocks([{ label: "Tokyo", timezone: "Asia/Tokyo" },
            { label: "São Paulo", timezone: "America/Sao_Paulo" }]);
        clocks.setVisible(true);
        clocks.setFormat("%H:%M");
        const rows = clocks.getClockEntries();
        rows[2].dayLabel = "Tomorrow";
        rows[3].dayLabel = "Today";
        clocks.updateClocks(rows);
        layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
        await settle();
        const tokyo = rows[2].clock;
        const saoPaulo = rows[3].clock;
        assert(tokyo.display.get_transformed_position()[0] + tokyo.display.width ===
            saoPaulo.display.get_transformed_position()[0] + saoPaulo.display.width,
        "T1174: unequal day lengths preserve right-aligned time columns");
        assert(tokyo.day.get_transformed_position()[0] === saoPaulo.day.get_transformed_position()[0],
            "T1174: unequal day labels share one start position");
        const read = clocks.getClockEntries;
        try {
            clocks.getClockEntries = () => rows;
            const namespace = imports.ui.appletManager.applets["chronos@geraldo-netto"];
            applet._calendar.setDate(namespace.dateMath.addCivilDays(applet._calendar.getSelectedDate(), 1), false);
            await settle();
            assert(clocks.clocks.map(clock => clock.day.text).join("|") ===
                rows.map(row => row.dayLabel).join("|"),
            "T1174: browsing another calendar date does not change current clock days");
        } finally {
            clocks.getClockEntries = read;
        }
        checks.push("T1174 shared time and day columns");
    }

    // T1358: Muffin's ClutterText queues a relayout on a text change only while
    // it holds an allocation. Midnight's rollover rewrites and measures a closed
    // popup's rows, so the rewrite on the next open kept midnight's widths:
    // "Tomorrow" drew as "To…" in the width of "Today"
    async function checkClockTextRelayout() {
        const clocks = applet._worldclocks;
        const rows = clocks.getClockEntries();
        const read = clocks.getClockEntries;
        const whole = label => !label.get_clutter_text().get_layout().is_ellipsized();
        clocks.getClockEntries = () => rows;
        try {
            applet.menu.close(false);
            await settle();
            Object.assign(rows[2], { time: "Friday 09:00", dayLabel: "Today" });
            applet._onDayChanged();
            Object.assign(rows[2], { time: "Saturday 09:00", dayLabel: "Tomorrow" });
            applet.menu.open(false);
            await settle();
            const { day, display } = rows[2].clock;
            assert(day.text === "Tomorrow" && whole(day),
                "T1358: a day rewritten after a closed-popup rollover is drawn whole");
            assert(display.text === "Saturday 09:00" && whole(display),
                "T1358: a time rewritten after a closed-popup rollover is drawn whole");
        } finally {
            clocks.getClockEntries = read;
        }
        checks.push("T1358 closed-popup clock text relayout");
    }

    const shortText = {
        place: "A", temperatureC: 5, condition: "☀", error: "X",
        date: { year: 123, month: 5, day: 2 }, reason: "Offline", week: "2",
        empty: "No Events", time: "8:00", countdown: "Soon"
    };
    const longText = {
        place: "Metropolitan Genoa", temperatureC: -15, condition: "⛅", error: "Service offline",
        date: { year: 2026, month: 9, day: 2 }, reason: "Holiday unavailable", week: "32",
        empty: "Calendar unavailable", time: "10:00 – 15:00", countdown: "In progress"
    };

    function popupWeather(sample) {
        const card = applet._weatherCard;
        const state = weatherFixture();
        state.place = { name: sample.place };
        state.reading = { temperatureC: sample.temperatureC, condition: sample.condition };
        state.error = sample.error;
        card.update(state);
        return { title: card.title, temperature: card.temperature, details: card.details, status: card.status };
    }

    function popupCalendar(sample) {
        const cal = applet._calendar;
        const date = sample.date;
        cal._selectedDate = date;
        cal._update();
        const month = cal._holidayAnnotator.monthLabel;
        month.setStatus("", sample.reason);
        cal._gridView.updateWeekNumbers({ weekLabelForRow: () => sample.week });
        const list = applet.event_list;
        list.set_date(date, GLib.DateTime.new_utc(date.year, date.month, date.day, 12, 0, 0));
        return { year: cal._yearLabel, month: month.label, reason: month.reasonLabel,
            week: cal._gridView.weekLabels[0], selected: list.selected_date_label };
    }

    function popupHeader(sample) {
        const presenter = applet._panelStatus();
        presenter.port.weatherPlaceName = () => sample.place;
        presenter.updateClockAndDate(true);
        applet._issueReporter.set("test", sample.error);
        return { header: applet._headerDate, issue: applet._issueReporter.label };
    }

    function popupLabels(sample) {
        const list = applet.event_list;
        list.set_no_events_text(sample.empty);
        return { ...popupCalendar(sample), ...popupHeader(sample), ...popupWeather(sample),
            empty: list.no_events_label };
    }

    function rowLabels(sample) {
        const row = applet.event_list.rows[0];
        row._presenter._setTimeText(sample.time);
        row._presenter._setCountdown(sample.countdown);
        return { time: row.event_time, countdown: row.countdown_label };
    }

    function measureLabel(name, label) {
        const text = label.get_clutter_text();
        const request = label.get_preferred_width(-1)[1];
        return { name, label, request, allocated: label.width, ellipsized: text.get_layout().is_ellipsized() };
    }

    async function reopenedLabelFailures(write) {
        write(longText);
        await settle();
        applet.menu.close(false);
        await settle();
        write(shortText);
        layout.reflow({ workAreaWidth: 1920, workAreaHeight: 1080 });
        const labels = write(longText);
        applet.menu.open(false);
        await settle();
        const measured = Object.entries(labels).map(([name, label]) => measureLabel(name, label));
        const failures = [];
        for (const { name, label, request, allocated, ellipsized } of measured) {
            label.get_clutter_text().queue_relayout();
            const fresh = label.get_preferred_width(-1)[1];
            if (!label.mapped || ellipsized || request !== fresh || allocated < fresh) {
                failures.push(`${name} "${label.text}": mapped=${label.mapped}, ` +
                    `ellipsized=${ellipsized}, request=${request}, allocated=${allocated}, fresh=${fresh}`);
            }
        }
        return failures;
    }

    async function checkPopupTextRelayout() {
        const cal = applet._calendar;
        const reset = applet._resetCalendar;
        const selected = cal.getSelectedDate();
        const oldWeeks = cal.show_week_numbers;
        const port = applet._panelStatus().port;
        const placeName = port.weatherPlaceName;
        try {
            cal.show_week_numbers = true;
            cal._applySettingsChange();
            // Keep these same snapshots through open-state-changed.
            applet._resetCalendar = () => true;
            applet.event_list.actor.show();
            applet.event_list.set_events(null, false);
            const failures = await reopenedLabelFailures(popupLabels);
            await agendaWidth(["Lunch"]);
            failures.push(...await reopenedLabelFailures(rowLabels));
            assert(failures.length === 0, "T1359 closed-popup labels: " + failures.join(" | "));
            checks.push("T1359 closed-popup label requests and allocations");
        } finally {
            applet._resetCalendar = reset;
            port.weatherPlaceName = placeName;
            cal.show_week_numbers = oldWeeks;
            cal._selectedDate = selected;
            cal._applySettingsChange();
            applet._issueReporter.set("test", "");
            applet.event_list.set_events(null, false);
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
            await prepare();
            checkWeatherCard();
            await checkWeatherCardBounds();
            checkWeatherTimezone();
            await checkLongHeading();
            await checkWeatherActions();
            await checkWidths();
            await checkAstronomyPairs();
            await checkNaturalWidth();
            await checkHeaderPlace();
            await checkAgendaWidth();
            checkHeaderButtons();
            await checkNoScrollbarStrip();
            await checkClockAlignment();
            await checkClockTextRelayout();
            await checkPopupTextRelayout();
            applet.menu.close(false);
            return { checks, allocations, failures: [] };
        } finally {
            applet._clockNotify = clockNotify;
            lifecycle.setVisibleRefresh = refresh;
            applet._syncVisibleRefresh();
        }
    }

    global.chronosLayoutRegression = null;
    void run().then(result => { global.chronosLayoutRegression = result; })
        .catch(error => { global.chronosLayoutRegression = { checks, allocations, failures: [String(error)] }; });
}
