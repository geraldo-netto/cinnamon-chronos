// Chronos Calendar — a Cinnamon calendar applet.
// Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
// Derived from calendar@ccprog (Claus Colloseus) and
// calendar@simonwiles.net (Simon Wiles).
//
// SPDX-License-Identifier: GPL-2.0-or-later
// This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
// this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

/* eslint camelcase: "off" */

var HOLIDAY_ERRORS = { // NOSONAR [S3504] -- GJS importer export
    SERVICE_UNAVAILABLE: "Holiday service unavailable",
    // A religion outside its coverage is not an error: the registry leaves it
    // out of that year, and settings lists it as unavailable this year.
    INVALID_RESPONSE: "Holiday data unavailable"
};
const HOLIDAY_ERROR_CODES = new Set(Object.values(HOLIDAY_ERRORS));

// An adapter may answer with one of these instead of a payload. They are the
// app's own vocabulary, translated at the label; a vendor's diagnostic string
// is not, and is collapsed onto INVALID_RESPONSE by the service.
function isHolidayErrorCode(value) {
    return HOLIDAY_ERROR_CODES.has(value);
}

var HOLIDAY_PROVIDER_NAMES = { // NOSONAR [S3504] -- GJS importer export
    ENRICO: "Enrico",
    OPEN_HOLIDAYS: "OpenHolidays",
    NAGER_DATE: "Nager.Date"
};
var GLOBAL_REGION = "global"; // NOSONAR [S3504] -- GJS importer export
// A country's provider can return optional, bank, or unclassified observances.
// Source category does not add PUBLIC_HOLIDAY_FLAG; only explicit provider
// classification marks a public holiday in the shared month map.
// One day of the matched-month map the calendar grid and the event column both
// read. It used to be an anonymous [name, flags] tuple, flattened by two
// producers and recovered by index in three places across two modules, with no
// name, type or validation anywhere and a one-line comment inside a consumer as
// its only description. That is the same shape as the popupEntry.temperature
// defect: adding a field meant editing five positional sites, and getting one
// wrong yields the wrong tooltip or agenda label rather than an exception.
//
// It lives here, with the flag vocabulary it carries, because this module has
// no dependencies — every producer and consumer of the map can reach it without
// pulling anything else along.
function monthHolidayEntry(name, flags) {
    return { name, flags: flags || [] };
}

var PUBLIC_HOLIDAY_FLAG = "public_holiday"; // NOSONAR [S3504] -- GJS importer export
var RELIGIOUS_HOLIDAY_FLAG = "religious_holiday"; // NOSONAR [S3504] -- GJS importer export
// an imported calendar's event that makes no non-working claim
var CALENDAR_OBSERVANCE_FLAG = "calendar_observance"; // NOSONAR [S3504] -- GJS importer export
// Enrico's own token, and the only holiday flag this applet does not mint
// itself. Its v2.0 rows carry an optional `flags` array beside `holidayType`,
// and EnricoServiceAdapter._flags keeps that array verbatim when it is present;
// Christmas Eve in Italy is the row that has it. The uppercase spelling is the
// wire's, which is why the two _flags implementations that lowercase a type
// enum can never produce it.
//
// It is a per-provider claim about one date, so holidayCache's merge keeps it
// only when both rows agree the day is partial: a full public holiday landing on
// the same date makes the whole day non-working.
var PART_DAY_HOLIDAY = "PART_DAY_HOLIDAY"; // NOSONAR [S3504] -- GJS importer export
// the countries the settings combobox offers; a value outside this list
// cannot be picked in the UI and no provider can answer for it
var SUPPORTED_COUNTRIES = [ // NOSONAR [S3504] -- GJS importer export
    "ago", "arg", "aus", "aut", "bel", "bih", "blr", "bgr", "bra", "can",
    "chl", "chn", "col", "hrv", "cyp", "cze", "dnk", "slv",
    "est", "esp", "fin", "fra", "deu", "grc", "hkg", "hun",
    "isl", "irl", "imn", "isr", "ita", "jpn", "kor", "xkx",
    "lva", "ltu", "lux", "mkd", "mne", "mex", "nld", "nzl",
    "nor", "per", "phl", "pol", "prt", "rou", "rus", "srb",
    "sgp", "svk", "svn", "zaf", "swe", "che", "tur", "ukr",
    "gbr", "usa"
];

