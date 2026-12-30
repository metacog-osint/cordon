"""Published values that were wrong on 29 Dec 2026, each held to what its source says."""
import json
import shutil
import subprocess
import sys
import unittest
import unittest.mock
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cordon import airports, common, events, faaprn, feed, japan, navarea, swx, tfr  # noqa: E402

NOW = datetime(2026, 12, 29, 22, 0, tzinfo=timezone.utc)
STAMP = "2026-12-29T22:00:00Z"


class SharedAdvice(unittest.TestCase):
    """Canada, New Zealand and Japan each keep one record for Israel and Palestine."""

    CANADA = {"key": "IL", "iso": "IL", "name": "Israel and Palestine", "level": 2, "regional": True,
              "advisory": "Avoid non-essential travel (with regional advisories)", "updated": "2026-12-01T20:18:17Z",
              "update_type": "Regular text update", "update": None, "link": "https://travel.gc.ca/destinations/israel-and-palestine"}
    NZ = {"key": "IL", "iso": "IL", "name": "Israel and the Occupied Palestinian Territories", "level": "high",
          "advice": "Avoid non-essential travel", "updated": "2026-10-14", "regional_note": None,
          "link": "https://www.safetravel.govt.nz/destinations/israel-and-the-occupied-palestinian-territories"}
    JAPAN = {"code": "0972", "iso": "IL", "name_ja": "イスラエル", "levels": [2, 3, 4], "max_level": 4,
             "risk_title_ja": "イスラエル、パレスチナの危険情報【一部地域の危険情報のレベル引き下げ】", "risk_lead_ja": None,
             "risk_at": "2026-09-09T15:00:00Z", "link": "https://www.anzen.mofa.go.jp/info/x.html"}

    def props(self, items):
        self.assertEqual(len(items), 1)
        return items[0]["properties"]

    def test_each_record_covers_both_places(self):
        ca = self.props(feed.canada_items({"countries": {"IL": self.CANADA}}, NOW, []))
        nz = self.props(feed.safetravel_items({"countries": {"IL": self.NZ}}, NOW, []))
        jp = self.props(feed.japan_items({"countries": {"IL": self.JAPAN}}, NOW, []))
        for p in (ca, nz, jp):
            self.assertEqual(p["countries"], ["IL", "PS"], p["id"])
        self.assertTrue(jp["title"].startswith("Japan's advice for Israel and Palestine: Level 4"), jp["title"])

    def test_a_change_of_a_shared_record_is_an_event_for_both_places(self):
        c = {"at": "2026-12-20T10:00:00Z", "lane": "japan", "kind": "level", "key": "IL", "iso": "IL", "link": "x",
             "name": "Israel and Palestine", "from": 4, "to": 3}
        said = {**self.CANADA, "updated": "2026-12-20T10:00:00Z", "update_type": "Regional advisory modified", "update": "Risk levels"}
        ev = events.build([], [c], NOW, canada={"IL": said})["events"]
        self.assertEqual([e["countries"] for e in ev], [["IL", "PS"]] * 2)

    def test_a_record_that_names_one_place_covers_one(self):
        self.assertEqual(common.covered("IL", "Israel"), ["IL"])
        self.assertEqual(common.covered("JO", "Jordan (border with Palestine)"), ["JO"])
        self.assertEqual(common.covered(None, "Palestine"), [])
        self.assertEqual(japan.places({"iso": "IL", "name_ja": "イスラエル", "title_ja": "新型インフルエンザ"}), ["IL"])


