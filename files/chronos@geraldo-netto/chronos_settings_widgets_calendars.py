#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""Available calendar choices and local manifest installation."""

from datetime import date
import logging

import JsonSettingsWidgets
from JsonSettingsWidgets import JSONSettingsBackend, JSONSettingsList
from gi.repository import Gtk, Pango
from xapp.SettingsWidgets import ComboBox, SettingsWidget, Switch

import chronos_calendar_plugin_data as plugin_data
from chronos_text import filename_display_text, trim_text
from chronos_settings_i18n import _
from chronos_settings_widgets_common import repair_widget_value, sync_option_accessible_name, wrap_option_labels


LOGGER = logging.getLogger("chronos@geraldo-netto.settings")
REVISION_KEY = "calendar-plugins-revision"
# Refresh rewrites the revision, and Cinnamon saves the whole settings file on
# every write, so it is also the retry for any earlier write that failed.
SETTINGS_NOT_SAVED = _("The calendar settings could not be saved. Choose Refresh to try again.")
SELECTION_CAPACITY = _("At most 32 calendars can be selected. Disable a calendar or clear a selection under Unavailable calendars.")


def _country_row(raw):
    if not isinstance(raw, dict):
        return None
    country = raw.get("country")
    region = raw.get("region", "global")
    enabled = raw.get("enabled", True)
    if not isinstance(country, str) or not isinstance(region, str) or type(enabled) is not bool:
        return None
    return {"enabled": enabled, "country": country, "region": region}


def normalize_country_rows(raw):
    if not isinstance(raw, list):
        return []
    return [row for row in map(_country_row, raw[:64]) if row is not None]


class CountryDialogProperty:
    """Dialog fields read their controls directly; no settings binding is needed."""

    def set_widget_value(self, value):
        self.content_widget.set_property(self.bind_prop, value)

    def get_widget_value(self):
        return self.content_widget.get_property(self.bind_prop)


class CountryDialogSwitch(CountryDialogProperty, Switch):
    pass


class CountryDialogCountry(ComboBox):
    def __init__(self, **properties):
        super().__init__(**properties)
        self._name_handler = 0
        try:
            wrap_option_labels(self.content_widget)
            self.connect("destroy", self._close_name)
            self._name_handler = self.content_widget.connect("changed", self._name_changed)
        except Exception:
            self.destroy()
            raise

    def _name_changed(self, *_args):
        sync_option_accessible_name(self)

    def _close_name(self, *_args):
        if self._name_handler:
            self.content_widget.disconnect(self._name_handler)
            self._name_handler = 0

    def set_options(self, options):
        self.option_map = {}
        super().set_options(options)

    def set_widget_value(self, value):
        self.content_widget.set_active_iter(self.option_map.get(value))

    def get_widget_value(self):
        selected = self.content_widget.get_active_iter()
        return self.model[selected][0] if selected is not None else None


def country_dialog_field(column, title):
    # Native list_edit_factory declares a permanent GType on every call. These
    # module-level field classes keep repeated Add/Edit dialogs resource-stable.
    # `title` is the schema's msgid: xlet-settings has already translated the
    # column titles it hands the widget, and translating those again would turn
    # a translation that is itself another msgid into that one's (T1274).
    if column["id"] in ("country", "region"):
        choices = column.get("options", {"Nationwide only": "global"})
        options = [(value, _(label)) for label, value in choices.items()]
        return CountryDialogCountry(label=_(title), options=options, valtype=str)
    return CountryDialogSwitch(label=_(title))


# T1185: what a holiday service cannot answer is said, not left to be inferred
# from a short region list.
NATIONWIDE_ONLY_NOTE = _("Only nationwide holidays are available for this country.")
LISTED_PLACES_NOTE = _("Regions and cities are offered only where a holiday service lists their holidays.")


class CountryRegionChoices:
    """The dialog owns one country-change subscription and borrows its fields."""

    def __init__(self, dialog, country, region, catalog, initial):
        self.country, self.region, self.catalog = country, region, catalog
        self.closed = False
        self.handler = 0
        self.note = Gtk.Label(label="", xalign=0, visible=True)
        self.note.set_line_wrap(True)
        dialog.get_content_area().pack_start(self.note, False, False, 0)
        dialog.connect("destroy", self.close)
        self.handler = country.content_widget.connect("changed", self._changed)
        self._replace(initial)

    def _replace(self, selected):
        if self.closed:
            return
        country = self.country.get_widget_value()
        choices = self.catalog.get(country, {"global": _("Nationwide only")})
        self.note.set_text(NATIONWIDE_ONLY_NOTE if len(choices) == 1 else LISTED_PLACES_NOTE)
        self.region.set_options(list(choices.items()))
        if not self.closed:
            self.region.set_widget_value(selected if selected in choices else "global")

    def _changed(self, *_args):
        self._replace("global")

    def close(self, *_args):
        if self.closed:
            return
        self.closed = True
        if self.handler:
            self.country.content_widget.disconnect(self.handler)
            self.handler = 0
        self.country = self.region = self.catalog = self.note = None


