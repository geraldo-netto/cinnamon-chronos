const assert = require("node:assert/strict");
const { test } = require("node:test");
const { spawnSync } = require("node:child_process");
const path = require("node:path");
const fixture = require("./fixtures/world_clock_preview.json");

test("T1214 actual world-clock rendering matches shared native preview examples", () => {
    const result = spawnSync("cjs", [path.join(__dirname, "helpers/worldClockPreviewGlib.js"),
        path.resolve(__dirname, "../files/chronos@geraldo-netto"),
        path.join(__dirname, "fixtures/world_clock_preview.json")],
    { encoding: "utf8", env: { ...process.env, LC_ALL: fixture.locale } });
    assert.equal(result.status, 0, result.stderr || String(result.error));
    assert.deepEqual(JSON.parse(result.stdout), fixture.cases.map(item =>
        ({ format: item.format, stamp: item.expected })));
});