class Lookup(unittest.TestCase):
    """The destination lookup, run in Node on made-up map data."""

    STUBS = """
      var window = {}, nodes = {};
      var T = { format: function (iso, o) { return new Date(iso).toLocaleDateString("en-GB",
        { timeZone: "America/Chicago", day: "numeric", month: "short", year: "numeric" }); } };
      function el() { return { options: [], kids: [], append: function (o) { this.options.push(o); }, addEventListener: function () {},
        replaceChildren: function () { this.kids = [].slice.call(arguments); }, value: "", hidden: false }; }
      var document = { getElementById: function (id) { return nodes[id] = nodes[id] || el(); } };
      function h(t, a, k) { var e = { tag: t, value: a && a.value, kids: k || [], addEventListener: function () {},
        cloneNode: function () { return e; } }; return e; }
      function link(u, t) { return t; }
      function table(head, rows) { return { rows: rows }; }
    """

    def rows(self, data, iso):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        js = (ROOT / "site_src" / "app.js").read_text(encoding="utf-8")
        head = js[js.index("var MONTHS"):js.index("function css(")]
        body = js[js.index("function day(d)"):js.index("// The date an advisory gives")]
        unread = js[js.index("function nlUnread("):js.index("// Leaflet inserts")]
        look = js[js.index("var TOP = {"):js.index("var folds = ")]
        run = (self.STUBS + head + body + unread + look + f"var D = {json.dumps(data)}; nodes.dest = el(); "
               f"nodes.dest.value = {json.dumps(iso)}; destination(D);"
               "console.log(JSON.stringify(nodes['dest-out'].kids[2].rows));")
        out = subprocess.run([node, "-"], input=run, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr)
        text = lambda c: c["td"] if isinstance(c, dict) else c  # noqa: E731
        return {text(r[0]): (text(r[1]), text(r[2])) for r in json.loads(out.stdout)}

    def data(self):
        both = ["IL", "PS"]
        keys = ("state-travel-advisories", "uk-fcdo-travel-advice", "gac-travel-advisories", "nz-mfat-safetravel",
                "jp-mofa-overseas-safety", "nl-minbuza-travel-advice", "cdc-travel-notices")
        return {"health": {k: {"state": "fresh"} for k in keys}, "fcdo": [], "cdc": [], "netherlands": [],
                "advisories": [{"key": "PS-GZ", "iso": "PS", "name": "Gaza", "level": 4, "level_text": "Do Not Travel",
                                "updated": "2026-08-25T20:00:00-04:00", "posture": "no_post"},
                               {"key": "KP", "iso": "KP", "name": "North Korea", "level": 4, "level_text": "Do Not Travel",
                                "updated": "2026-12-27T19:00:00-05:00", "posture": "none"}],
                "canada": [{"title": "Canada's advice for Israel and Palestine: Avoid non-essential travel", "countries": both,
                            "advisory": "Avoid non-essential travel", "level": 2, "updated": "2026-12-01T20:18:17Z"}],
                "safetravel": [{"title": "New Zealand's advice for Israel and the Occupied Palestinian Territories: Avoid",
                                "countries": both, "advice": "Avoid non-essential travel", "level": "high", "updated": "2026-10-14"}],
                "japan": [{"title": "Japan's advice for Israel and Palestine: Level 4", "countries": both, "level": 4,
                           "levels": [2, 3, 4], "advice": "Level 4: Evacuate, do not travel", "updated_day": "2026-09-10"}],
                "listed": {"fcdo": ["KP", "PS"], "canada": ["IL", "KP", "PS"], "safetravel": ["IL", "KP", "PS"],
                           "japan": ["IL", "PS"], "netherlands": ["KP", "PS"]}}

    def test_gaza_shows_the_advice_of_all_three_governments(self):
        r = self.rows(self.data(), "PS")
        self.assertEqual(r["Canada"][0], "Israel and Palestine: Avoid non-essential travel")
        self.assertEqual(r["New Zealand"][0], "Israel and the Occupied Palestinian Territories: Avoid non-essential travel")
        self.assertEqual(r["Japan"][0], "Israel and Palestine: Level 4: Evacuate, do not travel (other levels in some areas)")

    def test_a_place_a_government_does_not_list_is_not_at_its_lowest_level(self):
        r = self.rows(self.data(), "KP")
        self.assertIn("No separate entry", r["Japan"][0])
        self.assertIn("Nothing above", r["Canada"][0])

    def test_an_advisory_date_is_the_day_state_gives(self):
        # State's stamps are midnight UTC and hold no time of day; a viewer in Central time saw the day before.
        self.assertEqual(self.rows(self.data(), "KP")["US State Department"][1], "28 Dec 2026")
        self.assertEqual(self.rows(self.data(), "PS")["US State Department"][1], "26 Aug 2026")


