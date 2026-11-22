const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const ROOT = path.join(__dirname, "..");
const APPLET = path.join(ROOT, "files", "chronos@geraldo-netto");
const generator = () => import(pathToFileURL(path.join(ROOT, "scripts", "openholidays-subdivisions.mjs")).href);

// T1184: shapes recorded from OpenHolidays /Subdivisions and /PublicHolidays
const ITALY_EN = [{ code: "IT-LI", name: [{ language: "EN", text: "Liguria" }],
    category: [{ language: "EN", text: "region" }],
    children: [{ code: "IT-LI-GE", isoCode: "IT-GE", name: [{ language: "EN", text: "Genoa" }],
        category: [{ language: "EN", text: "metropolitan city" }] }] }];
const ITALY_IT = [{ code: "IT-LI", name: [{ language: "IT", text: "Liguria" }],
    children: [{ code: "IT-LI-GE", name: [{ language: "IT", text: "Genova" }] }] }];
const ITALY_HOLIDAYS = [
    { nationwide: true, subdivisions: [] },
    { nationwide: false, subdivisions: [{ code: "IT-LI-GE" }] }
];

test("T1184: only subdivisions a public holiday names are offered, by native name", async () => {
    const { countrySubdivisions, optionLabel } = await generator();
    const entries = countrySubdivisions({ iso2: "IT", english: ITALY_EN, native: ITALY_IT,
        holidays: ITALY_HOLIDAYS, isoCodes: new Set() });

    assert.deepEqual(entries, [{ key: "li-ge", code: "IT-LI-GE", name: "Genova",
        level: "metropolitan city", parent: "Liguria", isoCode: "IT-GE" }]);
    assert.equal(optionLabel(entries[0]), "Genova (metropolitan city, Liguria)");
    assert.equal(optionLabel({ name: "Azores", level: "autonomous region", parent: "" }),
        "Azores (autonomous region)");
    assert.deepEqual(countrySubdivisions({ iso2: "IT", english: ITALY_EN, native: [],
        holidays: ITALY_HOLIDAYS, isoCodes: new Set(["IT-LI-GE"]) }), [],
    "a region every service answers is not OpenHolidays-only");
    assert.equal(countrySubdivisions({ iso2: "IT", english: ITALY_EN, native: [],
        holidays: ITALY_HOLIDAYS, isoCodes: new Set() })[0].name, "Genoa",
    "the English name stands in for a missing native one");
});

test("T1184: the generator refuses subdivisions it cannot name or tell apart", async () => {
    const { countrySubdivisions, regionKey } = await generator();
    assert.throws(() => regionKey("IT", "DE-BY"), /not a IT subdivision/);
    // T1297: a key becomes a cache filename the cleanup script matches by [a-z0-9-]
    assert.throws(() => regionKey("AT", "AT-KÄ"), /AT-KÄ cannot name a region key/);
    assert.throws(() => regionKey("IT", "IT-LI GE"), /cannot name a region key/);
    assert.equal(regionKey("CH", "CH-AG-BA-BA"), "ag-ba-ba");
    assert.throws(() => countrySubdivisions({ iso2: "IT", english: [], native: [],
        holidays: ITALY_HOLIDAYS, isoCodes: new Set() }), /not listed as a subdivision/);
    const twins = [{ code: "PT-FA", name: [{ language: "EN", text: "Faro" }], category: [],
        children: ["PT-FA-LA", "PT-FA-LB"].map((code) => ({ code,
            name: [{ language: "EN", text: "Lagoa" }], category: [{ language: "EN", text: "municipality" }] })) }];
    assert.throws(() => countrySubdivisions({ iso2: "PT", english: twins, native: [],
        holidays: [{ subdivisions: [{ code: "PT-FA-LA" }, { code: "PT-FA-LB" }] }], isoCodes: new Set() }),
    /two PT subdivisions are labelled Lagoa/);
});

function sampleSchema() {
    return {
        layout: { section2: { keys: ["country", "region_deu", "extra-country-calendars"] } },
        region_deu: { options: { "Nationwide only": "global", Bayern: "by", "Stale (municipality, X)": "x-st" } }
    };
}

test("T1184: regenerating replaces earlier subdivisions and adds new countries", async () => {
    const { updateSchema } = await generator();
    const table = {
        deu: [{ key: "by-au", code: "DE-BY-AU", name: "Augsburg", level: "municipality", parent: "Bayern" }],
        ita: [{ key: "li-ge", code: "IT-LI-GE", name: "Genova", level: "metropolitan city", parent: "Liguria" }]
    };
    const schema = updateSchema(sampleSchema(), table, { deu: { by: "DE-BY" } });

    assert.deepEqual(schema.region_deu.options, { "Nationwide only": "global", Bayern: "by",
        "Augsburg (municipality, Bayern)": "by-au" });
    assert.deepEqual(schema.region_ita.options, { "Nationwide only": "global",
        "Genova (metropolitan city, Liguria)": "li-ge" });
    assert.equal(schema.region_ita.dependency, "country=ita");
    assert.equal(schema.region_ita.widget, "OptionLabelComboBox");
    assert.deepEqual(schema.layout.section2.keys,
        ["country", "region_deu", "region_ita", "extra-country-calendars"]);
    assert.deepEqual(updateSchema(schema, table, { deu: { by: "DE-BY" } }).layout.section2.keys,
        ["country", "region_deu", "region_ita", "extra-country-calendars"], "a rerun adds nothing");

    const dropped = updateSchema(schema, {}, { deu: { by: "DE-BY" } });
    assert.equal(dropped.region_ita, undefined, "a country no longer subdivided loses its selector");
    assert.deepEqual(dropped.region_deu.options, { "Nationwide only": "global", Bayern: "by" });
    assert.deepEqual(dropped.layout.section2.keys, ["country", "region_deu", "extra-country-calendars"]);
});

