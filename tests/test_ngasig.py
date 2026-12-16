"""NGA warning significance: the cause behind a navigational warning and which warnings read notable."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cordon import feed, navarea, ngasig  # noqa: E402


def w(category, text):
    return {"category": category, "text": text}


class Cause(unittest.TestCase):
    def test_mines_and_attacks_are_a_hazard_to_people(self):
        s = ngasig.assess(w("mines", "MINE REPORTED IN 26-24.58N 056-20.67E."))
        self.assertEqual((s["cause_group"], s["tier"]), ("hazard_to_people", "notable"))
        s = ngasig.assess(w("security", "M/V ACERS SUFFERED A SECURITY INCIDENT, ON FIRE AND ADRIFT"))
        self.assertEqual((s["cause"], s["tier"]), ("attack or security incident at sea", "notable"))
        self.assertIn("hazard to people", s["basis"])

    def test_a_word_never_moves_the_category_to_another_group(self):
        s = ngasig.assess(w("military", "GUNNERY EXERCISES. EXPLOSIVE ORDNANCE IN USE"))
        self.assertEqual((s["cause_group"], s["tier"]), ("military_and_test", "routine"))
        s = ngasig.assess(w("search_and_rescue", "VESSEL MISSING. SEARCH AND RESCUE OPS IN PROGRESS"))
        self.assertEqual(s["cause"], "search and rescue")

    def test_addresses_are_not_cause_words(self):
        s = ngasig.assess(w("radio_service", "NAVTEX UNRELIABLE. EMAIL NAVSAFETY@NGA.MIL OR HTTPS://MSI.NGA.SMIL.MIL"))
        self.assertEqual((s["cause"], s["cause_group"]), ("radio service notice", "unknown"))
        s = ngasig.assess(w("other", "PORT INFORMATION AT HOMEPORT.USCG.MIL"))
        self.assertEqual(s["cause_group"], "unknown")

    def test_navigational_hazards_keep_their_own_cause(self):
        s = ngasig.assess(w("aids_to_navigation", "RACON AT RELIEF ISLET 70-08.75N 130-49.67W INOPERATIVE."))
        self.assertEqual((s["cause"], s["tier"]), ("aid to navigation", "routine"))

    def test_open_categories_take_their_cause_from_the_words(self):
        s = ngasig.assess(w("restricted_area", "NAVIGATION PROHIBITED DUE TO MILITARY EXERCISES"))
        self.assertEqual(s["cause"], "military operation")
        s = ngasig.assess(w("restricted_area", "ANCHORING PROHIBITED IN AREA BOUND BY"))
        self.assertEqual(s["cause"], "restricted area, purpose not stated")
        s = ngasig.assess(w("pollution", "OIL SPILL REPORTED IN VICINITY"))
        self.assertEqual((s["cause"], s["tier"]), ("hazardous materials", "notable"))

    def test_launch_and_gnss_warnings_carry_none(self):
        self.assertIsNone(ngasig.assess(w("launch", "ROCKET LAUNCHING OPERATIONS")))
        self.assertIsNone(ngasig.assess(w("gnss", "GPS JAMMING")))

    def test_rarity_is_unmeasured_and_nothing_is_significant(self):
        for cat in ("mines", "security", "piracy", "military", "pollution", "wreck"):
            s = ngasig.assess(w(cat, "DETONATION OIL SPILL MINE"))
            self.assertNotEqual(s["tier"], "significant")
            self.assertEqual(s["rarity"], "history_short")
            self.assertIn("rarity not measured yet", s["basis"])


class Feed(unittest.TestCase):
    TEXT = ("141200Z DEC 26\nNAVAREA IV 1001/26.\nWESTERN NORTH ATLANTIC.\n1. MINE REPORTED IN 26-24.58N 076-20.67W.\n"
            "2. CANCEL THIS MSG 302359Z DEC 26.\n")

    def test_the_feed_item_carries_it_and_keeps_its_tier(self):
        at = "2026-12-15T11:00:00Z"
        warns = navarea.parse_text(self.TEXT, "4")
        self.assertEqual([x["category"] for x in warns], ["mines"], warns)
        fc = feed.build({"advisories": [], "fetched_at": at}, {"posts": {}, "fetched_at": at},
                        {"bulletins": [], "fetched_at": at}, {"warnings": warns, "fetched_at": at},
                        datetime(2026, 12, 15, 12, tzinfo=timezone.utc))
        p = next(f["properties"] for f in fc["features"] if f["properties"]["id"].startswith("cordon:navwarn:"))
        s = p["measures"]["significance"]
        self.assertEqual((s["tier"], s["cause"], p["tier"]), ("notable", "mines or unexploded ordnance", "anomaly"))


if __name__ == "__main__":
    unittest.main()
