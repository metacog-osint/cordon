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


def nrcan(stamp, issued, newest=True, **kw):
    s = {"type": "watch", "phenomenon": "major geomagnetic storm", "stated": "is in effect", "zone": "auroral",
         "valid_from": "2026-12-11T01:00:00Z", "valid_to": "2026-12-11T15:00:00Z",
         "times_as_issued": "10 DEC 2026 20:00 EST to 11 DEC 2026 10:00 EST", "times_unread": None,
         "text": "A major geomagnetic storm WATCH is in effect for the auroral zone.", "in_force": newest,
         "upcoming": False, **kw}
    flare = {"type": "solar flare", "phenomenon": "solar flare", "stated": "erupted", "zone": None,
             "valid_from": None, "valid_to": None, "text": "A solar flare erupted."}
    return {"id": f"NRCAN-{stamp}", "issuer": "NRCAN", "issuer_name": "Space Weather Canada, Natural Resources Canada",
            "product": "alert", "product_name": "Space Weather Alerts", "issued": issued, "text": s["text"],
            "statements": [flare, s], "source": "nrcan-swx-atom",
            "source_url": "https://www.spaceweather.gc.ca/atom/feed-en.xml", "credit": "a copy of the version at X",
            "file": f"https://example.org/kept/nrcan-{stamp}.xml", "superseded_by": None if newest else "NRCAN-later",
            "newest": newest}


def sidc(product, stamp, issued, statements=()):
    return {"id": f"SIDC-{product}-{stamp}", "issuer": "SIDC", "issuer_name": "SIDC, Royal Observatory of Belgium",
            "product": product, "product_name": product, "issued": issued, "text": "A fast halo CME was observed.",
            "statements": list(statements), "source": "sidc-rwc-products",
            "source_url": f"https://www.sidc.be/archive/{product}/{stamp}", "credit": "Source: SIDC",
            "file": f"https://example.org/kept/sidc-{stamp}.txt", "superseded_by": None, "newest": True}


class Areas(unittest.TestCase):
    def test_bands_become_rectangles(self):
        def box(lat, lon):
            return {"lat": lat, "lon": lon, "kind": "bands"}
        # two touching bands and a longitude range: one rectangle
        self.assertEqual(swx.area_rects(box([-90, -30], [-90, -30]), "HSH MSH W090 - W030"), [[-90, -30, -90, -30]])
        # across the antimeridian: east is counted past 180
        self.assertEqual(swx.area_rects(box([30, 60], [150, -150]), "MNH E150 - W150"), [[30, 60, 150, 210]])
        # bands that do not touch stay apart; no longitudes stated means every longitude
        self.assertEqual(swx.area_rects(box([-90, 90], None), "HNH HSH"), [[-90, -60, -180, 180], [60, 90, -180, 180]])
        self.assertEqual(swx.area_rects(box([0, 30], [-180, 180]), "EQN W180 - E180"), [[0, 30, -180, 180]])

    def test_areas_not_stated_as_bands_are_not_drawn(self):
        self.assertEqual(swx.area_rects({"lat": None, "lon": None, "kind": "dayside"}, "DAYSIDE"), [])
        self.assertEqual(swx.area_rects({"lat": [10, 20], "lon": [5, 9], "kind": "polygon"}, "N10 E005 - N20 E009"), [])
        self.assertEqual(swx.area_rects(None, "HNH"), [])
        # the file's box and the centre's text disagree, or a longitude is out of range: nothing is drawn
        self.assertEqual(swx.area_rects({"lat": [30, 90], "lon": None, "kind": "bands"}, "MNH"), [])
        self.assertEqual(swx.area_rects({"lat": [30, 60], "lon": None, "kind": "bands"}, ""), [])
        self.assertEqual(swx.area_rects({"lat": [30, 60], "lon": [0, 400], "kind": "bands"}, "MNH"), [])
        self.assertEqual(swx.area_rects({"lat": [30, 60], "lon": [0, True], "kind": "bands"}, "MNH"), [])


def notices_block(**kw):
    return {"read": {"nrcan-swx-atom": "2026-12-11T01:55:00Z", "sidc-rwc-products": "2026-12-11T01:55:00Z"},
            "items": [nrcan("20261211T0030Z", "2026-12-11T00:30:00Z"),
                      nrcan("20261210T1200Z", "2026-12-10T12:00:00Z", newest=False, type="warning",
                            valid_from="2026-12-10T12:00:00Z", valid_to="2026-12-11T06:00:00Z"),
                      nrcan("20261201T0000Z", "2026-12-01T00:00:00Z", newest=False,
                            valid_from="2026-12-01T00:00:00Z", valid_to="2026-12-01T12:00:00Z"),
                      sidc("presto", "20261210T1329Z", "2026-12-10T13:29:00Z"),
                      sidc("presto", "20261101T0810Z", "2026-11-01T08:10:00Z"),
                      sidc("quieta", "20261210T0934Z", "2026-12-10T09:34:00Z",
                           [{"type": "all quiet", "stated": "start", "text": "START OF ALL QUIET ALERT"}])], **kw}


OTHER_ROWS = [{"id": "nrcan-swx-atom", "stale": False, "fetched": NOW},
              {"id": "sidc-rwc-products", "stale": False, "fetched": NOW}]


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
                     {"id": "icao-swx-advisories", "stale": False, "fetched": NOW}] + OTHER_ROWS,
         "notices": notices_block()}
    d.update(kw)
    return d


def fetcher(d):
    return lambda u, t: (json.dumps(d).encode(), None)


