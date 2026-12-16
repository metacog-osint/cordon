"""TFR significance: the cause behind a closure, which hazards stand out, and which closures stay routine."""
import copy
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cordon import feed, tfr, tfrsig  # noqa: E402

IOWA = json.loads((ROOT / "tests" / "fixtures" / "tfr_iowa_6-8596.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 11, 18, 18, 0, tzinfo=timezone.utc)


def rec(regulation, text="", kind="HAZARDS", **detail):
    return {"type": kind, "state": "IA", "detail": {"regulation": regulation, "text": text, **detail}}


def item(r, now=NOW):
    items, _ = feed.tfr_items({"tfrs": {"6/8596": r}, "gone": {}, "fetched_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")}, now)
    return items[0]["properties"]


class Cause(unittest.TestCase):
    def test_the_iowa_detonation_stands_out_though_its_impact_is_low(self):
        p = item(IOWA)
        self.assertEqual((p["tier"], p["measures"]["impact"]), ("anomaly", "low"))
        s = p["measures"]["significance"]
        self.assertEqual((s["tier"], s["cause"], s["cause_group"]),
                         ("notable", "detonation or demolition", "hazard_to_people"))
        self.assertEqual(s["cause_basis"], ["14 CFR 91.137(a)(1)", "text: DETONATION"])
        self.assertNotIn("named", s)

    def test_it_is_routine_again_once_it_is_not_new(self):
        r = copy.deepcopy(IOWA)
        r["detail"]["expires"] = "2026-12-31T00:00:00Z"
        p = item(r, datetime(2026, 11, 22, 18, 0, tzinfo=timezone.utc))
        self.assertEqual((p["tier"], p["measures"]["significance"]["tier"]), ("routine", "notable"))

    def test_planned_work_and_the_legal_basis_alone_stay_routine(self):
        for words in ("MINE BLASTING", "AVALANCHE CONTROL", "GAS VENTING", "NATURAL GAS PIPELINE RELEASE",
                      "BLOWDOWN OF NATURAL GAS", "TO PROTECT PERSONS AND PROPERTY"):
            r = copy.deepcopy(IOWA)
            r["detail"]["text"] = "PURSUANT TO 14 CFR SECTION 91.137(A)(1) " + words
            p = item(r)
            self.assertEqual((p["tier"], p["measures"]["significance"]["tier"]), ("routine", "routine"), words)

    def test_a_word_never_moves_a_legal_basis_to_another_group(self):
        c = tfrsig.cause(rec("91.141", "VIP MOVEMENT. NO EXPLOSIVES", "VIP"))
        self.assertEqual(c["cause_group"], "scheduled_and_routine")
        c = tfrsig.cause(rec("91.137(a)(2)", purpose="Ordnance disposal ops"))
        self.assertEqual((c["cause_group"], c["named"]), ("disaster_response", False))

    def test_security_vip_and_stadium_rules_are_routine(self):
        for r in (rec("99.7", "SPECIAL SECURITY INSTRUCTIONS", "SECURITY"), rec("91.141", "VIP", "VIP"),
                  rec("99.7", "SPORTING EVENTS", "SECURITY", statutory=True)):
            self.assertEqual(tfrsig.assess(r, None)["tier"], "routine")

    def test_space_operations_and_unread_details_carry_no_significance(self):
        self.assertIsNone(tfrsig.assess(rec("91.143", "SPACE OPS AREA", "SPACE OPERATIONS"), None))
        self.assertIsNone(tfrsig.assess(rec("", "DUE TO SPACE OPS", "SPECIAL"), None))
        self.assertIsNone(tfrsig.assess({"type": "HAZARDS", "state": "IA"}, None))

    def test_rarity_is_said_to_be_unmeasured_and_nothing_is_significant(self):
        s = tfrsig.assess(IOWA, None)
        self.assertEqual(s["rarity"], "history_short")
        self.assertIn("90 days", s["rarity_basis"])
        self.assertIn("rarity not measured yet", s["basis"])

    def test_an_enlarged_reissue_is_notable(self):
        s = tfrsig.assess(rec("91.137(a)(1)", "GAS VENTING"), {"of": "x", "enlarged": True})
        self.assertEqual(s["tier"], "notable")


def reissued(nid, issued, effective, expires, seen):
    r = copy.deepcopy(IOWA)
    r.update({"notam_id": nid, "first_seen": seen})
    r.pop("subject", None)
    r["detail"].update({"name": nid, "issued": issued, "effective": effective, "expires": expires})
    return r


class DateSlips(unittest.TestCase):
    def old(self):
        r = copy.deepcopy(IOWA)
        r.pop("subject", None)
        return r

    def test_the_iowa_postponement_is_a_slip(self):
        # 6/8596 (20 Nov, 15:30-19:00Z) left the list; 6/9186, issued 19:16Z, set 23-25 Nov.
        new = reissued("6/9186", "2026-11-20T19:16:18Z", "2026-11-23T15:30:00Z", "2026-11-25T22:00:00Z",
                       "2026-11-20T19:47:52Z")
        tfr.remember({"6/8596": self.old()}, {"6/9186": new}, {}, "2026-11-20T19:47:52Z")
        self.assertEqual((new["slips"], new["slip_of"]), (1, "6/8596"))
        s = tfrsig.assess(new, None)
        self.assertEqual(s["dynamics"]["date_slips"], 1)
        self.assertIn("date moved once", s["basis"])

    def test_a_renewal_that_starts_where_the_old_window_ended_is_not_a_slip(self):
        new = reissued("6/9186", "2026-11-20T19:16:18Z", "2026-11-20T19:00:00Z", "2026-11-21T19:00:00Z",
                       "2026-11-20T19:47:52Z")
        tfr.remember({"6/8596": self.old()}, {"6/9186": new}, {}, "2026-11-20T19:47:52Z")
        self.assertEqual(new["slips"], 0)
        self.assertNotIn("slip_of", new)

    def test_a_later_closure_listed_alongside_is_not_a_slip(self):
        old = self.old()
        new = reissued("6/9186", "2026-11-19T12:00:00Z", "2026-11-23T15:30:00Z", "2026-11-23T19:00:00Z",
                       "2026-11-19T12:10:00Z")
        # Both listed: undecided within SLIP_OVERLAP_H of the first sighting, then not a slip.
        tfr.remember({"6/8596": old}, {"6/8596": old, "6/9186": new}, {}, "2026-11-19T12:40:00Z")
        self.assertNotIn("slips", new)
        tfr.remember({"6/8596": old}, {"6/8596": old, "6/9186": new}, {}, "2026-11-19T15:10:00Z")
        self.assertEqual(new["slips"], 0)

    def test_moved_before_it_began_is_a_slip_even_when_listed_briefly_together(self):
        old = self.old()
        new = reissued("6/9186", "2026-11-19T12:00:00Z", "2026-11-21T15:30:00Z", "2026-11-21T19:00:00Z",
                       "2026-11-19T12:10:00Z")
        tfr.remember({"6/8596": old}, {"6/8596": old, "6/9186": new}, {}, "2026-11-19T12:40:00Z")
        tfr.remember({"6/8596": old, "6/9186": new}, {"6/9186": new}, {}, "2026-11-19T13:10:00Z")
        self.assertEqual(new["slips"], 1)

    def test_slips_add_up_along_a_chain_and_two_make_it_notable(self):
        a = self.old()
        b = reissued("6/9186", "2026-11-20T19:16:18Z", "2026-11-23T15:30:00Z", "2026-11-23T19:00:00Z",
                     "2026-11-20T19:47:52Z")
        gone = tfr.remember({"6/8596": a}, {"6/9186": b}, {}, "2026-11-20T19:47:52Z")
        c = reissued("6/9900", "2026-11-23T20:00:00Z", "2026-11-27T15:30:00Z", "2026-11-27T19:00:00Z",
                     "2026-11-23T20:10:00Z")
        tfr.remember({"6/9186": b}, {"6/9900": c}, gone, "2026-11-23T20:10:00Z")
        self.assertEqual((c["slips"], c["slip_of"]), (2, "6/9186"))
        sec = copy.deepcopy(c)
        sec["detail"].update({"regulation": "99.7", "text": "SPECIAL SECURITY INSTRUCTIONS"})
        s = tfrsig.assess(sec, None)
        self.assertEqual((s["tier"], s["cause_group"]), ("notable", "security_and_law_enforcement"))
        self.assertIn("date moved 2 times", s["basis"])
        # Planned work stays routine however often its date moves.
        work = copy.deepcopy(c)
        work["detail"]["text"] = "PURSUANT TO 14 CFR SECTION 91.137(A)(1) MINE BLASTING"
        self.assertEqual(tfrsig.assess(work, None)["tier"], "routine")

    def test_the_stamp_survives_the_next_read_of_the_list(self):
        self.assertEqual(tfr.memory_entry({"slips": 2}, "x")["slips"], 2)


if __name__ == "__main__":
    unittest.main()
