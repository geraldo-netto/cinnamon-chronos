# Settings behavior

## Settings window lifetime

Cinnamon 6.6.9's `xlet-settings.py` creates each instance's settings handler and
widget pages once, in `load_instances()` during window construction. Switching
pages or applet instances reuses those widgets. Reset and Import call the
existing handler's value-update methods; they do not rebuild the pages. Closing
the window destroys its widgets and immediately exits the GTK main loop.

Chronos therefore relies on Cinnamon's listener lifetime for these pages, with
one exception the handler gives no public API for: a Chronos widget that owns a
change listener removes exactly that callback from the handler's `listeners`
list when it is destroyed, and leaves every other listener and property binding
alone. The settings-backed widgets in `chronos_settings_widgets_common.py`,
`_calendars.py`, `_worldclocks.py`, `_formats.py` and
`chronos_settings_clock_preview.py` do this. The format editor also replaces
the handler's in-memory settings document after a confirmed save
([format-editor.md](format-editor.md)). A future host that rebuilds pages while
retaining their handler will need a supported teardown contract.
Chronos-owned work has its own teardown: pending window-centering idles cancel
when their widget is destroyed.

Chronos repairs malformed saved country, region and clock rows when the settings
pages open. Cinnamon 6.6.9 creates its settings-window D-Bus proxy after building
these pages. If its startup callback cannot announce a saved repair, Chronos
requests a settings reload from Cinnamon and delivers the saved value to the
other settings controls. If the desktop is unavailable, it logs the missed reload.

Country-calendar Add/Edit dialogs reuse module-level widget classes. Reopening
them does not register additional native widget types; the native settings
checker verifies type counts and field values over repeated dialog cycles.

If an external reset or import updates country calendars or world clocks while
Add or Edit is open, saving closes that stale dialog and asks the user to reopen it. The
external choices stay intact, including when the original edited row was
removed or the list was rebuilt with identical values.

World-clock Add also rechecks the eight-clock limit when Save is accepted.
In the applet popup, a world-clock label always shows its full saved name,
wrapping within its column. Labels do not activate an action or enter keyboard navigation.

## About focus and screen-reader verification

On 2026-11-22, a private Cinnamon 6.6.9 X11 session exercised the Appearance
page in the installed `xlet-settings` application with GTK 3.24.41 and Orca
46.1. With **About and services** focused through AT-SPI, pressing Space
opened the shipped About window as a separate process and moved focus to
**Project website and source code**. Tab traversed the page. Orca’s generated
speech named all 21 of its 21 link buttons, including the provider attributions
and both original projects. GTK exposed these controls with the push-button role.

Alt+F4 closed About. Cinnamon restored the same active settings window,
AT-SPI reported focus on **About and services**, and Orca announced that
button again. Speech was observed in Orca’s debug output in English. The
separate native GTK suite checks each link target, reflow, translated text and
the resize lock.

## Named settings handlers

Applet settings and desktop signals keep individually named handlers. These
provide stable search targets, stack-frame names, and breakpoints when a specific
interaction fails. The common `_guarded` method owns error handling; each handler
states the operation and its diagnostic source. A dispatch table would shorten
these entry points without removing duplicated behavior, so this structure is
intentional.

## Settings facade ownership

`settingsFacade.js` keeps the desktop and applet facades together as the central
place for settings keys and typed reads. They remain separate classes:
`DesktopSettings` wraps a supplied `Gio.Settings`, while the applet facades wrap
the supplied Cinnamon `AppletSettings` object. Neither kind constructs or
finalizes the underlying settings object.

The caller owns each subscription and disconnects it during its own teardown.
Desktop clock, week-start, and text-scale handlers therefore have explicit
lifetimes independent of applet settings bindings. Keeping the classes in one
module preserves that separation while avoiding another runtime loader and
import boundary that would not change ownership or behavior.

## Local timezone

When `TZ` is explicitly empty, both the applet and settings treat local time as
UTC. A separate Rome clock remains selectable even if `/etc/localtime` names
`Europe/Rome`.

System timezone changes refresh the clock rows, their weather selections, and
the calendar and astronomy timezone state. If the desktop's timezone signal is
unavailable, the minute poll triggers the same reconciliation.

## Weather location