def render_country_cell(_column, renderer, model, row, data):
    country_index, labels = data
    country = model[row][country_index]
    renderer.set_property("text", labels.get(country, country))


def render_region_cell(_column, renderer, model, row, data):
    country_index, region_index, catalog = data
    country, region = model[row][country_index], model[row][region_index]
    label = catalog.get(country, {}).get(region, _("Unavailable region"))
    renderer.set_property("text", label)


class AdditionalCountryList(JSONSettingsList):
    def __init__(self, info, key, settings):
        self.key = key
        self.settings = settings
        self._settings_revision = 0
        self._closed = False
        self._dialog = None
        self._undo = None
        self.columns = info["columns"]
        self._column_titles = {column["id"]: column["title"]
                               for column in settings.get_property(key, "columns")}
        options = next(column["options"] for column in self.columns if column["id"] == "country")
        # xlet-settings translates list column titles but not their options (T1288)
        self.country_labels = {value: _(label) for label, value in options.items()}
        self.regions = {country: self._regions_for(country) for country in options.values()}
        self._normalize_setting()
        try:
            super().__init__(key, settings, info)
            self.connect("destroy", self._on_destroy)
            self._configure_place_columns()
            self.status = Gtk.Label(label=_("Enable at most 16 country/region pairs. Choose Nationwide only for national holidays."),
                                    xalign=0)
            self.pack_start(self.status, False, False, 0)
            self.status.set_line_wrap(True)
            self._build_undo_bar()
        except Exception:
            self._on_destroy()
            self.destroy()
            raise

    # T1185: Remove takes effect at once and offers to put the row back where it
    # was until the list next changes or the dialog closes.
    def _build_undo_bar(self):
        self.undo_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.undo_bar.set_no_show_all(True)
        self.undo_label = Gtk.Label(label="", xalign=0, visible=True)
        self.undo_label.set_line_wrap(True)
        self.undo_button = Gtk.Button(label=_("Undo"), visible=True)
        self.undo_button.connect("clicked", self._on_undo)
        self.undo_bar.pack_start(self.undo_label, True, True, 0)
        self.undo_bar.pack_start(self.undo_button, False, False, 0)
        self.pack_start(self.undo_bar, False, False, 0)
        self.undo_bar.set_visible(False)

    def _row_description(self, values):
        row = self._row_values(values)
        country = self.country_labels.get(row["country"], row["country"])
        region = self.regions.get(row["country"], {}).get(row["region"], row["region"])
        return country if row["region"] == "global" else "%s, %s" % (country, region)

    def _clear_undo(self):
        self._undo = None
        if getattr(self, "undo_bar", None) is not None:
            self.undo_bar.set_visible(False)

    def remove_item(self, *args):
        if self._closed:
            return
        model, tree_iter = self.content_widget.get_selection().get_selected()
        if tree_iter is None:
            return
        index = model.get_path(tree_iter).get_indices()[0]
        values, count = list(model[tree_iter]), len(model)
        super().remove_item(*args)
        if self._closed or len(self.model) != count - 1:
            return
        self._undo = (index, values)
        text = _("Removed %s") % self._row_description(values)
        self.undo_label.set_text(text)
        self.undo_bar.set_visible(True)
        # Remove is insensitive once nothing is selected, which would leave
        # focus nowhere; on Undo a screen reader also hears what was removed (T1289)
        self.undo_button.get_accessible().set_description(text)
        self.undo_button.grab_focus()

    def _on_undo(self, *_args):
        if self._closed or self._undo is None:
            return
        index, values = self._undo
        index = min(index, len(self.model))
        self.content_widget.grab_focus()
        self.model.insert(index, values)
        self.list_changed()
        if not self._closed and index < len(self.model):
            self.content_widget.get_selection().select_path(Gtk.TreePath.new_from_indices([index]))

    def _on_destroy(self, *_args):
        if self._closed:
            return
        self._closed = True
        self._settings_revision += 1
        listeners = self.settings.listeners.get(self.key, [])
        if self._settings_changed_callback in listeners:
            listeners.remove(self._settings_changed_callback)
        dialog, self._dialog = self._dialog, None
        if dialog is not None:
            dialog.destroy()

    def _regions_for(self, country):
        key = "region_" + country
        if self.settings.has_key(key) and self.settings.has_property(key, "options"):
            choices = {value: _(label) for label, value in self.settings.get_property(key, "options").items()}
            return {"global": _("Nationwide only"), **choices}
        return {"global": _("Nationwide only")}

    def _configure_place_columns(self):
        indices = {column["id"]: index for index, column in enumerate(self.columns)}
        for name, render, data in (
                ("country", render_country_cell, (indices["country"], self.country_labels)),
                ("region", render_region_cell, (indices["country"], indices["region"], self.regions))):
            column = self.content_widget.get_column(indices[name])
            renderer = column.get_cells()[0]
            column.clear_attributes(renderer)
            column.set_cell_data_func(renderer, render, data)

    def _canonical_row(self, raw):
        row = _country_row(raw)
        if row is None or row["country"] not in self.regions:
            return None
        row["region"] = trim_text(row["region"]).lower() or "global"
        return row if row["region"] in self.regions[row["country"]] else None

    def _normalized_rows(self, raw):
        result, seen, active = [], set(), 0
        for item in normalize_country_rows(raw):
            row = self._canonical_row(item)
            if row is None:
                continue
            pair = (row["country"], row["region"])
            if pair in seen:
                continue
            seen.add(pair)
            row["enabled"] = row["enabled"] and active < 16
            active += row["enabled"]
            result.append(row)
        return result

    def _normalize_setting(self):
        raw = self.settings.get_value(self.key)
        normalized = self._normalized_rows(raw)
        if normalized != raw:
            repair_widget_value(self, normalized)

    def on_setting_changed(self, *args):
        if self._closed:
            return
        self._clear_undo()
        self._settings_revision += 1
        self._normalize_setting()
        if not self._closed:
            super().on_setting_changed(*args)

    def _row_values(self, values):
        return {column["id"]: value for column, value in zip(self.columns, values)}

    def _selection_error(self, rows):
        if len(rows) > 64:
            return _("At most 64 country/region pairs can be stored. Remove a pair first.")
        if any(self._canonical_row(row) is None for row in rows):
            return _("Choose a supported country and region, or Nationwide only.")
        pairs = {(row["country"], row["region"]) for row in rows}
        if len(pairs) != len(rows):
            return _("This country/region pair is already listed. Edit the existing pair.")
        if sum(row["enabled"] for row in rows) > 16:
            return _("At most 16 country/region pairs can be enabled. Disable another pair first.")
        return ""

    def list_changed(self, *args):
        if self._closed:
            return
        self._clear_undo()
        error = self._selection_error([self._row_values(row) for row in self.model])
        if error:
            self.on_setting_changed()
            if not self._closed:
                self.status.set_text(error)
            return
        self.status.set_text("")
        super().list_changed(*args)

    def _dialog_fields(self, dialog, info):
        fields = []
        for index, column in enumerate(self.columns):
            field = self._attach_dialog_field(dialog, column)
            value = info[index] if info is not None else column.get("default")
            if value is not None:
                field.set_widget_value(value)
            fields.append(field)
        by_id = {column["id"]: field for column, field in zip(self.columns, fields)}
        region_index = next(index for index, column in enumerate(self.columns) if column["id"] == "region")
        selected = info[region_index] if info is not None else "global"
        CountryRegionChoices(dialog, by_id["country"], by_id["region"], self.regions, selected)
        return fields

    def _attach_dialog_field(self, dialog, column):
        field = country_dialog_field(column, self._column_titles.get(column["id"], column["title"]))
        try:
            dialog.get_content_area().pack_start(field, False, False, 0)
        except Exception:
            field.destroy()
            raise
        return field

    def _dialog_candidate(self, fields, info):
        row = self._canonical_row(self._row_values([field.get_widget_value() for field in fields]))
        if row is None:
            return None, _("Choose a supported country and region, or Nationwide only.")
        existing = [self._row_values(value) for value in self.model]
        if info is not None:
            existing.remove(self._row_values(info))
        return row, self._selection_error(existing + [row])

    def _dialog_is_current(self, revision):
        if self._closed:
            return False
        if revision != self._settings_revision:
            self.status.set_text(_("Country calendars changed while this dialog was open. Reopen Add or Edit to continue."))
            return False
        return True

    def _run_country_dialog(self, dialog, fields, info, revision):
        status = Gtk.Label(xalign=0)
        dialog.get_content_area().pack_start(status, False, False, 0)
        status.set_line_wrap(True)
        dialog.show_all()
        while not self._closed and dialog.run() == Gtk.ResponseType.OK:
            if not self._dialog_is_current(revision):
                return None
            row, error = self._dialog_candidate(fields, info)
            if not error:
                return [row[column["id"]] for column in self.columns]
            status.set_text(error)
        return None

    def open_add_edit_dialog(self, info=None):
        if self._closed or self._dialog is not None:
            return None
        # Copy the row; a settings update can invalidate the caller's iterator
        # during the nested GTK loop. The revision fence rejects that result.
        revision = self._settings_revision
        info = list(info) if info is not None else None
        dialog = Gtk.Dialog(title=_("Add country calendar") if info is None else _("Edit country calendar"),
                            transient_for=self.get_toplevel(), modal=True, destroy_with_parent=True)
        self._dialog = dialog
        try:
            dialog.add_buttons(_("Cancel"), Gtk.ResponseType.CANCEL, _("Save"), Gtk.ResponseType.OK)
            fields = self._dialog_fields(dialog, info)
            if self._closed:
                return None
            return self._run_country_dialog(dialog, fields, info, revision)
        finally:
            self._dialog = None
            dialog.destroy()


