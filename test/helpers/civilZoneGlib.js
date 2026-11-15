/* global ARGV, print */

// T1301: the process starts in one zone, the system zone changes under it.
const GLib = imports.gi.GLib;
imports.searchPath.unshift(ARGV[0]);
const instant = Date.UTC(2026, 10, 15, 8, 45);
const jsDay = () => new Date(instant).getDate();
const glibDay = () => GLib.DateTime.new_from_unix_local(instant / 1000).get_day_of_month();
const before = { js: jsDay(), glib: glibDay() };
GLib.setenv("TZ", ARGV[1], true);
const changed = { js: jsDay(), glib: glibDay() };
imports.civilTime.refreshLocalZone();
print(JSON.stringify({ before, changed, refreshed: { js: jsDay(), glib: glibDay() } }));
