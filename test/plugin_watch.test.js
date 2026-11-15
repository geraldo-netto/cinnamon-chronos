const assert = require("node:assert/strict");
const { test } = require("node:test");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const APPLET = path.join(__dirname, "..", "files", "chronos@geraldo-netto");

function loaderWith(gi) {
    const modulePath = path.join(APPLET, "calendarPluginLoader.js");
    delete require.cache[require.resolve(modulePath)];
    global.imports = { gi };
    return require(modulePath);
}

function fakeGi(monitorFails = false) {
    const state = { handlers: [], timers: [], removed: [], cancelled: 0, disconnected: [] };
    const monitor = {
        connect: (signal, handler) => { state.handlers.push(handler); return 7; },
        disconnect: (id) => state.disconnected.push(id),
        cancel: () => state.cancelled++
    };
    const gi = {
        Gio: {
            FileMonitorFlags: { NONE: 0 },
            file_new_for_path: (directory) => ({ monitor_directory() {
                state.directory = directory;
                if (monitorFails) throw new Error("no inotify");
                return monitor;
            } })
        },
        GLib: {
            PRIORITY_DEFAULT: 0, SOURCE_REMOVE: false,
            get_user_data_dir: () => "/home/user/.local/share", path_is_absolute: () => true,
            get_home_dir: () => "/home/user", build_filenamev: (parts) => parts.join("/"),
            timeout_add: (_priority, delay, callback) => { state.timers.push({ delay, callback }); return state.timers.length; },
            source_remove: (id) => state.removed.push(id)
        }
    };
    return { gi, state };
}

test("T1328: a burst of calendar-directory changes is one reload, and cancel releases it", () => {
    const { gi, state } = fakeGi();
    const { watchPluginDirectory, PLUGIN_RELOAD_DELAY_MS } = loaderWith(gi);
    let reloads = 0;
    const watch = watchPluginDirectory(() => reloads++);
    assert.equal(state.directory, "/home/user/.local/share/chronos@geraldo-netto/calendars");
    state.handlers[0](); state.handlers[0](); state.handlers[0]();
    assert.equal(state.timers.length, 1, "one reload for the burst");
    assert.equal(state.timers[0].delay, PLUGIN_RELOAD_DELAY_MS);
    assert.equal(state.timers[0].callback(), false);
    assert.equal(reloads, 1);
    state.handlers[0]();
    watch.cancel();
    assert.deepEqual(state.removed, [2], "a pending reload is removed");
    assert.deepEqual(state.disconnected, [7]);
    assert.equal(state.cancelled, 1);
});

test("T1328: an unwatchable directory is logged and changes nothing", () => {
    const { gi } = fakeGi(true);
    const errors = [];
    const original = global.logError;
    global.logError = (message) => errors.push(String(message));
    try {
        const { watchPluginDirectory } = loaderWith(gi);
        const watch = watchPluginDirectory(() => assert.fail("no reload without a monitor"));
        watch.cancel();
        assert.equal(errors.length, 1);
    } finally {
        global.logError = original;
    }
});

test("T1328: a real directory monitor sees another instance's write", (context) => {
    const home = fs.mkdtempSync(path.join(os.tmpdir(), "chronos-plugin-watch-"));
    context.after(() => fs.rmSync(home, { recursive: true, force: true }));
    const result = spawnSync("cjs", [path.join(__dirname, "helpers/pluginWatchGlib.js"), APPLET],
        { encoding: "utf8", timeout: 15000, env: { ...process.env, XDG_DATA_HOME: home, GIO_USE_FILE_MONITOR: "" } });
    if (result.error?.code === "ENOENT") {
        context.skip("cjs is not installed; the coalescing is covered above");
        return;
    }
    assert.equal(result.status, 0, result.stderr || String(result.error));
    assert.deepEqual(JSON.parse(result.stdout.trim().split("\n").at(-1)), { reloads: 1 });
});
