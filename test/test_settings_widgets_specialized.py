import shutil
import tempfile
import time
from unittest import mock

from helpers.settings_widgets_fixture import (
    APPLET_DIR, WEATHER_PATH, HOLIDAYS_PATH, WORLDCLOCKS_PATH, FIXED_LOCAL_TIMEZONE, BindObject, FakeSettings,
    FileStub, GLibError, GLibStub, PRIVATE_CACHE,
    Path, DialogSettings, json, load_gi_free_module, load_module,
    tearDownModule as teardown_fixture, unittest,
)


def tearDownModule():
    teardown_fixture()

class WeatherLocationCompletionTest(unittest.TestCase):
    """The weather location suggests cities, and suggests them from disk.

    The field used to be a bare entry: the user typed a name, saved, and learned
    from a warning marker on the panel — after a network round trip — that the
    geocoder had matched nothing. The suggestions come from the timezone database
    the world clocks already load, so no keystroke reaches the geocoder.
    """

    @classmethod
    def setUpClass(cls):
        cls.module = load_module(WEATHER_PATH, "settings_widgets_weather_completion")

    def entry(self, values=None):
        settings = FakeSettings(values or {"weather-location": ""})
        widget = self.module.WeatherLocationEntry(
            {"description": "Weather location", "tooltip": "a city"},
            "weather-location", settings)
        return widget, settings

    def marks_of(self, widget):
        entry = widget.bind_object
        return (entry.get_style_context().classes,
                entry.get_accessible().description)

    def test_t1221_cancelled_construction_releases_widget(self):
        failed = []

        def cancel(owner):
            failed.append(owner)
            owner.ensure_completion()
            raise KeyboardInterrupt()

        with mock.patch.object(self.module.WeatherLocationEntry, "connect_widget_handlers", cancel):
            with self.assertRaises(KeyboardInterrupt):
                self.entry()
        self.assertTrue(failed[0].destroyed)
        self.assertIsNone(failed[0].completion)
        self.assertEqual(failed[0].settings.listeners["weather-location"], [])

    def test_t1221_close_disposes_completion_when_commit_raises(self):
        widget, _settings = self.entry()
        widget.ensure_completion()
        completion = widget.completion
        with mock.patch.object(widget, "commit_edit", side_effect=RuntimeError("write failed")):
            with self.assertRaisesRegex(RuntimeError, "write failed"):
                widget.finish_edit_lifetime()
        self.assertTrue(widget._edit_closed)
        self.assertIsNone(widget.completion)
        self.assertIsNone(completion.model)

    def test_t1221_completion_detaches_and_disposes_on_close(self):
        widget, settings = self.entry()
        widget.ensure_completion()
        completion = widget.completion
        widget.destroy()
        widget.finish_edit_lifetime()
        self.assertIsNone(widget.completion)
        self.assertIsNone(completion.get_entry())
        self.assertIsNone(completion.model)
        self.assertEqual(completion.handlers, [])
        self.assertEqual(settings.listeners["weather-location"], [])

    def test_t1221_late_completion_return_is_disposed(self):
        widget, _settings = self.entry()
        attach = self.module.attach_city_completion
        returned = []

        def close_during_attach(*args, **kwargs):
            completion = attach(*args, **kwargs)
            returned.append(completion)
            widget.destroy()
            return completion

        with mock.patch.object(self.module, "attach_city_completion", close_during_attach):
            widget.ensure_completion()
        self.assertIsNone(widget.completion)
        self.assertIsNone(returned[0].get_entry())
        self.assertIsNone(returned[0].model)

    def test_t1169_weather_reason_is_visible_and_clears_with_correction(self):
        raw = "x" * (self.module.MAX_WEATHER_LOCATION_LENGTH + 1)
        widget, settings = self.entry({"weather-location": raw})
        self.assertTrue(widget.error_label.visible)
        self.assertEqual(widget.error_label.text, "This location is too long to save")
        self.assertTrue(widget.error_label.line_wrap)
        self.assertTrue(widget.error_label.no_show_all)
        self.assertEqual(settings.writes, [])
        widget.bind_object.set_text("Genoa")
        widget.on_entry_edited()
        self.assertFalse(widget.error_label.visible)
        self.assertEqual(widget.error_label.text, "")
        self.assertEqual(widget.bind_object.get_accessible().relationships, [])
        self.assertEqual(settings.get_value("weather-location"), raw)

    def test_t1208_weather_listener_detaches_and_late_callbacks_do_nothing(self):
        widget, settings = self.entry({"weather-location": "Genoa"})
        widget.destroy()
        self.assertEqual(settings.listeners["weather-location"], [])
        with mock.patch.object(widget.content_widget, "set_text") as write, \
                mock.patch.object(widget.error_label, "set_text") as error:
            widget.on_setting_changed()
            widget.on_entry_edited()
            widget.on_edit_end()
        write.assert_not_called()
        error.assert_not_called()
        self.assertEqual(settings.writes, [])

    def test_t1208_failed_weather_attachment_releases_listener_and_widget(self):
        failed = []

        def fail(owner):
            failed.append(owner)
            raise RuntimeError("attach failed")

        with mock.patch.object(self.module.WeatherLocationEntry, "connect_widget_handlers", fail):
            with self.assertRaisesRegex(RuntimeError, "attach failed"):
                self.entry()
        self.assertTrue(failed[0].destroyed)
        self.assertEqual(failed[0].settings.listeners["weather-location"], [])

    def test_t1208_closing_from_entry_change_stops_cursor_updates(self):
        for action in ("suggestion", "commit"):
            widget, settings = self.entry({"weather-location": "Lisbon"})
            original = widget.content_widget.set_text

            def close(text):
                original(text)
                widget.destroy()

            with mock.patch.object(widget.content_widget, "set_text", close), \
                    mock.patch.object(widget.content_widget, "set_position") as cursor:
                if action == "suggestion":
                    widget.on_suggestion_picked(None, [["Genoa"]], 0)
                else:
                    widget.commit(" Genoa ")
            cursor.assert_not_called()
            self.assertEqual(settings.get_value("weather-location"), "Genoa")
            widget.mark_refused("bad")

    def test_t1208_closing_from_error_notification_stops_display_updates(self):
        for handoff, later in (("set_text", "set_visible"), ("set_visible", "get_style_context")):
            widget, _settings = self.entry({"weather-location": "Lisbon"})
            with mock.patch.object(widget, "commit_edit"), \
                    mock.patch.object(widget.error_label, handoff, side_effect=lambda *_args: widget.destroy()), \
                    mock.patch.object(widget.error_label, later) as update:
                widget.mark_refused("W" * 500)
            update.assert_not_called()
            widget.mark_refused("bad")

    def test_weather_whitespace_matches_runtime_and_saved_location(self):
        cases = json.loads(
            (Path(__file__).parent / "fixtures" / "settings_whitespace_cases.json").read_text())
        for case in cases:
            with self.subTest(value=case["input"]):
                widget, settings = self.entry()
                widget.commit(case["input"])
                self.assertEqual(settings.values["weather-location"], case["weatherLocation"])
                self.assertEqual(widget.bind_object.get_text(), case["weatherLocation"])

    def test_a_stored_location_too_long_to_save_says_so(self):
        # T834: the entry caps typing, so the way in is a key written elsewhere.
        # normalize_weather_location turns it into "" and the field showed an
        # empty box for a key that is not empty, with nothing saying why.
        oversized = "x" * (self.module.MAX_WEATHER_LOCATION_LENGTH + 1)
        widget, _settings = self.entry({"weather-location": oversized})

        classes, description = self.marks_of(widget)
        self.assertEqual(widget.bind_object.get_text(), "")
        self.assertIn("error", classes)
        self.assertEqual(description, "This location is too long to save")

    def test_a_location_that_fits_leaves_no_mark(self):
        widget, _settings = self.entry({"weather-location": "Lisbon"})

        classes, description = self.marks_of(widget)
        self.assertNotIn("error", classes)
        self.assertEqual(description, "")

    def test_typing_a_valid_replacement_clears_an_external_refusal(self):
        oversized = "x" * (self.module.MAX_WEATHER_LOCATION_LENGTH + 1)
        widget, _settings = self.entry({"weather-location": oversized})

        widget.bind_object.set_text("Porto")
        widget.bind_object.emit_changed()

        classes, description = self.marks_of(widget)
        self.assertNotIn("error", classes)
        self.assertEqual(description, "")

    def test_external_refusal_survives_its_programmatic_text_change(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})
        entry = widget.bind_object
        set_text = entry.set_text

        def gtk_set_text(text):
            set_text(text)
            entry.emit_changed()

        entry.set_text = gtk_set_text
        settings.values["weather-location"] = (
            "x" * (self.module.MAX_WEATHER_LOCATION_LENGTH + 1)
        )

        widget.on_setting_changed()

        classes, description = self.marks_of(widget)
        self.assertEqual(entry.get_text(), "")
        self.assertIn("error", classes)
        self.assertEqual(description, "This location is too long to save")

    def test_committing_an_oversized_location_marks_and_saves_nothing(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})

        saved = widget.commit("y" * (self.module.MAX_WEATHER_LOCATION_LENGTH + 1))

        self.assertEqual(saved, "")
        self.assertEqual(settings.writes, [])
        self.assertIn("error", self.marks_of(widget)[0])
        # and typing something that fits takes the mark straight back off
        widget.commit("Porto")
        self.assertNotIn("error", self.marks_of(widget)[0])

    def test_a_refused_stored_location_survives_the_end_of_an_edit(self):
        # T1044: on_setting_changed blanks the field for a stored value past the
        # network bound and marks it refused. The blank is a projection of that
        # value, not an edit of it — but activate/focus-out/destroy all reach
        # on_commit, which committed the blank. Opening the settings page and
        # closing it again, without touching the field, wrote "" over the key
        # the widget had just finished explaining it could not show.
        oversized = "x" * (self.module.MAX_WEATHER_LOCATION_LENGTH + 1)
        widget, settings = self.entry({"weather-location": oversized})

        kept_open = widget.on_edit_end()

        self.assertFalse(kept_open, "the focus change carries on")
        self.assertEqual(settings.writes, [])
        self.assertEqual(settings.values["weather-location"], oversized)
        classes, description = self.marks_of(widget)
        self.assertIn("error", classes, "and the refusal is still on screen")
        self.assertEqual(description, "This location is too long to save")

    def test_a_replacement_still_clears_a_refused_stored_location(self):
        # the guard above is about the untouched blank only: a name the user
        # actually types still replaces the refused value
        oversized = "x" * (self.module.MAX_WEATHER_LOCATION_LENGTH + 1)
        widget, settings = self.entry({"weather-location": oversized})

        widget.content_widget.set_text("Porto")
        widget.on_edit_end()

        self.assertEqual(settings.values["weather-location"], "Porto")
        self.assertNotIn("error", self.marks_of(widget)[0])

    def test_an_empty_field_over_a_savable_value_still_clears_it(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})

        widget.content_widget.set_text("")
        widget.on_edit_end()

        self.assertEqual(settings.values["weather-location"], "")

    def test_whitespace_is_not_reported_as_too_long(self):
        # normalize_weather_location returns "" for both; only one is a refusal
        self.assertFalse(self.module.refuses_weather_location("   "))
        self.assertEqual(self.module.normalize_weather_location("   "), "")

    def test_city_names_are_cities_and_not_zones(self):
        resolver = self.module.common.TimezoneResolver(None, lambda: {
            "Europe/Lisbon", "America/Argentina/Buenos_Aires", "Etc/UTC", "UTC",
        })

        names = resolver.city_names()

        self.assertIn("Lisbon", names)
        # the region half of the world-clock label is noise on a geocoder field
        self.assertIn("Buenos Aires", names)
        for junk in ("UTC", "Etc/UTC", "Lisbon (Europe)"):
            self.assertNotIn(junk, names, "%s names no city" % junk)

    def test_city_names_are_sorted_case_insensitively(self):
        resolver = self.module.common.TimezoneResolver(None, lambda: {
            "Europe/Rome", "America/Anchorage", "Asia/Tokyo",
        })

        self.assertEqual(resolver.city_names(), ["Anchorage", "Rome", "Tokyo"])

    def test_the_entry_completes_on_a_typed_city(self):
        self.module.common._TIMEZONE_RESOLVER = None
        self.module._WEATHER_CITIES = None
        widget, _settings = self.entry()

        self.assertIsNone(widget.completion)
        self.assertIsNone(self.module.common._TIMEZONE_RESOLVER,
                          "building the settings page must not index every timezone")
        self.assertFalse(widget.ensure_completion())
        completion = widget.completion

        self.assertEqual(completion.text_column, 0)
        # two characters: one would pop the whole list on the first keystroke
        self.assertEqual(completion.minimum_key_length, 2)
        # the suggestion is the value, so completing it inline saves a keystroke
        self.assertTrue(completion.inline_completion)
        self.assertIs(widget.content_widget.completion, completion)
        self.assertEqual(widget.content_widget.placeholder,
                         self.module.local_city_name())
        self.assertFalse(widget.ensure_completion(), "a second focus does no work")

    def test_a_typed_fragment_matches_a_city_anywhere_in_the_name(self):
        model = self.module.city_completion_model(["Buenos Aires", "Rome"])
        match = self.module.common.plain_completion_match

        # substring, not prefix: people type the distinctive half of a name
        self.assertTrue(match(None, "aires", 0, model))
        self.assertTrue(match(None, "BUENOS", 0, model))
        self.assertFalse(match(None, "aires", 1, model))
        # an empty needle matches nothing rather than everything
        self.assertFalse(match(None, "", 0, model))

    def test_the_city_store_is_built_once_per_process(self):
        first = self.module.city_completion_model(["Rome"])
        again = self.module.city_completion_model(["Rome"])

        self.assertIs(again, first, "the store is built once for the whole process")

        other = self.module.city_completion_model(["Tokyo"])
        self.assertIsNot(other, first)

    def test_no_timezone_database_means_no_completion_and_a_usable_field(self):
        # the entry still takes any name the user types; the suggestions are a
        # shortcut, not a whitelist, so losing them must not lose the field
        self.assertIsNone(self.module.attach_city_completion(BindObject(), []))

    def test_the_cities_are_built_once_and_reused(self):
        self.module.common._TIMEZONE_RESOLVER = None
        self.module._WEATHER_CITIES = None

        cities = self.module.weather_cities()
        self.assertIs(self.module.weather_cities(), cities,
                      "the timezone database is read on the first field, not on every page")
        resolver = self.module.common.shared_timezone_resolver()
        # the clocks module is loaded against this test's exact common instance
        # — how the shim behaves in cinnamon-settings, where every feature
        # module imports the one cached chronos_settings_widgets_common
        clocks_module = load_module(
            WORLDCLOCKS_PATH, "settings_widgets_worldclocks_shared",
            preload={"chronos_settings_widgets_common": self.module.common})
        clocks = clocks_module.ClocksList({"value": []}, "worldclocks", DialogSettings())
        self.assertIs(clocks.timezone_resolver, resolver,
                      "weather and clocks must share one timezone index")

    def test_the_field_shows_the_saved_location(self):
        widget, _settings = self.entry({"weather-location": "Lisbon"})

        self.assertEqual(widget.content_widget.get_text(), "Lisbon")

    def test_the_field_and_runtime_share_one_location_limit(self):
        widget, _settings = self.entry({"weather-location": "Lisbon"})
        maximum = self.module.MAX_WEATHER_LOCATION_LENGTH
        runtime_source = (APPLET_DIR / "weatherFormat.js").read_text()

        self.assertEqual(widget.content_widget.max_length, maximum)
        self.assertRegex(
            runtime_source,
            r"var MAX_WEATHER_LOCATION_LENGTH = %d;" % maximum)

    def test_exact_and_over_limit_locations_are_distinguished_before_trimming(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})
        settings.writes.clear()
        maximum = self.module.MAX_WEATHER_LOCATION_LENGTH
        exact = "x" * maximum

        self.assertEqual(widget.commit(exact), exact)
        self.assertEqual(settings.values["weather-location"], exact)
        self.assertEqual(widget.commit("y" * (maximum + 1)), "")
        self.assertEqual(widget.commit(" " + exact), "",
                         "whitespace must not hide an over-limit raw value")
        self.assertEqual(settings.writes, [("weather-location", exact)])

    def test_the_location_limit_counts_unicode_characters(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})
        settings.writes.clear()
        maximum = self.module.MAX_WEATHER_LOCATION_LENGTH
        exact = "🎉" * maximum

        self.assertEqual(widget.commit(exact), exact)
        self.assertEqual(widget.commit(exact + "🎉"), "")
        self.assertEqual(settings.writes, [("weather-location", exact)])

    def test_an_over_limit_hand_edited_value_is_not_shown_in_the_widget(self):
        maximum = self.module.MAX_WEATHER_LOCATION_LENGTH
        hand_edited = "z" * (maximum + 1)
        widget, settings = self.entry({"weather-location": hand_edited})

        self.assertEqual(widget.content_widget.get_text(), "")
        self.assertEqual(settings.values["weather-location"], hand_edited,
                         "opening settings does not silently rewrite the file")
        self.assertEqual(settings.writes, [])

    def test_typing_writes_nothing_until_the_edit_is_finished(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})

        # every write of this key reaches the applet and geocodes what it finds
        # 750ms later. "Gen" is not a place, and Open-Meteo matching nothing sends
        # the fragment on to Nominatim, whose policy is one request a second.
        for fragment in ("G", "Ge", "Gen", "Geno", "Genoa"):
            widget.content_widget.set_text(fragment)
            widget.content_widget.emit_changed()

        self.assertEqual(settings.writes, [], "a half-typed name is not a location")

        # leaving the field ends the edit, and that is the one write
        widget.on_edit_end()
        self.assertEqual(settings.writes, [("weather-location", "Genoa")])

    def test_picking_a_suggestion_saves_it_at_once(self):
        widget, settings = self.entry({"weather-location": ""})
        settings.writes.clear()
        widget.ensure_completion()

        widget.completion.select(widget.completion.matches_index_for("Lisbon"))

        self.assertEqual(settings.values["weather-location"], "Lisbon")
        self.assertEqual(widget.content_widget.get_text(), "Lisbon")
        self.assertEqual(settings.writes, [("weather-location", "Lisbon")])

    def test_committing_the_same_location_writes_nothing(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})
        settings.writes.clear()

        # focus leaves the field and nothing was edited: a write here would
        # refetch the same place for nothing
        widget.on_edit_end()
        widget.content_widget.set_text("  Lisbon  ")
        widget.on_edit_end()

        self.assertEqual(settings.writes, [])
        self.assertEqual(widget.content_widget.get_text(), "Lisbon",
                         "the field shows the canonical value even without a write")

    def test_committing_a_new_location_trims_the_visible_and_saved_value(self):
        widget, settings = self.entry({"weather-location": "Porto"})
        settings.writes.clear()
        widget.content_widget.set_text("  Lisbon  ")

        saved = widget.commit(widget.content_widget.get_text())

        self.assertEqual(saved, "Lisbon")
        self.assertEqual(settings.values["weather-location"], "Lisbon")
        self.assertEqual(widget.content_widget.get_text(), "Lisbon")

    def test_clearing_the_location_is_saved_once(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})
        settings.writes.clear()

        self.assertEqual(widget.commit(None), "")
        self.assertEqual(settings.writes, [("weather-location", "")])

        self.assertEqual(widget.commit(None), "")
        self.assertEqual(settings.writes, [("weather-location", "")],
                         "an already-empty value is not written again")

    def test_closing_the_window_mid_edit_still_saves_the_name(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})
        settings.writes.clear()

        # the user types a name and closes the settings window with the cursor
        # still in the field: focus-out never fires, and the edit would be lost
        widget.content_widget.set_text("Genoa")
        widget.destroy()

        self.assertEqual(settings.values["weather-location"], "Genoa")
        self.assertEqual(settings.writes, [("weather-location", "Genoa")])
        self.assertEqual(widget.content_widget.get_text(), "")

    def test_a_location_changed_elsewhere_shows_up_in_the_field(self):
        widget, settings = self.entry({"weather-location": "Lisbon"})

        settings.set_value("weather-location", "Porto")

        self.assertEqual(widget.content_widget.get_text(), "Porto")


