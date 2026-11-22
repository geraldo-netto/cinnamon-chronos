# cinnamon-chronos

Chronos Calendar is a merge of `calendar@ccprog` and `calendar@simonwiles.net`.
It keeps the public-holiday, event, weather, and modern settings work from
`calendar@ccprog` while preserving the world-clock focus of Simon Wiles'
calendar fork.

## Requirements

### To run the applet

- The verified desktop is **Cinnamon 6.6.9**, with **CJS 115.1** and the
  **libsoup 3** typelib (`gir1.2-soup-3.0`). The event view uses Cinnamon's
  calendar server over DBus. Metadata admits the Cinnamon 6.6 series onward;
  the `6.0/` directory remains the loader tree selected by this desktop.
- The verified settings runtime is **Python 3.12.3** with GTK bindings
  (`python3-gi`). The settings dialog runs in its own Python process.
  Previous runtimes and implementations are not compatibility targets;
  changes are validated on the deployed desktop and development runtimes.
- An internet connection, only for public-holiday and weather data. Religious
  observances use bundled local data and need no connection. Weather is off by
  default. Public-holiday lookup starts automatically only when a resolved weather location or the
  operating-system timezone identifies a supported country. Choose **None (disable holidays)** to opt out.
- Optional: the Python 3 `pytz` module (`python3-pytz` on Mint/Debian/Ubuntu),
  used by the settings dialog to auto-complete and validate the timezone you
  type. Without it, Python's built-in `zoneinfo` database serves the same
  suggestions when available; if neither timezone database is available, the
  dialog falls back to plain typed timezone entry.
- `gettext`, for `msgfmt` and `msgattrib` — to compile translations at install
  time and reject ignored fuzzy entries in the i18n gate (step 2 below). Mint
  ships `gettext-base`, which does not carry these tools.

There is no build step for the code. Cinnamon loads the JavaScript from `files/`
as it is written — nothing is compiled, bundled, or transpiled. The one thing
that *is* compiled is the translations: the applet reads `po/*.mo` catalogs, and
only `po/*.po` sources are in the repository. Nothing compiles them for you —
not Cinnamon, not the applet — so a copy-and-reload install is English-only until
you run the one command in step 2 below, which is why it is a step and not a
footnote.

On Linux Mint everything above is already installed except `pytz` and `gettext`:

```sh
sudo apt install python3-pytz gettext
```

### To work on the applet

Only needed if you are running the suites or the linters — none of it ships
with the applet:

| Tool | Version | Needed for | Install |
| --- | --- | --- | --- |
| Node.js | **24.18.0** (24.x tooling line) | the JS suite and its coverage gate | install with `nvm` as described below |
| Python 3 | 3.12 (verified 3.12.3) | the development gates and settings-widget suite | use your distribution or `pyenv` |
| eslint | `^10` range in `package.json` (exact version in `package-lock.json`) | `npm run lint:js` | `npm install` |
| pyflakes | any | `npm run lint:py` — a gate: the step fails when it is missing | `python3 -m pip install pyflakes` |
| cinnamon-xlet-makepot | ships with Cinnamon | regenerating the template and merging `po/*.po` via `po/makepot` | part of the `cinnamon` package |
| gettext | any | compiling catalogs (`msgfmt`) and rejecting active fuzzy entries (`msgattrib`) | `sudo apt install gettext` |
| Cinnamon and CJS | 6.6 / the CJS it ships | `npm run test:py`: the native sessions start a disposable Cinnamon and load every module through its importer | part of the `cinnamon` package |
| csd-xsettings | ships with Cinnamon | `npm run test:py`: the native settings sessions | part of `cinnamon-settings-daemon` |
| xvfb-run and dbus-run-session | any | `npm run test:py`: each native session gets its own display and D-Bus | `sudo apt install xvfb xauth dbus-x11` |
| python3-gi, python3-xapp and pytz | distribution packages | `npm run test:py`: the settings widgets and their native sessions | `sudo apt install python3-gi python3-xapp python3-tz` |