class FaaPage(unittest.TestCase):
    SAUDI = ('<h2>Saudi Arabia<a id="saudi_arabia"></a></h2><p class="more"><a href="/x/kicz_advisory_notam_a0057_26_oejd.pdf">'
             'KICZ NOTAM A0057/26 - Security - United States of America Advisory for Potentially Hazardous Situation in the '
             'Jeddah Flight Information Region (OEJD)</a></p>')
    REST = "".join(f'<h2>{n}<a class="ck-anchor" id="{n}"></a></h2><ul><li>x</li></ul>'
                   '<p>See KICZ NOTAM A0001/26 above.</p>' for n in
                   ("Bahamas", "Belarus", "Canada", "Colombia", "Cuba", "Haiti", "Iran", "Iraq", "Libya", "Mali"))

    def test_a_section_without_the_class_and_an_entry_outside_a_list_are_read(self):
        s = faaprn.parse("<h2>Alphabetical List by Country</h2>" + self.REST + self.SAUDI)
        self.assertEqual(len(s), 11)
        e = s["saudi-arabia"]["entries"]["KICZ-A0057-26"]
        self.assertEqual((s["saudi-arabia"]["iso"], s["saudi-arabia"]["anchor"], e["kind"], e["firs"]),
                         ("SA", "saudi_arabia", "advisory", ["OEJD"]))
        self.assertEqual(s["cuba"]["entries"], {})  # a mention with no link is not an entry

    def test_the_first_reading_of_an_entry_already_on_the_page_is_no_change(self):
        old = faaprn.parse(self.REST)
        self.assertEqual(faaprn.diff(old, faaprn.parse(self.REST + self.SAUDI), STAMP), [])
        other = self.SAUDI.replace("A0057/26", "A0070/26")
        self.assertEqual([c["key"] for c in faaprn.diff(old, faaprn.parse(self.REST + other), STAMP)], ["KICZ-A0070-26"])

    def test_an_entry_listed_before_cordon_read_it_is_not_called_new(self):
        s = faaprn.parse(self.REST + self.SAUDI)
        item = next(f["properties"] for f in feed.faaprn_items({"sections": s}, NOW, []) if f["properties"]["id"].endswith("saudi-arabia"))
        self.assertEqual((item["last_change"], item["tier"]), ("none", "routine"))


class SpaceWeatherAlerts(unittest.TestCase):
    def msg(self, serial, code, kind, issued, start, end=None):
        return {"id": f"{code}-{serial}", "kind": kind, "code": code, "issued": issued, "headline": kind.upper(),
                "valid_from": start, "valid_to": end, "first_read": issued}

    def test_an_alert_with_no_end_is_not_in_force(self):
        flux = "2026-12-24T18:30:00Z"
        held = {m["id"]: m for m in (
            self.msg(3794, "ALTEF3", "continued alert", "2026-12-27T07:23:42Z", flux),
            self.msg(3795, "ALTEF3", "continued alert", "2026-12-28T05:07:00Z", flux),
            self.msg(2703, "ALTK04", "alert", "2026-12-29T06:01:19Z", "2026-12-29T05:59:00Z"),
            self.msg(2704, "ALTK04", "alert", "2026-12-29T21:52:15Z", "2026-12-29T21:52:00Z"),
            self.msg(5475, "WARK04", "warning", "2026-12-29T21:48:49Z", "2026-12-29T21:47:00Z", "2026-12-30T06:00:00Z"))}
        items = feed.swx_alert_items({"alerts": held}, NOW, STAMP)
        got = {f["properties"]["measures"]["serial"]: f["properties"]["measures"]["status"] for f in items}
        self.assertEqual(got, {"ALTEF3-3794": "replaced", "ALTEF3-3795": "issued", "ALTK04-2703": "issued",
                               "ALTK04-2704": "issued", "WARK04-5475": "in force"})

    def test_an_extended_warning_replaces_the_one_it_extends(self):
        first = self.msg(1, "WARK05", "warning", "2026-12-29T01:00:00Z", "2026-12-29T01:00:00Z", "2026-12-29T23:00:00Z")
        more = self.msg(2, "WARK05", "extended warning", "2026-12-29T12:00:00Z", "2026-12-29T01:00:00Z", "2026-12-30T09:00:00Z")
        held = {"a": first, "b": more}
        self.assertEqual((swx.alert_status(first, STAMP, held), swx.alert_status(more, STAMP, held)), ("replaced", "in force"))