IMPORT_DETAIL_LIMIT = 200


def import_failure_text(error):
    """Why an import failed, in words the user can act on (T1357).

    It used to be one sentence for every failure, asking for a valid file and
    fewer than 32 installed ones even when the file was simply malformed. The
    validator's detail names the field and what it expected; it is untranslated
    technical text, so it is bounded and stripped of controls.
    """
    detail = str(error).removeprefix("Calendar plugin ").strip()
    if "at most 32 calendars" in detail:
        return _("The calendar could not be imported: 32 calendars are already installed. "
                 "Unavailable calendars lets you remove old files.")
    if isinstance(error, OSError):
        detail = error.strerror or detail
        template = _("The calendar could not be imported: the file could not be read or copied (%s).")
    else:
        template = _("The calendar could not be imported because the file is not a valid calendar: %s.")
    return template % plugin_data.CONTROL_TEXT.sub(" ", detail)[:IMPORT_DETAIL_LIMIT]


def coverage_text(coverage):
    return _("Coverage: %(from)s–%(through)s") % {"from": coverage["from"], "through": coverage["through"]} \
        if coverage else _("Coverage unknown")


REVIEW_TEXT = {
    "computed": _("Computed by Chronos"),
    "issuing-authority": _("Dates from the issuing authority"),
    "planning-guide": _("Dates from institutional planning guides"),
    "community-source": _("Dates from named community sources"),
    "cultural-reference": _("Dates from a national tourism reference"),
}