class CountryComboBoxTest(unittest.TestCase):
    """The holiday country can be typed into, and only a real country saves.

    ~100 countries in a dropdown with no type-ahead meant scrolling to Zimbabwe.
    """

    OPTIONS = {
        "None (disable holidays)": "none",
        "Brazil": "bra",
        "Portugal": "prt",
        "United Kingdom": "gbr",
    }

    @classmethod
    def setUpClass(cls):
        cls.module = load_module(HOLIDAYS_PATH, "settings_widgets_holidays_country")

    def combo(self, value="none"):
        settings = FakeSettings({"country": value})
        widget = self.module.CountryComboBox(
            {"description": "Country", "tooltip": "holidays", "options": self.OPTIONS},
            "country", settings)
        return widget, settings

    def row_of(self, widget, value):
        return widget.option_map[value]

    def test_the_off_switch_stays_at_the_top(self):
        # schema order, not alphabetical: sorting buries "None" among the C's
        self.assertEqual(
            self.module.country_options(self.OPTIONS)[0], ("none", "None (disable holidays)"))

    def test_the_current_country_is_the_row_that_opens_selected(self):
        widget, _settings = self.combo("bra")

        self.assertEqual(widget.value, "bra")
        self.assertEqual(widget.content_widget.get_active_iter(), self.row_of(widget, "bra"))
        self.assertEqual(widget.entry.get_property("text"), "Brazil")

    def test_picking_a_suggestion_saves_that_country(self):
        widget, settings = self.combo("none")

        widget.completion.select(self.row_of(widget, "prt"))

        self.assertEqual(settings.values["country"], "prt")
        self.assertEqual(widget.entry.get_property("text"), "Portugal")

    def test_typing_half_a_country_name_saves_nothing(self):
        widget, settings = self.combo("bra")

        # a holiday lookup fires on every write of this key: half a name is not
        # a choice, and must not reach the settings file
        widget.content_widget.type_text("Portu")

        self.assertEqual(settings.writes, [])
        self.assertEqual(widget.value, "bra")

    def test_text_that_names_no_country_is_put_back_when_focus_leaves(self):
        widget, settings = self.combo("bra")
        widget.content_widget.type_text("Atlantis")

        kept_open = widget.on_edit_end()

        # the field cannot sit there showing a country the applet is not using
        self.assertEqual(widget.entry.get_property("text"), "Brazil")
        self.assertFalse(kept_open, "the focus change carries on")
        self.assertEqual(settings.writes, [])

    def test_a_country_typed_in_full_is_accepted_when_focus_leaves(self):
        # T728: GtkComboBox's entry handler sets the active item to -1 on every
        # edit, so get_active_iter() is None while typing and on_combo_changed
        # returns early. restore_entry_text then rewrote the entry from
        # self.value, so typing "Brazil" over "Portugal" and pressing Tab
        # snapped back to Portugal and holidays kept coming from Portugal —
        # with no error text, no error style and no message anywhere.
        widget, settings = self.combo("prt")
        widget.content_widget.type_text("Brazil")

        kept_open = widget.on_edit_end()

        self.assertEqual(widget.value, "bra")
        self.assertEqual(settings.values["country"], "bra")
        self.assertEqual(widget.entry.get_property("text"), "Brazil")
        self.assertFalse(kept_open, "the focus change carries on")

    def marks_of(self, widget):
        entry = widget.entry
        return (entry.get_style_context().classes,
                entry.get_accessible().description)

    def test_t1169_country_reason_is_visible_and_has_one_accessible_relation(self):
        widget, settings = self.combo("prt")
        widget.content_widget.type_text("Atlantis")
        widget.on_edit_end()
        self.assertTrue(widget.error_label.visible)
        self.assertIn("Atlantis is not in the list", widget.error_label.text)
        self.assertTrue(widget.error_label.line_wrap)
        widget.mark_refused("Atlantis")
        self.assertEqual(len(widget.entry.get_accessible().relationships), 1)
        widget.entry.set_text("Brazil")
        widget.on_entry_edited()
        self.assertFalse(widget.error_label.visible)
        self.assertEqual(widget.entry.get_accessible().relationships, [])
        self.assertEqual(settings.writes, [])

    def test_t1209_refused_country_display_is_bounded_and_native_safe(self):
        widget, settings = self.combo("prt")
        for raw in ("W" * 10000, "bad\0\n\u202e\udcff", "界" * 1000, "🌙" * 1000):
            with self.subTest(raw=raw[:20]):
                widget.mark_refused(raw)
                text = widget.error_label.text
                self.assertLessEqual(len(text), 150)
                self.assertIn("is not in the list, so the holiday country is unchanged", text)
                self.assertNotIn("\0", text)
                self.assertNotIn("\n", text)
                self.assertNotIn("\u202e", text)
                text.encode("utf-8")
                self.assertEqual(widget.entry.get_accessible().description, text)
        self.assertEqual(settings.writes, [])

    def test_t1208_country_listener_detaches_without_removing_neighbors(self):
        widget, settings = self.combo("prt")
        neighbor = mock.Mock()
        settings.listen("country", neighbor)
        widget.destroy()
        self.assertEqual(settings.listeners["country"], [neighbor])
        with mock.patch.object(widget.content_widget, "set_active_iter") as select:
            widget.on_setting_changed()
            widget.on_combo_changed(widget.content_widget)
            widget.on_edit_end()
        select.assert_not_called()
        self.assertEqual(settings.get_value("country"), "prt")

    def test_t1208_failed_country_attachment_releases_listener_and_widget(self):
        failed = []

        def fail(owner):
            failed.append(owner)
            raise RuntimeError("attach failed")

        with mock.patch.object(self.module.CountryComboBox, "connect_widget_handlers", fail):
            with self.assertRaisesRegex(RuntimeError, "attach failed"):
                self.combo()
        self.assertTrue(failed[0].destroyed)
        self.assertEqual(failed[0].settings.listeners["country"], [])

    def test_a_refused_country_says_so_instead_of_silently_snapping_back(self):
        # T834: the restore is what makes a message necessary — afterwards the
        # field reads as if nothing had been typed. The world-clock dialog had
        # this affordance and these two fields did not, which is the whole of
        # what T798 left behind when it moved set_invalid into common.
        widget, settings = self.combo("prt")
        widget.content_widget.type_text("Atlantis")

        widget.on_edit_end()

        classes, description = self.marks_of(widget)
        self.assertIn("error", classes, "the field is marked, not just reverted")
        self.assertEqual(
            description,
            "Atlantis is not in the list, so the holiday country is unchanged",
            "and it names what was refused, which the entry no longer shows")
        self.assertEqual(widget.entry.get_property("text"), "Portugal")
        self.assertEqual(settings.writes, [])

    # T1018: set_active_iter(None) blanks the entry and on_combo_changed
    # early-returns, so the dialog sat there showing no country at all while the
    # applet kept querying the stored one — the state the class docstring says
    # cannot happen.
    def test_an_unknown_stored_country_heals_to_the_schema_default(self):
        settings = FakeSettings({"country": "atl"})
        widget = self.module.CountryComboBox(
            {"description": "Country", "tooltip": "holidays",
             "options": self.OPTIONS, "default": "none"},
            "country", settings)

        self.assertEqual(widget.value, "none")
        self.assertEqual(settings.values["country"], "none")
        self.assertEqual(widget.entry.get_property("text"), "None (disable holidays)")
        self.assertNotIn("error", self.marks_of(widget)[0])

    def test_an_unknown_stored_country_with_no_default_is_announced(self):
        settings = FakeSettings({"country": "atl"})
        widget = self.module.CountryComboBox(
            {"description": "Country", "tooltip": "holidays", "options": self.OPTIONS},
            "country", settings)

        # nothing to heal to, so the blank field at least says what it holds
        self.assertEqual(settings.writes, [])
        classes, description = self.marks_of(widget)
        self.assertIn("error", classes)
        self.assertEqual(
            description, "atl is not in the list, so the holiday country is unchanged")

    def test_malformed_country_values_recover_on_load_and_external_updates(self):
        for default in ("none", ""):
            for value in ([], {}, ["bra"], {"country": "bra"}, None, False, 42, 1.5):
                with self.subTest(default=default, value=value):
                    settings = FakeSettings({"country": value})
                    widget = self.module.CountryComboBox(
                        {"options": self.OPTIONS, "default": default}, "country", settings)
                    self.assertEqual(settings.values["country"], default)
                    self.assertEqual(widget.value, default)
                    self.assertEqual(widget.content_widget.get_active_iter(), widget.option_map.get(default))
                    settings.set_value("country", "bra")
                    settings.set_value("country", value)
                    self.assertEqual(settings.values["country"], default)
                    self.assertEqual(widget.value, default)
                    self.assertEqual(widget.content_widget.get_active_iter(), widget.option_map.get(default))
                    self.assertNotIn("error", self.marks_of(widget)[0])

    def test_an_empty_field_is_unfinished_and_not_wrong(self):
        widget, _settings = self.combo("prt")
        widget.content_widget.type_text("   ")

        widget.on_edit_end()

        classes, description = self.marks_of(widget)
        self.assertNotIn("error", classes)
        self.assertEqual(description, "")

    def test_a_stored_refusal_is_not_cleared_by_an_edit_that_never_happened(self):
        # T1045: on_setting_changed states that for a stored code with nothing to
        # heal to "no row goes active, so on_combo_changed early-returns and this
        # mark stays up". It did not: activate/focus-out/destroy reach
        # restore_entry_text, which found nothing typed, set the entry to "" and
        # ended with mark_refused("") — clearing the mark and leaving an
        # unexplained blank combo for a key the applet is still querying.
        settings = FakeSettings({"country": "atl"})
        widget = self.module.CountryComboBox(
            {"description": "Country", "tooltip": "holidays", "options": self.OPTIONS},
            "country", settings)
        self.assertIn("error", self.marks_of(widget)[0], "the mark starts up")

        widget.on_edit_end()

        classes, description = self.marks_of(widget)
        self.assertIn("error", classes)
        self.assertEqual(
            description, "atl is not in the list, so the holiday country is unchanged")
        self.assertEqual(settings.writes, [])

    def test_the_mark_comes_off_when_the_user_answers_it(self):
        widget, _settings = self.combo("prt")
        widget.content_widget.type_text("Atlantis")
        widget.on_edit_end()
        self.assertIn("error", self.marks_of(widget)[0])

        # the message named text that is gone the moment editing resumes
        widget.entry.emit_changed()

        classes, description = self.marks_of(widget)
        self.assertNotIn("error", classes)
        self.assertEqual(description, "")

    def test_picking_the_country_already_in_use_still_clears_the_mark(self):
        # on_combo_changed returns early when the value is unchanged; clearing
        # after that early return would leave the mark on for good
        widget, _settings = self.combo("prt")
        widget.content_widget.type_text("Atlantis")
        widget.on_edit_end()

        widget.completion.select(self.row_of(widget, "prt"))

        self.assertNotIn("error", self.marks_of(widget)[0])

    def test_closing_the_window_mid_edit_still_saves_the_country(self):
        widget, settings = self.combo("prt")
        widget.content_widget.type_text("Brazil")

        widget.destroy()

        self.assertEqual(settings.values["country"], "bra")
        self.assertEqual(settings.writes, [("country", "bra")])
        self.assertEqual(widget.entry.get_text(), "")

    def test_pressing_enter_saves_the_country_without_leaving_the_field(self):
        widget, settings = self.combo("prt")
        widget.content_widget.type_text("Brazil")

        handlers = dict(widget.entry.handlers)
        self.assertIn("activate", handlers, "Enter ends an edit too")
        self.assertFalse(handlers["activate"](widget.entry),
                         "the activation carries on as it would have")

        self.assertEqual(settings.values["country"], "bra")

    def test_a_typed_country_is_matched_the_way_the_completion_matches(self):
        # the completion folds case and underscores, so focus-out must not be
        # stricter than the popup the user was just choosing from
        widget, settings = self.combo("prt")
        widget.content_widget.type_text("  united kingdom  ")

        widget.on_edit_end()

        self.assertEqual(settings.values["country"], "gbr")
        self.assertEqual(widget.entry.get_property("text"), "United Kingdom")

    def test_the_off_switch_can_be_typed_too(self):
        widget, settings = self.combo("bra")
        widget.content_widget.type_text("None (disable holidays)")

        widget.on_edit_end()

        self.assertEqual(settings.values["country"], "none")

    def test_a_country_the_schema_does_not_list_selects_nothing(self):
        # a settings file written by an older version, or by hand
        widget, _settings = self.combo("atlantis")

        self.assertIsNone(widget.content_widget.get_active_iter())
        widget.restore_entry_text()
        self.assertEqual(widget.entry.get_property("text"), "",
                         "an unknown country names no row, so the field is empty")

    def test_choosing_the_country_that_is_already_set_writes_nothing(self):
        widget, settings = self.combo("bra")

        widget.completion.select(self.row_of(widget, "bra"))

        self.assertEqual(settings.writes, [],
                         "re-picking the same country must not fire a holiday lookup")

    def test_a_country_changed_elsewhere_moves_the_widget(self):
        widget, settings = self.combo("none")

        # another page, or the applet itself, writes the key
        settings.values["country"] = "gbr"
        widget.on_setting_changed()

        self.assertEqual(widget.entry.get_property("text"), "United Kingdom")

    def test_the_completion_matches_any_part_of_a_country_name(self):
        widget, _settings = self.combo()
        match, model = widget.completion.match_func

        self.assertTrue(match(widget.completion, "kingdom", self.row_of(widget, "gbr"), model))
        self.assertTrue(match(widget.completion, "BRA", self.row_of(widget, "bra"), model))
        self.assertFalse(match(widget.completion, "kingdom", self.row_of(widget, "bra"), model))
        # one character is enough here: the list is short and the names are long
        self.assertEqual(widget.completion.minimum_key_length, 1)