class Shapes(unittest.TestCase):
    def test_a_trackline_phrase_broken_across_lines_is_drawn(self):
        # NAVAREA IV 2059/2026: the wording wraps between TRACKLINE and JOINING in paragraphs 4 and 5.
        text = ("1. ICEBERG LIMIT ALONG TRACKLINE JOINING\n   47-00N 052-00W, 46-00N 048-00W.\n"
                "4. WESTERN ICEBERG LIMIT ALONG TRACKLINE\n   JOINING\n   50-00N 055-00W, 51-00N 056-00W.\n"
                "5. SEA ICE LIMITS ALONG TRACKLINES\n   JOINING:\n   A. 48-00N 060-00W, 49-00N 061-00W.\n"
                "   B. 52-00N 054-00W, 53-00N 055-00W.\n6. CANCEL THIS MSG 300001Z DEC 26.")
        self.assertEqual([len(p) for p, _ in navarea.shapes(text)["lines"]], [2, 2, 2, 2])

    def ring(self, lat, lon, d):
        return [[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d], [lon - d, lat + d], [lon - d, lat - d]]

    def test_an_airport_inside_a_restriction_is_at_distance_zero(self):
        rec = {"detail": {"geometry": {"type": "Polygon", "coordinates": [self.ring(38.86, -77.03, 0.5)]},
                          "ceiling": "17999 ft MSL", "floor": "surface"}}
        got = tfr.impact(rec)
        self.assertEqual((got["nearest_core30"], got["impact"]), ({"airport": "DCA", "km": 0.0}, "high"))

    def test_an_airport_outside_is_measured_to_the_outline(self):
        code, d = airports.nearest_core30([[(39.3, -76.7), (39.4, -76.7), (39.4, -76.6)]])
        self.assertEqual(code, "BWI")
        self.assertAlmostEqual(d, 14.1, delta=0.2)
        self.assertIsNone(airports.nearest_core30([]))


class MapData(unittest.TestCase):
    def test_the_change_list_holds_thirty_days_and_no_more(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import cordon as pkg  # noqa: F401 - the package, loaded before the tool of the same name
        import importlib.util
        spec = importlib.util.spec_from_file_location("cordon_tool", ROOT / "tools" / "cordon.py")
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        now = datetime.now(timezone.utc)
        rows = [{"at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "key": str(i)} for i in range(70)]
        rows.append({"at": "2026-01-01T00:00:00Z", "key": "old"})
        d = tool.data()
        with unittest.mock.patch.object(feed, "read_jsonl", return_value=rows):
            m = tool.map_data(d, {"generated_at": STAMP, "features": [], "health": {}})
        self.assertEqual(len(m["changes"]), 70)
        self.assertNotIn("old", [c["key"] for c in m["changes"]])
        self.assertIn("PS", m["listed"]["canada"])
        self.assertNotIn("KP", m["listed"]["japan"])
        self.assertIn("BS", m["listed"]["fcdo"])  # the FCDO's page for The Bahamas, whatever code the held row has
        self.assertIn("AW", m["unread"]["japan"])


if __name__ == "__main__":
    unittest.main()
