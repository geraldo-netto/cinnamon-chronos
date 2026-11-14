#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""Explicit-save, two-field format editor inside Cinnamon's settings shell."""

from gi.repository import GLib, Gtk
from xapp.SettingsWidgets import SettingsWidget

from chronos_format_draft import FIELDS, FormatDraft, format_entry_text
from chronos_format_native import FormatSettingsStore, NativeFormatRenderer, NativeSettingsFile
from chronos_format_reference import insert_token
from chronos_settings_format_help import FormatHelp
from chronos_settings_i18n import _
from chronos_settings_widgets_common import describe_widget, set_invalid


def wrapped_label(text, width=26):
    label = Gtk.Label(label=text, xalign=0, valign=Gtk.Align.START)
    label.set_line_wrap(True)
    label.set_max_width_chars(width)
    return label


class FormatEditor(SettingsWidget):
    def __init__(self, _info, key, settings):
        super().__init__()
        self.key, self.settings = key, settings
        self._closed, self._saving, self._loading = False, False, False
        self._tick_id = 0
        self._help = None
        self._focused_field = "panel"
        self._listener = self._external
        self.renderer = None
        self.connect("destroy", self._close)
        try:
            self.renderer = NativeFormatRenderer()
            self.store = FormatSettingsStore(settings, key, NativeSettingsFile(settings.filepath))
            self.draft = FormatDraft(settings.get_value(key), self.renderer.render, self.store.save)
            self._build()
            settings.listen(key, self._listener)
            self._tick_id = GLib.timeout_add_seconds(1, self._tick)
        except Exception:
            self.destroy()
            raise

    def _build(self):
        self.entries, self.previews, self.errors = {}, {}, {}
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        grid = Gtk.Grid(column_spacing=20, row_spacing=16, column_homogeneous=True, hexpand=True)
        for index, field in enumerate(FIELDS):
            self._add_field(grid, index, field)
        help_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True)
        help_box.pack_start(wrapped_label(_("Format help")), False, False, 0)
        help_box.pack_start(wrapped_label(_("%a  Short weekday\n%A  Full weekday\n%d  Day\n%b  Short month\n%B  Full month\n%Y  Year\n%H:%M  24-hour time\n%I:%M %p  12-hour time\n%%  Percent sign")), False, False, 0)
        help_button = Gtk.Button(label=_("All formats"))
        help_button.connect("clicked", self._open_help)
        help_box.pack_start(help_button, False, False, 0)
        grid.attach(help_box, 2, 0, 1, 2)
        content.pack_start(grid, False, False, 0)
        self._add_actions(content)
        self.content_widget = content
        self.pack_start(content, True, True, 0)
        self._refresh_view()

    def _add_field(self, grid, row, field):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
        title = _("Panel and world clocks") if field == "panel" else _("Tooltip")
        entry = Gtk.Entry(text=format_entry_text(self.draft.fields[field]), width_chars=22, max_length=256)
        entry.get_accessible().set_name(title)
        box.pack_start(wrapped_label(title), False, False, 0)
        box.pack_start(entry, False, False, 0)
        error = wrapped_label("")
        box.pack_start(error, False, False, 0)
        preview_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
        preview_box.pack_start(wrapped_label(_("Rendered as")), False, False, 0)
        preview = wrapped_label("")
        preview_box.pack_start(preview, False, False, 0)
        grid.attach(box, 0, row, 1, 1)
        grid.attach(preview_box, 1, row, 1, 1)
        self.entries[field], self.errors[field], self.previews[field] = entry, error, preview
        entry.connect("changed", self._edited, field)
        entry.connect("focus-in-event", self._focus_field, field)

    def _focus_field(self, _entry, _event, field):
        if not self._closed:
            self._focused_field = field
        return False

    def _help_target(self):
        entry = self.entries[self._focused_field]
        selected = entry.get_selection_bounds()
        if not selected:
            selected = (entry.get_position(), entry.get_position())
        return entry, entry.get_text(), selected

    def _open_help(self, _button):
        if self._closed or self._help is not None:
            return
        target = self._help_target()
        try:
            title = _("Format reference: %s") % self._focused_field_title()
            self._help = FormatHelp(self.get_toplevel(), title, self.renderer.render)
            if not self._closed:
                token = self._help.run()
                self._insert_help_token(target, token)
        except Exception as error:
            self._set_status(_("Could not insert a format token: %s") % str(error))
        finally:
            if self._help is not None:
                self._help.close()
                self._help = None
            self._restore_help_focus(target)

    def _focused_field_title(self):
        return _("Panel and world clocks") if self._focused_field == "panel" else _("Tooltip")

    def _insert_help_token(self, target, token):
        if self._closed or token is None:
            return
        entry, original, selected = target
        if entry.get_text() != original:
            raise ValueError(_("The format changed while help was open. Open help again."))
        result = insert_token(original, *selected, token)
        entry.set_text(result.text)
        if not self._closed:
            entry.set_position(result.position)

    def _restore_help_focus(self, target):
        if self._closed:
            return
        entry, original, selected = target
        position = entry.get_position()
        entry.grab_focus_without_selecting()
        if self._closed:
            return
        if entry.get_text() == original:
            entry.select_region(*selected)
        else:
            entry.set_position(position)

    def _add_actions(self, content):
        actions = Gtk.Box(spacing=8)
        self.save_button = Gtk.Button(label=_("Save formats"))
        self.save_button.connect("clicked", self._save)
        reload_button = Gtk.Button(label=_("Reload saved formats"))
        reload_button.connect("clicked", self._reload)
        self.refresh_button = Gtk.Button(label=_("Refresh applet"))
        self.refresh_button.set_no_show_all(True)
        self.refresh_button.connect("clicked", self._notify)
        for button in (self.save_button, reload_button, self.refresh_button):
            actions.pack_start(button, False, False, 0)
        self.status = wrapped_label("")
        content.pack_start(actions, False, False, 0)
        content.pack_start(self.status, False, False, 0)

    def _refresh_view(self):
        if self._closed:
            return
        for field in FIELDS:
            error = self.draft.errors[field]
            explanation = error
            if format_entry_text(self.draft.fields[field]) != self.draft.fields[field]:
                explanation += " " + _("The saved format cannot be shown in this field. Enter a replacement to save it.")
            if error and self.draft.preview[field]:
                explanation += " " + _("Showing the last valid preview.")
            self.errors[field].set_text(explanation)
            self.previews[field].set_text(self.draft.preview[field])
            set_invalid(self.entries[field], bool(error), explanation)
            describe_widget(self.entries[field], self.errors[field], explanation)
        self.save_button.set_sensitive(self.draft.can_save)
        self.refresh_button.set_visible(self.store.notification_pending)

    def _set_status(self, text):
        if not self._closed:
            self.status.set_text(text)

    def _edited(self, entry, field):
        if self._closed or self._loading:
            return
        self.draft.edit(field, entry.get_text())
        self._set_status(_("Unsaved changes") if self.draft.dirty else "")
        self._refresh_view()

    def _tick(self):
        if self._closed:
            self._tick_id = 0
            return False
        if self.get_mapped():
            self.draft.refresh()
            self._refresh_view()
        return True

    def _save(self, _button):
        if self._closed:
            return
        self._saving = True
        try:
            message = self.draft.save()
            self._set_status(message or _("Formats saved"))
        except Exception as error:
            self._set_status(_("Formats were not saved: %s") % str(error))
        finally:
            self._saving = False
            self._refresh_view()

    def _set_saved(self, value):
        self._loading = True
        try:
            self.draft.reset(value)
            for field in FIELDS:
                self.entries[field].set_text(format_entry_text(self.draft.fields[field]))
            self._refresh_view()
        finally:
            self._loading = False

    def _reload(self, _button):
        if self._closed:
            return
        try:
            self._set_saved(self.store.read())
            self._set_status(_("Saved formats loaded"))
        except Exception as error:
            self._set_status(_("Could not reload formats: %s") % str(error))

    def _external(self, _key, value):
        if self._closed or self._saving:
            return
        if self.draft.dirty:
            self._set_status(_("Saved formats changed. Reload saved formats to discard your draft."))
            return
        self._set_saved(value)
        self._set_status("")

    def _notify(self, _button):
        if not self._closed:
            self._set_status(self.store.notify() or _("Applet refreshed"))
            self._refresh_view()

    def _close(self, *_args):
        if self._closed:
            return
        self._closed = True
        if self._help is not None:
            self._help.close()
            self._help = None
        if self._tick_id:
            GLib.source_remove(self._tick_id)
            self._tick_id = 0
        listeners = self.settings.listeners.get(self.key, [])
        if self._listener in listeners:
            listeners.remove(self._listener)
        if self.renderer is not None:
            self.renderer.close()