class WeatherLocationSuggestionTest(unittest.TestCase):
    """A timezone city is only a suggestion until the user commits a location."""

    @classmethod
    def setUpClass(cls):
        cls.module = load_module(WEATHER_PATH, "settings_widgets_weather_suggestion")

    def entry(self, saved="", local_zone="Europe/Rome"):
        def fixed_zone():
            return local_zone
        # local_city_name and TimezoneResolver live in the gi-free sibling and
        # read its copy of local_timezone_name; reach it through the imported
        # function's globals so the suggestion sees this zone, not the machine's own
        self.module.local_city_name.__globals__["local_timezone_name"] = fixed_zone
        settings = FakeSettings({"weather-location": saved})
        widget = self.module.WeatherLocationEntry(
            {"description": "Weather location"}, "weather-location", settings)
        return widget, settings

    def test_the_city_comes_out_of_the_timezone(self):
        city = self.module.local_city_name

        self.assertEqual(city("Europe/Rome"), "Rome")
        self.assertEqual(city("America/Argentina/Buenos_Aires"), "Buenos Aires")
        # a zone that names no place: UTC, an offset-only zone, the Etc/ block,
        # and a /etc/localtime that is not a zoneinfo symlink at all
        for nowhere in ("UTC", "+02", "Etc/UTC", ""):
            self.assertEqual(city(nowhere), "", "%r names no city" % (nowhere,))

        # no argument at all reads the machine's own zone, which is the whole point
        self.assertEqual(city(), "Rome")

    def test_local_city_name_uses_the_shared_timezone_extraction_cases(self):
        # Named identifiers share extraction cases with runtime weather queries.
        # The runtime additionally resolves symbolic local through native GLib;
        # this Python helper receives an already-resolved identifier instead.
        fixture = json.loads(
            (Path(__file__).parent / "fixtures" / "timezone_city_cases.json").read_text())
        city = self.module.local_city_name
        for case in fixture["cases"]:
            self.assertEqual(city(case["timezone"]), case["city"],
                             "%r must be %r" % (case["timezone"], case["city"]))

    def test_t1222_reentrant_saved_change_supersedes_empty_refresh(self):
        for target, method in (("location_status", "set_text"),
                               ("content_widget", "set_placeholder_text")):
            widget, settings = self.entry()
            field = getattr(widget, target)
            original = getattr(field, method)
            changed = []

            def replace(value):
                original(value)
                if not changed:
                    changed.append(True)
                    settings.set_value("weather-location", "Genoa")
                    widget.on_setting_changed()

            with mock.patch.object(field, method, replace):
                widget.suggest_from_timezone()
            self.assertEqual(widget.location_status.text, "Saved location: Genoa")
            self.assertFalse(widget.use_suggested_button.get_visible())
            self.assertEqual(widget.content_widget.placeholder, self.module.WEATHER_LOCATION_HINT)

    def test_t1273_closing_an_untouched_unnormalized_location_writes_nothing(self):
        widget, settings = self.entry(saved="  Lisbon  ")
        self.assertEqual(widget.content_widget.get_text(), "Lisbon")
        widget.commit_edit()
        widget.finish_edit_lifetime()
        self.assertEqual(settings.writes, [], "T1273: an untouched value causes no write and no refetch")
        edited, settings = self.entry(saved="  Lisbon  ")
        edited.content_widget.set_text("Porto")
        edited.commit_edit()
        self.assertEqual(settings.writes, [("weather-location", "Porto")], "a real edit still saves")

    def test_t1178_accepts_displayed_suggestion_exactly_once(self):
        widget, settings = self.entry()
        self.assertEqual(widget.location_status.text, "Suggested city: Rome")
        self.assertTrue(widget.use_suggested_button.get_visible())
        with mock.patch.object(self.module, "local_city_name", return_value="Lisbon"):
            widget.use_suggested_button.click()
            widget.use_suggested_button.click()
        self.assertEqual(settings.writes, [("weather-location", "Rome")])
        self.assertEqual(widget.location_status.text, "Saved location: Rome")
        self.assertFalse(widget.use_suggested_button.get_visible())
        self.assertTrue(widget.content_widget.focused)

    def test_t1178_saved_and_draft_locations_protect_user_choice(self):
        widget, settings = self.entry(saved="Genoa")
        self.assertEqual(widget.location_status.text, "Saved location: Genoa")
        widget.use_suggested_button.click()
        self.assertEqual(settings.writes, [])
        settings.set_value("weather-location", "")
        widget.on_setting_changed()
        widget.content_widget.set_text("Foxborough")
        widget.on_entry_edited()
        self.assertEqual(widget.location_status.text, "Not saved yet")
        self.assertFalse(widget.use_suggested_button.get_visible())
        widget.use_suggested_button.click()
        self.assertEqual(settings.get_value("weather-location"), "")
        widget.commit_edit()
        self.assertEqual(widget.location_status.text, "Saved location: Foxborough")

    def test_t1178_external_setting_updates_status(self):
        widget, settings = self.entry()
        settings.set_value("weather-location", "Graz")
        widget.on_setting_changed()
        self.assertEqual(widget.location_status.text, "Saved location: Graz")
        self.assertFalse(widget.use_suggested_button.get_visible())
        settings.set_value("weather-location", "x" * 257)
        widget.on_setting_changed()
        self.assertEqual(widget.location_status.text, "")
        self.assertFalse(widget.use_suggested_button.get_visible())

    def test_t1178_no_city_and_closed_callbacks_do_not_save(self):
        widget, settings = self.entry(local_zone="UTC")
        self.assertEqual(widget.location_status.text, "No saved location")
        self.assertFalse(widget.use_suggested_button.get_visible())
        widget.use_suggested_button.click()
        widget.destroy()
        with mock.patch.object(widget.location_status, "set_text") as update:
            widget.use_suggested_button.click()
            self.assertEqual(widget.suggest_from_timezone(), "")
        update.assert_not_called()
        self.assertEqual(settings.writes, [])

    def test_t1178_close_from_status_notification_stops_later_updates(self):
        widget, _settings = self.entry()
        with mock.patch.object(widget.location_status, "set_text", side_effect=lambda *_: widget.destroy()), \
                mock.patch.object(widget.content_widget, "set_placeholder_text") as placeholder:
            widget.suggest_from_timezone()
        placeholder.assert_not_called()

    def test_t1178_close_from_placeholder_stops_button_update(self):
        widget, _settings = self.entry()
        with mock.patch.object(widget.content_widget, "set_placeholder_text", side_effect=lambda *_: widget.destroy()), \
                mock.patch.object(widget.use_suggested_button, "set_visible") as visible:
            widget.suggest_from_timezone()
        visible.assert_not_called()

    def test_t1178_close_from_acceptance_does_not_focus_dead_entry(self):
        widget, _settings = self.entry()
        with mock.patch.object(widget, "commit", side_effect=lambda *_: widget.destroy()), \
                mock.patch.object(widget.content_widget, "grab_focus") as focus:
            widget.use_suggested_button.click()
        focus.assert_not_called()

    def test_an_empty_field_keeps_the_timezone_city_as_a_placeholder(self):
        widget, settings = self.entry(saved="")

        self.assertEqual(settings.values["weather-location"], "")
        self.assertEqual(settings.writes, [])
        self.assertEqual(widget.content_widget.get_text(), "")
        self.assertEqual(widget.content_widget.placeholder, "Rome")

    def test_open_focus_and_close_do_not_commit_an_untouched_suggestion(self):
        for signal in ("activate", "focus-out-event", "destroy"):
            widget, settings = self.entry(saved="")
            if signal == "destroy":
                widget.destroy()
            else:
                callback = dict(widget.content_widget.handlers)[signal]
                callback(widget.content_widget)
            self.assertEqual(settings.values["weather-location"], "", signal)
            self.assertEqual(settings.writes, [], signal)

    def test_an_explicit_edit_commits_the_suggested_city(self):
        widget, settings = self.entry(saved="")
        widget.content_widget.set_text("Rome")
        widget.on_edit_end()
        self.assertEqual(settings.values["weather-location"], "Rome")
        self.assertEqual(settings.writes, [("weather-location", "Rome")])

    def test_clearing_and_reopening_preserves_an_empty_location(self):
        widget, settings = self.entry(saved="Genoa")
        widget.content_widget.set_text("")
        widget.on_edit_end()
        reopened = self.module.WeatherLocationEntry(
            {"description": "Weather location"}, "weather-location", settings)
        self.assertEqual(settings.values["weather-location"], "")
        self.assertEqual(settings.writes, [("weather-location", "")])
        self.assertEqual(reopened.content_widget.placeholder, "Rome")

    def test_a_location_the_user_chose_is_never_overwritten(self):
        widget, settings = self.entry(saved="Genoa")

        self.assertEqual(settings.values["weather-location"], "Genoa")
        self.assertEqual(settings.writes, [], "nothing was written over it")
        self.assertEqual(widget.suggest_from_timezone(), "")

    def test_a_machine_whose_timezone_names_no_city_is_left_alone(self):
        _widget, settings = self.entry(saved="", local_zone="UTC")

        # the panel already says "Set a weather location"; guessing is worse
        self.assertEqual(settings.values["weather-location"], "")
        self.assertEqual(settings.writes, [])


