import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cordon import dvids, feed  # noqa: E402

IOWA = "Army announces controlled detonation of degraded explosive material at Iowa Army Ammunition Plant"


def item(n, title, lead, when="Tue, 24 Nov 2026 09:00:00 -0600"):
    return (f"<item><title>{title}</title><description><![CDATA[{lead}<br /><a href=\"https://www.dvidshub.net/news/"
            f"{n}/x\"><img src=\"https://d1.example/x.jpg\"/></a>]]></description><pubDate>{when}</pubDate>"
            f"<link>https://www.dvidshub.net/news/{n}/x</link><guid isPermaLink=\"false\">news:{n}</guid>"
            f"<author>A Writer</author></item>")


def page(*items):
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>DVIDS RSS Feed: News</title>'
            + "".join(items) + "</channel></rss>").encode()


FILLER = [item(100 + i, f"Soldiers join neighbors for cleanup {i}", "YOKOHAMA NORTH DOCK, Japan – Soldiers joined a "
               "recurring community cleanup.") for i in range(6)]


class DvidsTests(unittest.TestCase):
    def test_iowa_release_is_kept_and_placed(self):
        r = dvids.release({"id": "1", "title": IOWA, "lead": "", "published": None, "link": "u"})
        self.assertEqual((r["significance"]["cause"], r["significance"]["cause_group"]),
                         ("detonation or explosion", "hazard_to_people"))
        self.assertEqual(r["significance"]["tier"], "notable")
        self.assertEqual(r["subdivisions"], ["US-IA"])

    def test_training_ceremonies_and_medical_evacuation_are_not_events(self):
        for title, lead in [
            ("EOD technicians train on controlled detonation", "The public watched."),
            ("Fort Stewart sergeant responsible for active shooter incident pleads guilty", "Residents were told."),
            ("Dental readiness", "A dental emergency can require evacuation and place demands on resources."),
            ("Task force improves medical capability", "The task force completed a field hospital training. "
             "Residents were evacuated in the scenario."),
            ("Unit history", "An explosion in 1944 destroyed the depot."),
        ]:
            self.assertIsNone(dvids.cause(title, lead), title)

    def test_an_evacuation_needs_a_second_public_word(self):
        self.assertIsNone(dvids.cause("Guard helps", "Crews completed the evacuation of equipment."))
        c = dvids.cause("Fuel leak prompts closure", "FORT X, Texas – Residents were advised to avoid the area.")
        self.assertEqual(c["cause"], "hazardous materials")

    def test_places_from_dateline_then_title(self):
        self.assertEqual(dvids.places("x", "MIDDLETOWN, Iowa – The Army")["subdivisions"], ["US-IA"])
        self.assertEqual(dvids.places("x", "FORT BRAGG, N.C. — Soldiers")["subdivisions"], ["US-NC"])
        self.assertEqual(dvids.places("x", "YOKOHAMA NORTH DOCK, Japan – Soldiers")["countries"], ["JP"])
        self.assertEqual(dvids.places("Flooding in West Virginia", "")["subdivisions"], ["US-WV"])
        self.assertEqual(dvids.places("Georgia unit deploys", "")["subdivisions"], [], "Georgia only from a dateline")

    def test_collect_archives_every_story_and_holds_releases(self):
        body = page(item(581000, IOWA, "MIDDLETOWN, Iowa – The Army announced the plan."), *FILLER)
        with tempfile.TemporaryDirectory() as d:
            arc = Path(d) / "a.jsonl"
            keep = lambda s, w: dvids.archive(s, w, arc)  # noqa: E731
            held, read, err = dvids.collect(None, "2026-11-24T16:00:00Z", fetch=lambda u, t: (body, None), keep=keep)
            self.assertIsNone(err)
            self.assertEqual((read, list(held)), (7, ["581000"]))
            self.assertNotIn("author", held["581000"])
            dvids.collect(held, "2026-11-24T16:30:00Z", fetch=lambda u, t: (body, None), keep=keep)
            self.assertEqual(len(arc.read_text(encoding="utf-8").splitlines()), 7, "each story archived once")
            later, _, _ = dvids.collect(held, "2026-12-10T00:00:00Z", fetch=lambda u, t: (page(*FILLER), None), keep=keep)
            self.assertEqual(later, {}, "a release is held HOLD_DAYS")

    def test_a_failed_or_thin_page_keeps_the_last_good_set(self):
        old = {"1": {"published": "2026-11-24T00:00:00Z"}}
        for reply in ((None, "HTTP 503"), (page(*FILLER[:2]), None), (b"<html/>", None)):
            held, _, err = dvids.collect(old, "2026-11-24T16:00:00Z", fetch=lambda u, t, r=reply: r,
                                         keep=lambda s, w: 0)
            self.assertEqual(held, old)
            self.assertTrue(err)

    def test_feed_item_passes_the_contract(self):
        body = page(item(581000, IOWA, "MIDDLETOWN, Iowa – The Army announced the plan."), *FILLER)
        held, _, _ = dvids.collect(None, "2026-11-24T16:00:00Z", fetch=lambda u, t: (body, None), keep=lambda s, w: 0)
        now = datetime(2026, 11, 24, 17, tzinfo=timezone.utc)
        health = {"dvids-news": {"last_ok": "2026-11-24T16:00:00Z", "checked_at": "2026-11-24T16:00:00Z"}}
        fc = feed.build({}, {}, {}, {}, now, health=health,
                        releases={"releases": held, "fetched_at": "2026-11-24T16:00:00Z"})
        self.assertEqual([x for x in fc["dropped"] if "dvids" in x["id"]], [])
        f = next(f for f in fc["features"] if f["properties"]["id"] == "cordon:dvids:581000")
        p = f["properties"]
        self.assertEqual((p["tier"], p["precision_class"], p["subdivisions"]), ("routine", "admin1", ["US-IA"]))
        self.assertEqual(p["measures"]["significance"]["tier"], "notable")

    def test_withheld_when_never_read(self):
        fc = feed.build({}, {}, {}, {}, datetime(2026, 11, 24, tzinfo=timezone.utc),
                        releases={"releases": {"1": {}}})
        self.assertEqual(fc["health"]["dvids-news"]["withheld"], 1)


if __name__ == "__main__":
    unittest.main()