class SwxTests(unittest.TestCase):
    def test_reads_notices_once_each_and_leaves_summaries_and_old_endings_out(self):
        state, errs, detail = swx.collect(None, NOW, fetch=fetcher(doc()))
        self.assertEqual(errs, dict.fromkeys(swx.SOURCE_IDS))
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
                                            {"id": "icao-swx-advisories", "stale": True, "fetched": "x"}] + OTHER_ROWS)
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
        health = {sid: {"last_ok": NOW, "checked_at": NOW} for sid in swx.SOURCE_IDS}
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
        self.assertEqual((fc["health"][swx.NRCAN_ID]["withheld"], fc["health"][swx.SIDC_ID]["withheld"]), (2, 1))

    def test_other_authorities_watches_warnings_and_fast_warnings(self):
        state, errs, detail = swx.collect(None, NOW, fetch=fetcher(doc()))
        n = state["notices"]
        # flare notes, the all-quiet alert, a fast warning past 72 h and a statement ended over 72 h ago are left out
        self.assertEqual(sorted(n), ["NRCAN-20261210T1200Z-2", "NRCAN-20261211T0030Z-2", "SIDC-presto-20261210T1329Z"])
        self.assertIn("watch and warning statements: 2;", detail[swx.NRCAN_ID])
        self.assertEqual(swx.notice_status(n["NRCAN-20261211T0030Z-2"], NOW), "in force")
        self.assertEqual(swx.notice_status(n["NRCAN-20261211T0030Z-2"], "2026-12-11T00:45:00Z"), "upcoming")
        self.assertEqual(swx.notice_status(n["NRCAN-20261211T0030Z-2"], "2026-12-11T16:00:00Z"), "ended")
        self.assertEqual(swx.notice_status({**n["NRCAN-20261211T0030Z-2"], "stated": "was in effect"}, NOW), "ended")
        self.assertEqual(swx.notice_status(n["NRCAN-20261210T1200Z-2"], NOW), "replaced")
        self.assertEqual(swx.notice_status(n["SIDC-presto-20261210T1329Z"], NOW), "issued")
        health = {sid: {"last_ok": NOW, "checked_at": NOW} for sid in swx.SOURCE_IDS}
        fc = feed.build({}, {}, {}, {}, datetime(2026, 12, 11, 2, 30, tzinfo=timezone.utc), health=health,
                        swx_notices=state)
        self.assertEqual([x for x in fc["dropped"] if "swx" in x["id"]], [])
        by = {f["properties"]["id"]: f["properties"] for f in fc["features"]}
        w = by["cordon:swxnotice:NRCAN-20261211T0030Z-2"]
        self.assertEqual(w["title"], "Space Weather Canada major geomagnetic storm watch, auroral zone (in force)")
        self.assertEqual((w["tier"], w["valid_until"], w["measures"]["zone"]), ("routine", "2026-12-11T15:00:00Z", "auroral"))
        self.assertEqual((w["measures"]["credit"], w["sources"][0]["id"]), ("a copy of the version at X", swx.NRCAN_ID))
        self.assertIn("non-commercial", w["sources"][0]["licence"])
        self.assertEqual((w["measures"]["issuer_code"], w["sources"][0]["publisher"]),
                         ("NRCAN", "Space Weather Canada, Natural Resources Canada"))
        self.assertNotIn("issuer", w["measures"])   # the page's row spreads measures over its own issuer
        self.assertEqual(by["cordon:swxnotice:NRCAN-20261210T1200Z-2"]["measures"]["later_notice"], "NRCAN-later")
        p = by["cordon:swxnotice:SIDC-presto-20261210T1329Z"]
        self.assertEqual(p["title"], "SIDC fast warning (PRESTO) message of 2026-12-10 13:29 UTC (issued)")
        self.assertEqual((p["measures"]["statement"], p["link"]),
                         ("A fast halo CME was observed.", "https://www.sidc.be/archive/presto/20261210T1329Z"))
        self.assertNotIn("valid_until", p)

    def test_one_authority_not_read_keeps_its_notices_and_the_other_is_read(self):
        held, _, _ = swx.collect(None, NOW, fetch=fetcher(doc()))
        rows = [{"id": "noaa-swpc", "stale": False}, {"id": "icao-swx-advisories", "stale": False},
                {"id": "nrcan-swx-atom", "stale": True, "fetched": "x"}, OTHER_ROWS[1]]
        gone = notices_block(items=[], state="Space Weather Canada's feed not read this run")
        state, errs, _ = swx.collect(held, "2026-12-11T03:00:00Z",
                                     fetch=fetcher(doc(sources=rows, notices=gone, generated="2026-12-11T02:50:00Z")))
        self.assertIn("stale", errs[swx.NRCAN_ID])
        self.assertIsNone(errs[swx.SIDC_ID])
        self.assertEqual(sorted(state["notices"]), ["NRCAN-20261210T1200Z-2", "NRCAN-20261211T0030Z-2"])
        # a read time over MAX_AGE_H old, or no notices block at all, is no current reading either
        old = notices_block(items=[], read={"nrcan-swx-atom": "2026-12-10T10:00:00Z", "sidc-rwc-products": "2026-12-11T02:50:00Z"})
        state, errs, _ = swx.collect(held, "2026-12-11T03:00:00Z",
                                     fetch=fetcher(doc(notices=old, generated="2026-12-11T02:50:00Z")))
        self.assertIn("over 6 h ago", errs[swx.NRCAN_ID])
        self.assertEqual(len(state["notices"]), 2)
        d = doc(generated="2026-12-11T02:50:00Z")
        del d["notices"]
        state, errs, _ = swx.collect(held, "2026-12-11T03:00:00Z", fetch=fetcher(d))
        self.assertTrue(errs[swx.NRCAN_ID] and errs[swx.SIDC_ID])
        self.assertEqual(state["notices"], held["notices"])


if __name__ == "__main__":
    unittest.main()