Linux Mint's package repository can provide a different Node.js release.
Install [Node Version Manager
(`nvm`)](https://github.com/nvm-sh/nvm#installing-and-updating), then install and
verify the development runtime before installing project dependencies:

```sh
nvm install 24.18.0
nvm use 24.18.0
node --version                 # v24.18.0
npm ci
```

Use `npm install` instead when changing dependencies. npm installs the three
direct development dependencies declared in `package.json`; the applet itself
does not ship them. The suites run on Node's built-in test runner and Python's
`unittest`.

## Installation

### Manual installation

1. Copy the applet directory into your local applets folder:

   ```sh
   git clone https://github.com/geraldo-netto/cinnamon-chronos.git
   # the applets folder does not exist yet on a machine that has never
   # installed a third-party applet; rsync only creates the last component
   mkdir -p ~/.local/share/cinnamon/applets
   # --delete removes files upstream no longer ships; --delete-excluded also
   # clears stale bytecode and editor backups that the source omits
   rsync -a --delete --delete-excluded \
         --exclude '__pycache__' --exclude '*~' \
         "cinnamon-chronos/files/chronos@geraldo-netto" \
         ~/.local/share/cinnamon/applets/
   ```

2. Compile the translations. Copying the applet does not do this, and neither
   does Cinnamon: without it every string is English, whatever your locale.

   ```sh
   # msgfmt each po/*.po into ~/.local/share/locale/<lang>/LC_MESSAGES/,
   # which is where the applet looks the catalogs up
   cinnamon-xlet-makepot -i ~/.local/share/cinnamon/applets/chronos@geraldo-netto
   ```

   Re-run it after every update — a `.po` that changed upstream is a `.mo` that
   is stale here.

3. Restart Cinnamon (press `Ctrl`+`Alt`+`Esc`, or log out and back in — on
   Wayland only the latter works). After an in-place update, restart Cinnamon
   fully; do not use the Applets manager's **Reload** action or `ReloadXlet`,
   because they keep the previous root modules cached.
4. Right-click a panel → **Applets** → **Manage**, select **Chronos Calendar**
   and click **+** to add it to the panel.

Since it replaces the stock clock, you may want to right-click the stock
**Calendar** applet and remove it from the panel afterwards.

### From Cinnamon Spices

Not yet published. Once the applet is accepted into the
[Cinnamon Spices](https://cinnamon-spices.linuxmint.com/applets) catalogue you
will be able to install it from a panel's **Applets → Download** tab by
searching for **Chronos Calendar**; until then, use the manual installation
above.

### Preparing a Cinnamon Spices submission

Run `npm run package:spices` after the gates. It recreates
`dist/chronos@geraldo-netto/` with only `info.json`, `screenshot.png`,
`README.md`, and `files/` — the applet subtree that belongs in the Spices
catalogue. Development files such as the test suite, npm metadata, audit ledger,
and CI configuration are deliberately excluded. The staged files come from the
Git index, so ignored or untracked artifacts cannot enter it. Tracked symlinks
are accepted only when their final target is also tracked inside the source
tree, and are copied as real files for archive-based delivery.

Rebuilds prepare and validate a private sibling tree before publishing it.
Failed copies leave the last complete package available. The Linux `flock`
utility serializes publication; an overlapping builder exits with a lock error
and can be retried after the first finishes. Publication temporarily moves the
previous tree aside under this lock and restores it if replacement fails.
If restoration itself fails, the error's staging path retains `previous/` for
manual recovery. The persistent `.lock` file is coordination state, not a stale
lock to delete.

`scripts/archive-spices.sh dist` takes the same lock, copies the package into a
private snapshot, and hashes and archives that snapshot. Each completed output
is published with an atomic rename while holding the lock. Consumers should use
the archive after the command succeeds; its embedded checksum manifest belongs
to that exact snapshot even if a later build replaces the package directory.
Failed snapshot creation or archiving preserves the previous published outputs.

`npm run i18n:check` validates every language catalog with `msgfmt`, rejects
active fuzzy translations with `msgattrib`, checks that the translation template
is valid gettext, and checks the catalog inventory.
Missing or untranslated messages use English. Catalog merging, source-reference
updates, and template regeneration are optional translation maintenance through
`po/makepot`; they do not block packaging. CI runs every check
and builds the Spices tree after the lint and test gates pass on Node 24.18.0
and Python 3.12. Pyflakes checks Python syntax using that interpreter; no
separate gate restricts source to an older runtime's grammar or library APIs.

### Releasing

Releases use strict `major.minor.patch` versions. Git history, Conventional
Commits, and annotated tags are the change record. The upstream default and release
branch is `develop`. Version `0.0.1` records the untagged development baseline,
not a published release, so public releases begin with `0.0.2`. Prepare it with:

```sh
npm run release:bump -- 0.0.2
npm run lint
npm test
npm run i18n:check
git diff --check
git add package.json package-lock.json files/chronos@geraldo-netto/metadata.json \
        files/chronos@geraldo-netto/po/chronos@geraldo-netto.pot
git commit -m "chore(release): 0.0.2"
npm run package:spices
```

Version components are compared as exact integers, including values beyond
JavaScript's safe-integer range. The bump command refuses a version that does
not increase and atomically updates
`metadata.json`, `package.json`, both version owners in `package-lock.json`, and
the `Project-Id-Version` header of the translation template, which `po/makepot`
stamps from `metadata.json` and `npm run release:check` verifies.
A bump interrupted mid-write leaves a journal behind; `npm run release:check`
reports it and changes nothing, and `npm run release:recover` is the one command
that finishes it, so a CI check can never green-light files it wrote itself.
Release lock candidates include their PID and process start identity in the
filename. The next command collects abandoned candidates even if interruption
left their JSON incomplete, while retaining candidates owned by live processes.
Review the changes before staging them, and replace the example version in both
the command and commit message. Packaging comes after the commit because the
submission is built from Git-index bytes; this guarantees the staged artifact
contains the version that just passed the gates instead of pre-bump metadata.

**A new export on an already-shipped root module can break the update itself.**
Cinnamon reloads an applet after a Spices update, and that reload does not clear
the GJS importer's cached `imports.ui.appletManager.applets[uuid]` subtree. The
`6.0/` tree is re-read; everything one directory up is not. So a release whose
`6.0/` code calls something that exists only in the *new* copy of a root module
runs against the old one and throws — the applet lands broken on an ordinary
update, and stays broken until the user restarts Cinnamon, which nothing in the
update prompts them to do. Releases that change root modules require a full
Cinnamon restart; state that requirement in the release notes. Place code
according to its responsibility and update callers to the current API. The
project does not require compatibility with previously cached implementations.

The workflow runs only when dispatched by hand: automatic push, pull-request
and scheduled triggers are disabled in `.github/workflows/ci.yml`. After that
commit is pushed to `develop`, dispatch CI on it and wait for it to pass, then
create and push an annotated matching tag and dispatch CI on the tag:

```sh
gh workflow run CI --ref develop
git tag -a v0.0.2 -m "Cinnamon Chronos 0.0.2"
git push origin v0.0.2
gh workflow run CI --ref v0.0.2
```

Pushing the tag starts nothing by itself. CI dispatched on the tag reruns the gates, packages with the verified Node runtime, then
rejects any tag that disagrees with `metadata.json`, `package.json`, either
version owner in `package-lock.json`, or the translation template's
`Project-Id-Version`. The packaging job puts the exact gated tree and its
SHA-256 manifest in a mode-preserving `chronos-spices.tar`, then uploads it as
`chronos-spices-<commit SHA>`, replacing that same deterministic artifact when
all jobs are rerun. The archive sorts paths and normalizes timestamps,
ownership, and portable file modes while preserving which tracked files are
executable. The release job
downloads the tar, verifies every checksum and executable mode, and extracts the
Spices tree. After the release job is green, download that artifact from the
workflow run, extract `chronos-spices.tar`, and publish or submit the
`chronos@geraldo-netto/` directory; do not rebuild the release from a local
checkout.

### Configuration

Open **Chronos Settings** from the popup header. Settings use the five tabs
below. Open **About and services** from Appearance, or **About** from the
applet’s right-click menu.

**Appearance page**

| Setting | Default | What it does |
|---|---|---|
| Clock formats | `%d %b %H:%M` | **Panel and world clocks** and **Tooltip** each have an independent live **Rendered as** preview. Common format tokens appear beside the fields; **All formats** opens a searchable reference with current examples and insertion into the active field. **Save formats** commits both fields together. |
| Panel text size | 100% | Adjusts the clock label from 80% to 160% of the theme size. At 100%, the theme and desktop font scaling determine its size. |

The panel label and world-clock rows use **Panel and world clocks**. Every tooltip location
row uses **Tooltip**, followed by its temperature and weather
description when available. The weather readout, when enabled, follows the panel
label.

Editing keeps an unsaved draft. Invalid input leaves the last valid preview visible
with an explanation and prevents saving either field. Formats and rendered output
are limited to 256 Unicode characters on one line; control characters, incomplete
tokens and formats rejected by either native clock engine cannot be saved.
**Reload saved formats** discards the draft. External changes are detected before
saving, and a failed write leaves the draft available for retry.
[Format editor contracts](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/format-editor.md) describe the persistence and
lifecycle boundaries. Invalid settings supplied outside the editor retain the
existing applet warning and readable fallback behavior.

**Calendar page**

| Setting | Default | What it does |
|---|---|---|
| Show calendar events | on | Shows the event column beside the grid, from your Evolution/GNOME calendars. |
| Show week numbers in calendar | off | Adds the week-number gutter. |
| Mark as weekend days | two days | How many days a week are styled as non-working; which days come from your locale. |
| Show calendar (under **Keyboard shortcuts**) | `<Super>c` | Opens the calendar menu. |

**World clocks page**

| Setting | Default | What it does |
|---|---|---|
| Show world clocks in the calendar menu | on | Shows the clock rows in the current-information column, including the built-in UTC and local time. |
| World Clocks | empty | Up to 8 timezones on top of the built-in rows. |

**Add clock** starts with the city or timezone, then suggests an editable display
name. A manually edited name stays unchanged when the timezone changes.
**Edit clock** preserves the saved name and uses **Save changes** to accept edits.
The list shows the two built-in clocks and the number of additional clocks used.
The live **Current time** preview uses the saved panel format in the selected
timezone. Long previews show an ellipsis after two lines; assistive technology
retains the full rendered text.

**Weather page**

Weather-service credits and links are in About. The popup groups the local
location, temperature, condition, update age, sun/moon pairs and timezone in one
compact card. Update age uses the original fetch time, including cached readings.
Loading and failure messages appear beside weather; retained readings are marked
as last known. A service failure offers Try again, which asks the forecast
service again instead of the retained reading and keeps the last good reading's
age if it fails too; every failure offers Weather settings, which closes the
popup and opens this page. Under the location field the page shows what the
running applet resolved the saved location to — place, timezone and update age —
or why it could not, read from the applet's cache directory and only while it
answers the saved text; settings itself makes no network request. Popup and tooltip descriptions
contain conditions and status without provider footers.

| Setting | Default | What it does |
|---|---|---|
| Show weather on the panel | off | A small weather readout in the applet label (see below), next to the local time on every panel orientation. |
| Show sun and moon times | on when weather is enabled | Shows sunrise/sunset and moonrise/moonset as two aligned pairs in the popup. The switch is available only while weather is enabled because it reuses weather's resolved location. |
| Weather location / units | empty / Celsius (°C) | The place to forecast and the temperature scale. The location field suggests city names as you type. The suggestions come from the timezone database already on the machine (the few hundred cities it names, the same list the world clocks complete against), so nothing is sent anywhere while you type — and because that is not a full gazetteer, a smaller town will not be suggested. The field stays free text: any name you type is still saved and sent to the geocoder when the applet next refreshes. |

**The location stays empty until you choose it.** A timezone-derived city is
shown only as a suggestion: `Europe/Rome` can suggest Rome, which may differ
from your town. Nothing is saved or looked up until you select **Use suggested
city**, choose a completion, or finish typing a location. **Saved location**
shows the stored search text; it does not claim that a weather service has resolved
the place. Units are **Celsius (°C)** or **Fahrenheit (°F)**. Clearing the field saves
an empty location. Reopening the settings dialog or reloading the applet keeps
it empty, and the panel retains its setup warning. Suggestions use local data;
no IP geolocation service is queried. See [settings behavior](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/settings-behavior.md)
for commit semantics and system-file validation.
Country and weather fields show a wrapped explanation below rejected input.
Typing a correction clears that explanation; edits still save only when the
existing field workflow finishes, not on every keystroke.

When weather and **Show sun and moon times** are enabled, the popup also shows
today's sunrise, sunset, moonrise, and moonset. It reuses the geocoder's retained
latitude and longitude: the event times are calculated locally, with no
astronomy service or additional network request. When the weather geocoder
returns the place's timezone, it also defines which civil day and wall-clock
times the popup shows; a fallback geocoder without timezone data uses the
machine's local timezone. Polar days and nights are shown as continuous above-
or below-horizon states instead of invented event times. Disabling weather hides
these rows along with stopping the location lookup.

The world clocks never appear on the panel. The panel is one line, which the date
and the weather readout already share; the clocks are a table, and they are shown
in the two places with room for them — the panel's tooltip and the popup.

**Calendars & holidays page**

The **Get Public Holidays for** section contains the primary and additional
country settings. **Imported calendars** contains personal calendar plugins. Each built-in religious calendar shows its scope, date basis, review status and coverage; [the calendar catalog review](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/calendar-catalog.md) is the source-linked review behind them.

| Setting | Default | What it does |
|---|---|---|
| Country / Region | Automatic (weather location or timezone country) | Marks that country's public holidays in the grid: the nationwide ones, plus those of the selected region or subdivision (see below). Type into the field to filter the country list instead of scrolling it; any country you select overrides the inferred default. |
| Additional country calendars | empty | Enables more countries and regions simultaneously, with separate caches. |
| Imported calendars | empty | Imports and selects personal JSON calendar plugins. Each row shows whether it is enabled, its category, source and coverage. An import says whether the calendar is enabled, available or outside this year's coverage, and offers Enable calendar when it is available; calendars outside their coverage are listed under Unavailable calendars. |

**Automatic** follows the place resolved for the panel weather. Its country and
administrative areas select the most specific listed subdivision Chronos can
match. For example, Genoa in Liguria selects **Genova (metropolitan city,
Liguria)**. When a subdivision cannot be matched, the popup says so and shows
nationwide holidays. A place with an unavailable country also shows a message.
With no resolved weather place, Chronos uses the country of the operating-system
timezone when available. Thus `Europe/Rome` supplies Italy nationwide.
Choosing a country gives you control over its region, including **Nationwide
only**. Choose **None (disable holidays)** to turn holiday marking off.
An enabled holiday lookup sends the selected
country and region to third-party holiday services.

**Religious Observances section**

| Setting | Default | What it does |
|---|---|---|
| Religions | none selected | Each selected religion shows its locally calculated observances. They are underlined but remain working days; see the date limits below. |

In the menu the grid is keyboard-navigable: arrows move by day and week,
PageUp/PageDown by month, Home returns to today.
Agenda updates keep keyboard focus on a surviving event. If that event disappears,
focus moves to the next available row, then the previous row, or the date heading
when no event can be activated. Moving focus yourself during an update takes
precedence over restoring the old event.
When events arrive while the empty-state button has focus, focus moves to the
first available event, or stays on the date heading for informational rows.
Loading and empty-state refreshes preserve that button's focus.
Disabling **Show calendar events** moves focus from the agenda to the selected calendar
day and keeps the popup open.
The popup also adjusts to the available screen area when monitors or panel sizes
change, including while it is open.

### Running the tests and linters (development)

From the repository root, after `npm ci`, using Node 24.18.0 and Python 3.12:

```sh
npm test          # both suites, behind the coverage gate
npm run test:js   # JS only
npm run test:py   # the whole Python suite, including the native sessions
```

`test:py` runs every `test/test_*.py`: the settings widgets, and the native
sessions that start a disposable Cinnamon, settings windows and About dialog on a
private display. A missing native tool from the
[Requirements](#to-work-on-the-applet) table fails the run rather than skipping it.

Run the input fuzz audit separately:

```sh
npm run test:fuzz:inputs
FUZZ_SEED=42 FUZZ_CASES=2000 npm run test:fuzz:inputs
```

The audit exercises production calendar/plugin validators, Gregorian dates,
settings text, weather payloads and geocoding with malformed types, invalid
Unicode, empty and oversized values, and values outside allowed bounds. Valid
controls and neighboring records check that rejection preserves usable data.
It uses deterministic seeds, defaults to 512 generated rounds per suite, and
accepts 1–10,000 rounds with a seed from 0 through 4,294,967,295. Each isolated
worker has a 30-second timeout; no requests or desktop changes are made.

The JSON report counts all failed checks and retains the first witness per
target, including its seed, case and input. Re-run the same seed and round count
to reproduce it. Exit 0 means all checks passed; exit 1 means an invariant,
worker or timeout failed; exit 2 means invalid invocation. This review audit runs
separately from `npm test`; passing the regression suite does not imply the fuzz
audit passed. Record actionable failures in `TODO.md` and keep their assertions
strict until the corresponding behavior is fixed.

The linters do need the two tools listed under
[Requirements](#to-work-on-the-applet). Neither is optional: `lint:py` fails when
pyflakes is missing rather than skipping itself, because a lint step that passes
by not running is worse than no lint step at all.

```sh
npm ci                           # installs the locked JavaScript tooling
python3 -m pip install pyflakes   # required: the Python lint step is a gate

npm run lint                  # eslint and pyflakes on the current runtime
npm run lint:js               # eslint only
npm run lint:py               # pyflakes over shipped code, scripts, and tests
```

The eslint rules live in [`eslint.config.mjs`](eslint.config.mjs). It lints the
applet under `files/` as GJS and the suites under `test/` as Node, so run it
before opening a pull request — a lint failure is a build failure. That is
literal: [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs `npm run
lint` and `npm test` — both suites and both coverage gates — but runs only when
manually dispatched. Push, pull-request and scheduled triggers are disabled.
Maintainers start the pipeline from GitHub Actions or with
`gh workflow run CI --ref develop`. Dependency advisories are checked on manual
runs, not by an unattended weekly audit.

The [native import check](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/native-imports.md)
constructs the applet and loads every JavaScript module in a disposable
Cinnamon desktop. `npm test` and `npm run test:py` run it; run it on its own
with the command on that page to read its JSON report.

An [optional manual mutation runner](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/mutation-testing.md) provides bounded
scopes and configuration previews. Mutation campaigns and report interpretation
remain maintainer tasks; the regular test and CI commands do not run them.

### How the source is laid out (development)

`metadata.json` sets `"multiversion": true`, so Cinnamon loads the applet from
`files/chronos@geraldo-netto/6.0/` — that is where `applet.js`, the UI classes,
the stylesheet and the settings schema live. Everything one directory up
(`weather.js`, `holidays.js`, `eventsManager.js`, …) is shared, GJS-and-Node
portable logic with no St or Clutter in it, which is what lets the test suite run
it under plain Node. The one-line files in `6.0/` with the same names as those
modules are shims: they hand the `6.0` tree the single importer-loaded copy of a
root module rather than a second one.

Two things about that split will bite you:

- **The two trees are loaded by different loaders.** Cinnamon's `require()` loads
  the `6.0/` tree and hands back a plain `module.exports`, so `const` and `class`
  export fine there. The root modules are loaded by the *GJS importer*, which
  only exposes top-level `var` and `function` declarations — a `const` reads back
  as `undefined` from another module. `test/applet_static.test.js` enforces this;
  Node cannot see the difference on its own.
- **Changing a root module needs a full Cinnamon restart.** GJS caches importer
  modules for the life of the process. The Applets manager's **Reload** action
  and `ReloadXlet` re-run the `6.0/` tree against the *old* root modules.
  On X11, `Alt`+`F2` → `r` (or `Ctrl`+`Alt`+`Esc`) restarts the entire Cinnamon
  process and clears that cache. On Wayland, log out and back in instead.
  The `6.0/` shims resolve through that same cached
  `imports.ui.appletManager.applets[uuid]` subtree, so they are not a way around
  it. This is a release constraint as much as a development one — see
  [Releasing](#releasing).

`po/` stays outside `6.0/` because a translation domain belongs to the applet,
not to a Cinnamon version: `cinnamon-xlet-makepot` extracts from the whole tree,
and both trees call the same `_()`.

## Features

The popup header places **Today** beside the date and **Chronos Settings** at
the right. The date reads as one line with the local time, in the desktop's
12- or 24-hour form, and the resolved weather place when weather is on — for
example "Sunday, November 15, 2026 · 14:05 · Genova". Today returns from a selected date to the current day; it remains
visible but disabled when today is selected. **Chronos Settings** opens this
applet's preferences, organized into Appearance, Calendar, World clocks, Weather,
and Calendars & holidays. **About and services** is available under Appearance.
About uses two service columns when they fit and stacks them at larger text
sizes. Its calendar column credits every source behind the built-in religious
calendars as well as the public-holiday services. A divider separates those integrations from Chronos and original-project
credits; the fixed-size window scrolls within the monitor's work area.
**System Date and Time Settings** opens Cinnamon's
separate system clock settings. The calendar, agenda and current information
use adjacent columns when they fit. Current information wraps below first;
the calendar and agenda stack only when their combined width no longer fits.
The popup remains bounded by the monitor work area.

Public holidays are underlined in the calendar grid and styled as non-working
days like the weekend. Optional religious observances are also underlined, but
remain working days unless a public holiday falls on the same date. Hovering a
marked day shows combined holiday and observance names, one line per
calendar entry: each name is limited to 300 characters and the whole day to
4,000. World clocks show
additional time zones with aligned time/day columns relative to the main
local clock. The World clocks table and the weather card beside it, headed by
the place and its timezone, always show current information, whatever date the
calendar has selected. Long city labels wrap
within the column rather than requiring hover. The event view works like the
stock Cinnamon calendar.

Choose the country and region under **Calendars & holidays → Get Public Holidays for**
in Configure. **Automatic** follows the resolved weather place and uses the
system timezone's country when no place is available. A country or **None**
stays selected until you choose another option. Besides first-level regions, the region list offers the
smaller subdivisions that OpenHolidays lists public holidays for — districts,
departments, provinces, metropolitan cities, islands, municipalities and others —
labelled with their level, for example
"Genova (metropolitan city, Liguria)" or "Lisboa (municipality, Lisboa)". Only
OpenHolidays answers those, so when it is unreachable that region shows an error
rather than the nationwide list. The world-clock list in the calendar menu always
shows UTC, your local time, and the digital readouts for any configured
timezones; uncheck **Show world clocks in the calendar menu** to hide the whole
block. Add up to 8 extra timezones under **World clocks** in
Configure. Type the city into the timezone field and
pick it from the suggestions ("Buenos Aires (America / Argentina)"), or type an
IANA timezone identifier (e.g. `America/Sao_Paulo`) or a bare city name (e.g.
`tokyo`) yourself.

No religions are selected by default. In **Calendars & holidays → Religious Observances**, select
one or more of Christianity, Islam, Hinduism,
Buddhism, Sikhism, Judaism, the Bahá'í Faith, Jainism, Shinto, Taoism, and Umbanda. The
selected religions appear immediately; deselect all religions to hide their
observances. The catalogue and every religion selection stay on this computer: enabling them
makes no network request and writes no religious preference outside Cinnamon's
local applet settings.

Additional country calendars can be enabled together, each with a named region
or **Nationwide only**. Changing a country resets its region to Nationwide only,
and the dialog says when a country has only nationwide holidays. Removing a
calendar takes effect at once and offers **Undo** until the list next changes.
Personal country, religious, municipal, and other calendars can also be imported
as JSON plugins in **Imported calendars**. They remain user-local and are
independently selectable. See [Calendar plugins](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/calendar-plugins.md) for
installation, supported rules, provenance, and the extension contract.

Christian, Hebrew, and Shinto calendars are computed from rules.
[Umbanda](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/umbanda-calendar.md) repeats the documented FUCESP Orixá dates
annually, with Oxalá on 25 December credited to TUCTVC. It includes regional
and alternative dates, without marking them as non-working public holidays. Other religious
calendars use bounded published dates: **2025–2027** for the current Islamic,
Hindu, Buddhist, Sikh, Jain, and Taoist selections, and **1844–2064** for the
implemented Baha'i observances. A calendar without complete coverage is listed
in settings as unavailable this year, with its coverage and any kept selection,
and contributes no entries outside its range, while the main calendar and other sources keep working. Such dates can differ by
community, location, and moon sighting. Sunset-starting and multi-day
observances are represented by their first listed civil day. Treat the display
as a calendar aid, not an authority for leave, worship, or travel planning.

The optional weather readout uses Open-Meteo, falling back to the NOAA
Aviation Weather METAR service and then to MET Norway. The applet remembers
which service answered last and asks that one first for the rest of the session,
so after one Open-Meteo failure it will keep going to NOAA first — the order
above is the starting order, not a fixed priority. When enabled, the
configured weather location is sent to `geocoding-api.open-meteo.com` to
resolve coordinates (falling back to `nominatim.openstreetmap.org` when
Open-Meteo cannot resolve the place), then the coordinates are sent to
`api.open-meteo.com` for the current forecast about every 30 minutes; if that
fails, `aviationweather.gov` is asked for the METARs around the place and the
nearest reporting airport is used, and `api.met.no` is the last resort. The
applet keeps resolved coordinates in memory for a day, so the place is sent to
the geocoder again at least daily while weather is on; disabling weather stops
these lookups.

Nominatim search data is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
All panel and world-clock Nominatim fallbacks share one process-wide queue:
requests are single-flight and start no more than once per second.

With weather on, each configured world-clock city is resolved and read the same
way, so the tooltip can show a temperature next to every clock. That is one
lookup per city, on the same 30-minute period; with weather off, no city is
looked up and the tooltip shows times only.

Hovering the panel gives the whole table — UTC first, then local time, then
each configured city — as `city  date time  temperature  condition`. The
tooltip remains only that table. The popup visibly shows each city's time and
temperature. Its table is named **World clocks** for accessibility; individual
rows describe conditions and errors. Weather-service credits appear in **About**.
Each tooltip row uses **Tooltip**, whose default is the fixed day-month, 24-hour order `11 Jul
22:52`, independent of the desktop clock preference. The columns are as wide as
their longest cell, so any city name lines up, and the condition is spelled out
rather than drawn: the weather emoji are taller than the text font and would
space the rows unevenly. UTC is a time scale, not a place, so it carries no
temperature; a reading nobody has managed to refresh for an hour is marked as
the last known one rather than shown as current.

The city a world clock's weather is looked up for comes from its **timezone**,
not from the name you gave the clock: a clock called "Mom's place" is looked up
as the city its timezone names, and the name you typed never leaves the machine.
The clock's timezone and country constrain that lookup, so Argentina's San Juan
does not receive Puerto Rico's weather. Its cache stays separate from unqualified
panel searches. [Geocoder behavior](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/weather-geocoding.md) documents the
country-only limit of the fallback provider.

Public-holiday data are obtained from the web service [Enrico](https://kayaposoft.com/enrico/)
by Kayaposoft.com, with [OpenHolidays](https://www.openholidaysapi.org/) and
[Nager.Date](https://date.nager.at/) as fallbacks. For nationwide holidays in a
country Enrico divides into regions — Australia, Belgium, Canada, Germany, New
Zealand, Slovakia, Spain, Switzerland, the United Kingdom and the United States —
Nager.Date is asked first and Enrico last, because Enrico's nationwide answer
there leaves out holidays that do not hold in every region. After a provider
answers, it is tried first for the rest of the session, within that order. Automatic starts holiday lookup when it has a supported country.
Choosing a country starts lookup for that calendar. The selected country, and the region where
a provider supports it, are sent to the providers at most once every 50 days
per year of data (sooner after a failure), and the response is cached under
`~/.cache/chronos@geraldo-netto/`.

Religious-observance data are bundled with the applet and computed locally.
Neither the enabled religions nor their dates are sent to Enrico, OpenHolidays,
Nager.Date, or any other service.

Holiday cache timestamps use strict receive-time validation: missing, invalid,
or future provider dates fall back to receipt time. See
[holiday cache timestamps](https://github.com/geraldo-netto/cinnamon-chronos/blob/develop/docs/holiday-cache.md) for examples.

### Third-party data

Weather and public-holiday readouts fetch from third-party services over HTTPS;
religious observances do not. Weather is off by default; public holidays start
automatically only when the operating-system timezone maps to a supported
country. Responses are treated as untrusted: they are size-capped,
shape-checked, and colors or text taken from them are never interpolated into
markup. No account or API key is involved. The network-visible values are the
weather location and world-clock cities used for forecasts, the holiday
country and region you configure, and the session language, which names
results and holidays: it is sent to the Open-Meteo geocoder (`language`),
Nominatim (`accept-language`) and OpenHolidays (`languageIsoCode`).

The applet maintains its own supported-country and region mappings because the
three holiday providers cover different sets and formats. Enrico Service 2.0 is
[MIT-licensed open-source software](https://github.com/jurajmajer/enrico); its
[service page](https://holidays.kayaposoft.com/) lists Enrico's own coverage.
If a holiday looks wrong, report the country, region, year, and observed result
to the [Chronos issue tracker](https://github.com/geraldo-netto/cinnamon-chronos/issues)
first so the adapter and fallback path can be identified. Provider-specific
source-data corrections can then be reported to Enrico, OpenHolidays, or
Nager.Date through the links above.

## About Events and Holidays

Most people using calendars today have adopted the logic behind the iCalendar
format (RFC 5545). Applications using it may gloss over that, but the available
categories for things entered in a calendar are limited to event, to-do,
journal, free/busy, and alarm.

Holidays do not really fit any of those. And because of that, they mostly get entered as
all-day (probably recurring) events, without any more distinction from the rest.

Suppose your calendar mentions someone's birthday. You will add it as an all-day
event. If the calendar also mentions your country's national holiday, neither
entry has a feature that makes it possible to mark one, but not the other, as a
non-working day.

This applet distinguishes between holidays and events. They have separate data
sources and are visualized differently.

Public holidays are marked as non-working days, the same as a weekend day.
Religious observances use the same underline and tooltip but do not change a
working day into a non-working one.

Events are marked separately, and their details are shown in a side column.
The fetched month grid retains up to 2,000 distinct events. If a delivery exceeds
that limit or is truncated, the column warns that events may be hidden. Removing
an indexed event frees capacity but does not recover omitted events, so the
warning remains for that snapshot. Switching to another month and back rebuilds
it; the warning clears if the replacement data fits the limits.

## Authors and credits

Chronos Calendar is maintained by **Geraldo Netto** (`geraldo-netto`) at
[github.com/geraldo-netto/cinnamon-chronos](https://github.com/geraldo-netto/cinnamon-chronos).

It is a derived work. The original applets, and their authors, are:

- **`calendar@ccprog`** — Claus Colloseus (`ccprog`): public holidays, events,
  weather, the settings dialog, the world-clock settings workflow, and the
  locale-aware weekend handling. The shipped icon is an original Chronos
  design and the screenshot is a current Chronos capture; neither is a
  `calendar@ccprog` asset anymore.
- **`calendar@simonwiles.net`** — Simon Wiles (`simonwiles`): the world-clock
  focus that Chronos keeps in the popup and the panel tooltip.

Both upstreams live in
[linuxmint/cinnamon-spices-applets](https://github.com/linuxmint/cinnamon-spices-applets).
The translations under `files/chronos@geraldo-netto/po/` keep their original
translator credits.

## License

GPL-2.0-or-later, the same license as the applets it derives from.
