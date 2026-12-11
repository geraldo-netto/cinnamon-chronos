# TODO

## Open

| id | status | severity | effort | description |
| --- | --- | --- | --- | --- |
| T1364 | open | medium | s | `test/eventWindow_glib.test.js:32` and `test/astronomy_glib.test.js:10-12` hard-code a future America/Havana fall-back on 2026-11-01. With tzdata 2026f (Ubuntu 2026f-0ubuntu0.24.04.1) Cuba stays on CDT until 2027-11-07, so the native Havana window ends at 1797134399 instead of the expected 1797137999 (`eventWindow_glib.test.js:49`) and both cases fail on a clean HEAD. Pin the cases to past transitions or derive the expected instants from the host zone database, and keep a fold case that every current tzdata still contains. |

## Blocked / Deferred

| id | status | severity | effort | description |
| --- | --- | --- | --- | --- |
| T1180 | blocked | medium | m | Native keyboard acceptance of the settings window is blocked because Tab never enters a settings page; the trap is in the native settings shell, not Chronos. Reproduced 2026-11-15 with real X key events (xdotool) under metacity in Xvfb, so not a no-window-manager artefact: on the built Chronos pages Tab walks the five StackSwitcher buttons and then stays on the last one (0/15 page-entry trials across five tabs and three profiles in Cinnamon 6.6.9). The focus signal stops at the first page row, a Gtk.ListBoxRow(can_focus=False) created by python3-xapp 3.0.3 xapp/SettingsWidgets.py SettingsSection.add_row/add_reveal_row for every schema row; under GTK 3.24.41 that row accepts the focus move without taking focus, so traversal neither reaches its child nor moves on. A stock xapp page with no Chronos code traps the same way (a button before one SettingsSection with two button rows: Tab never leaves the button); the same page with those rows made focusable traverses before → one → two and wraps. The earlier observation that Tab does not leave the panel-text-size Scale or the ListBox ComboBox toggles is consistent with the same trap at the next row. Chronos's own rows (CalendarPluginChoices) are focusable. No upstream report was found; Chronos does not patch shell internals. Unblock when python3-xapp makes its rows traversable; then (1) add a permanent native traversal regression (real key events under a window manager across all five pages, including focus return), and (2) repeat keyboard-only navigation into each page, edit and save a live clock format, verify the popup reading and focus return, and record the end-to-end result in docs/format-editor.md. Popup profiles, maximum lists, weather/error states, preview results, Orca and About evidence are already in docs/popup-verification.md, docs/format-editor.md and docs/settings-behavior.md. |

## Rejected / Won't fix