class WeatherLocationRuntimeStatusTest(unittest.TestCase):
    """T1178: the Weather page shows what the runtime resolved, for the saved query only."""

    @classmethod
    def setUpClass(cls):
        cls.module = load_module(WEATHER_PATH, "settings_widgets_weather_status")

    def setUp(self):
        self.path = PRIVATE_CACHE / "chronos@geraldo-netto" / "weather-location-status-1.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.addCleanup(self.path.unlink, missing_ok=True)
        FileStub.monitors.clear()

    def publish(self, query="Genoa", place=None, error="", fresh_minutes=5, **overrides):
        record = {"version": 1, "query": query, "place": place, "error": error,
                  "freshAt": None if fresh_minutes is None else time.time() * 1000 - fresh_minutes * 60000}
        record.update(overrides)
        self.path.write_text(json.dumps(record), encoding="utf-8")

    def entry(self, saved="Genoa", instance="1", filepath=None):
        settings = FakeSettings({"weather-location": saved})
        settings.filepath = filepath if filepath is not None else \
            f"/home/user/.config/cinnamon/spices/chronos@geraldo-netto/{instance}.json"
        widget = self.module.WeatherLocationEntry(
            {"description": "Weather location"}, "weather-location", settings)
        self.addCleanup(widget.finish_edit_lifetime)
        return widget, settings

    def test_t1178_resolved_place_freshness_and_timezone_for_the_saved_query(self):
        self.publish(place={"name": "Genoa, Liguria, Italy", "timezone": "Europe/Rome"})
        widget, _settings = self.entry()
        self.assertEqual(widget.location_status.text,
                         "Resolved location: Genoa, Liguria, Italy · Europe/Rome · Updated 5 min ago")

    def test_t1178_stale_answer_for_another_query_is_not_shown(self):
        self.publish(query="Rome", place={"name": "Rome, Lazio, Italy", "timezone": "Europe/Rome"})
        widget, _settings = self.entry()
        self.assertEqual(widget.location_status.text, "Saved location: Genoa",
                         "T1178: saved search text is never presented as a resolved place")

    def test_t1178_failed_resolution_and_retained_reading_say_so(self):
        self.publish(error="Location not found", fresh_minutes=None)
        widget, _settings = self.entry()
        self.assertEqual(widget.location_status.text, "Saved location: Genoa · Location not found")
        self.publish(place={"name": "Genoa, Liguria, Italy", "timezone": ""},
                     error="Weather service unavailable", fresh_minutes=120)
        FileStub.monitors[-1].emit_changed()
        self.assertEqual(widget.location_status.text,
                         "Resolved location: Genoa, Liguria, Italy · Updated 2 h ago · Weather service unavailable")
        self.publish(place=None, error="something unexpected", fresh_minutes=None)
        FileStub.monitors[-1].emit_changed()
        self.assertEqual(widget.location_status.text, "Saved location: Genoa · Weather service unavailable")

    def test_t1178_a_new_runtime_answer_updates_the_open_page(self):
        widget, settings = self.entry()
        self.assertEqual(widget.location_status.text, "Saved location: Genoa")
        self.publish(place={"name": "Genoa, Liguria, Italy", "timezone": "Europe/Rome"}, fresh_minutes=0)
        FileStub.monitors[-1].emit_changed()
        self.assertEqual(widget.location_status.text,
                         "Resolved location: Genoa, Liguria, Italy · Europe/Rome · Updated just now")
        settings.set_value("weather-location", "Lisbon")
        widget.on_setting_changed()
        self.assertEqual(widget.location_status.text, "Saved location: Lisbon",
                         "T1178: the old answer is stale the moment another query is saved")
        self.assertEqual(settings.writes, [("weather-location", "Lisbon")],
                         "T1178: reading the status saves nothing of its own")

    def test_t1314_the_shown_age_advances_while_the_page_is_open(self):
        GLibStub.timeouts.clear()
        GLibStub.removed.clear()
        self.publish(place={"name": "Genoa, Liguria, Italy", "timezone": "Europe/Rome"}, fresh_minutes=0)
        widget, _settings = self.entry()
        self.assertTrue(widget.location_status.text.endswith("Updated just now"))
        seconds, tick, _args = GLibStub.timeouts[-1]
        self.assertEqual(seconds, 60)
        later = time.time() + 5 * 60
        with mock.patch.object(self.module.time, "time", return_value=later):
            self.assertTrue(tick())
        self.assertTrue(widget.location_status.text.endswith("Updated 5 min ago"),
                        "the applet rewrites the file only when its record changes")
        widget.finish_edit_lifetime()
        self.assertIn(len(GLibStub.timeouts), GLibStub.removed, "closing the page removes the tick")
        self.assertFalse(tick(), "a tick already queued ends itself")

    def test_t1178_teardown_stops_status_notifications(self):
        widget, _settings = self.entry()
        monitor = FileStub.monitors[-1]
        widget.finish_edit_lifetime()
        self.assertTrue(monitor.cancelled)
        self.assertEqual(monitor.handlers, {})
        self.assertIsNone(widget._location_status)
        self.publish(place={"name": "Genoa, Liguria, Italy", "timezone": "Europe/Rome"})
        monitor.emit_changed()
        self.assertEqual(widget.location_status.text, "Saved location: Genoa")

    def test_t1178_failed_construction_closes_the_status_monitor(self):
        with mock.patch.object(self.module.WeatherLocationEntry, "attach", side_effect=RuntimeError("attach failed")):
            with self.assertRaisesRegex(RuntimeError, "attach failed"):
                self.entry()
        self.assertTrue(FileStub.monitors[-1].cancelled)

    def test_t1178_malformed_status_files_are_ignored(self):
        for raw in (b"{", b"[]", b"\xff", b"x" * 5000,
                    json.dumps({"version": 2, "query": "Genoa"}).encode(),
                    json.dumps({"version": 1, "query": "Gen\u0000oa"}).encode(),
                    json.dumps({"version": 1, "query": "Genoa", "place": "Genoa"}).encode(),
                    json.dumps({"version": 1, "query": "Genoa", "freshAt": "soon",
                                "place": {"name": 42}}).encode()):
            with self.subTest(raw=raw[:40]):
                self.path.write_bytes(raw)
                widget, _settings = self.entry()
                self.assertEqual(widget.location_status.text, "Saved location: Genoa")

    def test_t1260_each_instance_reads_only_its_own_status(self):
        self.publish(place={"name": "Genoa, Liguria, Italy", "timezone": "Europe/Rome"})
        other = self.path.with_name("weather-location-status-2.json")
        self.addCleanup(other.unlink, missing_ok=True)
        other.write_text(json.dumps({"version": 1, "query": "Genoa", "error": "Location not found"}))
        first, _settings = self.entry(instance="1")
        second, _settings = self.entry(instance="2")
        self.assertTrue(first.location_status.text.startswith("Resolved location: Genoa, Liguria, Italy"))
        self.assertEqual(second.location_status.text, "Saved location: Genoa · Location not found",
                         "T1260: another instance's answer is not this page's")

    def test_t1260_an_unsafe_or_missing_instance_reads_and_watches_nothing(self):
        self.publish(place={"name": "Genoa, Liguria, Italy", "timezone": "Europe/Rome"})
        spices = "/home/user/.config/cinnamon/spices/chronos@geraldo-netto/"
        for filepath in ("", spices, spices + "a b.json", spices + "a" * 65 + ".json", spices + "1.json.bak.json"):
            with self.subTest(filepath=filepath):
                FileStub.monitors.clear()
                widget, _settings = self.entry(filepath=filepath)
                self.assertEqual(widget.location_status.text, "Saved location: Genoa")
                self.assertEqual(FileStub.monitors, [])
        settings = FakeSettings({"weather-location": "Genoa"})
        self.assertIsNone(self.module.weather_status.settings_instance(settings))

    def test_t1332_status_text_loses_bidi_overrides_and_line_controls(self):
        raw = json.dumps({"version": 1, "query": "Genova", "error": "",
                          "place": {"name": "Genova\u0085\u202eailatI", "timezone": "Europe/Rome"}}).encode()
        status = self.module.weather_status.parse_location_status(raw)
        self.assertEqual(status["place"], "Genova ailatI")

    def test_t1333_a_fifo_or_symlink_status_file_is_not_followed(self):
        import os
        target = self.path.with_name("elsewhere.json")
        self.addCleanup(target.unlink, missing_ok=True)
        target.write_text(json.dumps({"version": 1, "query": "Genoa", "error": "",
                                      "place": {"name": "Spoofed", "timezone": ""}}))
        self.path.unlink(missing_ok=True)
        os.symlink(target, self.path)
        source = self.module.weather_status.LocationStatusFile(self.path)
        self.assertIsNone(source.read(), "a symlink is not followed")
        self.path.unlink()
        os.mkfifo(self.path)
        started = time.monotonic()
        self.assertIsNone(source.read(), "a FIFO is refused, not waited on")
        self.assertLess(time.monotonic() - started, 1)

    def test_t1178_age_wording_matches_the_popup(self):
        age = self.module.weather_age_text
        self.assertEqual(age(None, 1000), "")
        self.assertEqual(age(2000, 1000), "", "a future fetch time is not fabricated into an age")
        self.assertEqual(age(0, 86400000), "Updated 1 day ago")
        self.assertEqual(age(0, 3 * 86400000), "Updated 3 days ago")


