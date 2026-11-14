const assert = require("node:assert/strict");
const { test } = require("node:test");
const calendar = require("../files/chronos@geraldo-netto/religiousHolidays");
const schema = require("../files/chronos@geraldo-netto/6.0/settings-schema.json");

// T1187: independent month/day contract from the approved source review.
const expected = [
    [1, 20, "Oxóssi"], [2, 2, "Iemanjá"], [4, 23, "Ogum — São Paulo"],
    [6, 13, "Exu"], [6, 13, "Ogum — Bahia"], [6, 24, "Xangô"],
    [6, 29, "Xangô"], [7, 26, "Nanã"], [8, 16, "Obaluaê"],
    [9, 27, "Ibeji / Erês"], [9, 30, "Xangô"], [10, 5, "Ossain"],
    [10, 12, "Oxum"], [11, 2, "Obaluaê"], [12, 4, "Iansã"],
    [12, 8, "Oxum"], [12, 17, "Obaluaê"], [12, 25, "Oxalá"]
];

test("T1187: Umbanda retains every approved fixed date throughout years 1–9999", () => {
    for (let year = 1; year <= 9999; year++) {
        const rows = calendar.holidaysForYear(year, ["umbanda"]);
        assert.deepEqual(rows.map(({ month, day, name }) => [month, day, name]),
            expected.map(([month, day, name]) => [month, day, `${name} (Umbanda)`]));
        assert.ok(rows.every((row) => row.year === year));
        assert.ok(rows.every((row) => row.flags.length === 1 &&
            row.flags[0] === "religious_holiday"));
        assert.deepEqual(calendar.availableReligionIds(year, ["umbanda"]), ["umbanda"]);
    }
    calendar.releaseMemos();
});

test("T1187: same-day Exu and regional Ogum remain visible together", () => {
    const row = calendar.monthMap(2026, 6, ["umbanda"]).get("6/13");
    assert.match(row.name, /Exu \(Umbanda\)/);
    assert.match(row.name, /Ogum — Bahia \(Umbanda\)/);
    assert.deepEqual(row.flags, ["religious_holiday"]);
    calendar.releaseMemos();
});

test("T1187: Umbanda is opt-in and rejects invalid years", () => {
    assert.equal(schema["religion-umbanda"].default, false);
    assert.equal(schema["religion-umbanda"].description, "Umbanda");
    assert.ok(schema.layout.section6.keys.includes("religion-umbanda"));
    for (const year of [0, 10000, -1, 1.5, NaN, Infinity, "2026", null, {}]) {
        assert.deepEqual(calendar.holidaysForYear(year, ["umbanda"]), []);
        assert.deepEqual(calendar.availableReligionIds(year, ["umbanda"]), []);
    }
    assert.deepEqual(calendar.holidaysForYear(2026, []), []);
    calendar.releaseMemos();
});