// The ISO-639-1 language Nager.Date writes a country's `localName` in.
//
// The adapter used to tag that name `lang: "local"`, which `localizeName` can
// never select — it keeps only the message language or `en` — so the local name
// was fetched, validated, and then discarded on every non-English desktop. A
// real language tag is what makes it selectable, and it has to be the country's
// language rather than a generic "local" marker: a Spanish desktop asking for
// German holidays must still get the English name, not the German one.
//
// Sampled from the live API rather than assumed, because the multilingual
// countries each pick one: Belgium answers in Dutch, Switzerland in German,
// Ireland in Irish, Luxembourg in Luxembourgish, the Philippines in Tagalog.
// Norwegian is tagged `nb` because that is what Nager writes and what a
// Norwegian desktop's message locale reports; `no` would never match.
// Countries that answer in English are absent: their `localName` equals `name`,
// and a second `en` entry would only make the selection ambiguous.
var COUNTRY_TO_LANGUAGE = { // NOSONAR [S3504] -- GJS importer export
    ago: "pt",
    arg: "es",
    aut: "de",
    bel: "nl",
    bih: "bs",
    blr: "be",
    bgr: "bg",
    bra: "pt",
    che: "de",
    chl: "es",
    chn: "zh",
    col: "es",
    cyp: "el",
    cze: "cs",
    deu: "de",
    dnk: "da",
    esp: "es",
    est: "et",
    fin: "fi",
    fra: "fr",
    grc: "el",
    hkg: "zh",
    hrv: "hr",
    hun: "hu",
    irl: "ga",
    isl: "is",
    isr: "he",
    ita: "it",
    jpn: "ja",
    kor: "ko",
    ltu: "lt",
    lux: "lb",
    lva: "lv",
    mex: "es",
    mkd: "mk",
    mne: "sr",
    nld: "nl",
    nor: "nb",
    per: "es",
    phl: "tl",
    pol: "pl",
    prt: "pt",
    rou: "ro",
    rus: "ru",
    slv: "es",
    srb: "sr",
    svk: "sk",
    svn: "sl",
    swe: "sv",
    tur: "tr",
    ukr: "uk",
    xkx: "sq"
};

var OPEN_HOLIDAYS_COUNTRIES = { // NOSONAR [S3504] -- GJS importer export
    aut: true,
    bel: true,
    blr: true,
    bgr: true,
    bra: true,
    che: true,
    cze: true,
    deu: true,
    esp: true,
    est: true,
    fra: true,
    hrv: true,
    hun: true,
    irl: true,
    ita: true,
    ltu: true,
    lux: true,
    lva: true,
    mex: true,
    nld: true,
    pol: true,
    prt: true,
    rou: true,
    srb: true,
    svk: true,
    svn: true,
    swe: true,
    zaf: true
};
var COUNTRY_TO_ISO2 = { // NOSONAR [S3504] -- GJS importer export
    ago: "AO",
    arg: "AR",
    aus: "AU",
    aut: "AT",
    bel: "BE",
    bih: "BA",
    blr: "BY",
    bgr: "BG",
    bra: "BR",
    can: "CA",
    che: "CH",
    chl: "CL",
    chn: "CN",
    col: "CO",
    cyp: "CY",
    cze: "CZ",
    deu: "DE",
    dnk: "DK",
    esp: "ES",
    est: "EE",
    fin: "FI",
    fra: "FR",
    gbr: "GB",
    grc: "GR",
    hkg: "HK",
    hrv: "HR",
    hun: "HU",
    imn: "IM",
    irl: "IE",
    isl: "IS",
    isr: "IL",
    ita: "IT",
    jpn: "JP",
    kor: "KR",
    ltu: "LT",
    lux: "LU",
    lva: "LV",
    mex: "MX",
    mkd: "MK",
    mne: "ME",
    nld: "NL",
    nor: "NO",
    nzl: "NZ",
    per: "PE",
    phl: "PH",
    pol: "PL",
    prt: "PT",
    rou: "RO",
    rus: "RU",
    sgp: "SG",
    slv: "SV",
    srb: "RS",
    svk: "SK",
    svn: "SI",
    swe: "SE",
    tur: "TR",
    ukr: "UA",
    usa: "US",
    // Kosovo has no assigned ISO 3166-1 code; XK is the user-assigned one both
    // fallback providers key on
    xkx: "XK",
    zaf: "ZA"
};
var ISO2_TO_COUNTRY = {}; // NOSONAR [S3504] -- GJS importer export
for (let country of Object.keys(COUNTRY_TO_ISO2)) {
    ISO2_TO_COUNTRY[COUNTRY_TO_ISO2[country]] = country;
}

function countryFromIso2(code) {
    if (typeof code !== "string") {
        return "";
    }

    return ISO2_TO_COUNTRY[code.trim().toUpperCase()] || "";
}