def religious_summary(identifier, coverage):
    """What a built-in calendar is, where its dates come from and how far they reach.

    Showing the calendar is not a claim that its dates were verified: the review
    status says which kind of source stands behind them (docs/calendar-catalog.md).
    """
    entry = plugin_data.builtin_catalog_entry(identifier)
    if entry is None:
        return coverage_text(coverage)
    parts = (_(entry["scope"]), _(entry["basis"]), REVIEW_TEXT[entry["review"]], coverage_text(coverage),
             _(entry["caveat"]) if entry["caveat"] else "")
    return " · ".join(part for part in parts if part)


def catalog_msgids():
    """calendar-catalog.json's displayed scope, basis and caveat text, for xgettext.

    The catalog is data, so extraction cannot see it; religious_summary
    translates each string through the catalog at display time, and a test
    keeps this list equal to the JSON (T1282).
    """
    return (
        _("Western churches; no denomination chosen"),
        _("Gregorian Easter computus and fixed Gregorian dates; Eastern Orthodox dates are not included"),
        _("Broad label; no school, authority or locality chosen"),
        _("Published dates for 2025–2027; actual dates can differ by moon sighting"),
        _("Broad label; no tradition or locality chosen"),
        _("Published dates for 2025–2027; Makar Sankranti as a fixed 14 January"),
        _("Broad label; no school or locality chosen"),
        _("Published Vesak dates for 2025–2027; Parinirvana and Bodhi Day as fixed Gregorian dates"),
        _("Broad label; no reckoning chosen"),
        _("Published dates for 2025–2027"),
        _("Guru Gobind Singh Jayanti follows the guides, not a chosen Sikh reckoning"),
        _("Rule-based Hebrew calendar; diaspora and Israel practice are not distinguished"),
        _("Arithmetic Hebrew calendar; each observance on the civil day it begins, without sunset rollover; Sefirat HaOmer as 49 daily entries"),
        _("Badí' calendar as published by the Bahá'í World Centre"),
        _("21 March Naw-Rúz before 2015, then the World Centre's published Naw-Rúz through 2064; Ridván derived from Naw-Rúz"),
        _("Broad label; no sect chosen"),
        _("Paryushana dates follow the guides and do not consistently match one Jain tradition"),
        _("Japanese seasonal observances kept at shrines and at home"),
        _("Fixed modern Gregorian dates; some regions keep Tanabata on 7 August, and Shichi-Go-San visits usually fall on the nearest weekend"),
        _("Chinese festival dates; no Taoist tradition chosen"),
        _("Published dates for 2025–2027; no in-tree astronomical calendar"),
        _("FUCESP Orixá dates with regional alternatives; no agreement across communities claimed"),
        _("Documented annual Gregorian dates; Oxalá on 25 December from TUCTVC"),
    )