| id | status | severity | effort | description |
| --- | --- | --- | --- | --- |
| T774 | wont_fix | — | — | The shipped paryushana-start dates do not consistently match a Jain tradition, and the key names no sect. The maintainer declined choosing one; revisit only when the encoded tradition is named. |
| T775 | wont_fix | — | — | Guru Gobind Singh Jayanti cannot fit one Gregorian date per year without choosing a Sikh reckoning; active calendars can produce zero or two dates. The maintainer declined choosing one. |
| T776 | wont_fix | — | — | Do not implement Chinese observances without an in-tree ephemeris and a bounded authoritative range. ICU disagrees with validated civil dates near midnight, historical time standards differ, and future delta-T makes some dates undecidable; carrying that machinery was declined. |
| T816 | wont_fix | — | — | Do not duplicate every Python coverage percentage and override in contributor prose; the executable coverage gate remains authoritative. |
| T1016 | wont_fix | medium | xs | Keep the current gettext catalog selection without per-message fallback from user to system catalogs; the maintainer declined translation changes. |
| T1197 | rejected | low | xs | Reported rejection of %O_d, %E_d and %EOd was not reproduced: the preliminary token check accepts them through regex backtracking, then both native engines validate the complete string. Permanent pure/native cases pass without a parser change; no grammar fix is needed. |
| R05 | rejected | — | — | GJS var barrel re-exports are the module import mechanism, not unused indirection, and tests reach modules through them. |
| R06 | rejected | — | — | The commented gnome-calendar spawn is a documented compatibility switch with an adjacent maintainer note. |
| R08 | rejected | — | — | A panel applet does not require watchdogs, metrics, circuit breakers, or a health surface; provider failover and freshness checks are proportionate. |
| R09 | wont_fix | — | — | The calendar color strip cannot announce a calendar name because cinnamon-calendar-server publishes only color. It is exposed as a separator so screen readers skip it; an upstream contract change is required. |
| R11 | rejected | — | — | The surviving validDateParts year/day guard mutants are equivalent because strict Date round-trip comparisons subsume them; only the coercing month guard is independently load-bearing. |
| R12 | rejected | — | — | The surviving religiousHolidays mutants are equivalent: exhaustive witnesses distinguish none, the hour never reaches the returned date, and the month guard is subsumed by row filtering. |
| R13 | rejected | — | — | metadata.json need not contain icon or author; Cinnamon requires uuid, name, and description, while the Spices author belongs in info.json. |
| R14 | rejected | — | — | The 6.0 versioned loaders import root modules through Cinnamon's applet-folder namespace; the deployed Cinnamon 6.6 desktop requires this module mechanism, covered by import tests. |
| R16 | rejected | — | — | Cinnamon-version entries control minimum admission independently of versioned-directory selection; metadata admits the verified Cinnamon 6.6 series while its loader selects 6.0/. |
| R17 | rejected | — | — | icon-size is a valid St theme property used by Cinnamon itself, so Sonar's browser-CSS warning is a false positive. |
| R18 | rejected | — | — | Sonar's tooltip, lexical-sort, optional-path regex, and reduce findings are false positives: lifecycle callbacks retain tooltips and the other behaviors are deliberate and tested. |
| R19 | rejected | — | — | Sonar's reported test-helper vulnerabilities are not shipped boundaries: /tmp/cache is an in-memory double value and the harness invokes the already-trusted Node executable. |
| R20 | rejected | — | — | GJS export bindings, deliberate test doubles, and local style are not defects by themselves; change them for a concrete behavior or maintenance benefit. |
| R21 | rejected | — | — | The two end-whitespace regexes receive bounded inputs, so their theoretical backtracking does not create an unbounded workload and a separate rewrite adds no mitigation. |
| R22 | wont_fix | — | — | The maintainer declined replacing SonarCloud automatic analysis with scoped CI analysis; local and CI coverage gates remain authoritative. |
| R23 | rejected | — | — | The suite is not host-timezone dependent: its clock is frozen, LOCAL_TIMEZONE is explicit, and the full gate passes under widely separated timezones. |
| R24 | rejected | — | — | An empty holiday response is trusted only when every provider agrees. Preferring one empty response over another provider's failure would cache unsupported countries as holiday-free and make results depend on runtime provider order. |
| R25 | rejected | — | — | Applying the Open-Meteo population floor per candidate fixes Malmo but misroutes Genova to Guatemala. The current primary refusal plus typed-name-ranked Nominatim fallback resolves both correctly. |
| R26 | wont_fix | — | — | Opening world-clock settings normalizes and rewrites saved rows, potentially discarding invalid, built-in, or ninth-and-later entries. The maintainer knowingly declined changing that behavior; reverse only by a new decision. |
| R27 | rejected | — | — | Enumerating requested versus inflight locale queries is equivalent for reachable state because both maps are written and cleared together and cancellation guards on the inflight record. |
| R28 | rejected | — | — | EventIndex event-id and day maps are synchronized by register, remove, clear, and rebuild; their only temporary difference is inside one synchronous call and cannot be observed. |
| R29 | rejected | — | — | A resync retry cannot inherit a temporary overflow warning because the reload idle retires and publishes the marker before any retry runs. |
| R30 | rejected | — | — | Holiday annotation passes do not share live counters: every render advances a generation and stale callbacks return before mutating counters, credit, status, or cells. |
| R31 | rejected | — | — | The reported scan measured cyclomatic complexity, not the documented cognitive limit; JavaScript and Python cognitive-complexity gates already fail at 11. |
