# Calendar catalog review

What each calendar Chronos offers covers, where its dates come from and how far
that source has been reviewed. Reviewed on 15 November 2026. The settings page
shows the same scope, basis and review status beside each built-in calendar,
read from [`calendar-catalog.json`](../files/chronos@geraldo-netto/calendar-catalog.json).
That text is translated like any other settings message: its strings are
listed for extraction in `chronos_settings_widgets_calendars.catalog_msgids`,
which a test keeps equal to the catalog.

Showing a calendar is not a claim that its dates are correct. The review
status says which kind of source stands behind them. No date below was
re-verified one by one for this review, and sample cards in a UI proposal verify
nothing.

The Calendars & holidays page keeps three groups:

1. **Get Public Holidays for**: national and listed regional public holidays.
2. **Religious Observances**: opt-in built-in calendars, each with its scope,
   date basis, review status and coverage. A calendar with no dates for the
   current year is listed as unavailable, with its coverage and any kept
   selection, instead of disappearing.
3. **Imported calendars**: local JSON calendars, each with its enabled state,
   category, source and coverage.

## Review status

| Status | Meaning |
| --- | --- |
| Computed by Chronos | Dates come from a documented algorithm implemented and tested in Chronos. |
| Dates from the issuing authority | Dates come from a table published by the religion's own authority. |
| Dates from institutional planning guides | Dates come from university accommodation guides. These are not issuing authorities, and actual dates can differ by community, locality and moon sighting. |
| Dates from named community sources | Dates come from named community organizations. No agreement across communities is claimed. |
| Dates from a national tourism reference | Fixed civil dates documented by a national tourism body. |

## Public holidays

