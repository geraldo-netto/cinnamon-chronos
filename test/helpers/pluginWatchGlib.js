/* global ARGV, print */

// T1328: a real Gio directory monitor on a private XDG data directory sees a
// calendar file another instance's settings wrote, and coalesces the burst.
const GLib = imports.gi.GLib;
imports.searchPath.unshift(ARGV[0]);
const directory = GLib.build_filenamev([GLib.get_user_data_dir(), "chronos@geraldo-netto", "calendars"]);
GLib.mkdir_with_parents(directory, 0o700);
const modules = {};
const runtime = { gi: imports.gi, ui: { appletManager: { applets: { "chronos@geraldo-netto": modules } } } };
for (const name of ["textUtils", "dateMath", "diagnostics", "religiousCatalog", "holidayConstants",
    "holidayRecord", "calendarPluginData", "calendarPluginLoader"]) {
    const source = new TextDecoder().decode(GLib.file_get_contents(`${ARGV[0]}/${name}.js`)[1]);
    const loaded = { exports: {} };
    new Function("imports", "module", source)(runtime, loaded);
    modules[name] = loaded.exports;
}
const module = { exports: modules.calendarPluginLoader };

const loop = GLib.MainLoop.new(null, false);
let reloads = 0;
const watch = module.exports.watchPluginDirectory(() => reloads++);
GLib.timeout_add(GLib.PRIORITY_DEFAULT, 200, () => {
    const file = GLib.build_filenamev([directory, "family.dates.json"]);
    GLib.file_set_contents(file, "{}");
    GLib.file_set_contents(file, "{\"changed\": true}");
    return GLib.SOURCE_REMOVE;
});
GLib.timeout_add(GLib.PRIORITY_DEFAULT, 2000, () => {
    watch.cancel();
    loop.quit();
    return GLib.SOURCE_REMOVE;
});
loop.run();
print(JSON.stringify({ reloads }));