test("T1184: the generated block loads and names its source", async () => {
    const { renderBlock, replaceBlock } = await generator();
    const block = renderBlock({ ita: [{ key: "li-ge", code: "IT-LI-GE", name: "Genova" }] },
        { retrieved: "2026-11-15", years: [2025, 2026, 2027] });
    const source = replaceBlock("head\n// BEGIN GENERATED SUBDIVISIONS\nstale\n// END GENERATED SUBDIVISIONS\ntail\n", block);
    const [table, names] = new Function(`${source.replace(/^(head|tail)$/gm, "")};
        return [OPEN_HOLIDAYS_SUBDIVISIONS, OPEN_HOLIDAYS_SUBDIVISION_NAMES];`)();

    assert.deepEqual(table, { ita: { "li-ge": "IT-LI-GE" } });
    assert.deepEqual(names, { ita: { "li-ge": "Genova" } }, "T1327: the place names travel with the codes");
    assert.doesNotMatch(source, /stale/);
    assert.match(source, /on 2026-11-15 from\n\/\/ https:\/\/openholidaysapi\.org public holidays for 2025–2027/);
    assert.throws(() => replaceBlock("no markers", block), /no generated subdivision block/);
});

function copyApplet() {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "chronos-subdivisions-"));
    fs.copyFileSync(path.join(APPLET, "holidayConstants.js"), path.join(root, "holidayConstants.js"));
    fs.mkdirSync(path.join(root, "6.0"));
    fs.copyFileSync(path.join(APPLET, "6.0", "settings-schema.json"), path.join(root, "6.0", "settings-schema.json"));
    return root;
}

function fakeService(requests) {
    const answers = [
        [/\/Countries\?/, [{ isoCode: "IT", officialLanguages: ["IT"] }]],
        [/\/Subdivisions\?countryIsoCode=IT&languageIsoCode=EN$/, ITALY_EN],
        [/\/Subdivisions\?countryIsoCode=IT&languageIsoCode=IT$/, ITALY_IT],
        [/\/PublicHolidays\?countryIsoCode=IT&validFrom=2025-01-01&validTo=2027-12-31/, ITALY_HOLIDAYS]
    ];
    return async (url) => {
        requests.push(url);
        const found = answers.find(([pattern]) => pattern.test(url));
        return found ? found[1] : { error: "unexpected" };
    };
}

test("T1184: a full run writes the module and the schema from the service's answers", async () => {
    const { main } = await generator();
    const root = copyApplet();
    const requests = [];
    try {
        const table = await main(new Date("2026-11-15T12:00:00Z"), fakeService(requests), root);
        assert.deepEqual(Object.keys(table), ["ita"]);
        assert.equal(requests.length, 4, "one country list, two subdivision trees, one holiday range");
        const written = fs.readFileSync(path.join(root, "holidayConstants.js"), "utf8");
        assert.match(written, /ita: \{\n {8}"li-ge": "IT-LI-GE"\n {4}\}/);
        const schema = JSON.parse(fs.readFileSync(path.join(root, "6.0", "settings-schema.json"), "utf8"));
        assert.equal(schema.region_ita.options["Genova (metropolitan city, Liguria)"], "li-ge");
        assert.equal(schema.region_prt, undefined, "a country the service did not list is dropped");

        await assert.rejects(main(new Date("2026-11-15T12:00:00Z"), async () => ({}), root),
            /\/Countries\?languageIsoCode=EN answered no list/);
    } finally {
        fs.rmSync(root, { recursive: true, force: true });
    }
});

// T1354: the generator kept the region tooltip from before e16ded5, so a rerun
// that created a region key dropped its privacy sentence
test("T1354: a generated region setting matches every region setting in the schema", async () => {
    const { regionSetting } = await generator();
    const schema = JSON.parse(fs.readFileSync(path.join(APPLET, "6.0", "settings-schema.json"), "utf8"));
    const keys = Object.keys(schema).filter((key) => key.startsWith("region_"));
    assert.ok(keys.length > 0);
    for (const key of keys) {
        const country = key.slice("region_".length);
        assert.deepEqual(regionSetting(country, schema[key].options), schema[key], key);
    }
});

test("T1363: the ISO catalogue includes exact identities and refuses a shared boundary", async () => {
    const { countrySubdivisions, renderBlock } = await generator();
    const sibling = { code: "IT-LI-XX", isoCode: "IT-GE", name: [{ language: "EN", text: "Other" }] };
    const english = [{ ...ITALY_EN[0], children: [...ITALY_EN[0].children, sibling] }];
    const [genoa] = countrySubdivisions({ iso2: "IT", english, native: ITALY_IT,
        holidays: ITALY_HOLIDAYS, isoCodes: new Set() });
    assert.equal(genoa.isoCode, undefined);
    const block = renderBlock({ fra: [{ code: "FR-BL", isoCode: "FR-BL", key: "bl", name: "Saint-Barthélemy" }] },
        { years: [2025, 2027], retrieved: "2026-11-22" });
    assert.match(block, /OPEN_HOLIDAYS_ISO_REGIONS = \{\n\s*"FR-BL": "bl"/);
});
