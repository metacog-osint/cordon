import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cordon import feed, swx  # noqa: E402

NOW = "2026-12-11T02:00:00Z"


def advisory(n, centre="SWPC", **kw):
    return {"id": f"{centre}-2026/{n}", "centre": centre, "centre_name": f"{centre}, ICAO space weather centre",
            "effect": "HF COM", "effect_name": "HF radio", "level": "SEV", "level_name": "severe",
            "forecast_level": None, "observed": True, "status": "in force", "area": "the dayside",
            "area_box": {"lat": None, "lon": None, "kind": "dayside"}, "area_icao": "DAYSIDE",
            "valid_from": "2026-12-11T01:13:00Z", "valid_to": None, "issued": "2026-12-11T01:13:00Z",
            "updated": "2026-12-11T01:13:00Z", "next_due": None, "nr": f"2026/{n}", "advisories": [f"2026/{n}"],
            "files": [f"https://example.org/kept/{n}.txt"], "text": "stated", "in_force": True, **kw}


def alert(serial, kind="warning", code="WARK04", **kw):
    return {"id": f"{code}-{serial}", "kind": kind, "code": code, "issued": "2026-12-11T00:10:00Z",
            "headline": f"{kind.upper()}: Geomagnetic K-index of 4 expected", "source_url": "https://www.swpc.noaa.gov/x",
            "scale": None, "level": None, "valid_from": "2026-12-11T00:05:00Z", "valid_to": "2026-12-11T12:00:00Z", **kw}


def doc(**kw):
    d = {"contract": "nf-swx/1", "generated": "2026-12-11T01:55:00Z", "valid_for_s": 10800,
         "advisories": [advisory(41),
                        advisory(55, "CRC", level=None, level_name=None, forecast_level="MOD", observed=False,
                                 effect="SATCOM", effect_name="SATCOM", area=None, area_box=None, area_icao=None),
                        advisory(7, "ACFJ", status="ended", in_force=False, valid_to="2026-12-10T20:00:00Z"),
                        advisory(1, "PECASUS", status="ended", in_force=False, valid_to="2026-12-01T00:00:00Z")],
         "alerts": [alert(5466), alert(5466), alert(5467, "cancel warning", valid_from=None, valid_to=None),
                    alert(9, "summary", "SUMX01"), alert(12, "watch", "WATA20", valid_from="2026-12-12T00:00:00Z",
                                                         valid_to="2026-12-12T23:59:00Z")],
         "sources": [{"id": "noaa-swpc", "stale": False, "fetched": NOW},
                     {"id": "icao-swx-advisories", "stale": False, "fetched": NOW}]}
    d.update(kw)
    return d


def fetcher(d):
    return lambda u, t: (json.dumps(d).encode(), None)