// Regions every service answers: Enrico by key, OpenHolidays and Nager.Date by
// the ISO 3166-2 code.
var ISO_REGION_TO_SUBDIVISION = { // NOSONAR [S3504] -- GJS importer export
    aus: {
        act: "AU-ACT",
        nsw: "AU-NSW",
        nt: "AU-NT",
        qld: "AU-QLD",
        sa: "AU-SA",
        tas: "AU-TAS",
        vic: "AU-VIC",
        wa: "AU-WA"
    },
    bel: {
        bru: "BE-BRU",
        vlg: "BE-VLG",
        wal: "BE-WAL"
    },
    can: {
        ab: "CA-AB",
        bc: "CA-BC",
        mb: "CA-MB",
        nb: "CA-NB",
        nl: "CA-NL",
        ns: "CA-NS",
        nt: "CA-NT",
        nu: "CA-NU",
        on: "CA-ON",
        pe: "CA-PE",
        qc: "CA-QC",
        sk: "CA-SK",
        yt: "CA-YT"
    },
    che: {
        ag: "CH-AG",
        ai: "CH-AI",
        ar: "CH-AR",
        be: "CH-BE",
        bl: "CH-BL",
        bs: "CH-BS",
        fr: "CH-FR",
        ge: "CH-GE",
        gl: "CH-GL",
        gr: "CH-GR",
        ju: "CH-JU",
        lu: "CH-LU",
        ne: "CH-NE",
        nw: "CH-NW",
        ow: "CH-OW",
        sg: "CH-SG",
        sh: "CH-SH",
        so: "CH-SO",
        sz: "CH-SZ",
        tg: "CH-TG",
        ti: "CH-TI",
        ur: "CH-UR",
        vd: "CH-VD",
        vs: "CH-VS",
        zg: "CH-ZG",
        zh: "CH-ZH"
    },
    deu: {
        bb: "DE-BB",
        be: "DE-BE",
        bw: "DE-BW",
        by: "DE-BY",
        hb: "DE-HB",
        he: "DE-HE",
        hh: "DE-HH",
        mv: "DE-MV",
        ni: "DE-NI",
        nw: "DE-NW",
        rp: "DE-RP",
        sh: "DE-SH",
        sl: "DE-SL",
        sn: "DE-SN",
        st: "DE-ST",
        th: "DE-TH"
    },
    esp: {
        an: "ES-AN",
        ar: "ES-AR",
        as: "ES-AS",
        cb: "ES-CB",
        ce: "ES-CE",
        cl: "ES-CL",
        cm: "ES-CM",
        cn: "ES-CN",
        ct: "ES-CT",
        ex: "ES-EX",
        ga: "ES-GA",
        ib: "ES-IB",
        mc: "ES-MC",
        md: "ES-MD",
        ml: "ES-ML",
        nc: "ES-NC",
        pv: "ES-PV",
        ri: "ES-RI",
        vc: "ES-VC"
    },
    gbr: {
        eng: "GB-ENG",
        nir: "GB-NIR",
        sct: "GB-SCT",
        wls: "GB-WLS"
    },
    nzl: {
        auk: "NZ-AUK",
        bop: "NZ-BOP",
        can: "NZ-CAN",
        cit: "NZ-CIT",
        gis: "NZ-GIS",
        hkb: "NZ-HKB",
        mbh: "NZ-MBH",
        mwt: "NZ-MWT",
        nsn: "NZ-NSN",
        ntl: "NZ-NTL",
        ota: "NZ-OTA",
        stl: "NZ-STL",
        tas: "NZ-TAS",
        tki: "NZ-TKI",
        wgn: "NZ-WGN",
        wko: "NZ-WKO",
        wtc: "NZ-WTC"
    },
    svk: {
        bc: "SK-BC",
        bl: "SK-BL",
        ki: "SK-KI",
        ni: "SK-NI",
        pv: "SK-PV",
        ta: "SK-TA",
        tc: "SK-TC",
        zi: "SK-ZI"
    },
    usa: {
        al: "US-AL",
        ak: "US-AK",
        ar: "US-AR",
        az: "US-AZ",
        ca: "US-CA",
        co: "US-CO",
        ct: "US-CT",
        dc: "US-DC",
        de: "US-DE",
        fl: "US-FL",
        ga: "US-GA",
        hi: "US-HI",
        ia: "US-IA",
        id: "US-ID",
        il: "US-IL",
        in: "US-IN",
        ks: "US-KS",
        ky: "US-KY",
        la: "US-LA",
        ma: "US-MA",
        md: "US-MD",
        me: "US-ME",
        mi: "US-MI",
        mn: "US-MN",
        mo: "US-MO",
        ms: "US-MS",
        mt: "US-MT",
        nc: "US-NC",
        nd: "US-ND",
        ne: "US-NE",
        nh: "US-NH",
        nj: "US-NJ",
        nm: "US-NM",
        nv: "US-NV",
        ny: "US-NY",
        oh: "US-OH",
        ok: "US-OK",
        or: "US-OR",
        pa: "US-PA",
        ri: "US-RI",
        sc: "US-SC",
        sd: "US-SD",
        tn: "US-TN",
        tx: "US-TX",
        ut: "US-UT",
        va: "US-VA",
        vt: "US-VT",
        wa: "US-WA",
        wi: "US-WI",
        wv: "US-WV",
        wy: "US-WY"
    }
};

