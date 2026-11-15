const assert = require("node:assert/strict");
const { test } = require("node:test");
const { spawnSync } = require("node:child_process");
const path = require("node:path");

const APPLET = path.join(__dirname, "..", "files", "chronos@geraldo-netto");
// T1331: GLib.TimeZone.new_identifier accepts a path, so a provider-supplied
// "timezone" could make the shell open (and block on) any file.
const HOSTILE = ["/usr/share/zoneinfo/Asia/Tokyo", "../../../usr/share/zoneinfo/Asia/Tokyo",
    ":Europe/Rome", ":/etc/localtime", "Europe/../../../tmp/x", "./UTC", "Asia/./Tokyo", "/run/user/1000/fifo"];
// IANA names, POSIX TZ rules and offsets stay accepted (test/fixtures/timezone_nul_cases.json)
const ORDINARY = ["Europe/Rome", "America/Argentina/Buenos_Aires", "America/Port-au-Prince",
    "Etc/GMT-14", "Etc/GMT+5", "UTC", "Japan", "EST5EDT,M3.2.0/2,M11.1.0/2", "+05:30"];

function worldclockDataWith(asked) {
    for (const name of ["worldclockData", "textUtils"]) {
        delete require.cache[require.resolve(path.join(APPLET, `${name}.js`))];
    }
    global.imports = { gi: { GLib: { TimeZone: {
        new_local: () => ({ get_identifier: () => "Europe/Rome" }),
        new_identifier: (identifier) => { asked.push(identifier); return { get_identifier: () => identifier }; }
    } } } };
    return require(path.join(APPLET, "worldclockData.js"));
}

test("T1331: only IANA-shaped identifiers reach GLib", () => {
    const asked = [];
    const { timezoneFromIdentifier } = worldclockDataWith(asked);
    for (const identifier of HOSTILE) {
        assert.equal(timezoneFromIdentifier(identifier), null, identifier);
    }
    assert.deepEqual(asked, [], "no path was handed to GLib");
    for (const identifier of ORDINARY) {
        assert.ok(timezoneFromIdentifier(identifier), identifier);
    }
    assert.deepEqual(asked, ORDINARY);
});

test("T1331: a geocoded place keeps no path-shaped timezone", () => {
    worldclockDataWith([]);
    const adapters = require(path.join(APPLET, "weatherServiceAdapters.js"));
    for (const timezone of HOSTILE) {
        const place = adapters.openMeteoGeocodePlace({ results: [{ name: "Genova", latitude: 44.4,
            longitude: 8.9, population: 580000, timezone }] }, "Genova");
        assert.equal(place && place.timezone, "", timezone);
        assert.equal(adapters.openMeteoTimezone({ timezone }), "", timezone);
    }
    assert.equal(adapters.openMeteoTimezone({ timezone: "Europe/Rome" }), "Europe/Rome");
    const TextUtils = require(path.join(APPLET, "textUtils.js"));
    for (const identifier of HOSTILE) {
        assert.equal(TextUtils.validTimezoneIdentifier(identifier), false, identifier);
    }
    for (const identifier of ORDINARY) {
        assert.equal(TextUtils.validTimezoneIdentifier(identifier), true, identifier);
    }
});

test("T1331: on real GLib a path is refused before it is opened", (context) => {
    const result = spawnSync("cjs", [path.join(__dirname, "helpers/timezoneShapeGlib.js"), APPLET],
        { encoding: "utf8", timeout: 10000 });
    if (result.error?.code === "ENOENT") {
        context.skip("cjs is not installed");
        return;
    }
    assert.equal(result.status, 0, result.stderr);
    assert.deepEqual(JSON.parse(result.stdout.trim().split("\n").at(-1)), [null, null, "Asia/Tokyo"]);
});
