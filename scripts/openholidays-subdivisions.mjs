// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
//
// SPDX-License-Identifier: GPL-2.0-or-later

// Regenerates the subdivisions only OpenHolidays answers (T1184): the ones its
// public-holiday rows actually name, beyond the ISO regions Enrico and
// Nager.Date answer. It rewrites the generated block in holidayConstants.js and the
// matching region_<country> choices in the settings schema. Run by hand, like po/makepot; it needs the
// network, and nothing at build or test time calls the service.
//
//     node scripts/openholidays-subdivisions.mjs

import { readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

/* global fetch, AbortSignal */

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const APPLET = path.join(ROOT, "files", "chronos@geraldo-netto");
const API = "https://openholidaysapi.org";
const REGION_TOOLTIP = "Region whose public holidays are marked, on top of the national ones. " +
    "Choose Nationwide only to mark just the holidays that apply nationwide. " +
    "The region is sent to the holiday services along with the country.";

function englishOrFirst(texts) {
    const list = Array.isArray(texts) ? texts : [];
    const english = list.find((entry) => entry.language === "EN");
    return (english || list[0] || { text: "" }).text.trim();
}

// code -> { node, parent code }, over a /Subdivisions tree
function indexSubdivisions(trees) {
    const index = new Map();
    const visit = (nodes, parent) => {
        for (const node of nodes || []) {
            index.set(node.code, { node, parent });
            visit(node.children, node.code);
        }
    };
    visit(trees, null);
    return index;
}

// Every subdivision a non-nationwide public-holiday row names.
function referencedCodes(holidays) {
    const codes = new Set();
    for (const holiday of holidays) {
        if (holiday.nationwide) continue;
        for (const entry of holiday.subdivisions || []) codes.add(entry.code);
    }
    return codes;
}

// "IT-LI-GE" is stored as "li-ge", as the ISO regions store "CH-ZH" as "zh".
// The key also names the holiday cache file, which
// scripts/cleanup-calendar-cache.mjs matches by [a-z0-9-] (T1297).
const REGION_KEY = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

function regionKey(iso2, code) {
    const prefix = iso2 + "-";
    if (!code.startsWith(prefix)) throw new Error(`${code} is not a ${iso2} subdivision`);
    const key = code.slice(prefix.length).toLowerCase();
    if (!REGION_KEY.test(key)) throw new Error(`${code} cannot name a region key`);
    return key;
}

function optionLabel(entry) {
    const scope = entry.parent ? `${entry.level}, ${entry.parent}` : entry.level;
    return `${entry.name} (${scope})`;
}

function subdivisionEntry(iso2, code, english, native, isoOwners) {
    const found = english.get(code);
    if (!found) throw new Error(`${code} is named by a holiday but not listed as a subdivision`);
    const name = (local) => englishOrFirst(local?.node.name) || englishOrFirst(found.node.name);
    const parent = found.parent ? englishOrFirst(native.get(found.parent)?.node.name) ||
        englishOrFirst(english.get(found.parent).node.name) : "";
    if (found.parent && found.parent !== code.slice(0, code.lastIndexOf("-"))) {
        throw new Error(`${code} does not identify its listed parent ${found.parent}`);
    }
    const isoCode = isoOwners.get(found.node.isoCode) === code ? found.node.isoCode : undefined;
    return { key: regionKey(iso2, code), code, name: name(native.get(code)),
        level: englishOrFirst(found.node.category), parent, isoCode };
}

// A shared ISO code identifies neither individual subdivision, including when
// just one of them has a listed public holiday.
function uniqueIsoOwners(index) {
    const owners = new Map();
    for (const { node } of index.values()) {
        if (node.isoCode) owners.set(node.isoCode, owners.has(node.isoCode) ? null : node.code);
    }
    return owners;
}

// The subdivisions of one country that only OpenHolidays answers, by label.
function countrySubdivisions({ iso2, english, native, holidays, isoCodes }) {
    const englishIndex = indexSubdivisions(english);
    const nativeIndex = indexSubdivisions(native);
    const isoOwners = uniqueIsoOwners(englishIndex);
    const entries = [...referencedCodes(holidays)].filter((code) => !isoCodes.has(code))
        .map((code) => subdivisionEntry(iso2, code, englishIndex, nativeIndex, isoOwners))
        .sort((a, b) => optionLabel(a).localeCompare(optionLabel(b), "en") || a.code.localeCompare(b.code));
    const labels = new Set();
    for (const entry of entries) {
        const label = optionLabel(entry);
        if (labels.has(label)) throw new Error(`two ${iso2} subdivisions are labelled ${label}`);
        labels.add(label);
    }
    return entries;
}

const BEGIN = "// BEGIN GENERATED SUBDIVISIONS\n";
const END = "// END GENERATED SUBDIVISIONS\n";

function renderTable(table, value) {
    return Object.keys(table).sort().map((country) => {
        const rows = table[country].map((entry) =>
            `        ${JSON.stringify(entry.key)}: ${JSON.stringify(value(entry))}`);
        return `    ${country}: {\n${rows.join(",\n")}\n    }`;
    }).join(",\n");
}

function parentNames(table) {
    const names = Object.values(table).flat().filter(entry => entry.parent)
        .map(entry => [entry.code.slice(0, entry.code.lastIndexOf("-")), entry.parent]);
    return Object.fromEntries(names.sort(([a], [b]) => a.localeCompare(b, "en")));
}

function isoRegions(table) {
    return Object.fromEntries(Object.values(table).flat().filter(entry => entry.isoCode)
        .map(entry => [entry.isoCode, entry.key]));
}

// The codes route requests; the names label a subdivision's holidays (T1327).
function renderBlock(table, { retrieved, years }) {
    return `// Generated by scripts/openholidays-subdivisions.mjs on ${retrieved} from
// ${API} public holidays for ${years[0]}–${years.at(-1)}; do not edit by hand.
var OPEN_HOLIDAYS_SUBDIVISIONS = { // NOSONAR [S3504] -- GJS importer export
${renderTable(table, (entry) => entry.code)}
};
var OPEN_HOLIDAYS_SUBDIVISION_NAMES = { // NOSONAR [S3504] -- GJS importer export
${renderTable(table, (entry) => entry.name)}
};
const OPEN_HOLIDAYS_ISO_REGIONS = ${JSON.stringify(isoRegions(table), null, 4)};
const OPEN_HOLIDAYS_PARENT_NAMES = ${JSON.stringify(parentNames(table), null, 4)};
`;
}

function replaceBlock(source, block) {
    const start = source.indexOf(BEGIN);
    const end = source.indexOf(END);
    if (start < 0 || end < start) throw new Error("holidayConstants.js has no generated subdivision block");
    return source.slice(0, start + BEGIN.length) + block + source.slice(end);
}

function regionSetting(country, options) {
    return { type: "custom", file: "settings_widgets.py", widget: "OptionLabelComboBox",
        default: "global", description: "Region", tooltip: REGION_TOOLTIP,
        dependency: `country=${country}`, options };
}

function isoOptions(schema, key, isoRegions, country) {
    const iso = new Set(["global", ...Object.keys(isoRegions[country] || {})]);
    return Object.fromEntries(Object.entries(schema[key]?.options || { "Nationwide only": "global" })
        .filter(([, value]) => iso.has(value)));
}

// Rebuilds every region_<country> choice list from the ISO regions it offers
// plus the generated subdivisions, so a rerun replaces, not appends, and a
// country the service no longer subdivides loses its selector.
// Only Nationwide only left: there is nothing to choose, so no selector.
function placeRegionSetting(schema, country, options) {
    const keys = schema.layout.section2.keys;
    const key = `region_${country}`;
    if (Object.keys(options).length < 2) {
        delete schema[key];
        if (keys.includes(key)) keys.splice(keys.indexOf(key), 1);
    } else if (schema[key]) {
        schema[key].options = options;
    } else {
        schema[key] = regionSetting(country, options);
        keys.splice(keys.indexOf("extra-country-calendars"), 0, key);
    }
}

function updateSchema(schema, table, isoRegions) {
    const countries = new Set([...Object.keys(table),
        ...Object.keys(schema).filter((key) => key.startsWith("region_")).map((key) => key.slice(7))]);
    for (const country of countries) {
        const options = isoOptions(schema, `region_${country}`, isoRegions, country);
        for (const entry of table[country] || []) options[optionLabel(entry)] = entry.key;
        placeRegionSetting(schema, country, options);
    }
    return schema;
}

async function getJson(fetchJson, route) {
    const data = await fetchJson(`${API}${route}`);
    if (!Array.isArray(data)) throw new Error(`${route} answered no list`);
    return data;
}

async function countryData(fetchJson, iso2, language, years) {
    const subdivisions = (lang) => getJson(fetchJson, `/Subdivisions?countryIsoCode=${iso2}&languageIsoCode=${lang}`);
    const holidays = await getJson(fetchJson, `/PublicHolidays?countryIsoCode=${iso2}` +
        `&validFrom=${years[0]}-01-01&validTo=${years.at(-1)}-12-31&languageIsoCode=EN`);
    return { english: await subdivisions("EN"), native: await subdivisions(language), holidays };
}

async function buildTable(fetchJson, constants, years) {
    const languages = new Map((await getJson(fetchJson, "/Countries?languageIsoCode=EN"))
        .map((country) => [country.isoCode, (country.officialLanguages || ["EN"])[0]]));
    const table = {};
    for (const country of Object.keys(constants.OPEN_HOLIDAYS_COUNTRIES).sort()) {
        const iso2 = constants.COUNTRY_TO_ISO2[country];
        if (!languages.has(iso2)) continue;
        const data = await countryData(fetchJson, iso2, languages.get(iso2), years);
        const isoCodes = new Set(Object.values(constants.ISO_REGION_TO_SUBDIVISION[country] || {}));
        const entries = countrySubdivisions({ iso2, isoCodes, ...data });
        if (entries.length) table[country] = entries;
    }
    return table;
}

async function fetchJson(url) {
    const response = await fetch(url, { headers: { accept: "application/json" },
        signal: AbortSignal.timeout(60000) });
    if (!response.ok) throw new Error(`${url} answered ${response.status}`);
    return response.json();
}

async function main(now = new Date(), fetcher = fetchJson, root = APPLET) {
    const constants = createRequire(import.meta.url)(path.join(root, "holidayConstants.js"));
    const year = now.getUTCFullYear();
    const years = [year - 1, year, year + 1];
    const table = await buildTable(fetcher, constants, years);
    const schemaPath = path.join(root, "6.0", "settings-schema.json");
    const schema = updateSchema(JSON.parse(await readFile(schemaPath, "utf8")), table,
        constants.ISO_REGION_TO_SUBDIVISION);
    const constantsPath = path.join(root, "holidayConstants.js");
    await writeFile(constantsPath, replaceBlock(await readFile(constantsPath, "utf8"),
        renderBlock(table, { retrieved: now.toISOString().slice(0, 10), years })));
    await writeFile(schemaPath, JSON.stringify(schema, null, 4) + "\n");
    return table;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    await main();
}

export { countrySubdivisions, indexSubdivisions, main, optionLabel, referencedCodes, regionKey,
    regionSetting, renderBlock, replaceBlock, updateSchema };