// Subdivisions that only OpenHolidays answers (T1184). Their codes are
// OpenHolidays' own, not ISO 3166-2, and Enrico would answer them nationally,
// so the other services decline them.
// BEGIN GENERATED SUBDIVISIONS
// Generated by scripts/openholidays-subdivisions.mjs on 2026-11-15 from
// https://openholidaysapi.org public holidays for 2025–2027; do not edit by hand.
var OPEN_HOLIDAYS_SUBDIVISIONS = { // NOSONAR [S3504] -- GJS importer export
    che: {
        "ag-aa": "CH-AG-AA",
        "so-th-ad": "CH-SO-TH-AD",
        "ai-ap": "CH-AI-AP",
        "ag-ba": "CH-AG-BA",
        "ag-ba-ba": "CH-AG-BA-BA",
        "so-th-bt": "CH-SO-TH-BT",
        "ag-ba-bl": "CH-AG-BA-BL",
        "ag-ba-be": "CH-AG-BA-BE",
        "ag-ba-bi": "CH-AG-BA-BI",
        "ag-bg": "CH-AG-BG",
        "ag-br": "CH-AG-BR",
        "so-bb": "CH-SO-BB",
        "so-de": "CH-SO-DE",
        "ag-ba-eh": "CH-AG-BA-EH",
        "sz-es": "CH-SZ-ES",
        "ow-en": "CH-OW-EN",
        "ag-ba-en": "CH-AG-BA-EN",
        "ag-ba-fi": "CH-AG-BA-FI",
        "fr-la-fr": "CH-FR-LA-FR",
        "ag-ba-fr": "CH-AG-BA-FR",
        "so-ga": "CH-SO-GA",
        "ag-ba-ge": "CH-AG-BA-GE",
        "ai-go": "CH-AI-GO",
        "so-gg": "CH-SO-GG",
        "fr-la-gr": "CH-FR-LA-GR",
        "ag-rf-he": "CH-AG-RF-HE",
        "so-th-hw": "CH-SO-TH-HW",
        "so-th-hb": "CH-SO-TH-HB",
        "ag-rf-ka": "CH-AG-RF-KA",
        "fr-la-ke": "CH-FR-LA-KE",
        "ag-ba-ki": "CH-AG-BA-KI",
        "ag-ku": "CH-AG-KU",
        "ag-ba-ku": "CH-AG-BA-KU",
        "ag-la": "CH-AG-LA",
        "so-th-ld": "CH-SO-TH-LD",
        "so-lb": "CH-SO-LB",
        "ag-lb": "CH-AG-LB",
        "ag-rf-ma": "CH-AG-RF-MA",
        "ag-ba-ma": "CH-AG-BA-MA",
        "so-th-md": "CH-SO-TH-MD",
        "ag-ba-me": "CH-AG-BA-ME",
        "fr-la-me": "CH-FR-LA-ME",
        "ag-rf-mo": "CH-AG-RF-MO",
        "fr-la-mo": "CH-FR-LA-MO",
        "sz-sz-mo": "CH-SZ-SZ-MO",
        "so-th-mr": "CH-SO-TH-MR",
        "ag-rf-mu": "CH-AG-RF-MU",
        "fr-la-mn": "CH-FR-LA-MN",
        "sz-sz-mu": "CH-SZ-SZ-MU",
        "ag-mu": "CH-AG-MU",
        "fr-la-mr": "CH-FR-LA-MR",
        "ag-ba-nh": "CH-AG-BA-NH",
        "ag-ba-nr": "CH-AG-BA-NR",
        "ag-rf-ob": "CH-AG-RF-OB",
        "ag-ba-or": "CH-AG-BA-OR",
        "ag-ba-os": "CH-AG-BA-OS",
        "ag-rf-ol": "CH-AG-RF-OL",
        "so-ol": "CH-SO-OL",
        "ag-ba-re": "CH-AG-BA-RE",
        "ag-rf": "CH-AG-RF",
        "ag-rf-rf": "CH-AG-RF-RF",
        "fr-la-ri": "CH-FR-LA-RI",
        "sz-sz-rt": "CH-SZ-SZ-RT",
        "sz-sz-sa": "CH-SZ-SZ-SA",
        "ai-sh": "CH-AI-SH",
        "ag-rf-su": "CH-AG-RF-SU",
        "ai-sr": "CH-AI-SR",
        "sz-sz-sz": "CH-SZ-SZ-SZ",
        "so-so": "CH-SO-SO",
        "ag-ba-sp": "CH-AG-BA-SP",
        "ag-rf-st": "CH-AG-RF-ST",
        "ag-ba-st": "CH-AG-BA-ST",
        "so-th": "CH-SO-TH",
        "so-ts": "CH-SO-TS",
        "fr-la-ul": "CH-FR-LA-UL",
        "sz-sz-ub": "CH-SZ-SZ-UB",
        "ag-ba-un": "CH-AG-BA-UN",
        "ag-rf-wa": "CH-AG-RF-WA",
        "so-wa": "CH-SO-WA",
        "ag-rf-we": "CH-AG-RF-WE",
        "so-th-wg": "CH-SO-TH-WG",
        "ag-ba-we": "CH-AG-BA-WE",
        "ag-ba-wo": "CH-AG-BA-WO",
        "ag-ba-wu": "CH-AG-BA-WU",
        "ag-ba-wr": "CH-AG-BA-WR",
        "ag-rf-ze": "CH-AG-RF-ZE",
        "ag-zf": "CH-AG-ZF",
        "zh-zh-zh": "CH-ZH-ZH-ZH",
        "ag-zz": "CH-AG-ZZ",
        "ag-rf-zu": "CH-AG-RF-ZU"
    },
    deu: {
        "by-au": "DE-BY-AU"
    },
    esp: {
        "cn-sc-eh": "ES-CN-SC-EH",
        "cn-lp-fv": "ES-CN-LP-FV",
        "cn-lp-gc": "ES-CN-LP-GC",
        "cn-sc-lg": "ES-CN-SC-LG",
        "cn-sc-lp": "ES-CN-SC-LP",
        "cn-lp-la": "ES-CN-LP-LA",
        "cn-sc-te": "ES-CN-SC-TE"
    },
    fra: {
        "ge-br": "FR-GE-BR",
        "gp": "FR-GP",
        "gy": "FR-GY",
        "ge-hr": "FR-GE-HR",
        "ru": "FR-RU",
        "mq": "FR-MQ",
        "yt": "FR-YT",
        "ge-mo": "FR-GE-MO",
        "bl": "FR-BL",
        "mf": "FR-MF"
    },
    ita: {
        "pu-ba": "IT-PU-BA",
        "er-bo": "IT-ER-BO",
        "tr-bz": "IT-TR-BZ",
        "sa-ca": "IT-SA-CA",
        "to-fi": "IT-TO-FI",
        "li-ge": "IT-LI-GE",
        "lo-mi": "IT-LO-MI",
        "cm-na": "IT-CM-NA",
        "si-pa": "IT-SI-PA",
        "la-rm": "IT-LA-RM",
        "sa": "IT-SA",
        "pi-to": "IT-PI-TO",
        "fv-ts": "IT-FV-TS",
        "ve-ve": "IT-VE-VE"
    },
    prt: {
        "sa-ab": "PT-SA-AB",
        "av-ag": "PT-AV-AG",
        "gu-ab": "PT-GU-AB",
        "ev-al": "PT-EV-AL",
        "av-al": "PT-AV-AL",
        "fa-ab": "PT-FA-AB",
        "se-as": "PT-SE-AS",
        "sa-ac": "PT-SA-AC",
        "le-ac": "PT-LE-AC",
        "se-ac": "PT-SE-AC",
        "fa-ac": "PT-FA-AC",
        "li-al": "PT-LI-AL",
        "ba-af": "PT-BA-AF",
        "vr-al": "PT-VR-AL",
        "fa-aj": "PT-FA-AJ",
        "be-aj": "PT-BE-AJ",
        "se-am": "PT-SE-AM",
        "gu-al": "PT-GU-AL",
        "sa-am": "PT-SA-AM",
        "be-am": "PT-BE-AM",
        "sa-ap": "PT-SA-AP",
        "pa-ac": "PT-PA-AC",
        "le-av": "PT-LE-AV",
        "be-av": "PT-BE-AV",
        "li-am": "PT-LI-AM",
        "po-am": "PT-PO-AM",
        "br-am": "PT-BR-AM",
        "av-an": "PT-AV-AN",
        "ac-ah": "PT-AC-AH",
        "le-an": "PT-LE-AN",
        "vc-av": "PT-VC-AV",
        "co-ar": "PT-CO-AR",
        "vi-ar": "PT-VI-AR",
        "av-ar": "PT-AV-AR",
        "ev-ar": "PT-EV-AR",
        "pa-ar": "PT-PA-AR",
        "li-av": "PT-LI-AV",
        "av-av": "PT-AV-AV",
        "pa-av": "PT-PA-AV",
        "li-az": "PT-LI-AZ",
        "po-ba": "PT-PO-BA",
        "br-ba": "PT-BR-BA",
        "be-ba": "PT-BE-BA",
        "se-ba": "PT-SE-BA",
        "le-ba": "PT-LE-BA",
        "be-be": "PT-BE-BE",
        "cb-be": "PT-CB-BE",
        "sa-be": "PT-SA-BE",
        "le-bo": "PT-LE-BO",
        "ev-bo": "PT-EV-BO",
        "vr-bo": "PT-VR-BO",
        "br-br": "PT-BR-BR",
        "ba-br": "PT-BA-BR",
        "br-cb": "PT-BR-CB",
        "li-cd": "PT-LI-CD",
        "le-cr": "PT-LE-CR",
        "ac-ca": "PT-AC-CA",
        "ma-ct": "PT-MA-CT",
        "ma-cl": "PT-MA-CL",
        "vc-ca": "PT-VC-CA",
        "pa-cm": "PT-PA-CM",
        "co-ca": "PT-CO-CA",
        "ba-ca": "PT-BA-CA",
        "vi-cs": "PT-VI-CS",
        "sa-ca": "PT-SA-CA",
        "li-cs": "PT-LI-CS",
        "le-cp": "PT-LE-CP",
        "cb-cb": "PT-CB-CB",
        "av-cp": "PT-AV-CP",
        "pa-cv": "PT-PA-CV",
        "vi-cd": "PT-VI-CD",
        "fa-cm": "PT-FA-CM",
        "be-cv": "PT-BE-CV",
        "gu-cb": "PT-GU-CB",
        "br-cl": "PT-BR-CL",
        "sa-ch": "PT-SA-CH",
        "vr-ch": "PT-VR-CH",
        "vi-ci": "PT-VI-CI",
        "co-co": "PT-CO-CO",
        "co-cn": "PT-CO-CN",
        "sa-cn": "PT-SA-CN",
        "sa-cr": "PT-SA-CR",
        "ac-co": "PT-AC-CO",
        "cb-co": "PT-CB-CO",
        "pa-cr": "PT-PA-CR",
        "be-cu": "PT-BE-CU",
        "pa-el": "PT-PA-EL",
        "sa-en": "PT-SA-EN",
        "av-en": "PT-AV-EN",
        "br-es": "PT-BR-ES",
        "av-er": "PT-AV-ER",
        "ev-es": "PT-EV-ES",
        "ev-ev": "PT-EV-EV",
        "br-fa": "PT-BR-FA",
        "fa-fa": "PT-FA-FA",
        "po-fe": "PT-PO-FE",
        "be-fa": "PT-BE-FA",
        "sa-fz": "PT-SA-FZ",
        "co-ff": "PT-CO-FF",
        "gu-fc": "PT-GU-FC",
        "le-fv": "PT-LE-FV",
        "gu-fa": "PT-GU-FA",
        "ba-fe": "PT-BA-FE",
        "pa-fr": "PT-PA-FR",
        "ma-fu": "PT-MA-FU",
        "cb-fu": "PT-CB-FU",
        "pa-ga": "PT-PA-GA",
        "co-go": "PT-CO-GO",
        "sa-go": "PT-SA-GO",
        "po-go": "PT-PO-GO",
        "gu-go": "PT-GU-GO",
        "se-gr": "PT-SE-GR",
        "gu-gu": "PT-GU-GU",
        "br-gu": "PT-BR-GU",
        "ac-ho": "PT-AC-HO",
        "cb-in": "PT-CB-IN",
        "av-il": "PT-AV-IL",
        "ac-lg": "PT-AC-LG",
        "fa-la": "PT-FA-LA",
        "fa-ls": "PT-FA-LS",
        "ac-lf": "PT-AC-LF",
        "ac-lp": "PT-AC-LP",
        "vi-la": "PT-VI-LA",
        "le-le": "PT-LE-LE",
        "li-li": "PT-LI-LI",
        "fa-lo": "PT-FA-LO",
        "li-ls": "PT-LI-LS",
        "li-ln": "PT-LI-LN",
        "co-lo": "PT-CO-LO",
        "po-lo": "PT-PO-LO",
        "sa-ma": "PT-SA-MA",
        "ba-mc": "PT-BA-MC",
        "ma-ma": "PT-MA-MA",
        "ac-ma": "PT-AC-MA",
        "li-ma": "PT-LI-MA",
        "po-mi": "PT-PO-MI",
        "vi-ma": "PT-VI-MA",
        "gu-ma": "PT-GU-MA",
        "po-mc": "PT-PO-MC",
        "le-mg": "PT-LE-MG",
        "pa-ma": "PT-PA-MA",
        "po-mt": "PT-PO-MT",
        "av-me": "PT-AV-ME",
        "gu-me": "PT-GU-ME",
        "vc-me": "PT-VC-ME",
        "be-me": "PT-BE-ME",
        "vr-mf": "PT-VR-MF",
        "co-mi": "PT-CO-MI",
        "co-mc": "PT-CO-MC",
        "ba-md": "PT-BA-MD",
        "ba-mi": "PT-BA-MI",
        "ba-mo": "PT-BA-MO",
        "vi-mb": "PT-VI-MB",
        "se-mt": "PT-SE-MT",
        "vc-mo": "PT-VC-MO",
        "fa-mo": "PT-FA-MO",
        "vr-mb": "PT-VR-MB",
        "pa-mo": "PT-PA-MO",
        "vr-mt": "PT-VR-MT",
        "ev-mn": "PT-EV-MN",
        "co-mv": "PT-CO-MV",
        "se-mn": "PT-SE-MN",
        "ev-mr": "PT-EV-MR",
        "vi-mr": "PT-VI-MR",
        "be-mo": "PT-BE-MO",
        "ev-mo": "PT-EV-MO",
        "vr-mu": "PT-VR-MU",
        "av-mu": "PT-AV-MU",
        "le-na": "PT-LE-NA",
        "vi-ne": "PT-VI-NE",
        "pa-ni": "PT-PA-NI",
        "ac-no": "PT-AC-NO",
        "le-ob": "PT-LE-OB",
        "be-od": "PT-BE-OD",
        "li-od": "PT-LI-OD",
        "li-oe": "PT-LI-OE",
        "cb-ol": "PT-CB-OL",
        "fa-ol": "PT-FA-OL",
        "av-oa": "PT-AV-OA",
        "vi-of": "PT-VI-OF",
        "av-ob": "PT-AV-OB",
        "co-oh": "PT-CO-OH",
        "sa-ou": "PT-SA-OU",
        "be-ou": "PT-BE-OU",
        "av-ov": "PT-AV-OV",
        "po-pf": "PT-PO-PF",
        "se-pa": "PT-SE-PA",
        "co-ps": "PT-CO-PS",
        "po-pa": "PT-PO-PA",
        "vc-pc": "PT-VC-PC",
        "le-pg": "PT-LE-PG",
        "co-pc": "PT-CO-PC",
        "po-pe": "PT-PO-PE",
        "vi-pc": "PT-VI-PC",
        "cb-pe": "PT-CB-PE",
        "vi-pe": "PT-VI-PE",
        "co-pl": "PT-CO-PL",
        "le-pn": "PT-LE-PN",
        "vr-pr": "PT-VR-PR",
        "gu-pi": "PT-GU-PI",
        "le-pb": "PT-LE-PB",
        "ac-pd": "PT-AC-PD",
        "ma-pd": "PT-MA-PD",
        "vc-pb": "PT-VC-PB",
        "vc-pl": "PT-VC-PL",
        "pa-ps": "PT-PA-PS",
        "pa-pa": "PT-PA-PA",
        "ev-po": "PT-EV-PO",
        "fa-po": "PT-FA-PO",
        "po-po": "PT-PO-PO",
        "le-pm": "PT-LE-PM",
        "ma-pm": "PT-MA-PM",
        "ma-ps": "PT-MA-PS",
        "br-pl": "PT-BR-PL",
        "po-pv": "PT-PO-PV",
        "ac-pc": "PT-AC-PC",
        "ac-pv": "PT-AC-PV",
        "cb-pn": "PT-CB-PN",
        "ev-rd": "PT-EV-RD",
        "ma": "PT-MA",
        "ac": "PT-AC",
        "ev-rm": "PT-EV-RM",
        "vi-re": "PT-VI-RE",
        "ma-rb": "PT-MA-RB",
        "vr-rp": "PT-VR-RP",
        "ac-rg": "PT-AC-RG",
        "sa-rm": "PT-SA-RM",
        "vr-sa": "PT-VR-SA",
        "gu-sa": "PT-GU-SA",
        "sa-sm": "PT-SA-SM",
        "vi-sc": "PT-VI-SC",
        "ma-sc": "PT-MA-SC",
        "ac-sg": "PT-AC-SG",
        "ac-sf": "PT-AC-SF",
        "av-sm": "PT-AV-SM",
        "vr-sm": "PT-VR-SM",
        "ma-sa": "PT-MA-SA",
        "sa-sa": "PT-SA-SA",
        "se-sc": "PT-SE-SC",
        "po-st": "PT-PO-ST",
        "fa-sb": "PT-FA-SB",
        "av-sj": "PT-AV-SJ",
        "vi-sj": "PT-VI-SJ",
        "vi-sp": "PT-VI-SP",
        "ac-sp": "PT-AC-SP",
        "ma-sv": "PT-MA-SV",
        "sa-sd": "PT-SA-SD",
        "vi-st": "PT-VI-ST",
        "gu-se": "PT-GU-SE",
        "se-sx": "PT-SE-SX",
        "vi-se": "PT-VI-SE",
        "be-se": "PT-BE-SE",
        "cb-se": "PT-CB-SE",
        "se-ss": "PT-SE-SS",
        "se-se": "PT-SE-SE",
        "av-sv": "PT-AV-SV",
        "fa-si": "PT-FA-SI",
        "se-si": "PT-SE-SI",
        "li-si": "PT-LI-SI",
        "li-sm": "PT-LI-SM",
        "co-so": "PT-CO-SO",
        "pa-so": "PT-PA-SO",
        "co-ta": "PT-CO-TA",
        "vi-tb": "PT-VI-TB",
        "vi-tr": "PT-VI-TR",
        "fa-ta": "PT-FA-TA",
        "br-tb": "PT-BR-TB",
        "sa-tm": "PT-SA-TM",
        "vi-to": "PT-VI-TO",
        "ba-tm": "PT-BA-TM",
        "sa-tn": "PT-SA-TN",
        "li-tv": "PT-LI-TV",
        "gu-tr": "PT-GU-TR",
        "po-tr": "PT-PO-TR",
        "av-vg": "PT-AV-VG",
        "av-vc": "PT-AV-VC",
        "vc-va": "PT-VC-VA",
        "po-va": "PT-PO-VA",
        "vr-va": "PT-VR-VA",
        "ac-ve": "PT-AC-VE",
        "ev-vn": "PT-EV-VN",
        "ev-va": "PT-EV-VA",
        "vc-vc": "PT-VC-VC",
        "be-vi": "PT-BE-VI",
        "br-vm": "PT-BR-VM",
        "cb-vr": "PT-CB-VR",
        "fa-vb": "PT-FA-VB",
        "po-vc": "PT-PO-VC",
        "ac-vp": "PT-AC-VP",
        "ba-vf": "PT-BA-VF",
        "li-vx": "PT-LI-VX",
        "ac-vc": "PT-AC-VC",
        "sa-vb": "PT-SA-VB",
        "vc-vn": "PT-VC-VN",
        "br-vf": "PT-BR-VF",
        "gu-vf": "PT-GU-VF",
        "po-vg": "PT-PO-VG",
        "vi-vp": "PT-VI-VP",
        "co-vp": "PT-CO-VP",
        "vr-vp": "PT-VR-VP",
        "vr-vr": "PT-VR-VR",
        "fa-vs": "PT-FA-VS",
        "cb-vv": "PT-CB-VV",
        "br-vv": "PT-BR-VV",
        "ev-vv": "PT-EV-VV",
        "ba-vm": "PT-BA-VM",
        "ba-vn": "PT-BA-VN",
        "vi-vs": "PT-VI-VS",
        "br-vz": "PT-BR-VZ",
        "vi-vo": "PT-VI-VO"
    }
};
// END GENERATED SUBDIVISIONS

