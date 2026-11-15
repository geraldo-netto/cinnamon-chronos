#!/usr/bin/python3

import json
import re
import types
from unittest import mock

from helpers.settings_widgets_fixture import (
    APPLET_DIR,
    GtkImage,
    GtkLabel,
    GtkLinkButton,
    GtkWindow,
    load_module,
    tearDownModule as teardown_fixture,
    unittest,
)


ABOUT_PATH = APPLET_DIR / "6.0" / "settings_about.py"
SCHEMA_PATH = APPLET_DIR / "6.0" / "settings-schema.json"


def tearDownModule():
    teardown_fixture()


class AboutPageTests(unittest.TestCase):
    def setUp(self):
        GtkLabel.instances.clear()
        GtkLinkButton.instances.clear()
        GtkImage.instances.clear()
        GtkWindow.instances.clear()
        self.module = load_module(ABOUT_PATH, "settings_about_test")

    def test_t1295_openholidays_role_names_the_subdivisions_only_it_answers(self):
        # T1326: the role is an open description whose examples are levels the
        # generated table really holds, not a closed list that drifts with it
        constants = (APPLET_DIR / "holidayConstants.js").read_text(encoding="utf-8")
        block = constants.split("// BEGIN GENERATED SUBDIVISIONS")[1].split("// END GENERATED SUBDIVISIONS")[0]
        generated = {country: set(re.findall(r'"([a-z0-9-]+)": "', body))
                     for country, body in re.findall(r"(\w+): \{([^}]*)\}", block)}
        schema = json.loads((APPLET_DIR / "6.0/settings-schema.json").read_text(encoding="utf-8"))
        levels = {re.match(r".*\(([^,()]+)(?:, [^()]+)?\)$", label).group(1)
                  for country, keys in generated.items()
                  for label, value in schema["region_" + country]["options"].items() if value in keys}
        role = next(service[3] for service in self.module.HOLIDAY_SERVICES if service[0] == "OpenHolidays")
        self.assertIn("subdivisions", role)
        examples = role.split("such as ")[1].rstrip(".").replace(" and ", ", ").split(", ")
        singular = {word[:-3] + "y" if word.endswith("ies") else word[:-1] for word in examples}
        self.assertTrue(singular and singular <= levels, f"{singular - levels} are not levels the table holds")

    def page_and_metadata(self):
        return (
            self.module.AboutPage({}, object()),
            json.loads((APPLET_DIR / "metadata.json").read_text()),
        )

    def test_t1190_sources_precede_implementation_credits_between_two_dividers(self):
        page, _metadata = self.page_and_metadata()
        self.assertEqual(page.children, [page.identity, page.first_divider, page.sources,
                                         page.second_divider, page.credits])
        self.assertEqual(len(page.sources.children), 2)
        self.assertFalse(page.sources.can_focus)
        self.assertTrue(all(not child.can_focus for child in page.sources.children))

    def test_about_content_remains_available_outside_configuration(self):
        schema = json.loads(SCHEMA_PATH.read_text())
        for key in schema["layout"]["pages"]:
            self.assertNotEqual(schema["layout"][key]["title"], "About")
            self.assertNotEqual(schema["layout"][key].get("widget"), "AboutPage")

        page, _metadata = self.page_and_metadata()
        self.assertEqual(
            [child.children[0].children[0].text for child in page.sources.children],
            [
                "Weather and location services",
                "Calendar and holiday sources",
            ],
        )

    def test_page_shows_identity_and_all_service_links(self):
        self.assertNotIn("openstreetmap-attribution", json.loads(SCHEMA_PATH.read_text()))
        _page, metadata = self.page_and_metadata()
        visible_text = "\n".join(label.text for label in GtkLabel.instances)
        for expected in (
            metadata["name"],
            metadata["uuid"],
            metadata["version"],
            metadata["description"],
            "Chronos author and maintainer",
            "Based on",
        ):
            self.assertIn(expected, visible_text)

        links = {button.label: button.uri for button in GtkLinkButton.instances}
        self.assertEqual(
            links,
            {
                "Project website and source code":
                    "https://github.com/geraldo-netto/cinnamon-chronos",
                "License: GPL 2.0 or later":
                    "https://www.gnu.org/licenses/old-licenses/gpl-2.0.html",
                "Geraldo Netto": "https://github.com/geraldo-netto",
                "calendar@ccprog — Claus Colloseus (ccprog)":
                    "https://github.com/linuxmint/cinnamon-spices-applets/tree/master/calendar%40ccprog",
                "calendar@simonwiles.net — Simon Wiles (simonwiles)":
                    "https://github.com/linuxmint/cinnamon-spices-applets/tree/master/calendar%40simonwiles.net",
                "Open-Meteo": "https://open-meteo.com/",
                "Nominatim": "https://nominatim.org/",
                "OpenStreetMap contributors":
                    "https://www.openstreetmap.org/copyright",
                "Aviation Weather Center": "https://aviationweather.gov/",
                "MET Norway": "https://www.met.no/en",
                "Enrico": "https://kayaposoft.com/enrico/",
                "OpenHolidays API": "https://www.openholidaysapi.org/",
                "Nager.Date": "https://date.nager.at/",
                "Case Western Reserve University":
                    "https://case.edu/studentlife/dean/interreligious-council-irc/religious-holidays-observances-calendar",
                "Xavier University":
                    "https://www.xavier.edu/jesuitresource/online-resources/calendar-religious-holidays-and-observances/"
                    "multi-faith-calendar---next-year",
                "Bahá'í World Centre": "https://bahai-library.com/pdf/uhj/uhj_bahai_dates_172-221.pdf",
                "Japan National Tourism Organization": "https://www.japan.travel/en/",
                "Reingold & Dershowitz": "https://doi.org/10.1017/9781107415058",
                "Meeus/Jones/Butcher": "https://en.wikipedia.org/wiki/Date_of_Easter#Anonymous_Gregorian_algorithm",
                "FUCESP": "https://www.fucesp.com.br/orixas-na-umbanda",
                "TUCTVC": "https://tuctvc.com/AUmbanda_OXALA.php",
            },
        )
        self.assertTrue(all(button.halign == 0 for button in GtkLinkButton.instances))
        # the link's text lines up with the description under it: the button
        # and its label drop the theme's side padding, margin and border
        for button in GtkLinkButton.instances:
            for widget in (button, button.get_child()):
                provider, priority = widget.get_style_context().providers[-1]
                self.assertIs(provider, self.module.flush_link_provider())
                self.assertEqual(priority, 600)
        self.assertIn(b"padding-left: 0", self.module.FLUSH_LINK_CSS)
        self.assertNotIn(metadata["license"], visible_text)
        self.assertIn("does not download map tiles or other map assets", visible_text)
        self.assertTrue(all(label.line_wrap for label in GtkLabel.instances))

    def test_t1186_every_religious_calendar_source_is_credited(self):
        catalog = json.loads((APPLET_DIR / "calendar-catalog.json").read_text(encoding="utf-8"))
        _page, _metadata = self.page_and_metadata()
        credited = {self.domain(button.uri) for button in GtkLinkButton.instances}
        for identifier, entry in catalog["religious"].items():
            for source in entry["sources"]:
                with self.subTest(calendar=identifier, source=source["name"]):
                    self.assertIn(self.domain(source["url"]), credited,
                                  "T1186: a built-in calendar's source is credited in About")

    @staticmethod
    def domain(url):
        host = url.split("/")[2]
        return ".".join(host.split(".")[-2:])

    def test_only_copyable_identity_text_enters_the_label_tab_order(self):
        _page, metadata = self.page_and_metadata()
        selectable = [label for label in GtkLabel.instances if label.selectable]

        self.assertEqual(len(selectable), 1)
        self.assertIn(metadata["uuid"], selectable[0].text)
        self.assertEqual(
            [label.can_focus for label in GtkLabel.instances],
            [label is selectable[0] for label in GtkLabel.instances],
        )

    def test_identity_and_credits_use_compact_horizontal_layout(self):
        page, metadata = self.page_and_metadata()
        self.assertEqual(
            [image.path for image in GtkImage.instances],
            [str(APPLET_DIR / "icon.png")],
        )
        self.assertEqual(GtkImage.instances[0].valign, 0)
        identity = page.identity
        self.assertIs(identity.children[0], GtkImage.instances[0])
        self.assertIn(
            metadata["description"],
            "\n".join(
                child.text
                for child in identity.children[1].children
                if isinstance(child, GtkLabel)
            ),
        )
        identity_links = identity.children[1].children[1]
        self.assertEqual(identity_links.kwargs["orientation"], 2)
        self.assertEqual(
            [child.label for child in identity_links.children],
            [
                "Project website and source code",
                "License: GPL 2.0 or later",
            ],
        )
        # T1191: upstream authors belong only to their own project credits.
        author = page.credits.children[0].children[0]
        self.assertEqual(author.children[0].text, "Chronos author and maintainer")
        self.assertEqual(author.children[1].label, "Geraldo Netto")
        self.assertEqual(metadata["contributors"], "Geraldo Netto")
        upstream = page.credits.children[1].children[0]
        self.assertEqual(upstream.children[0].text, "Based on")
        self.assertEqual([link.label for link in upstream.children[1:]], [
            "calendar@ccprog — Claus Colloseus (ccprog)",
            "calendar@simonwiles.net — Simon Wiles (simonwiles)",
        ])

    def test_service_and_attribution_links_have_separate_rows(self):
        page, _metadata = self.page_and_metadata()
        for wrapper, services in zip(page.sources.children, (
                self.module.WEATHER_SERVICES, self.module.HOLIDAY_SERVICES + self.module.CALENDAR_REFERENCES)):
            column = wrapper.children[0]
            disclosure = column.children[1]
            self.assertTrue(disclosure.line_wrap)
            self.assertIn("enabled", disclosure.text)
            rows = iter(column.children[2:])
            for _runtime_name, name, _uri, description, attribution in services:
                summary = next(rows)
                self.assertEqual(summary.kwargs["orientation"], 1)
                self.assertEqual(summary.children[0].label, name)
                self.assertEqual(summary.children[1].text, description)
                if attribution:
                    credit = next(rows)
                    self.assertEqual((credit.label, credit.uri), attribution)
            self.assertEqual(list(rows), [])

    def test_about_inventory_matches_the_live_service_adapters(self):
        weather = (APPLET_DIR / "weatherServiceAdapters.js").read_text()
        holidays = (APPLET_DIR / "holidayServiceAdapters.js").read_text()

        for host in (
            "geocoding-api.open-meteo.com",
            "api.open-meteo.com",
            "nominatim.openstreetmap.org",
            "aviationweather.gov",
            "api.met.no",
        ):
            self.assertIn(host, weather)

        for host in (
            "kayaposoft.com",
            "openholidaysapi.org",
            "date.nager.at",
        ):
            self.assertIn(host, holidays)

        credited = " ".join(
            uri
            for _runtime_name, _name, uri, _description, _attribution
            in self.module.WEATHER_SERVICES + self.module.HOLIDAY_SERVICES
        )
        for provider_domain in (
            "open-meteo.com",
            "nominatim.org",
            "aviationweather.gov",
            "met.no",
            "kayaposoft.com",
            "openholidaysapi.org",
            "date.nager.at",
        ):
            self.assertIn(provider_domain, credited)

    def test_disclosures_have_exact_runtime_registry_parity(self):
        def registry_names(filename, export_name):
            source = (APPLET_DIR / filename).read_text()
            match = re.search(
                r"var %s = \{(?P<body>.*?)\n\};" % export_name,
                source,
                re.DOTALL,
            )
            self.assertIsNotNone(match, "%s is not exported" % export_name)
            return tuple(re.findall(
                r'^\s*[A-Z_]+:\s*"([^"]+)"',
                match.group("body"),
                re.MULTILINE,
            ))

        disclosures = (
            (
                self.module.WEATHER_SERVICES,
                registry_names(
                    "weatherServiceAdapters.js", "WEATHER_PROVIDER_NAMES"
                ),
            ),
            (
                self.module.HOLIDAY_SERVICES,
                registry_names("holidayConstants.js", "HOLIDAY_PROVIDER_NAMES"),
            ),
        )
        for services, runtime_names in disclosures:
            self.assertEqual(
                tuple(service[0] for service in services),
                runtime_names,
                "About provider names/order diverged from the runtime registry",
            )

        aliases = {
            runtime_name: display_name
            for services, _runtime_names in disclosures
            for runtime_name, display_name, _uri, _description, _attribution
            in services
            if runtime_name != display_name
        }
        self.assertEqual(
            aliases,
            {
                "Aviation Weather": "Aviation Weather Center",
                "OpenHolidays": "OpenHolidays API",
            },
            "display-name aliases must remain explicit",
        )

    def test_standalone_window_reuses_the_complete_settings_page(self):
        window = self.module.show_about_window()
        metadata = json.loads((APPLET_DIR / "metadata.json").read_text())

        self.assertIs(window, GtkWindow.instances[-1])
        self.assertEqual(window.title, metadata["name"])
        self.assertEqual(window.default_size, (960, 552))
        self.assertEqual(window.position, 1)
        self.assertEqual(window.icon_path, str(APPLET_DIR / "icon.png"))
        self.assertTrue(window.shown)
        self.assertEqual(window.scroller.policy, (0, 1))
        self.assertFalse(window.scroller.propagate_natural_height)
        self.assertIs(window.scroller.children[0], window.page)
        self.assertIs(window.children[0], window.scroller)
        self.assertEqual(
            [child.children[0].children[0].text for child in window.page.sources.children],
            [
                "Weather and location services",
                "Calendar and holiday sources",
            ],
        )
        self.assertEqual(dict(window.handlers)["destroy"], window._on_destroy)

    def test_t1211_destroy_only_quits_an_active_gtk_loop(self):
        window = self.module.AboutWindow()
        with mock.patch.object(self.module.Gtk, "main_quit") as quit_loop:
            window._on_destroy(window)
            quit_loop.assert_not_called()
            with mock.patch.object(self.module.Gtk, "main_level", return_value=1):
                window._on_destroy(window)
            quit_loop.assert_called_once_with()

    def test_t1190_partial_page_and_window_setup_release_owned_widgets(self):
        failed = []

        def fail(owner):
            failed.append(owner)
            raise RuntimeError("sources failed")

        with mock.patch.object(self.module.AboutPage, "_source_columns", fail):
            with self.assertRaisesRegex(RuntimeError, "sources failed"):
                self.module.AboutWindow()
        self.assertTrue(failed[0].destroyed)
        self.assertTrue(GtkWindow.instances[-1].destroyed)

    def test_t1211_cancelled_about_construction_releases_owned_widgets(self):
        failed = []

        def cancel(owner):
            failed.append(owner)
            raise KeyboardInterrupt("cancel setup")

        with mock.patch.object(self.module.AboutPage, "_source_columns", cancel):
            with self.assertRaisesRegex(KeyboardInterrupt, "cancel setup"):
                self.module.AboutWindow()
        self.assertTrue(failed[0].destroyed)
        self.assertTrue(GtkWindow.instances[-1].destroyed)

    def test_t1190_window_bounds_follow_monitor_and_missing_primary(self):
        for width in range(0, 4000, 79):
            for height in (0, 240, 600, 2160):
                actual = self.module.about_window_size(width, height)
                self.assertGreaterEqual(min(actual), 1)
                self.assertLessEqual(actual[0], min(960, max(1, width)))
                self.assertLessEqual(actual[1], min(760, max(1, height)))
        monitor = types.SimpleNamespace(get_workarea=lambda: types.SimpleNamespace(width=640, height=480))
        display = types.SimpleNamespace(get_primary_monitor=lambda: None, get_monitor=lambda _index: monitor)
        with mock.patch.object(GtkWindow, "get_display", return_value=display):
            window = self.module.AboutWindow()
        self.assertEqual(window.default_size, (592, 432))

    def test_about_window_locks_resize_and_maximize(self):
        window = self.module.AboutWindow()
        self.assertFalse(window.resizable)
        native = mock.Mock()
        with mock.patch.object(window, "get_window", return_value=native, create=True):
            dict(window.handlers)["realize"](window)
        native.set_functions.assert_called_once()
        functions = native.set_functions.call_args.args[0]
        self.assertFalse(functions & self.module.Gdk.WMFunction.MAXIMIZE)
        self.assertFalse(functions & self.module.Gdk.WMFunction.RESIZE)
        self.assertFalse(functions & self.module.Gdk.WMFunction.ALL)
        for action in ("MOVE", "MINIMIZE", "CLOSE"):
            self.assertTrue(functions & getattr(self.module.Gdk.WMFunction, action))


if __name__ == "__main__":
    unittest.main()