class WeatherLocationStatusFileTest(unittest.TestCase):
    """T1178: the status file adapter refuses what it cannot trust and stops when closed."""

    @classmethod
    def setUpClass(cls):
        cls.module = load_module(WEATHER_PATH, "settings_widgets_weather_status_file").weather_status

    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="chronos-status-"))
        self.addCleanup(shutil.rmtree, self.directory)
        self.path = self.directory / "status.json"
        FileStub.monitors.clear()

    def test_t1178_missing_oversized_and_valid_files(self):
        source = self.module.LocationStatusFile(self.path)
        self.assertIsNone(source.read())
        self.path.write_bytes(b" " * (self.module.MAX_STATUS_BYTES + 1))
        self.assertIsNone(source.read())
        self.path.write_text(json.dumps({"version": 1, "query": " Genoa ", "place": None,
                                         "error": "x" * 300, "freshAt": float("inf")}))
        self.assertEqual(source.read(), {"query": "Genoa", "place": "", "timezone": "",
                                         "error": "", "fresh_at": None})

    def test_t1178_watch_notifies_until_closed(self):
        source = self.module.LocationStatusFile(self.path)
        calls = []
        self.assertTrue(source.watch(lambda: calls.append("changed")))
        monitor = FileStub.monitors[-1]
        self.assertEqual(monitor.path, str(self.path))
        monitor.emit_changed()
        source.close()
        source._changed()
        source.close()
        self.assertEqual(calls, ["changed"])
        self.assertTrue(monitor.cancelled)

    def test_t1178_unmonitorable_file_still_reads(self):
        source = self.module.LocationStatusFile(self.path)
        with mock.patch.object(FileStub, "monitor_file", side_effect=GLibError("no monitor")):
            self.assertFalse(source.watch(lambda: None))
        self.path.write_text(json.dumps({"version": 1, "query": "Genoa"}))
        self.assertEqual(source.read()["query"], "Genoa")
        source.close()

    def test_t1178_default_path_is_the_applet_cache(self):
        self.assertEqual(self.module.status_path("7"),
                         PRIVATE_CACHE / "chronos@geraldo-netto" / "weather-location-status-7.json")