function mergedRegions() {
    const merged = {};
    for (const country of new Set([...Object.keys(ISO_REGION_TO_SUBDIVISION), ...Object.keys(OPEN_HOLIDAYS_SUBDIVISIONS)])) {
        merged[country] = Object.assign({}, ISO_REGION_TO_SUBDIVISION[country], OPEN_HOLIDAYS_SUBDIVISIONS[country]);
    }
    return merged;
}

var REGION_TO_SUBDIVISION = mergedRegions(); // NOSONAR [S3504] -- GJS importer export

// The region a stored setting names, trimmed and lowercased, or null when the
// country's table does not list it. Primary and additional calendars share it.
function listedRegion(country, region) {
    if (typeof region !== "string") return null;
    const key = region.trim().toLowerCase() || GLOBAL_REGION;
    if (key === GLOBAL_REGION) return key;
    return Object.hasOwn(REGION_TO_SUBDIVISION, country) &&
        Object.hasOwn(REGION_TO_SUBDIVISION[country], key) ? key : null;
}

function openHolidaysOnlyRegion(country, region) {
    return Object.hasOwn(OPEN_HOLIDAYS_SUBDIVISIONS, country) && Object.hasOwn(OPEN_HOLIDAYS_SUBDIVISIONS[country], region);
}