| Jurisdiction | Provenance | Review |
| --- | --- | --- |
| The supported countries, nationally | [Enrico](https://kayaposoft.com/enrico/), [OpenHolidays API](https://www.openholidaysapi.org/) and [Nager.Date](https://date.nager.at/), in that order of preference | Third-party service data. Chronos validates the response shape and reports failures; it does not review the dates. |
| Regions of Australia, Belgium, Canada, Germany, Spain, New Zealand, Slovakia, Switzerland, the United Kingdom and the United States | The same services' subdivision answers | Same as above. |
| Cities and municipalities | None | **Unsupported.** No integrated source answers for a city. A country or region setting does not establish a municipal observance, and a timezone name never identifies a municipality (T1184). |

The supported country list is `SUPPORTED_COUNTRIES` in
[`holidayConstants.js`](../files/chronos@geraldo-netto/holidayConstants.js).
[holiday-cache.md](holiday-cache.md) describes how answers are cached.

## Religious calendars

Coverage is the single source in
[`religious-coverage.json`](../files/chronos@geraldo-netto/religious-coverage.json);
[calendar-sources.md](calendar-sources.md) explains how it is derived and checked.

| Calendar | Scope | Date basis | Review | Sources |
| --- | --- | --- | --- | --- |
| Christianity | Western churches; no denomination chosen | Gregorian Easter computus and fixed Gregorian dates. Eastern Orthodox dates are not included. | Computed by Chronos | [Anonymous Gregorian computus (Meeus/Jones/Butcher)](https://en.wikipedia.org/wiki/Date_of_Easter#Anonymous_Gregorian_algorithm) |
| Islam | Broad label; no school, authority or locality chosen | Published dates for 2025–2027 | Planning guides | [CWRU](https://case.edu/studentlife/dean/interreligious-council-irc/religious-holidays-observances-calendar), [Xavier](https://www.xavier.edu/jesuitresource/online-resources/calendar-religious-holidays-and-observances/multi-faith-calendar---next-year) |
| Hinduism | Broad label; no tradition or locality chosen | Published dates for 2025–2027; Makar Sankranti as a fixed 14 January | Planning guides | As Islam |
| Buddhism | Broad label; no school or locality chosen | Published Vesak dates for 2025–2027; Parinirvana and Bodhi Day as fixed dates | Planning guides | As Islam |
| Sikhism | Broad label; no reckoning chosen | Published dates for 2025–2027 | Planning guides | As Islam |
| Judaism | Rule-based Hebrew calendar; diaspora and Israel practice not distinguished | Arithmetic Hebrew calendar. Each observance is placed on the civil day it begins, without sunset rollover. Sefirat HaOmer is 49 daily entries. | Computed by Chronos | [Reingold & Dershowitz, *Calendrical Calculations*](https://doi.org/10.1017/9781107415058) |
| Bahá'í Faith | Badí' calendar as published by the Bahá'í World Centre | 21 March Naw-Rúz before 2015, then the published Naw-Rúz through 2064. Ridván is derived from Naw-Rúz. | Issuing authority | [Bahá'í World Centre, 172–221 BE](https://bahai-library.com/pdf/uhj/uhj_bahai_dates_172-221.pdf) |
| Jainism | Broad label; no sect chosen | Published dates for 2025–2027 | Planning guides | As Islam |
| Shinto | Japanese seasonal observances kept at shrines and at home | Fixed modern Gregorian dates. Some regions keep Tanabata on 7 August, and Shichi-Go-San shrine visits usually fall on the nearest weekend. | National tourism reference | JNTO: [Shōgatsu](https://asset.japan.travel/image/upload/v1735541334/pdf/2024_TIC/202501/Calender-Events_Jan.2025.pdf), [Hinamatsuri](https://www.japan.travel/en/de/story/hinamatsuri-kindertag/), [Tanabata](https://asset.japan.travel/image/upload/v1719904529/pdf/2024_TIC/202407/Calendar-Events-July.2024.pdf), [Shichi-Go-San](https://asset.japan.travel/image/upload/v1762259805/pdf/2025_TIC/202511/Calendar-Events-Nov.2025.pdf) |
| Taoism | Chinese festival dates; no Taoist tradition chosen | Published dates for 2025–2027 | Planning guides | As Islam |
| Umbanda | FUCESP Orixá dates with regional alternatives | Documented annual dates; Oxalá on 25 December from TUCTVC | Community sources | [FUCESP](https://www.fucesp.com.br/orixas-na-umbanda), [TUCTVC](https://tuctvc.com/AUmbanda_OXALA.php); per-date references in [umbanda-calendar.md](umbanda-calendar.md) |

All religious calendars are off until the user turns them on. Their entries
are religious observances and never mark a day as a non-working public holiday.

## Imported calendars

An imported calendar's category, source and coverage are whatever its own file
declares. Chronos validates the file's structure, size, identifiers and text
([calendar-plugins.md](calendar-plugins.md)) but does not review its dates. The
settings page shows the declared source and coverage and keeps imports local.

## Overlapping entries

When several calendars mark the same day, the cell and the selected-day
column follow one identity contract (T1183):

- An entry is identified by its calendar, its name and its civil date. Its
  source is part of the displayed name: an additional country appends its
  country and region, a religious calendar its religion, and an imported
  calendar its own name. For example, the primary country's "Christmas Day"
  and the built-in Christianity calendar's "Christmas Day (Christianity)" are
  two entries.
- A calendar repeating itself on one day is one entry. The same text from a
  different calendar is never folded into the first; it is kept and qualified
  with that calendar's identifier, e.g. "Dinner (Family) [plugin:family.two]".
- Nothing is discarded because another calendar has an entry on the same day.
  Each name is bounded on its own, and the day as a whole has a separate, much
  larger bound that fits one entry from every calendar the settings admit, so
  one calendar's long names cannot cut another calendar's entries off.
- Day classification is the union of the entries' claims: any public holiday
  makes the day non-working, a full public holiday outranks a partial one, and
  religious observances make no non-working claim. An imported event makes the
  claim only when its file marks it `nonWorking`.
- Observed and actual dates are separate entries on their own dates, under the
  names their provider gives them.

## Deferred and unsupported

These entries stay out of the catalog until the recorded decision changes.

| Entry | Reason | Record |
| --- | --- | --- |
| Paryushana for a named Jain tradition | The maintainer declined choosing a Jain sect, and the shipped dates are not tied to one. | T774 |
| Guru Gobind Singh Jayanti in a named Sikh reckoning | One Gregorian date per year requires choosing a reckoning, and the maintainer declined choosing one. | T775 |
| Chinese observances beyond published tables | No in-tree ephemeris with an authoritative bounded range; carrying that machinery was declined. | T776 |
| Municipal public holidays | No integrated city observance source. | T1184 |
