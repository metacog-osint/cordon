import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cordon import fedreg, feed  # noqa: E402

NOW = "2026-12-16T12:00:00Z"


def doc(n, title, abstract, pub, action="Temporary final rule."):
    return {"document_number": n, "title": title, "type": "Rule", "action": action, "publication_date": pub,
            "effective_on": pub, "dates": "This rule is effective from ...", "abstract": abstract,
            "html_url": f"https://www.federalregister.gov/documents/x/{n}", "docket_ids": ["USCG-2026-1"]}


DOCS = [
    doc("2026-1", "Safety Zone; Downed Aircraft, San Juan Harbor; San Juan, PR",
        "... potential hazards associated with a downed aircraft that sank in navigable waters.", "2026-12-07"),
    doc("2026-2", "Safety Zone; Sandusky Bay, Sandusky, OH", "... hazards associated with an over water fireworks "
        "display.", "2026-12-11"),
    doc("2026-3", "Safety Zone; Mississippi River, New Orleans, LA", "... the response to a vessel collision and "
        "sinking.", "2026-12-15"),
    doc("2026-4", "Safety Zone; Mississippi River, New Orleans, LA", "... the response to a vessel collision.",
        "2026-06-01"),
    doc("2026-5", "Safety Zone; Atlantic Ocean, Cape Canaveral, FL", "... commercial spaceflight activities.",
        "2026-12-12"),
    doc("2026-6", "Safety Zones; Annual Events, Detroit, MI", "... fireworks.", "2026-12-12",
        action="Notification of enforcement of regulation."),
]


def reply(docs):
    return json.dumps({"count": len(docs), "results": docs}).encode()


class FedregTests(unittest.TestCase):
    def test_causes_places_and_space(self):
        self.assertEqual(fedreg.cause(DOCS[0]["title"], DOCS[0]["abstract"])["cause_group"], "hazard_to_people")
        self.assertEqual(fedreg.cause(DOCS[1]["title"], DOCS[1]["abstract"])["cause"], "public event or display")
        self.assertEqual(fedreg.cause(DOCS[4]["title"], DOCS[4]["abstract"])["excluded"], "space")
        self.assertEqual(fedreg.cause("Security Zone; VIP Visit to Vizcaya Museum, Miami, FL", "")["cause"],
                         "VIP movement")
        for title, code in [("Safety Zone; Atlantic Ocean, Culebra, Puerto Rico", "PR"),
                            ("Safety Zone; Delaware River, Camden, NJ, Battleship New Jersey", "NJ"),
                            ("Safety Zone; Port of Los Angeles, Los Angeles, CA.", "CA"),
                            ("Safety Zone; 1 NM around the pier", None)]:
            self.assertEqual(fedreg.state_of(title), code, title)

    def test_backfill_rarity_and_holding(self):
        with tempfile.TemporaryDirectory() as d:
            arc = Path(d) / "a.jsonl"
            asked = []

            def fetch(url, t):
                asked.append(url)
                return reply(DOCS), None
            state, read, err = fedreg.collect(None, NOW, fetch=fetch, path=arc)
            self.assertEqual((read, err, state["history_start"]), (6, None, "2025-11-11"))
            self.assertIn("2025-11-11", asked[0])
            self.assertEqual(sorted(state["zones"]), ["2026-1", "2026-2", "2026-3"])  # space, enforcement, old: out
            sig = state["zones"]["2026-3"]["significance"]
            self.assertEqual((sig["tier"], sig["rarity"]), ("notable", "uncommon"))  # the June collision counts
            sig = state["zones"]["2026-1"]["significance"]
            self.assertEqual((sig["tier"], sig["rarity"]), ("significant", "rare"))
            self.assertEqual(state["zones"]["2026-2"]["significance"]["tier"], "notable")  # rare in OH
            self.assertEqual(len(arc.read_text(encoding="utf-8").splitlines()), 6)
            # a later read asks for the last 14 days only and archives nothing twice
            state2, _, _ = fedreg.collect(state, "2026-12-16T18:00:00Z", fetch=fetch, path=arc)
            self.assertIn("2026-12-02", asked[-1])
            self.assertEqual(len(arc.read_text(encoding="utf-8").splitlines()), 6)
            self.assertEqual(state2["zones"]["2026-1"]["first_read"], NOW)

    def test_failures_keep_what_is_held_and_interval(self):
        old = {"tried_at": NOW, "history_start": "2025-11-11", "zones": {"x": {"publication_date": "2026-12-10"}}}
        self.assertFalse(fedreg.due(old, "2026-12-16T17:00:00Z"))
        self.assertTrue(fedreg.due(old, "2026-12-16T18:00:00Z"))
        for r in ((None, "HTTP 503"), (b"<html>captcha</html>", None)):
            state, _, err = fedreg.collect(old, NOW, fetch=lambda u, t, r=r: r, path=Path("unused"))
            self.assertTrue(err)
            self.assertEqual(state["zones"], old["zones"])

    def test_feed_items_pass_the_linter_and_are_withheld_when_stale(self):
        with tempfile.TemporaryDirectory() as d:
            state, _, _ = fedreg.collect(None, NOW, fetch=lambda u, t: (reply(DOCS), None), path=Path(d) / "a")
        health = {"fedreg-33cfr165": {"last_ok": NOW, "checked_at": NOW}}
        now = datetime(2026, 12, 16, 12, 30, tzinfo=timezone.utc)
        fc = feed.build({}, {}, {}, {}, now, health=health, zones=state)
        self.assertEqual([x for x in fc["dropped"] if "fedreg" in x["id"]], [])
        f = next(f for f in fc["features"] if f["properties"]["id"] == "cordon:fedreg:2026-1")
        self.assertEqual(f["properties"]["subdivisions"], ["US-PR"])
        self.assertEqual(f["properties"]["tier"], "routine")
        self.assertEqual(f["properties"]["measures"]["significance"]["tier"], "significant")
        fc = feed.build({}, {}, {}, {}, datetime(2026, 12, 20, tzinfo=timezone.utc), health=health, zones=state)
        self.assertEqual(fc["health"]["fedreg-33cfr165"]["withheld"], 3)


if __name__ == "__main__":
    unittest.main()