class SwxTests(unittest.TestCase):
    def test_reads_notices_once_each_and_leaves_summaries_and_old_endings_out(self):
        state, errs, detail = swx.collect(None, NOW, fetch=fetcher(doc()))
        self.assertEqual(errs, {swx.ICAO_ID: None, swx.NOAA_ID: None})
        self.assertEqual(sorted(state["advisories"]), ["ACFJ-2026-7", "CRC-2026-55", "SWPC-2026-41"])
        self.assertEqual(sorted(state["alerts"]), ["WARK04-5466", "WARK04-5467", "WATA20-12"])
        self.assertIn("2 in force, 1 ended", detail[swx.ICAO_ID])
        self.assertEqual(swx.level_words(state["advisories"]["CRC-2026-55"]), "moderate (MOD) forecast, none observed")
        self.assertEqual(swx.alert_status(state["alerts"]["WARK04-5466"], NOW), "in force")
        self.assertEqual(swx.alert_status(state["alerts"]["WARK04-5466"], "2026-12-11T13:00:00Z"), "ended")
        self.assertEqual(swx.alert_status(state["alerts"]["WARK04-5467"], NOW), "cancellation")
        self.assertEqual(swx.alert_status(state["alerts"]["WATA20-12"], NOW), "upcoming")

    def test_a_file_that_is_not_current_keeps_what_was_held(self):
        held, _, _ = swx.collect(None, NOW, fetch=fetcher(doc()))
        for bad in (doc(contract="nf-swx/2"), doc(generated="2026-12-10T10:00:00Z"), doc(generated=None)):
            state, errs, _ = swx.collect(held, NOW, fetch=fetcher(bad))
            self.assertEqual(state, held)
            self.assertTrue(errs[swx.ICAO_ID] and errs[swx.NOAA_ID])
        state, errs, _ = swx.collect(held, NOW, fetch=lambda u, t: (None, "HTTP 503"))
        self.assertEqual((state, errs[swx.NOAA_ID]), (held, "HTTP 503"))
        self.assertEqual(swx.collect(held, NOW, fetch=lambda u, t: (b"<html>", None))[1][swx.ICAO_ID], "not JSON")

    def test_a_stale_source_in_the_file_is_not_read_as_none_in_force(self):
        held, _, _ = swx.collect(None, NOW, fetch=fetcher(doc()))
        stale = doc(advisories=[], sources=[{"id": "noaa-swpc", "stale": False},
                                            {"id": "icao-swx-advisories", "stale": True, "fetched": "x"}])
        state, errs, _ = swx.collect(held, "2026-12-11T03:00:00Z", fetch=fetcher(stale))
        self.assertEqual(state["advisories"], held["advisories"])
        self.assertIn("stale", errs[swx.ICAO_ID])
        self.assertIsNone(errs[swx.NOAA_ID])
        # a good read with none on file does empty the list, and first_read is carried for what stays
        state, errs, _ = swx.collect(held, "2026-12-11T03:00:00Z", fetch=fetcher(doc(advisories=[], generated="2026-12-11T02:50:00Z")))
        self.assertEqual(state["advisories"], {})
        self.assertEqual(state["alerts"]["WARK04-5466"]["first_read"], NOW)

    def test_feed_items_pass_the_linter_and_are_withheld_when_stale(self):
        state, _, _ = swx.collect(None, NOW, fetch=fetcher(doc()))
        health = {swx.ICAO_ID: {"last_ok": NOW, "checked_at": NOW}, swx.NOAA_ID: {"last_ok": NOW, "checked_at": NOW}}
        now = datetime(2026, 12, 11, 2, 30, tzinfo=timezone.utc)
        fc = feed.build({}, {}, {}, {}, now, health=health, swx_notices=state)
        self.assertEqual([x for x in fc["dropped"] if "swx" in x["id"]], [])
        by = {f["properties"]["id"]: f for f in fc["features"]}
        a = by["cordon:swxadvisory:SWPC-2026-41"]["properties"]
        self.assertEqual(a["tier"], "routine")
        self.assertIsNone(by["cordon:swxadvisory:SWPC-2026-41"]["geometry"])
        self.assertIn("severe (SEV) observed, the dayside (in force)", a["title"])
        self.assertEqual(a["link"], "https://example.org/kept/41.txt")
        self.assertEqual(a["sources"][0]["publisher"], "SWPC, ICAO space weather centre")
        f = by["cordon:swxadvisory:CRC-2026-55"]["properties"]
        self.assertIn("forecast, none observed, no area stated", f["title"])
        self.assertFalse(f["measures"]["observed"])
        e = by["cordon:swxadvisory:ACFJ-2026-7"]["properties"]
        self.assertEqual((e["measures"]["status"], e["valid_until"]), ("ended", "2026-12-10T20:00:00Z"))
        w = by["cordon:swxalert:WARK04-5466"]["properties"]
        self.assertEqual((w["measures"]["status"], w["valid_until"]), ("in force", "2026-12-11T12:00:00Z"))
        self.assertEqual(by["cordon:swxalert:WARK04-5467"]["properties"]["measures"]["status"], "cancellation")
        later = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)   # over swx.STALE_HOURS since the last good read
        fc = feed.build({}, {}, {}, {}, later, health=health, swx_notices=state)
        self.assertEqual(fc["health"][swx.ICAO_ID]["withheld"], 3)
        self.assertEqual(fc["health"][swx.NOAA_ID]["withheld"], 3)
        self.assertFalse([f for f in fc["features"] if ":swx" in f["properties"]["id"]])


if __name__ == "__main__":
    unittest.main()
