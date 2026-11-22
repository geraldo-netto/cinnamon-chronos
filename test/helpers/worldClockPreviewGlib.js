/* global ARGV, print */
const GLib = imports.gi.GLib;
const CinnamonDesktop = imports.gi.CinnamonDesktop;
const modules = { localeText: { translate: text => text }, worldclockData: {}, elapsedTime: {} };
const runtime = { gi: { GLib, CinnamonDesktop }, ui: { appletManager: {
    applets: { "chronos@geraldo-netto": modules }
} } };

function readModule(name, file) {
    const source = new TextDecoder().decode(GLib.file_get_contents(`${ARGV[0]}/${file}`)[1]);
    const module = { exports: {} };
    new Function("imports", "module", "require", source)(runtime, module,
        dependency => modules[dependency.replace("./", "")]);
    modules[name] = module.exports;
}

for (const name of ["textUtils", "dateMath", "dateFormats"]) {
    readModule(name, `${name}.js`);
}
readModule("popupLabel", "6.0/popupLabel.js");
readModule("worldclocks", "6.0/worldclocks.js");

const fixture = JSON.parse(new TextDecoder().decode(GLib.file_get_contents(ARGV[1])[1]));
const instant = GLib.DateTime.new_from_iso8601(fixture.instant, null);
const clock = new CinnamonDesktop.WallClock();

function renderCase(input) {
    const accepted = modules.dateFormats.dateFormatWithinLimit(input.input) &&
        clock.set_format_string(input.input);
    const format = accepted ? input.input : (input.use24h ? "%H:%M" : "%-l:%M %p");
    const world = Object.create(modules.worldclocks.Worldclocks.prototype);
    world.format = null;
    world.clocks = [];
    world.setFormat(format);
    const zone = GLib.TimeZone.new_identifier(input.zone);
    return { format: world.format, stamp: world._formatTime(instant.to_timezone(zone)) };
}

try {
    print(JSON.stringify(fixture.cases.map(renderCase)));
} finally {
    clock.run_dispose();
}
