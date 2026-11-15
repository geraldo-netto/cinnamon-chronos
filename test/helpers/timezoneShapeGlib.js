/* global ARGV, print */

// T1331: the real worldclockData on real GLib, which would open a path.
const GLib = imports.gi.GLib;
const modules = { localeText: { translate: (text) => text }, ioUtils: {} };
const runtime = { gi: imports.gi, ui: { appletManager: { applets: { "chronos@geraldo-netto": modules } } } };
for (const name of ["textUtils", "clockLimits", "diagnostics", "providerUtils", "worldclockData"]) {
    const source = new TextDecoder().decode(GLib.file_get_contents(`${ARGV[0]}/${name}.js`)[1]);
    const module = { exports: {} };
    new Function("imports", "module", source)(runtime, module);
    modules[name] = module.exports;
}
const tz = (identifier) => modules.worldclockData.timezoneFromIdentifier(identifier);
print(JSON.stringify([tz("/usr/share/zoneinfo/Asia/Tokyo"), tz("../../../usr/share/zoneinfo/Asia/Tokyo"),
    tz("Asia/Tokyo")?.get_identifier() ?? null]));