// Which countries get a region selector is a property of the release, not a
// user choice, but it used to be a `generic` schema default read back out of the
// *instance* file. Cinnamon keeps the stored value for a generic key across an
// upgrade, so the array froze at whatever shipped on first install: a release
// that added a region-capable country still rendered its new combobox — the
// `dependency: country=<new>` is satisfied by the country key alone — while
// `bindRegions()` never bound the key, so every choice made in it was discarded
// and nationwide holidays were requested silently. Deriving it from the
// subdivision table also removes the second place the list could be wrong.
var REGION_COUNTRIES = Object.keys(REGION_TO_SUBDIVISION); // NOSONAR [S3504] -- GJS importer export


if (typeof module !== "undefined") {
    module.exports = { HOLIDAY_ERRORS, isHolidayErrorCode, HOLIDAY_PROVIDER_NAMES, GLOBAL_REGION, PUBLIC_HOLIDAY_FLAG, PART_DAY_HOLIDAY,
        monthHolidayEntry, RELIGIOUS_HOLIDAY_FLAG, CALENDAR_OBSERVANCE_FLAG, SUPPORTED_COUNTRIES, OPEN_HOLIDAYS_COUNTRIES, COUNTRY_TO_ISO2, ISO2_TO_COUNTRY, countryFromIso2, ISO_REGION_TO_SUBDIVISION, OPEN_HOLIDAYS_SUBDIVISIONS, REGION_TO_SUBDIVISION, listedRegion, openHolidaysOnlyRegion, REGION_COUNTRIES, COUNTRY_TO_LANGUAGE };
}