def AvailableReligionSwitch(info, key, settings):
    if not plugin_data.builtin_available(key.removeprefix("religion-")):
        return UnavailableCalendarNotice(info, key, settings)
    return ReligiousCalendarChoice(info, key, settings)


class ReligiousCalendarChoice(SettingsWidget):
    """The opt-in switch with the calendar's scope, basis and coverage beneath it."""

    def __init__(self, info, key, settings):
        SettingsWidget.__init__(self)
        self.set_orientation(Gtk.Orientation.VERTICAL)
        identifier = key.removeprefix("religion-")
        self.switch = JsonSettingsWidgets.JSONSettingsSwitch(key, settings, info)
        self.pack_start(self.switch, False, False, 0)
        self.summary = Gtk.Label(label=religious_summary(identifier, plugin_data.builtin_coverage(identifier)),
                                 xalign=0)
        self.summary.set_line_wrap(True)
        self.summary.set_max_width_chars(60)
        self.pack_start(self.summary, False, False, 0)


class UnavailableCalendarNotice(SettingsWidget):
    """A built-in calendar with no dates for this year, said rather than hidden.

    Its saved choice is left exactly as it is: the runtime already ignores a
    calendar outside its coverage, and the same choice applies again in a year
    the calendar covers.
    """

    def __init__(self, info, key, settings):
        SettingsWidget.__init__(self)
        identifier = key.removeprefix("religion-")
        coverage = plugin_data.builtin_coverage(identifier)
        state = _("Enabled, but unavailable this year") if settings.get_value(key) is True else _("Unavailable this year")
        self.label = Gtk.Label(label=f'{info.get("description", key)} · {state} · {religious_summary(identifier, coverage)}',
                               xalign=0)
        self.label.set_line_wrap(True)
        self.label.set_max_width_chars(60)
        self.pack_start(self.label, False, False, 0)


def selected_ids(raw):
    if not isinstance(raw, list):
        return []
    valid = (value for value in raw if isinstance(value, str) and len(value) <= 96
             and plugin_data.CALENDAR_ID.fullmatch(value))
    return list(dict.fromkeys(valid))[:plugin_data.MAX_PLUGINS]


def calendar_summary(manifest, enabled):
    state = _("Enabled") if enabled else _("Available, not enabled")
    return f'{state} · {manifest["category"]} · {manifest["source"]["name"]} · {coverage_text(manifest["coverage"])}'


