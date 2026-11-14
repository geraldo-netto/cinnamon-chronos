#!/usr/bin/python3
# Chronos Calendar — a Cinnamon calendar applet.
# Copyright (C) Geraldo Netto <geraldonetto@gmail.com> and contributors.
# Derived from calendar@ccprog (Claus Colloseus) and
# calendar@simonwiles.net (Simon Wiles).
#
# SPDX-License-Identifier: GPL-2.0-or-later
# This program comes with ABSOLUTELY NO WARRANTY. See the LICENSE file beside
# this one, or <https://www.gnu.org/licenses/old-licenses/gpl-2.0.html>.

"""One transient native reference dialog, borrowing the editor's formatter."""

from gi.repository import GLib, Gtk, Pango

from chronos_format_reference import reference_rows, search_rows
from chronos_settings_i18n import _


class FormatHelp:
    def __init__(self, parent, title, render):
        self.dialog = None
        self.rows = reference_rows(render)
        try:
            self.dialog = Gtk.Dialog(title=title, transient_for=parent, modal=True, destroy_with_parent=True)
            self.dialog.set_default_size(760, 500)
            self.dialog.add_button(_("Close"), Gtk.ResponseType.CANCEL)
            self.dialog.add_button(_("Insert"), Gtk.ResponseType.OK)
            self.dialog.set_default_response(Gtk.ResponseType.OK)
            self._build()
        except Exception:
            self.close()
            raise

    def _build(self):
        content = self.dialog.get_content_area()
        content.set_spacing(10)
        content.set_border_width(12)
        self.search = Gtk.SearchEntry(max_length=256)
        self.search.set_placeholder_text(_("Search tokens or meanings"))
        self.search.get_accessible().set_name(_("Search formats"))
        content.pack_start(self.search, False, False, 0)
        self._add_table(content)
        self._add_notes(content)
        self.search.connect("search-changed", self._filter)
        self._filter()
        content.show_all()
        self.search.grab_focus()

    def _add_table(self, content):
        self.model = Gtk.ListStore(str, str, str, bool)
        self.tree = Gtk.TreeView(model=self.model)
        for index, title in enumerate((_("Token"), _("Meaning"), _("Example or availability"))):
            renderer = Gtk.CellRendererText(wrap_mode=Pango.WrapMode.WORD_CHAR, wrap_width=240)
            column = Gtk.TreeViewColumn(title, renderer, text=index, sensitive=3)
            self.tree.append_column(column)
        self.tree.get_selection().connect("changed", self._selection_changed)
        self.tree.get_accessible().set_name(_("Format tokens and current examples"))
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.add(self.tree)
        content.pack_start(scrolled, True, True, 0)

    def _add_notes(self, content):
        text = _("Examples use local time and your language. Each world clock uses its own timezone. "
                 "Modifiers precede the final letter, for example %-d. Padding, case, alternative digits "
                 "and era forms apply where supported. Numeric widths such as %2d are unavailable.")
        label = Gtk.Label(label=text, xalign=0)
        label.set_line_wrap(True)
        label.set_max_width_chars(80)
        content.pack_start(label, False, False, 0)
        version = "GLib %s.%s.%s · Cinnamon Desktop API 3.0" % (
            GLib.MAJOR_VERSION, GLib.MINOR_VERSION, GLib.MICRO_VERSION)
        content.pack_start(Gtk.Label(label=version, xalign=0), False, False, 0)

    def _filter(self, *_args):
        if self.dialog is None:
            return
        self.model.clear()
        for row in search_rows(self.rows, self.search.get_text()):
            self.model.append((row.token, row.meaning, row.example, row.available))
        self._selection_changed()

    def _selected(self):
        if self.dialog is None:
            return None
        model, selected = self.tree.get_selection().get_selected()
        if selected is None:
            return None
        row = model[selected]
        return row[0] if row[3] else None

    def _selection_changed(self, *_args):
        if self.dialog is not None:
            self.dialog.set_response_sensitive(Gtk.ResponseType.OK, self._selected() is not None)

    def run(self):
        while self.dialog is not None:
            response = self.dialog.run()
            if response != Gtk.ResponseType.OK:
                return None
            token = self._selected()
            if token is not None:
                return token
        return None

    def close(self):
        if self.dialog is not None:
            dialog = self.dialog
            self.dialog = None
            dialog.destroy()