Malformed Unicode, such as an isolated surrogate in an imported JSON string,
is refused before it reaches GTK or a geocoder URL. The weather field shows a
blank projection and an explanatory error while retaining the saved value until
a valid replacement is entered. Embedded null characters are refused in the
same way, so GTK cannot truncate the location and save a different place.
Invalid Unicode in a saved clock label or timezone removes only that row;
saved timezone identifiers containing NUL are refused before GTK receives them.
Valid neighboring clocks remain, including supported named and POSIX zones.
Provider timezone strings follow the same refusal before trimming or clamping;
an invalid optional timezone does not discard usable coordinates or weather.
The shared GLib timezone boundary also refuses NUL, so native conversion cannot
reinterpret a prefix as a different identifier.
Refused country codes retain their stored
value and use replacement characters in diagnostics.

Run `/usr/bin/python3 scripts/check_gtk_settings.py` to check these boundaries
with native GTK and an in-memory settings backend under private D-Bus/Xvfb.
The checker requires the installed Cinnamon settings modules and Python GI;
missing dependencies or native diagnostics fail the check.

An empty saved weather location stays empty when the applet starts, reloads,
or the settings dialog opens. If the operating-system timezone names a city,
that city appears as placeholder text in the empty field. For example,
`Europe/Rome` suggests Rome, even though someone using that timezone may live
in Genoa. The suggestion does not change the setting or trigger a weather
lookup for that location.

To save a location, type a city and press Enter or leave the field, or select a
city from the completion list. Closing the dialog also saves text the user has
entered. The settings widget commits before GTK clears its child entry during
teardown; an untouched value causes no write, and a pending edit saves once.
Opening and closing the dialog, focusing the untouched field, or
pressing Enter while it is still empty does not accept the placeholder.
Clearing an existing location saves an empty value, which stays empty on the
next opening or applet reload.

When weather is enabled and this location is empty, the panel retains the
weather setup warning. The local suggestion uses timezone data and does not
query an IP geolocation service. Weather beside enabled world clocks continues
to use those clocks' own timezone cities independently of this setting.

## Scheduled weather failures

Unexpected exceptions during scheduled weather retries are logged and end
that one retry. The normal periodic refresh remains active, so the next
period can recover without a settings change. An exception during a periodic
refresh is also logged and keeps that periodic source active. Logging failures
do not interrupt either timer's cleanup or continuation.

Direct calls to schedule an immediate refresh still propagate exceptions to
their caller after securing the periodic timer. Ordinary provider failures
continue to use the existing bounded retry schedule.

Rescheduling invalidates the previous weather request immediately, before the
scheduler starts the replacement refresh. The refresh then claims its own
request generation. These two steps deliberately protect the gap when a
scheduler delays or cannot start the replacement; an old location's answer
cannot become current during that gap.

## Automatic holiday calendar

Automatic follows the resolved panel weather place. The country comes from the
geocoder. Subdivisions match administrative identifiers or an unambiguous
listed administrative name within its parent. The popup reports an unmatched
subdivision and uses nationwide holidays. A manual country and region or None
overrides Automatic. No additional geocoding request is made for holidays.

Without a resolved place, Chronos looks for an exact timezone
mapping in the operating system's `zone.tab`. A malformed row is skipped and
logged; unrelated valid rows remain usable. For example, a valid
`Europe/Rome` → `IT` mapping still works when another row contains invalid
coordinates. A malformed row never supplies a country code.

If a timezone appears more than once, the first valid row is retained and later
duplicates are logged and skipped. A malformed earlier row does not reserve the
timezone: a later valid row may supply its mapping. Diagnostic row text is
limited to 200 characters and escaped before logging. Missing or oversized
tables, or a timezone without a valid match, still yield no inferred country.
Manual country choices remain available. The [source investigation](timezone-country-inference.md)
explains why the current exact lookup and skip-and-log behavior are retained.

## Trusted system files and size checks

`ioUtils.readTextFileCapped` intentionally reads `/etc/timezone` and
`/usr/share/zoneinfo/zone.tab` before checking their size. These paths are
assumed to be controlled by the administrator and supplied by the operating
system. The accepted limits are 1 KiB for `/etc/timezone` and 256 KiB for
`zone.tab`; oversized contents are rejected after the read.

This is an explicit exception for these trusted system inputs: **the size
check does not bound memory allocated by the read**. An unexpectedly large
file is already in the Cinnamon process's memory before it is rejected. The
current behavior does not perform a size preflight.

If future packaging, permissions, path selection, symlink handling, containers,
or another feature makes these paths or their contents influenceable by an
untrusted party, that party could use a large file to cause memory exhaustion
or disrupt the desktop session. Revisit this assumption before extending the
helper to such inputs. A size check before reading can reject an already-large
file; enforcing a strict allocation limit also requires bounded reads because
a file can grow between the check and the read.

This exception does not apply to imported calendar manifests or holiday cache
files. Their own input validation and size limits remain separate.