class CalendarPluginChoices(SettingsWidget, JSONSettingsBackend):
    bind_dir = None

    def __init__(self, info, key, settings):
        self.backend = "json"
        self.key = key
        self.settings = settings
        self._destroyed = False
        self._confirmation = None
        self._import_dialog = None
        SettingsWidget.__init__(self)
        try:
            self.connect("destroy", self._on_destroy)
            self._build_controls(info)
            self.attach()
        except Exception:
            self._on_destroy()
            self.destroy()
            raise

    def _build_controls(self, info):
        self.set_orientation(Gtk.Orientation.VERTICAL)
        self.set_spacing(8)
        self.set_tooltip_text(info.get("tooltip", ""))
        scroll = Gtk.ScrolledWindow()
        self.pack_start(scroll, True, True, 0)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(160)
        scroll.set_max_content_height(280)
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        scroll.add(self.listbox)
        self.content_widget = self.listbox
        self.listbox.connect("row-selected", self._on_row_selected)
        self._build_actions()
        self._build_unavailable()
        self.status = Gtk.Label(xalign=0)
        self.pack_start(self.status, False, False, 0)
        self.status.set_line_wrap(True)
        self.status.set_max_width_chars(60)
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        self._build_enable_action()

    def _build_actions(self):
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.pack_start(actions, False, False, 0)
        buttons = (
            (_("Import JSON"), self._on_import),
            (_("Delete imported file"), self._on_remove),
            (_("Refresh"), self._on_refresh),
        )
        for label, callback in buttons:
            button = Gtk.Button(label=label)
            actions.pack_start(button, False, False, 0)
            button.connect("clicked", callback)
            if callback == self._on_remove:
                self.remove_button = button
        self.remove_button.set_sensitive(False)

    def connect_widget_handlers(self, *args):
        pass

    def _build_enable_action(self):
        self.enable_button = Gtk.Button(label=_("Enable calendar"))
        self.pack_start(self.enable_button, False, False, 0)
        self.enable_button.set_no_show_all(True)
        self.enable_button.set_visible(False)
        self.enable_button.connect("clicked", self._on_enable_imported)
        self._enable_target = None

    def _offer_enable(self, manifest):
        if self._destroyed:
            return
        self._enable_target = manifest["id"] if manifest is not None else None
        self.enable_button.set_visible(manifest is not None)

    def _on_enable_imported(self, *_args):
        identifier, self._enable_target = self._enable_target, None
        if self._destroyed or identifier is None:
            return
        self.enable_button.set_visible(False)
        chosen = selected_ids(self.get_value())
        if identifier in chosen:
            return
        if len(chosen) >= plugin_data.MAX_PLUGINS:
            self.status.set_text(SELECTION_CAPACITY)
            return
        saved = self._save(lambda: self.set_value(chosen + [identifier]))
        self.on_setting_changed()
        if saved and not self._destroyed:
            self.status.set_text(_("The imported calendar is enabled."))
        self._report_unsaved(saved)

    def _build_unavailable(self):
        expander = Gtk.Expander(label=_("Unavailable calendars"))
        self.pack_start(expander, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        expander.add(scroll)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(100)
        scroll.set_max_content_height(240)
        self.unavailable_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scroll.add(self.unavailable_list)

    def _add_unavailable(self, identifier, filename, name, detail, chosen):
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.unavailable_list.pack_start(row, False, False, 0)
        row.calendar_id, row.calendar_filename, row.calendar_name = identifier, filename, name
        label = Gtk.Label(label=f"{name} · {detail}", xalign=0)
        row.pack_start(label, False, False, 0)
        label.set_line_wrap(True)
        label.set_max_width_chars(60)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.pack_start(actions, False, False, 0)
        row.remove_button = row.clear_button = None
        if filename is not None:
            row.remove_button = Gtk.Button(label=_("Delete imported file"))
            actions.pack_start(row.remove_button, False, False, 0)
            row.remove_button.connect("clicked", self._on_unavailable_remove, row)
        if identifier in chosen:
            label.set_text(f"{name} · {detail} · " + _("Enabled, but not loaded"))
            row.clear_button = Gtk.Button(label=_("Clear selection"))
            actions.pack_start(row.clear_button, False, False, 0)
            row.clear_button.connect("clicked", self._on_clear_selection, identifier)

    def _unavailable_file(self, entry, chosen):
        path, manifest = entry["path"], entry["manifest"]
        identifier = path.stem if path.stem in selected_ids([path.stem]) else None
        if manifest is None:
            name, detail = filename_display_text(path.name), _("Invalid calendar file")
        else:
            name = manifest["name"]
            coverage = manifest["coverage"]
            detail = coverage_text(coverage)
        self._add_unavailable(identifier, path.name, name, detail, chosen)

    def _show_unavailable(self, found, available, chosen):
        for row in self.unavailable_list.get_children():
            row.destroy()
        active = {manifest["id"] for manifest in available}
        installed = {entry["path"].stem for entry in found}
        for entry in found:
            if entry["manifest"] is None or entry["manifest"]["id"] not in active:
                self._unavailable_file(entry, chosen)
        for identifier in chosen:
            if identifier not in installed:
                self._add_unavailable(identifier, None, identifier, _("Not loaded"), chosen)
        self.unavailable_list.show_all()

    def _on_clear_selection(self, _button, identifier):
        saved = self._forget_selection(identifier)
        self.on_setting_changed()
        self._report_unsaved(saved)

    def _forget_selection(self, identifier):
        return self._save(lambda: self.set_value(
            [value for value in selected_ids(self.get_value()) if value != identifier]))

    # Cinnamon's JSONSettingsHandler stores a value in memory before it writes
    # the file, so a failed save leaves memory ahead of the file -- and
    # JSONSettingsBackend.set_value leaves _saving set, which would silently
    # stop this widget hearing external changes. Writes report; they never
    # escape into a GTK handler halfway through a settled operation.
    def _save(self, write):
        try:
            write()
            return True
        except OSError as error:
            LOGGER.warning("Calendar settings could not be saved: %s", error)
            return False
        finally:
            self._saving = False

    def _report_unsaved(self, saved, text=SETTINGS_NOT_SAVED):
        if not saved and not self._destroyed:
            self.status.set_text(text)

    def _on_unavailable_remove(self, _button, row):
        identifier, filename, name = row.calendar_id, row.calendar_filename, row.calendar_name
        if self._confirm_deletion(name, filename):
            self._remove_calendar(lambda: plugin_data.remove_plugin_file(filename), identifier)

    def _on_destroy(self, *_args):
        if self._destroyed:
            return
        self._destroyed = True
        listeners = self.settings.listeners.get(self.key, [])
        if self._settings_changed_callback in listeners:
            listeners.remove(self._settings_changed_callback)
        confirmation, self._confirmation = self._confirmation, None
        chooser, self._import_dialog = self._import_dialog, None
        try:
            if confirmation is not None:
                confirmation.destroy()
        finally:
            if chooser is not None:
                chooser.destroy()

    def _on_row_selected(self, _listbox, row):
        if not self._destroyed:
            self.remove_button.set_sensitive(row is not None)

    def _on_toggled(self, checkbox, row):
        self.listbox.select_row(row)
        chosen = selected_ids(self.get_value())
        identifier = row.calendar_id
        if checkbox.get_active() and identifier not in chosen:
            if len(chosen) >= plugin_data.MAX_PLUGINS:
                checkbox.set_active(False)
                self.status.set_text(SELECTION_CAPACITY)
                return
            chosen.append(identifier)
        elif not checkbox.get_active() and identifier in chosen:
            chosen.remove(identifier)
        self._report_unsaved(self._save(lambda: self.set_value(chosen)))
        if not self._destroyed:
            row.summary.set_text(calendar_summary(row.manifest, identifier in selected_ids(self.get_value())))

    def _add_choice(self, manifest, chosen):
        row = Gtk.ListBoxRow()
        row.calendar_id, row.calendar_name, row.manifest = manifest["id"], manifest["name"], manifest
        self.listbox.add(row)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        row.add(box)
        checkbox = Gtk.CheckButton(label=manifest["name"])
        row.checkbox = checkbox
        box.pack_start(checkbox, False, False, 0)
        label = checkbox.get_child()
        label.set_max_width_chars(40)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        checkbox.set_active(manifest["id"] in chosen)
        checkbox.set_tooltip_text(f'{manifest["name"]}\n{manifest["category"]} · {manifest["source"]["name"]}')
        # the source and coverage, visible: a tooltip is a mouse-only answer
        row.summary = Gtk.Label(label=calendar_summary(manifest, manifest["id"] in chosen), xalign=0)
        row.summary.set_line_wrap(True)
        row.summary.set_max_width_chars(60)
        box.pack_start(row.summary, False, False, 0)
        checkbox.connect("toggled", self._on_toggled, row)

    def _load_choices(self):
        try:
            found, errors = plugin_data.discover_plugins()
        except (OSError, ValueError) as error:
            found, errors = [], [str(error)]
        for error in errors:
            LOGGER.warning("Calendar import: %s", error)
        return found, errors

    def on_setting_changed(self, *_args):
        if self._destroyed:
            return
        for row in self.listbox.get_children():
            row.destroy()
        self.remove_button.set_sensitive(False)
        chosen = selected_ids(self.get_value())
        if self._enable_target in chosen:
            self._offer_enable(None)
        found, errors = self._load_choices()
        current = date.today().year
        available = [entry["manifest"] for entry in found
                     if entry["manifest"] is not None and plugin_data.available(entry["manifest"], current)]
        if self._enable_target not in {manifest["id"] for manifest in available}:
            self._offer_enable(None)
        for manifest in available:
            self._add_choice(manifest, chosen)
        self._show_unavailable(found, available, chosen)
        self.status.set_text(self._availability_message(available, errors))
        self.listbox.show_all()

    def _availability_message(self, available, errors):
        if errors:
            return _("Some imported calendars could not be loaded. Check Unavailable calendars to manage their files and selections.")
        if not available:
            return _("No imported calendars cover this year. Import a calendar to add choices, or manage files under Unavailable calendars.")
        return _("Calendars unavailable for this year are hidden.")

    def _bump_revision(self):
        revision = self.settings.get_value(REVISION_KEY)
        revision = revision if type(revision) is int and 0 <= revision < 2147483647 else 0
        self.settings.set_value(REVISION_KEY, revision + 1)

    def _on_refresh(self, *_args):
        if self._destroyed:
            return False
        self.on_setting_changed()
        if self._destroyed:
            return False
        saved = self._save(self._bump_revision)
        self._report_unsaved(saved)
        return saved

    def _import_is_current(self, dialog):
        return not self._destroyed and self._import_dialog is dialog

    def _configure_import(self, dialog):
        dialog.add_buttons(_("Cancel"), Gtk.ResponseType.CANCEL, _("Import"), Gtk.ResponseType.ACCEPT)
        if not self._import_is_current(dialog):
            return
        dialog.set_local_only(True)
        file_filter = Gtk.FileFilter()
        file_filter.set_name(_("JSON calendar files"))
        file_filter.add_pattern("*.json")
        if self._import_is_current(dialog):
            dialog.add_filter(file_filter)

    def _choose_import(self):
        if self._destroyed or self._import_dialog is not None:
            return None
        dialog = Gtk.FileChooserDialog(
            title=_("Import calendar"), transient_for=self.get_toplevel(),
            action=Gtk.FileChooserAction.OPEN, modal=True, destroy_with_parent=True,
        )
        self._import_dialog = dialog
        try:
            if not self._import_is_current(dialog):
                return None
            self._configure_import(dialog)
            if not self._import_is_current(dialog):
                return None
            response = dialog.run()
            if not self._import_is_current(dialog) or response != Gtk.ResponseType.ACCEPT:
                return None
            filename = dialog.get_filename()
            return filename if self._import_is_current(dialog) else None
        finally:
            if self._import_dialog is dialog:
                self._import_dialog = None
            dialog.destroy()

    def _on_import(self, *_args):
        if self._destroyed:
            return
        filename = self._choose_import()
        if filename is None or self._destroyed:
            return
        try:
            manifest = plugin_data.import_plugin(filename)
        except (OSError, ValueError, UnicodeError) as error:
            LOGGER.warning("Calendar import failed: %s", error)
            if not self._destroyed:
                self.status.set_text(import_failure_text(error))
            return
        if self._destroyed:
            return
        imported = _("Imported %s.") % manifest["name"]
        if not self._on_refresh():
            self._report_unsaved(False, f"{imported} {SETTINGS_NOT_SAVED}")
        elif not self._destroyed:
            self._report_import(manifest, imported)

    # What the import changed, said plainly: importing never enables a calendar
    # by itself, so an available one is offered an explicit Enable calendar.
    def _report_import(self, manifest, imported):
        if not plugin_data.available(manifest, date.today().year):
            self._offer_enable(None)
            self.status.set_text(imported + " " + _("It has no dates for this year (%s), so it is listed under "
                                                    "Unavailable calendars.") % coverage_text(manifest["coverage"]))
        elif manifest["id"] in selected_ids(self.get_value()):
            self._offer_enable(None)
            self.status.set_text(imported + " " + _("It is enabled."))
        else:
            self._offer_enable(manifest)
            self.status.set_text(imported + " " + _("It is available but not enabled."))

    def _on_remove(self, *_args):
        if self._destroyed:
            return
        row = self.listbox.get_selected_row()
        if row is None:
            return
        identifier, name = row.calendar_id, row.calendar_name
        if self._confirm_deletion(name, identifier + ".json"):
            self._remove_calendar(lambda: plugin_data.remove_plugin(identifier), identifier)

    def _confirm_deletion(self, name, filename):
        if self._destroyed or self._confirmation is not None:
            return False
        dialog = Gtk.MessageDialog(transient_for=self.get_toplevel(), modal=True,
                                   destroy_with_parent=True, message_type=Gtk.MessageType.QUESTION,
                                   text=_("Delete imported calendar “%s”?") % name)
        self._confirmation = dialog
        try:
            self._configure_deletion(dialog, filename)
            if self._destroyed:
                return False
            response = dialog.run()
            return not self._destroyed and response == Gtk.ResponseType.ACCEPT
        finally:
            self._confirmation = None
            dialog.destroy()

    def _configure_deletion(self, dialog, filename):
        dialog.add_buttons(_("Cancel"), Gtk.ResponseType.CANCEL,
                           _("Delete file"), Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        dialog.format_secondary_text(
            _("This deletes %s from Chronos and removes its selection. To hide events without deleting the file, cancel and turn off the calendar.")
            % repr(filename))
        if self._destroyed:
            return
        for label in dialog.get_message_area().get_children():
            if isinstance(label, Gtk.Label):
                label.set_line_wrap(True)
                label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                label.set_max_width_chars(60)

    def _remove_calendar(self, remove, identifier):
        if self._destroyed:
            return
        try:
            remove()
        except (OSError, ValueError, UnicodeError) as error:
            LOGGER.warning("Calendar removal failed: %s", error)
            if not self._destroyed:
                self.status.set_text(_("The calendar could not be removed. Refresh the choices and try again."))
            return
        # The file is gone and nothing below brings it back, so a settings write
        # that fails now is a completed deletion with unsaved settings, not a
        # failed removal. Refresh still runs: the list shows the files as they are.
        saved = self._forget_selection(identifier)
        if self._destroyed:
            return
        saved = self._on_refresh() and saved
        self._report_unsaved(saved, _("The calendar file was deleted, but the calendar settings could not be saved. Choose Refresh to try again."))