class TimezoneDataStandsAloneTest(unittest.TestCase):
    """chronos_timezone_data.py is the gi-free half of the feature — no Gtk/Atk/GLib and
    no widgets. It has to import and answer with none of them present, which is
    the whole reason the split exists: the timezone logic can be exercised
    without a settings-dialog environment.
    """

    def load_gi_free(self):
        # deliberately no install_stubs(): chronos_timezone_data reaches for nothing in
        # gi.repository, so it execs against the bare standard library. A future
        # edit that imports gi here would make this raise instead.
        return load_gi_free_module(
            APPLET_DIR / "chronos_timezone_data.py", "chronos_timezone_data_standalone")

    def test_timezone_whitespace_matches_shared_runtime_identities(self):
        module = self.load_gi_free()
        fixture = json.loads(
            (Path(__file__).parent / "fixtures" / "timezone_whitespace_cases.json").read_text())

        for case in fixture["identifiers"]:
            with self.subTest(value=case["input"]):
                self.assertEqual(module.zoneinfo_identifier(case["input"]), case["normalized"])
                self.assertEqual(module.is_runtime_builtin_timezone(
                    case["input"], fixture["local_timezone"]), case["builtin"])

    def test_timezone_editor_trims_bom_and_retains_invalid_c0_and_c1(self):
        module = self.load_gi_free()
        module.ZONEINFO_DIRECTORY = self.zone_directory("Europe/Paris")
        resolver = module.TimezoneResolver(None, None, local_timezone=FIXED_LOCAL_TIMEZONE)

        self.assertEqual(resolver.classify("\ufeffEurope/Paris\ufeff"), (False, "Europe/Paris"))
        self.assertEqual(resolver.classify("\ufeffUTC\ufeff"), (True, None))
        self.assertEqual(resolver.classify("\ufefflocal\ufeff"), (True, None))
        self.assertEqual(resolver.classify("\ufeff \t"), (False, None))
        for value in ("\u001cEurope/Paris\u001f", "\u0085Europe/Paris\u0085"):
            self.assertFalse(module.looks_like_iana(value))
            self.assertFalse(module.accepts_undatabased_timezone(value))
            self.assertEqual(resolver.classify(value), (False, None))

    def test_the_source_reaches_for_no_gtk_atk_or_glib(self):
        source = (APPLET_DIR / "chronos_timezone_data.py").read_text()
        for forbidden in ("import gi", "gi.repository", "from xapp", "JsonSettingsWidgets"):
            self.assertNotIn(forbidden, source,
                             "chronos_timezone_data must stay free of the widget toolkit: %r" % forbidden)

    def test_it_resolves_and_folds_without_the_toolkit(self):
        module = self.load_gi_free()

        # neither pytz nor zoneinfo: the resolver still checks IANA shape. A
        # fixed local zone keeps the built-in set off the machine's own, so
        # "Europe/Rome" is not reserved wherever this runs.
        module.ZONEINFO_DIRECTORY = self.zone_directory("Europe/Rome")
        resolver = module.TimezoneResolver(None, None, local_timezone=FIXED_LOCAL_TIMEZONE)
        self.assertFalse(resolver.any_timezone_data())
        self.assertEqual(resolver.normalize("Europe/Rome"), "Europe/Rome")
        self.assertIsNone(resolver.normalize("not a zone"))

        self.assertEqual(module.completion_key("Buenos_Aires"), "buenos aires")
        self.assertEqual(module.local_city_name("Europe/Rome"), "Rome")
        self.assertEqual(module.local_city_name("Etc/UTC"), "")
        self.assertTrue(module.looks_like_iana("America/Sao_Paulo"))
        # the non-string guard: junk off a settings file is not an identifier
        self.assertFalse(module.looks_like_iana(None))
        self.assertIn("utc", module.RESERVED_TIMEZONES)

        self.assertFalse(module.is_runtime_builtin_timezone(
            None, FIXED_LOCAL_TIMEZONE))
        self.assertFalse(module.is_runtime_builtin_timezone(
            "  ", FIXED_LOCAL_TIMEZONE))
        self.assertTrue(module.is_runtime_builtin_timezone("local", ""))

        original_local_timezone_name = module.local_timezone_name
        module.local_timezone_name = lambda: FIXED_LOCAL_TIMEZONE
        try:
            self.assertTrue(module.is_runtime_builtin_timezone(
                FIXED_LOCAL_TIMEZONE))
        finally:
            module.local_timezone_name = original_local_timezone_name

    def zone_directory(self, *zones):
        """A zoneinfo directory holding exactly the zone files named."""
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, True)
        for zone in zones:
            target = root.joinpath(*zone.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"TZif2")
        return root

    def test_a_zone_in_the_wrong_case_is_not_a_zone_with_no_python_tzdata(self):
        """T814: with neither Python timezone index supplying data,
        looks_like_iana was the only check a typed zone got, and it
        is case-blind. The applet's
        lookup is not: GLib.TimeZone.new_identifier searches the zone directory
        case-sensitively. So "america/sao_paulo" was previewed, made the OK
        button sensitive, was saved, and the popup then drew an italic "Invalid
        timezone" row with nothing connecting the two - the exact outcome the
        shape check exists to prevent. tzdata is not a Python package: the
        directory is there when the modules are not.
        """
        module = self.load_gi_free()
        module.ZONEINFO_DIRECTORY = self.zone_directory(
            "America/Sao_Paulo", "Europe/Rome")
        resolver = module.TimezoneResolver(None, None,
                                           local_timezone=FIXED_LOCAL_TIMEZONE)

        self.assertFalse(resolver.any_timezone_data())
        self.assertEqual(resolver.normalize(" America/Sao_Paulo "),
                         "America/Sao_Paulo")
        self.assertIsNone(resolver.normalize("america/sao_paulo"))
        self.assertIsNone(resolver.normalize("Mars/Olympus"),
                          "a well-shaped name is not a zone the runtime knows")
        # a region directory exists, but it is not a zone file
        self.assertIsNone(resolver.normalize("Europe/Atlantis"))
        self.assertIsNone(resolver.normalize("Europe"))

    def test_a_host_with_no_zone_directory_still_accepts_a_well_shaped_zone(self):
        """A container carrying neither tzdata nor pytz has nothing left to ask.
        Rejecting every zone there would leave the dialog unable to add a clock
        at all, so the shape rule stays its only answer."""
        module = self.load_gi_free()
        module.ZONEINFO_DIRECTORY = self.zone_directory() / "absent"
        resolver = module.TimezoneResolver(None, None,
                                           local_timezone=FIXED_LOCAL_TIMEZONE)

        self.assertEqual(resolver.normalize("Mars/Olympus"), "Mars/Olympus")
        self.assertIsNone(resolver.normalize("not a zone"))

    def test_an_unreadable_zone_directory_answers_no_rather_than_raising(self):
        module = self.load_gi_free()
        module.ZONEINFO_DIRECTORY = self.zone_directory("Europe/Rome")
        resolver = module.TimezoneResolver(None, None,
                                           local_timezone=FIXED_LOCAL_TIMEZONE)
        module.ZONEINFO_DIRECTORY.joinpath("Europe").chmod(0o000)
        self.addCleanup(module.ZONEINFO_DIRECTORY.joinpath("Europe").chmod, 0o700)

        self.assertIsNone(resolver.normalize("Europe/Rome"))

    def test_the_place_fold_matches_the_runtime_geocode_matcher(self):
        """T795: one rule - fold a place name so two spellings of it meet - had
        three implementations. completion_key folded with
        strip/lower/replace('_',' '), so the suggestion list would not offer
        "São Paulo" for a typed "Sao" nor "Saint-Étienne" for "saint etienne",
        while weatherServiceAdapters.foldPlaceName folded both: the user was
        shown a narrower set of suggestions than the thing that actually
        answers accepts. The JS suite asserts the same table."""
        module = self.load_gi_free()
        cases = json.loads(
            (Path(__file__).parent / "fixtures" / "place_name_fold_cases.json").read_text())

        for case in cases["cases"]:
            self.assertEqual(module.fold_place_name(case["input"]),
                             case["folded"], case["why"])
        for pair in cases["distinct"]:
            self.assertNotEqual(module.fold_place_name(pair["left"]),
                                module.fold_place_name(pair["right"]), pair["why"])

        # and the completion matcher is that fold, not a fourth rule beside it
        self.assertEqual(module.completion_key("  SÃO_PAULO "), "sao paulo")
        self.assertEqual(module.completion_key(None), "")

    def test_a_broken_zoneinfo_alias_names_no_city(self):
        module = self.load_gi_free()

        class BrokenZoneinfo:
            def joinpath(self, *_parts):
                return self

            def is_symlink(self):
                return True

            def resolve(self, strict):
                self.strict = strict
                raise OSError("broken alias")

        module.ZONEINFO_DIRECTORY = BrokenZoneinfo()
        self.assertEqual(module.local_city_name("Europe/Rome"), "")

    def test_builtin_rules_match_the_js_clock_selector(self):
        module = self.load_gi_free()
        fixture = json.loads(
            (Path(__file__).parent / "fixtures" / "timezone_builtin_cases.json").read_text())
        resolver = module.TimezoneResolver(
            None, None, local_timezone=fixture["local_timezone"])

        self.assertEqual(
            sorted(resolver.builtin_timezones), fixture["builtin_identities"])
        self.assertEqual(
            sorted(module.RESERVED_TIMEZONES),
            sorted(value.lower() for value in fixture["reserved_inputs"]))
        for timezone in fixture["reserved_inputs"]:
            self.assertTrue(resolver.is_reserved(timezone), timezone)
        self.assertFalse(resolver.is_reserved(fixture["ordinary_timezone"]))
        for timezone in fixture["builtin_identities"] + ["local"]:
            self.assertTrue(
                module.is_runtime_builtin_timezone(
                    timezone, fixture["local_timezone"]), timezone)
        self.assertFalse(module.is_runtime_builtin_timezone(
            fixture["ordinary_timezone"], fixture["local_timezone"]))

        # T782: TZ takes a POSIX colon prefix and an absolute path, and GLib
        # does not canonicalize, so both sides reduce an identifier the same way
        # before comparing. worldclockData.zoneinfoIdentifier is this rule in
        # JavaScript, and the same fixture holds it there.
        for spelling, reduced in fixture["identifier_spellings"].items():
            self.assertEqual(module.zoneinfo_identifier(spelling), reduced, spelling)
            self.assertEqual(
                module.is_runtime_builtin_timezone(spelling, fixture["local_timezone"]),
                reduced in set(fixture["builtin_identities"]),
                spelling)


class WorldClockSavedNormalizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module(
            WORLDCLOCKS_PATH, "settings_widgets_saved_clock_normalization")

    def test_timezone_whitespace_matches_runtime_selection_and_stored_rows(self):
        fixture = json.loads(
            (Path(__file__).parent / "fixtures" / "timezone_whitespace_cases.json").read_text())
        settings = FakeSettings({"worldclocks": fixture["saved"]})

        with mock.patch.object(self.module, "runtime_local_timezone",
                               return_value=fixture["local_timezone"]):
            clocks = self.module.ClocksList(
                {"value": fixture["saved"]}, "worldclocks", settings)
            self.assertEqual(self.module.normalize_saved_clocks(fixture["selected"]),
                             fixture["selected"])

        self.assertEqual(settings.values["worldclocks"], fixture["selected"])
        self.assertEqual(settings.writes, [("worldclocks", fixture["selected"])])
        self.assertEqual(clocks.model.rows, fixture["selected"])
        self.assertEqual(fixture["saved"][3]["timezone"], "\ufeffEurope/Paris\ufeff")

    def test_t1272_a_long_saved_list_selects_what_the_runtime_selects(self):
        fixture = json.loads(
            (Path(__file__).parent / "fixtures" / "worldclock_long_list_cases.json").read_text())
        with mock.patch.object(self.module, "runtime_local_timezone",
                               return_value=fixture["local_timezone"]):
            for case in fixture["cases"]:
                with self.subTest(rows=len(case["saved"])):
                    self.assertEqual(self.module.normalize_saved_clocks(case["saved"]), case["selected"],
                                     "T1272: settings selects exactly the runtime's clocks")

    def test_timezone_editor_checks_normalized_duplicates_and_empty_text(self):
        saved = [{"label": "Paris", "timezone": "Europe/Paris"}]
        settings = FakeSettings({"worldclocks": saved})
        clocks = self.module.ClocksList({"value": saved}, "worldclocks", settings)
        choice = {"timezone": "\ufeffEurope/Paris\ufeff"}

        self.assertTrue(clocks.resolve_timezone_choice(choice)["duplicate"])
        self.assertEqual(clocks.resolve_timezone_choice(
            choice, original_timezone="Europe/Paris")["timezone"], "Europe/Paris")
        self.assertTrue(clocks.resolve_timezone_choice({"timezone": "\ufeffUTC\ufeff"})["reserved"])
        self.assertFalse(clocks.resolve_timezone_choice({"timezone": " \ufeff\t"})["typed_invalid"])

    def test_saved_rows_match_the_runtime_filter_and_cap(self):
        ordinary = [
            {"label": "Clock %d" % index, "timezone": "Region/City_%d" % index}
            for index in range(self.module.MAX_CLOCKS + 1)
        ]
        saved = [
            None,
            {"label": "", "timezone": "Europe/Rome"},
            {"label": "UTC duplicate", "timezone": "UTC"},
            {"label": "Etc duplicate", "timezone": "Etc/UTC"},
            {"label": "Local marker", "timezone": "local"},
            {"label": "Local identity", "timezone": FIXED_LOCAL_TIMEZONE},
        ] + ordinary
        settings = FakeSettings({"worldclocks": saved})

        clocks = self.module.ClocksList(
            {"value": saved}, "worldclocks", settings)

        expected = ordinary[:self.module.MAX_CLOCKS]
        self.assertEqual(settings.values["worldclocks"], expected)
        self.assertEqual(settings.writes, [("worldclocks", expected)])
        self.assertEqual(clocks.model.rows, expected)
        self.assertFalse(clocks.add_button.sensitive)

    def test_saved_timezone_uses_the_editor_length_bound(self):
        maximum = self.module.common.MAX_COMPLETION_INPUT_LENGTH
        exact = "R/" + "x" * (maximum - 2)
        oversized = exact + "x"

        self.assertEqual(
            self.module.normalize_saved_clock(
                {"label": "Exact", "timezone": exact}, FIXED_LOCAL_TIMEZONE),
            {"label": "Exact", "timezone": exact})
        self.assertIsNone(self.module.normalize_saved_clock(
            {"label": "Too long", "timezone": oversized}, FIXED_LOCAL_TIMEZONE))

    def count_local_timezone_reads(self, answer=FIXED_LOCAL_TIMEZONE):
        """Count the one place the local zone is read from.

        runtime_local_timezone and is_runtime_builtin_timezone's per-call
        fallback both reach the gi-free sibling's own global, so patching it
        there counts every read either path could make.
        """
        reads = []

        def counted():
            reads.append(True)
            return answer

        sibling = self.module.is_runtime_builtin_timezone.__globals__
        original = sibling["local_timezone_name"]
        sibling["local_timezone_name"] = counted
        self.addCleanup(sibling.__setitem__, "local_timezone_name", original)
        return reads

    def test_the_local_zone_is_read_once_for_a_whole_saved_list(self):
        """T844: is_runtime_builtin_timezone was called without the
        local_timezone argument it already accepts, so every saved row
        re-resolved the machine's own zone — $TZ, or an os.readlink of
        /etc/localtime — on the GTK main thread before the page was drawn."""
        reads = self.count_local_timezone_reads()
        rows = [{"label": "Clock %d" % index, "timezone": "Region/City_%d" % index}
                for index in range(self.module.MAX_CLOCKS)]

        self.assertEqual(self.module.normalize_saved_clocks(rows), rows)
        self.assertEqual(len(reads), 1, "once for the list, not once per row")

    def test_a_machine_with_no_zoneinfo_name_is_still_read_once(self):
        """None is what asks is_runtime_builtin_timezone to resolve a zone for
        itself, so the once-per-list answer has to be "" — otherwise the machines
        with no name to find are the ones that pay the lookup on every row."""
        reads = self.count_local_timezone_reads(answer=None)
        rows = [{"label": "Clock %d" % index, "timezone": "Region/City_%d" % index}
                for index in range(self.module.MAX_CLOCKS)]

        self.assertEqual(self.module.normalize_saved_clocks(rows), rows)
        self.assertEqual(len(reads), 1)

    def test_the_first_saved_clock_for_a_timezone_wins(self):
        rows = [
            {"label": "Rome", "timezone": "Europe/Rome"},
            {"label": "Rome duplicate", "timezone": ":Europe/Rome"},
            {"label": "Tokyo", "timezone": "Asia/Tokyo"},
        ]

        self.assertEqual(self.module.normalize_saved_clocks(rows), [rows[0], rows[2]])

    def test_a_hand_edited_list_bounds_the_rows_it_examines(self):
        """T844: the loop stopped at MAX_CLOCKS *accepted* rows, so a list whose
        entries were all rejected never filled the quota and walked every one."""
        examined = []
        original = self.module.normalize_saved_clock

        def counted(row, local_timezone=None):
            examined.append(row)
            return original(row, local_timezone)

        self.module.normalize_saved_clock = counted
        self.addCleanup(
            lambda: setattr(self.module, "normalize_saved_clock", original))
        rejected = [{"label": "UTC duplicate", "timezone": "UTC"}] * (
            self.module.MAX_SAVED_CLOCK_ROWS + 25)

        self.assertEqual(self.module.normalize_saved_clocks(rejected), [])
        self.assertEqual(len(examined), self.module.MAX_SAVED_CLOCK_ROWS)

    def test_a_reset_or_import_is_projected_too(self):
        """T1014: the projection ran once, in __init__. "Reset to defaults" and
        "Import from a file" reach the list through do_key_update, whose base
        handler clears the model and repopulates straight from the stored value
        — so an imported file was drawn verbatim, and the Add button and the
        dialog's duplicate check judged rows the applet drops."""
        saved = [{"label": "Rome", "timezone": "Europe/Rome"}]
        settings = FakeSettings({"worldclocks": saved})
        clocks = self.module.ClocksList({"value": saved}, "worldclocks", settings)
        settings.writes.clear()

        imported = [
            {"label": "Local marker", "timezone": "local"},
            {"label": "Rome", "timezone": "Europe/Rome"},
            {"label": "Rome again", "timezone": ":Europe/Rome"},
        ] + [{"label": "Clock %d" % index, "timezone": "Region/City_%d" % index}
             for index in range(self.module.MAX_CLOCKS)]
        settings.values["worldclocks"] = imported
        clocks.on_setting_changed()

        expected = self.module.normalize_saved_clocks(imported)
        self.assertEqual(len(expected), self.module.MAX_CLOCKS)
        self.assertEqual(settings.values["worldclocks"], expected)
        self.assertEqual(clocks.model.rows, expected)
        self.assertFalse(clocks.add_button.sensitive)

    def test_an_effective_list_is_not_rewritten(self):
        saved = [{"label": "Rome", "timezone": "Europe/Rome"}]
        settings = FakeSettings({"worldclocks": saved})

        clocks = self.module.ClocksList(
            {"value": saved}, "worldclocks", settings)

        self.assertEqual(clocks.model.rows, saved)
        self.assertEqual(settings.writes, [])
        self.assertTrue(clocks.add_button.sensitive)
