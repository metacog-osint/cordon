"""TFR significance: the cause behind a closure, which hazards stand out, and which closures stay routine."""
import copy
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cordon import feed, tfrsig  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
