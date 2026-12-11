# Format editor contracts

The Appearance editor owns two draft strings, `panel` and `tooltip`. The native
settings record `clock-formats` stores them together. The former separate format
keys and external help launcher are removed; no migration or alias is provided.
Panel font size remains a separate setting.

## Rendering and validation

Each input and rendered result must contain 1–256 Unicode characters and visible
content on one line. Control characters, surrogates, Unicode line/paragraph
separators and unfinished percent directives are refused. The native adapter
checks both `CinnamonDesktop.WallClock.get_clock_for_format` and
`GLib.DateTime.format`, using the current local timezone and locale. The preview
shows the local panel rendering; remote clocks use their own timezone.

Editing and visible one-second ticks refresh each field independently. A failed
render preserves only that field's last valid result and displays an explanation.
Typing never writes settings. Save revalidates both fields immediately before
passing one snapshot to persistence. A synchronous publication edit remains a
new unsaved draft; successful persistence settles only the submitted snapshot.

## Persistence boundary

`FormatDraft` depends on rendering and persistence callables, without GTK, OS or
storage types. Its persistence port accepts a candidate and expected baseline.
Success means the candidate was stored; an exception leaves that baseline intact.
The native adapter reads the latest settings document, rejects a changed formats
baseline, preserves unrelated keys and schema metadata, then uses Gio file
replacement with the read etag. Input and serialized documents are bounded to
4 MiB; reads use bounded chunks and close the stream on success and failure.

After replacement, the adapter updates Cinnamon's in-memory document and publishes
changed controls. Applet notification is a separate outcome: a notification
failure reports that formats were saved and offers **Refresh applet**, without
rolling back or rewriting the saved pair. A failed replacement leaves the draft
available for a fresh read and retry.

Gio replacement provides local file replacement and optimistic etag conflict
detection. It does not serialize this transaction with every other Cinnamon
writer: a writer racing after the etag check can still win or be overwritten.
This is not a claim of multi-writer serializability or power-loss durability.

## Ownership and acceptance

One widget owns one draft, native wall clock and recurring GLib source. It borrows
the Cinnamon settings handler and registers one removable listener. Destruction
marks the widget closed before removing the source/listener and disposing its
clock. Post-save callbacks check that cutoff before touching controls. Partial
construction performs the same cleanup. The backend retains ownership of its
file monitor; the editor never pauses, replaces or cancels that monitor.

Permanent tests cover independent previews, malformed/boundary inputs, a bounded
300-case input corpus, save revalidation, failed-write retry, external conflicts,
unrelated-setting publication, notification failure, synchronous edits and
destruction during save. The isolated native GTK test constructs the actual
Cinnamon settings pages and exercises real formatters and a private settings
file.

On 2026-11-22, the installed Cinnamon settings window was exercised under
Metacity on a 1366×768 X11 display. Three profiles covered German Mint-Y
at Sans 10, Arabic Mint-Y-Dark with RTL at Sans 15, and German HighContrast
at Sans 15. The settings window fit the work area in all three profiles
(838×632, 1168×632 and 1046×647 px respectively). At revision `772e23f`,
the HighContrast window measured 1858×647 px and extended past that display.

In each profile the settings window loaded eight configured clocks, 64 saved
country/region pairs and 32 selected local calendar manifests. The last
calendar option accepted focus, and Add clock was disabled at the limit.
Both the panel and Tokyo previews advanced in all three profiles. In a separate
Cinnamon run, saving a seconds format and the Tokyo clock through settings
produced a popup reading matching Japan time from Python's zoneinfo.

Keyboard-only entry into a settings page remains blocked by the host
(T1180). Starting on each of five page tabs, ten real Tab presses per tab
failed to enter the page in all three profiles (0 of 15 page-entry trials).
Tests that place focus on a field directly can exercise its preview and save
behavior independently. The widget sizes, task results and keyboard evidence
cover these specific desktop profiles.

## Searchable reference

**All formats** opens one transient dialog for the last focused field, or the
panel field initially. `chronos_format_reference.py:OPTIONS` is the authoritative
inventory of base directives, aliases and meaningful modifier examples. Meanings
follow the [GLib format reference](https://docs.gtk.org/glib/method.DateTime.format.html);
examples and availability are checked with both installed native engines when
opening help. The dialog displays its GLib version and Cinnamon Desktop API.

The inventory includes padding, alternative digits/month forms, case, alternate
era and timezone-offset modifiers. Numeric widths and unknown conversions are
rejected by native formatting. Newline and tab remain visible but cannot be
inserted because Chronos requires one line. Empty language-specific outputs are
shown explicitly and remain insertable into a nonempty combined format.
`%r` is unavailable in the tested Italian locale; `%p` may contribute no text.
The reference does not assume English AM/PM output in other languages.

The installed GLib 2.80.0 and CinnamonDesktop 6.6.2 formatters were checked in
`C`, `en_US.utf8` and `it_IT.utf8`. Permanent native tests compare the reference
against every ASCII letter conversion and check locale-dependent availability.
Case and alternate-era modifiers require GLib 2.80; their acceptance is checked
at runtime. Alternative-digit and era output in other locales has not been
validated by these tests. Examples are snapshots of local time, while the
editor's two previews continue refreshing independently.

Search input is bounded to 256 characters. The fixed catalog owns the bounded
row set. Insertion snapshots the invoking field's text and Unicode selection,
replaces only that selection and rejects overflow before GTK can truncate it.
A changed field is not overwritten. Cancel preserves text and selection; success
restores focus with the caret after the inserted token. Insertion never saves.
The editor owns at most one help dialog, destroys it before releasing the shared
formatter, and refuses control access after editor destruction. The dialog owns
its GTK model, search callback and modal loop; it owns no additional clock or
refresh timer.
