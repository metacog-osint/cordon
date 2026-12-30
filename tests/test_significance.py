"""Offline tests for the significance of international NOTAMs (cordon/significance.py, method tic-significance-0.2)
and its place in the NMS lane: no network. tests/fixtures/notams-named-2026-12.json holds 13 real ones."""
import copy
import json
import sys
import tempfile
import textwrap
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from cordon import common, nms, nmsarchive, significance as sg  # noqa: E402
from test_nms import KEYS, SEED, FakeFAA  # noqa: E402

DAY0 = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)
NAMED = json.loads((ROOT / "tests" / "fixtures" / "notams-named-2026-12.json").read_text(encoding="utf-8"))


def named(number):
    return copy.deepcopy(next(f for f in NAMED["features"] if nms.meta(f)["number"] == number))


def feat(number, q="QRTCA", typ="N", text="AIRSPACE CLSD", fir="UUWV", start="2026-11-20T00:00:00.000Z",
         end="2026-11-20T06:00:00.000Z", radius="5", fl="100", refers=None, nid=None, lu="2026-11-19T00:00:00.000Z",
         cls="INTL", loc=None, point=(37.6, 55.7)):
    head = f"{number} NOTAM{typ}" + (f" {refers}" if refers else "")
    icao = f"{head}\nQ) {fir}/{q}/IV/BO/W/000/{fl}/5530N03730E{int(radius):03d}\nA) {loc or fir}\nE) {text}"
    n = {"id": nid or "NMS_" + number, "number": number, "type": typ, "classification": cls, "selectionCode": q,
         "affectedFir": fir, "location": loc or fir, "icaoLocation": loc or fir, "issued": lu, "lastUpdated": lu,
         "effectiveStart": start, "effectiveEnd": end, "minimumFl": "000", "maximumFl": fl, "radius": radius,
         "text": text}
    return {"type": "Feature", "geometry": {"type": "GeometryCollection",
                                            "geometries": [{"type": "Point", "coordinates": list(point)}]},
            "properties": {"coreNOTAMData": {"notam": n, "notamTranslation": [{"type": "ICAO",
                                                                               "formattedText": icao}]}}}


class Cause(unittest.TestCase):
    def c(self, **kw):
        return sg.cause(feat("A0001/26", **kw))

    def test_fireworks_under_wd_or_wh_are_scheduled(self):
        for q in ("QWDLW", "QWHLW"):
            c = self.c(q=q, text="FIREWORK DISPLAY WILL TAKE PLACE AT 050127N 1181916E")
            self.assertEqual((c["cause"], c["cause_group"]), ("fireworks", "scheduled_and_routine"))
            self.assertIn("text: FIREWORK", c["cause_basis"])

    def test_wd_wh_wr_are_a_hazard_only_with_hazard_words(self):
        c = self.c(q="QWDLW", text="BOMB DISPOSAL: ALERT AREA RADIUS 300M (NAGOYA-SHI)")
        self.assertEqual((c["cause"], c["cause_group"]), ("demolition of explosives", "hazard_to_people"))
        self.assertEqual(c["cause_basis"], ["Q-code WD (demolition of explosives)", "text: BOMB"])
        self.assertEqual(self.c(q="QWHLW", text="DEMOLITION OF THE COOLING TOWERS")["cause_group"],
                         "hazard_to_people")
        self.assertEqual(self.c(q="QWRLW", text="TOXIC GAS LEAK. EVACUATION")["cause_group"], "hazard_to_people")

    def test_wd_wh_wr_without_hazard_words(self):
        c = self.c(q="QWHLW", text="BLASTING ACT WILL TAKE PLACE WITHIN RADIUS 1NM")
        self.assertEqual((c["cause_group"], c["cause_basis"][-1]), ("scheduled_and_routine", "no hazard words"))
        self.assertEqual(self.c(q="QWHLW", text="AVALANCHE CTL BLASTING ACT")["cause"], "avalanche control")
        self.assertEqual(self.c(q="QWHLW", text="QUARRY AND BLASTING")["cause"], "quarry or mine blasting")
        self.assertEqual(self.c(q="QWRLW", text="FOREST TREATMENT ACTIVITY")["cause_group"], "scheduled_and_routine")
        self.assertEqual(self.c(q="QWDLW", text="DEMOLITION OF EXPLOSIVES TRG(WITH FIRING)")["cause_group"],
                         "military_and_test")
        self.assertEqual(self.c(q="QWDLW", text="DEMOLITION OF EXPLOSIVES WILL TAKE PLACE")["cause_group"],
                         "military_and_test")
        self.assertEqual(self.c(q="QWRLW", text="ACTIVITY IN AREA")["cause_group"], "unknown")

    def test_words_never_override_the_code(self):
        c = self.c(q="QWMLW", text="MISSILE FIRING. SECURITY ZONE")
        self.assertEqual(c["cause_group"], "military_and_test")
        self.assertIsNone(c["excluded"], "a missile firing is military, not space")

    def test_rt_takes_its_cause_from_the_words(self):
        self.assertEqual(self.c(text="AIRSPACE CLSD FOR SECURITY REASONS")["cause_group"],
                         "security_and_law_enforcement")
        self.assertEqual(self.c(text="POLICE OPERATION")["cause"], "law enforcement operation")
        self.assertEqual(self.c(text="VIP FLT. SECURITY AREA")["cause"], "VIP movement")
        self.assertEqual(self.c(text="CONTROLLED DETONATION")["cause_group"], "hazard_to_people")
        c = self.c(text="AIRSPACE CLSD WI AREA 5530N03730E")
        self.assertEqual((c["cause"], c["cause_group"], c["cause_basis"][-1]), ("unknown", "unknown",
                                                                                 "no cause words"))

    def test_a_medical_evacuation_in_a_military_area_is_military(self):
        # E4492/26 (YMMM, QRRCA), published as hazard to people on 27 Nov 2026 for "EVACUATION".
        text = ("TASMAN SEA AIRSPACE M440CDGHLM ACT DUE MIL FLYING AND NON-FLYING\r\nFOR SAR, MEDICAL EMERG EVACUATION "
                "(MEDEVAC) AND FLOOD OR FIRE RELIEF\r\nFIRE FIGHTING (FFR) ACFT CTC TEL: 02 9537 4652\r\n"
                "POINT OF CTC: FLEET EXERCISE COORDINATOR")
        c = self.c(q="QRRCA", text=text, fir="YMMM")
        self.assertEqual((c["cause"], c["cause_group"], c["cause_basis"][-1]),
                         ("military operation", "military_and_test", "text: MIL"))
        # A medical evacuation alone is no evacuation; an evacuation of people still is.
        self.assertNotEqual(self.c(text="AIRSPACE CLSD FOR MEDICAL EVACUATION FLT")["cause_group"], "hazard_to_people")
        self.assertNotEqual(self.c(text="AEROMEDICAL EVACUATION OPS")["cause_group"], "hazard_to_people")
        self.assertEqual(self.c(text="EVACUATION OF RESIDENTS DUE TO GAS LEAK")["cause_group"], "hazard_to_people")

    def test_a_military_word_before_the_hazard_word_wins_in_rt_rr_ra(self):
        # E4739/26 (RKRR, QRTCA): an explosive device carried by military aircraft, not a hazard to people.
        c = self.c(text="TEMPO RESTRICTED AREA ACT AS FLW : ... THIS NOTAM APPLIES ONLY TO THE MIL ACFT EQUIPPED WITH "
                        "EED (ELECTRO EXPLOSIVE DEVICE).", fir="RKRR")
        self.assertEqual(c["cause_group"], "military_and_test")
        self.assertEqual(self.c(q="QRRCA", text="MIL FLYING FOR FIRE FIGHTING")["cause_group"], "military_and_test")
        # The hazard word first still wins, and other subjects are unchanged.
        self.assertEqual(self.c(text="CONTROLLED DETONATION OF UXO BY MIL EOD TEAM")["cause_group"], "hazard_to_people")
        self.assertEqual(self.c(q="QWULW", text="MIL UAS IN SUPPORT OF EXPLOSIVE DEMOLITION")["cause_group"],
                         "hazard_to_people")

    def test_a_training_word_anywhere_keeps_wd_military(self):
        for t in ("TRG WITH LIVE AMMUNITION", "MIL TRG WITH LIVE AMMUNITION", "MILITARY EOD TRAINING"):
            self.assertEqual(self.c(q="QWDLW", text=t)["cause_group"], "military_and_test", t)

    def test_space_words_are_launchs(self):
        for t in ("TEMPORARY DANGER AREA DUE TO SPACE DEBRIS RETURN", "AEROSPACE FLT ACT BY CHINA",
                  "DANGEROUS AREA FOR ROCKET LAUNCH STAGE 1"):
            c = self.c(q="QRDCA", text=t)
            self.assertEqual((c["cause_group"], c["excluded"]), ("space_operations", "launch"), t)
        for t in ("MISSILE, ROCKET FIRING", "INTENSIVE LAUNCH OF MODEL ROCKETS", "AIRSPACE FLT OPS RESTRICTED"):
            self.assertIsNone(self.c(q="QRDCA", text=t)["excluded"], t)

    def test_gnss_is_excluded(self):
        c = self.c(q="QGAXX", text="GNSS UNRELIABLE")
        self.assertEqual((c["cause_group"], c["excluded"]), ("gnss", "noisefloor"))
        self.assertFalse(sg.candidate(feat("A0001/26", q="QGAXX")), "not a ranked subject either")

    def test_candidates(self):
        self.assertTrue(sg.candidate(feat("A0001/26")))
        self.assertFalse(sg.candidate(feat("A0001/26", cls="DOMESTIC")))
        self.assertFalse(sg.candidate(feat("A0001/26", q="QFALC")))
        self.assertFalse(sg.candidate(feat("A0001/26", typ="C", refers="A0000/26")))


class Baseline(unittest.TestCase):
    def setUp(self):
        self.b, self.ch = sg.new_baseline("2026-11-19"), {}

    def test_a_version_counts_once(self):
        f = feat("A0001/26")
        r = sg.update(self.b, self.ch, [f, f], DAY0)
        self.assertEqual((r["new"], r["repeat"]), (1, 1))
        later = feat("A0001/26", lu="2026-11-19T05:00:00.000Z")      # a later version of the same NOTAM
        self.assertEqual(sg.update(self.b, self.ch, [later], DAY0 + timedelta(hours=6))["new"], 0)
        self.assertEqual(sg.update(self.b, self.ch, [feat("A0002/26")], DAY0 + timedelta(hours=7))["new"], 1)
        self.assertEqual(self.b["counts"], {"UUWV|RT|unknown": {"0": 2}}, "per region, subject and cause group")
        sg.update(self.b, self.ch, [feat("A0003/26", text="VIP FLT")], DAY0 + timedelta(hours=8))
        self.assertEqual(self.b["counts"]["UUWV|RT|scheduled_and_routine"], {"0": 1})
        self.assertEqual(self.b["first"], {"UUWV": 0, "UU": 0})

    def test_a_notam_listed_per_location_counts_once(self):
        r = sg.update(self.b, self.ch, [feat("A0001/26", fir="LEXX", loc="LECB", nid="N1"),
                                        feat("A0001/26", fir="LEXX", loc="LECM", nid="N2")], DAY0)
        self.assertEqual((r["new"], r["other_location"]), (1, 1))
        self.assertEqual(len(self.ch), 2, "each location keeps its chain, for its replacements")
        store = {nms.key(f): f for f in (feat("A0001/26", fir="LEXX", loc="LECB", q="QWHLW", text="UXO DISPOSAL"),
                                         feat("A0001/26", fir="LEXX", loc="LECM", q="QWHLW", text="UXO DISPOSAL"))}
        out, tiers = sg.ranked(store, self.b, self.ch, DAY0, country=None)
        self.assertEqual((len(out), tiers["notable"]), (1, 1))

    def test_lost_chains_do_not_count_again(self):
        sg.update(self.b, self.ch, [feat("A0001/26")], DAY0)
        r = sg.update(self.b, {}, [feat("A0001/26"), feat("A0002/26", lu="2026-11-20T00:00:00.000Z")],
                      DAY0 + timedelta(days=1), counted_before=self.b["updated_at"])
        self.assertEqual((r["rechained"], r["new"]), (1, 1))
        self.assertEqual(self.b["counts"]["UUWV|RT|unknown"], {"0": 1, "1": 1})

    def test_rarity_waits_for_90_days_of_history(self):
        sg.update(self.b, self.ch, [feat("A0001/26", q="QFALC")], DAY0)       # any INTL NOTAM starts the history
        H = "hazard_to_people"
        lab, nums = sg.rarity(self.b, "UUWV", "WH", H, 10)
        self.assertEqual((lab, nums), ("history_short", ["UUWV", 0, 10]))
        self.assertIn("10 days held; rarity needs 90", sg.rarity_text(lab, nums, "WH", "UUWV", H))
        self.assertEqual(sg.rarity(self.b, "UUWV", "WH", H, 120)[0], "rare")
        self.b["counts"]["UUWV|WH|hazard_to_people"] = {"5": 1, "60": 1}
        self.b["counts"]["UUWV|WH|scheduled_and_routine"] = {"5": 9}
        self.assertEqual(sg.rarity(self.b, "UUWV", "WH", H, 120), ("uncommon", ["UUWV", 2, 120]))
        self.b["counts"]["UUWV|WH|hazard_to_people"]["100"] = 1
        self.assertEqual(sg.rarity(self.b, "UUWV", "WH", H, 120)[0], "common")
        self.assertEqual(sg.rarity(self.b, "UUWV", "WH", H, 500), ("rare", ["UUWV", 0, 365]), "a year's window")
        self.assertEqual(sg.rarity(self.b, "UUWV", "WH", "military_and_test", 120)[0], "rare", "per cause group")

    def test_rarity_falls_back_to_the_icao_prefix(self):
        self.b["first"] = {"UUWV": 0, "UU": 0, "UUEE": 80}
        self.b["counts"] = {"UUWV|WH|hazard_to_people": {"3": 1}}
        lab, nums = sg.rarity(self.b, "UUEE", "WH", "hazard_to_people", 100)
        self.assertEqual((lab, nums), ("uncommon", ["UU", 1, 100]))
        self.assertIn("ICAO prefix UU", sg.rarity_text(lab, nums, "WH", "UUEE"))

    def test_large_for_region_needs_30_and_90_days(self):
        for i in range(29):
            sg.update(self.b, self.ch, [feat(f"A{i:04d}/26", radius="2")], DAY0)
        big40 = sg.area_km2(feat("X", radius="40"))
        self.assertIsNone(sg.large(self.b, "UUWV", "RT", big40, 120)[0], "29 held")
        sg.update(self.b, self.ch, [feat("A0099/26", radius="2")], DAY0)
        self.assertIsNone(sg.large(self.b, "UUWV", "RT", big40, 30)[0], "30 days of history")
        big, nums = sg.large(self.b, "UUWV", "RT", big40, 90)
        self.assertTrue(big)
        self.assertIn("area", sg.large_text(big, nums, "RT", "UUWV"))
        self.assertFalse(sg.large(self.b, "UUWV", "RT", sg.area_km2(feat("X", radius="2")), 90)[0])

    def test_dynamics_along_a_replacement_chain(self):
        sg.update(self.b, self.ch, [feat("A0001/26", start="2026-11-20T00:00:00.000Z",
                                         end="2026-11-20T06:00:00.000Z", radius="4")], DAY0)
        r = sg.update(self.b, self.ch, [feat("A0002/26", typ="R", refers="A0001/26", start="2026-11-23T00:00:00.000Z",
                                             end="2026-11-23T06:00:00.000Z", radius="4",
                                             lu="2026-11-19T06:00:00.000Z")], DAY0 + timedelta(hours=6))
        self.assertEqual((r["replaced"], r["new"]), (1, 0))
        sg.update(self.b, self.ch, [feat("A0003/26", typ="R", refers="A0002/26", start="2026-11-25T00:00:00.000Z",
                                         end="2026-11-26T06:00:00.000Z", radius="6",
                                         lu="2026-11-19T08:00:00.000Z")], DAY0 + timedelta(hours=8))
        d = sg.dynamics(self.ch["A0003/26|UUWV|UUWV"])
        self.assertEqual(d, {"date_slips": 2, "extended": True, "enlarged": True, "cancelled_early": False,
                             "notams": 3})
        self.assertEqual(self.b["counts"]["UUWV|RT|unknown"], {"0": 1}, "a chain counts once")
        sg.update(self.b, self.ch, [feat("A0004/26", typ="C", refers="A0003/26", start="2026-11-25T02:00:00.000Z",
                                         lu="2026-11-25T02:00:00.000Z")], DAY0 + timedelta(days=6))
        self.assertTrue(sg.dynamics(self.ch["A0003/26|UUWV|UUWV"])["cancelled_early"])
        # the ended chains leave once they are CHAIN_KEEP_DAYS past their end
        sg.prune(self.ch, DAY0 + timedelta(days=30))
        self.assertEqual(self.ch, {})
        self.assertEqual(self.b["counts"]["UUWV|RT|unknown"], {"0": 1}, "the baseline is never pruned")
        sg.prune(self.ch, DAY0 + timedelta(days=3000))
        self.assertEqual(self.b["counts"]["UUWV|RT|unknown"], {"0": 1})

    def test_a_daily_reactivation_is_not_a_slip(self):
        sg.update(self.b, self.ch, [feat("E0001/26", start="2026-11-19T08:00:00.000Z",
                                         end="2026-11-19T18:00:00.000Z")], DAY0)
        # re-issued on 19 Nov at 12:00, after the 08:00 start: tomorrow's activation, not a postponement
        sg.update(self.b, self.ch, [feat("E0002/26", typ="R", refers="E0001/26", start="2026-11-20T08:00:00.000Z",
                                         end="2026-11-20T18:00:00.000Z", lu="2026-11-19T12:00:00.000Z")],
                  DAY0 + timedelta(hours=1))
        self.assertEqual(sg.dynamics(self.ch["E0002/26|UUWV|UUWV"])["date_slips"], 0)

    def test_dumps_round_trips(self):
        sg.update(self.b, self.ch, [feat("A0001/26")], DAY0)
        text = sg.dumps(self.b)
        self.assertEqual(json.loads(text), self.b)
        self.assertIn('\n "UUWV|RT|unknown":{"0":1}', text, "one entry per line")


class NamedNotams(unittest.TestCase):
    """Real international NOTAMs whose cause, growth or country method 0.1 misread."""

    def c(self, q, text):
        c = sg.cause(feat("A0001/26", q=q, text=text))
        return c["cause"], c["cause_group"]

    def test_exemption_lists_set_no_cause(self):
        for n in ("Q2065/26", "D4489/26", "D4484/26", "D2840/26", "A3370/26"):
            c = sg.cause(named(n))
            self.assertEqual((c["cause"], c["cause_group"]), ("unknown", "unknown"), n)

    def test_words_before_an_exemption_still_count(self):
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD DUE TO VIP MOVEMENT. FLW FLT NOT AFFECTED: SAR FLT")[0],
                         "VIP movement")
        self.assertEqual(self.c("QRTCA", "RESTRICTED AREA FOR FOREST FIRE FIGHTING EXCEPT STATE FLT")[1],
                         "disaster_response")
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD FOR VIP FLT, SKED FLT NOT AFFECTED")[0], "VIP movement")
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD.\nVIP AND STATE FLT NOT AFFECTED.")[0], "unknown")

    def test_lists_that_open_with_a_phrase(self):
        clsd = "AIRSPACE CLSD WI CIRCLE RADIUS 30KM CENTRE 580012N0331947E."
        for n, text in (
            ("H6295/26, UUWV", clsd + "\r\nRESTRICTIONS NOT AFFECT:\r\n- VIP FLT AND SUPPORTING FLT\r\n"
                                      "- INTL AND DOM FLT VIA ATS RTE"),
            ("N0291/26, UWWW", clsd + "\nCLOSURE NOT AFFECT:\n- VIP FLT AND ACFT FOR THEIR SUPPORT.\n"
                                      "- INTL AND DOM FLT VIA ATS RTE.\n- FLT ARR TO/DEP FM UWKE AD."),
            ("Z6733/26, USSV", clsd + "\nRESTRICTION NOT APPLY TO ACFT OPERATING:\n"
                                      "1. VIP FLT AND FLT OPERATED FOR ITS PURPOSE,\n"
                                      "2. INTL AND DOM FLT ALONG ATS RTE,\n3. FLT TO/FM CHELYABINSK (BALANDINO) AD."),
            ("Z6913/26, USSV", clsd + "\nFLW FLT NOT AFFECTED:\n1. VIP SPECIAL FLT AND ACFT FOR THEIR SUPPORT.\n"
                                      "2. INTL AND DOM FLT VIA ATS RTE.\n3. FLT FROM/TO PERM (BOLSHOE SAVINO) AD."),
            ("Q4092/26, ULLL", clsd + "\nCLOSURE NOT AFFECT:\n1. STATE AVITION. 2. VIP FLT AND ACFT FOR THEIR\n"
                                      "SUPPOT.\n3. SAR, EMERGENCY AND SAN FLT."),
            ("D6779/26, LECM", "TEMPORARY RESTRICTED AREA ESTABLISHED\n\nRMK: OVERFLIGHT AUTHORIZED FOR EMERGENCY\n"
                               "     ACFT, STATE, VIP, SAR, HOSPITAL AND ACFT PARTICIPATING IN THE ACT."),
            ("D6812/26, LECB", "IFR TFC WILL NOT BE AFFECTED BY THIS RESTRICTION. OVERFLIGHT CLEARED\n"
                               "ONLY ACFT PROPERLY AUTHORIZED, STATE ACFT,\nACFT OF THE FORCES AND CORPS OF STATE\n"
                               "SECURITY AND ACFT OF \nTHE EMERGENCY SERVICES."),
            ("D5977/26, LECM", "RMK: EXCEPTED FLT (EMERGENCY SITUATIONS, SPECIAL OPERATIONS AND\n     POLICE ACFT IN "
                               "REAL MISSION) MUST COORINATE WITH ATC UNIT"),
            ("R2307/26, LFFF", "COMPLUSORY BY-PASSING, EXC FOR :\n. UA AUTHORIZED BY MANAGER\n. ACFT ON MIL, "
                               "CUSTOMS, POLICE MISSIONS\n5- ACTUAL ACTIVITY AVBL AT : SEINE INFO"),
        ):
            with self.subTest(n):
                self.assertEqual(self.c("QRTCA", text), ("unknown", "unknown"))

    def test_lists_that_close_with_a_phrase(self):
        for n, q, text in (
            ("Q1594/26, ULLL", "QRTCA", "AIRSPACE CLSD WI CIRCLE RADIUS 40KM CENTRE 592700N0320000E.\nVIP FLT AND "
                                        "FLT FOR THEIR SUPPORT, SKED FLT VIA ATS RTE, FLT TO/FM\nULLI AD NOT "
                                        "AFFECTED."),
            ("E2969/26, LIBB", "QRPCA", "RMK: MANNED AND UNMANNED STATE ACFT, EMERG, BUSTER AIR TRAFFIC\n(BAT), FIRE "
                                        "FIGHTING AND HOSP FLT, FROM/TO LIBN AD,'SNAM-TAP'\nAUTHORIZED ACFT AND "
                                        "FURTHER ACTIVITIES AUTHORIZED BY 'PREFETTURA\nLECCE' ARE NOT AFFECTED"),
            ("A8733/26, ENOR", "QRTCA", "EFFECTING UNMANNED AND MODEL ACFT ONLY. PSN 661648N 0140212E RADIUS 0.1NM. "
                                        "MIL/POLICE/HOSP/SAR \nEXEMPTED."),
            ("A1341/26, ESAA", "QRTCA", "ALL AIR TRAFFIC NOT PARTICIPATING IN THE ACTIVITY \nIS PROHIBITED. "
                                        "MILITARY FLIGHTS, POLICE, AMBULANCE AND LIFE-SAVING \nOPERATIONS, THE COAST "
                                        "GUARD, SEARCH AND RESCUE (SAR) OPERATIONS, AND \nRESCUE SERVICES IN "
                                        "ACCORDANCE WITH CIVIL PROTECTION ACT (2003:778), \nALL OF THEM WHEN ON "
                                        "MISSION, ARE EXEMPT FROM THE RESTRICTIONS"),
            ("I0801/26, SBRE", "QRRCA", "PUBLIC SAFETY ACFT (MILITARY POLICE, FIRE DEPARTMENT AND CIVIL POLICE) "
                                        "ALREADY HAVE PRIOR COORDINATION WITH COFIC"),
        ):
            with self.subTest(n):
                self.assertEqual(self.c(q, text), ("unknown", "unknown"))
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD FOR VIP FLT, SKED FLT, EMERG FLT NOT AFFECTED")[0],
                         "VIP movement", "the list is not read back over what is closed")
        self.assertEqual(self.c("QRTCA", "AREA ACT FOR MISSILE FRNG, SKED FLT NOT AFFECTED")[1], "military_and_test")

    def test_a_cause_on_the_line_before_a_list_counts(self):
        for q, text, group in (
            ("QWDLW", "UXO DISPOSAL\nTFC NOT AFFECTED", "hazard_to_people"),
            ("QWDLW", "UXO DISPOSAL\nTRG FLT NOT AFFECTED", "hazard_to_people"),
            ("QWRLW", "AMMONIA LEAK\nACFT NOT AFFECTED", "hazard_to_people"),
            ("QWRLW", "AMMONIA LEAK\nAGRICULTURAL FLT NOT AFFECTED", "hazard_to_people"),
            ("QRTCA", "GAS EXPLOSION\nFLT NOT AFFECTED", "hazard_to_people"),
            ("QRTCA", "VIP MOVEMENT\nSKED FLT NOT AFFECTED", "scheduled_and_routine"),
            ("QRTCA", "VIP FLT OF HEAD OF STATE, SFC-FL100\nSKED FLT NOT AFFECTED", "scheduled_and_routine"),
            ("QRTCA", "AIRSPACE CLSD WI 5KM OF PSN DUE TO\nVIP FLT, SKED FLT NOT AFFECTED", "scheduled_and_routine"),
            ("QRTCA", "MIL EXERCISE WILL TAKE PLACE\nCIV TFC NOT AFFECTED", "military_and_test"),
            ("QRTCA", "FIRE FIGHTING IN PROGRESS\nIFR TFC NOT AFFECTED", "disaster_response"),
            ("QRTCA", "FIRE FIGHTING ACFT AND HEL IN OPS\nIFR TFC NOT AFFECTED", "disaster_response"),
            ("QRTCA", "PRESIDENTIAL FLT, ALL OTHER TFC NOT AFFECTED", "scheduled_and_routine"),
        ):
            with self.subTest(text):
                self.assertEqual(self.c(q, text)[1], group)

    def test_a_list_on_several_lines_sets_no_cause(self):
        for text in ("TEMPO RESTRICTED AREA\nVIP FLT, STATE ACFT AND\nSAR FLT NOT AFFECTED",
                     "AIRSPACE CLSD\nPOLICE, SAR AND HOSP FLT NOT AFFECTED", "AIRSPACE CLSD\nVIP FLT\nARE EXEMPTED",
                     "AIRSPACE CLSD\nVIP MOVEMENT NOT AFFECTED"):
            with self.subTest(text):
                self.assertEqual(self.c("QRTCA", text), ("unknown", "unknown"))
        # the lists of Q1594/26 (ULLL), E2969/26 (LIBB), A1341/26 (ESAA) and I0801/26 (SBRE), with their lines broken
        # at every width that publishers use
        for text in ("VIP FLT AND FLT FOR THEIR SUPPORT, SKED FLT VIA ATS RTE, FLT TO/FM ULLI AD NOT AFFECTED.",
                     "RMK: MANNED AND UNMANNED STATE ACFT, EMERG, BUSTER AIR TRAFFIC (BAT), FIRE FIGHTING AND HOSP "
                     "FLT, FROM/TO LIBN AD,'SNAM-TAP' AUTHORIZED ACFT AND FURTHER ACTIVITIES AUTHORIZED BY "
                     "'PREFETTURA LECCE' ARE NOT AFFECTED",
                     "MILITARY FLIGHTS, POLICE, AMBULANCE AND LIFE-SAVING OPERATIONS, THE COAST GUARD, SEARCH AND "
                     "RESCUE (SAR) OPERATIONS, AND RESCUE SERVICES IN ACCORDANCE WITH CIVIL PROTECTION ACT (2003:778), "
                     "ALL OF THEM WHEN ON MISSION, ARE EXEMPT FROM THE RESTRICTIONS",
                     "PUBLIC SAFETY ACFT (MILITARY POLICE, FIRE DEPARTMENT AND CIVIL POLICE) ALREADY HAVE PRIOR "
                     "COORDINATION WITH COFIC"):
            for width in range(40, 111):
                lines = "AIRSPACE CLSD.\r\n" + "\r\n".join(textwrap.wrap(text, width, break_on_hyphens=False))
                self.assertEqual(self.c("QRTCA", lines)[0], "unknown", lines)

    def test_more_ways_to_let_flights_through(self):
        for text in ("AIRSPACE CLSD EXC STATE, SAR, EVACUATION AND FIRE FIGHTING FLT",
                     "AIRSPACE CLSD EXC EVACUATION, SAR AND POLICE FLT", "EXEMPT FLT: POLICE, FIRE FIGHTING",
                     "EXC WHEN AUTHORIZED: POLICE, FIRE FIGHTING FLT", "NOT RESTRICTED FLT: VIP, POLICE",
                     "EXC ACFT DIVERTING DUE TO WX, POLICE AND FIRE FIGHTING FLT",
                     "AIRSPACE CLSD EXC ACFT DIVERTING DUE TO WX\nPOLICE FLT",
                     "AIRSPACE CLSD\nPOLICE FLT NOT AFFECTED AND MAY PROCEED",
                     "AIRSPACE CLSD. RESTRICTION NOT AFFECT: 1. VIP MOVEMENT, 2. SAR OPS",
                     # R2484/26, LFXX: the name of another area
                     "ADD : 'EXC ZRT 'LE TOUQUET AIR SHOW' PUBLISHED BY NOTAM WHEN IT IS\nACTIVE'"):
            with self.subTest(text):
                self.assertEqual(self.c("QRTCA", text), ("unknown", "unknown"))

    def test_no_entry_permitted_lets_nothing_through(self):
        for text in ("NO ENTRY PERMITTED FOR CIV ACFT, MIL EXERCISE IN PROGRESS",
                     "ENTRY NOT PERMITTED FOR CIV ACFT, MIL EXERCISE IN PROGRESS",
                     "NO OVERFLIGHT OR ENTRY PERMITTED FOR CIV ACFT\nMIL UNITS ON THE GROUND"):
            with self.subTest(text):
                self.assertEqual(self.c("QRTCA", text)[1], "military_and_test")

    def test_a_list_of_flights_without_a_phrase(self):
        # Q4024/26, ULLL
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD WI CIRCLE RADIUS 100KM CENTRE 575800N0331400E.\r\n"
                                         "- VIP FLT AND FLT FOR THEIR SUPPORT,\r\n"
                                         "- INTL AND DOM FLT ALONG ATS RTE,\r\n"
                                         "- SKED FLT TO/FROM CIVIL AD.")[0], "unknown")

    def test_what_follows_a_list_still_counts(self):
        for text in ("AIRSPACE CLSD (EXC MIL FLT) FOR VIP MOVEMENT",
                     "AREA CLSD. EXC: 1. POLICE FLT. 2. MIL FLT. VIP MOVEMENT",
                     "2. PROHIBITED EXC MILITARY ACFT \n3. VIP MOVEMENT",
                     "ALL FLT EXC SKED FLT PROHIBITED FOR VIP MOVEMENT"):
            with self.subTest(text):
                self.assertEqual(self.c("QRTCA", text)[0], "VIP movement")

    def test_a_cause_on_the_line_after_a_list_counts(self):
        for q, text, group in (
            ("QWHLW", "ALL ACFT EXC HEMS TO AVOID AREA: DEMOLITION OF THE SILO", "hazard_to_people"),
            ("QRTCA", "AREA CLSD EXC POLICE\nEVACUATION, SKED FLT DIVERTED", "hazard_to_people"),
            ("QRTCA", "AREA CLSD EXC SKED FLT\nVIP MOVEMENT", "scheduled_and_routine"),
            ("QRTCA", "AREA CLSD EXC SKED FLT\nREASON: VIP FLT", "scheduled_and_routine"),
            ("QRTCA", "AIRSPACE CLSD EXC SAR ACFT\nMISSILE FRNG TAKING PLACE", "military_and_test"),
            ("QRTCA", "TFC TO/FM AD NOT AFFECTED\nFIRE FIGHTING", "disaster_response"),
            ("QRTCA", "AREA CLSD EXC HEMS, SAR OPS IN PROGRESS", "disaster_response"),
        ):
            with self.subTest(text):
                self.assertEqual(self.c(q, text)[1], group)

    def test_a_cause_stated_after_an_exemption_counts(self):
        for q, text, group in (
            # the first one is A0426/26, VGFR, which writes EXP where this has EXC
            ("QRTCA", "ALL ACFT ARE RESTRICTED TO FLY (NO FLY ZONE) EXC FOR TKOF AND LDG AND CENTRED AT SENAKUNJO, "
                      "DHAKA CANTONMENT DUE TO VVIP MOV.", "scheduled_and_routine"),
            ("QRTCA", "ALL FLT PROHIBITED EXCEPT EMERG FLT DUE TO GAS LEAK AND EVACUATION OF RESIDENTS",
             "hazard_to_people"),
            ("QWHLW", "ALL ACFT EXC HEMS PROHIBITED WI 1NM DUE TO DEMOLITION OF THE COOLING TOWERS",
             "hazard_to_people"),
            ("QRTCA", "ALL FLT EXCEPT FIRE FIGHTING ACFT PROHIBITED DUE TO WILDFIRE", "disaster_response"),
        ):
            with self.subTest(text):
                self.assertEqual(self.c(q, text)[1], group)

    def test_hazard_words_count_inside_an_exemption(self):
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD EXC EMERG FLT, GAS LEAK, RESIDENTS EVACUATED")[1],
                         "hazard_to_people")
        self.assertEqual(self.c("QWDLW", "AREA CLSD EXC FOR EOD TEAM: DISPOSAL OF UNEXPLODED ORDNANCE")[1],
                         "hazard_to_people")
        self.assertEqual(self.c("QRTCA", "EVACUATION, EMERG FLT NOT AFFECTED")[1], "hazard_to_people")
        self.assertEqual(self.c("QRTCA", "RESTRICTION NOT APPLY TO EVACUATION FLT AND BOMB DISPOSAL HEL"),
                         ("unknown", "unknown"), "there the words name flights")

    def test_days_left_out_of_a_schedule_are_not_an_exemption(self):
        # A3190/26, FAJA, and other ways to leave out days and hours
        text = "DAILY 0600-1430 EXC SUN AND PUBLIC HOL FAR148 (ALKANTPAN TEST RANGE): MISSILE FRNG TAKING PLACE."
        for days in ("SUN AND PUBLIC HOL", "LEGAL HOL", "DEC 25", "24 AND 25 DEC", "ON 2026 NOV 11", "BTN 1200-1300",
                     "WHEN NOTIFIED"):
            with self.subTest(days):
                self.assertEqual(self.c("QRRCA", text.replace("SUN AND PUBLIC HOL", days))[1], "military_and_test")
        self.assertEqual(self.c("QRRCA", "ACT DAILY EXC HOLDERS OF POLICE PERMIT AND 2 MIL HEL")[1], "unknown")

    def test_the_aircraft_taking_part_name_the_cause(self):
        # R3338/26, LFFF
        self.assertEqual(self.c("QRTCA", "TEMPORARY RESTRICTED AREA (ZRT) 'EXTEL 14' FOR MICRODRONE ACT: COMPULSORY "
                                         "AREA AVOIDANCE EXC : - ACFT INVOLVED IN THE EXERCISE, - ACFT CARRYING OUT "
                                         "POLICE, SEARCH AND RESCUE, FIREFIGHTING MISSIONS")[1], "military_and_test")

    def test_a_stated_military_purpose_comes_first(self):
        # R3114/26, LFFF
        self.assertEqual(self.c("QRTCA", "TEMPORARY RESTRICTED AREA (ZRT) 'CRUCEY' FOR MIL ACT RDL 110/19NM LFOL. ACT "
                                         "SUSPENDED: AEROBATICS 6206")[1], "military_and_test")
        self.assertEqual(self.c("QRTCA", "CTC MIL ATC. AREA CLSD FOR AIRSHOW")[0], "public event",
                         "a military word that states no purpose does not")

    def test_a_military_purpose_names_an_activity(self):
        for text in ("AIRSPACE CLSD DUE TO MILITARY PARADE", "TEMPO RESTRICTED AREA FOR MIL AIR DISPLAY"):
            self.assertEqual(self.c("QRTCA", text)[0], "public event", text)
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD FOR MIL VIP FLT")[0], "VIP movement")
        for what in ("ACTIVITY", "LIVE FIRING", "FLYING", "EXERCISE", "OPS", "UAS TRAINING"):
            self.assertEqual(self.c("QRTCA", f"AREA ACT DUE TO MIL {what}. AIRSHOW")[1], "military_and_test", what)
        for text in ("AREA FOR MILITARY POLICE OPERATION", "AREA FOR MIL OPS. SECURITY AREA"):
            self.assertEqual(self.c("QRTCA", text)[1], "security_and_law_enforcement", "only before an event or a VIP")

    def test_a_presidential_movement_is_a_vip_movement(self):
        # A3173/26, KZMA: its list of aircraft let in ends one sentence and firefighting is named in another
        self.assertEqual(self.c("QRTCA", "PURSUANT TO 14 CFR 91.141, ALL ACFT FLT OPS ARE PROHIBITED EXC FOR: APPROVED "
                                         "LAW ENFORCEMENT, MIL ACFT. EMERGENCY FLIGHTS (MEDICAL, FIREFIGHTING) CTC ATC")
                         , ("VIP movement", "scheduled_and_routine"))

    def test_a_royal_name_is_no_vip_movement(self):
        # F4644/26, YMMM
        self.assertEqual(self.c("QWULW", "UA OPS (MULTI-ROTOR BLW 2KG) WILL TAKE PLACE BRG 257 MAG 350M FM ROYAL PERTH "
                                         "HOSPITAL HELIPAD (YXRP)")[0], "unknown")
        self.assertEqual(self.c("QRTCA", "AIRSPACE CLSD DUE TO ROYAL FLT")[0], "VIP movement")

    def test_search_and_rescue_under_ra(self):
        for n in ("A4391/26", "M5322/26"):
            c = sg.cause(named(n))
            self.assertEqual((c["cause"], c["cause_group"]), ("search and rescue", "disaster_response"), n)
        self.assertEqual(self.c("QRACA", "ACT DUE MIL FLYING FOR SAR TRAINING")[1], "military_and_test",
                         "a military word first still wins")

    def test_weather_modification(self):
        c = sg.cause(named("A4429/26"))
        self.assertEqual((c["cause"], c["cause_group"]), ("weather modification", "scheduled_and_routine"))

    def test_hazards_kept(self):
        self.assertEqual(sg.cause(named("A4551/26"))["cause_group"], "hazard_to_people")
        self.assertEqual(sg.cause(named("A0442/26"))["cause_group"], "hazard_to_people")
        self.assertEqual(sg.cause(named("E4739/26"))["cause_group"], "military_and_test")

    def test_three_notices_marked_enlarged_by_the_older_rule_are_routine(self):
        now = DAY0 + timedelta(days=41)
        for n in ("B5387/26", "B0170/26", "A4429/26"):
            f = named(n)
            ch = {nms.key(f): {"g": "unknown", "a": sg.area_km2(f), "fl": 999, "n": 2, "sl": 0, "ex": True, "en": True,
                               "ra": "history_short", "rn": [nms.meta(f)["affectedFir"], 3, 0], "lg": None,
                               "ln": [[3, 0]]}}
            s = sg.assess(f, sg.new_baseline("2026-11-19"), ch, now)
            self.assertEqual((s["tier"], s["reasons"], s["dynamics"]["enlarged"]), ("routine", [], None), n)

    def test_the_country_is_the_one_at_the_centre(self):
        # A0442/26, VGFR: an ammunition burn in Gazipur whose Q) radius is 999 NM; the drawn circle starts in China
        f = named("A0442/26")
        self.assertEqual(sg.country_of(f), "Bangladesh")
        s = sg.assess(f, sg.new_baseline("2026-11-19"), {}, DAY0 + timedelta(days=41))
        self.assertEqual((s["tier"], s["method"]), ("notable", "tic-significance-0.2"))
        self.assertTrue(s["basis"].startswith("demolition of explosives notice, Bangladesh (VGFR); "), s["basis"])

    def test_centre(self):
        f = feat("A0001/26", point=(-30.0, 30.0))
        self.assertEqual(sg.centre(f), (55.5, 37.5), "the Q) line's centre, before the point NMS gives")
        nms.meta(f)["coordinates"] = "2124S04749W"
        self.assertEqual(sg.centre(f), (55.5, 37.5), "the Q) line's centre, before NMS's coordinates field")
        icao = f["properties"]["coreNOTAMData"]["notamTranslation"][0]
        icao["formattedText"] = icao["formattedText"].replace("5530N03730E", "0000N00000E")
        self.assertEqual([round(x, 3) for x in sg.centre(f)], [-21.4, -47.817], "a blank centre is passed over")
        nms.meta(f)["coordinates"] = "0000N00000E"
        self.assertEqual(sg.centre(f), (30.0, -30.0), "no centre in either: the shape")
        f["geometry"] = {"type": "Polygon", "coordinates": [[[179, 10], [-177, 10], [-177, 14], [179, 14], [179, 10]]]}
        self.assertEqual(sg.centre(f), (12.0, -179.0), "across 180 degrees")
        f["geometry"] = None
        self.assertIsNone(sg.centre(f))


class NotamTier(unittest.TestCase):
    NONE = {"date_slips": 0, "enlarged": False}

    def test_rules(self):
        t = sg.notam_tier
        en = {"date_slips": 0, "enlarged": True}
        self.assertEqual(t("hazard_to_people", "rare", self.NONE, None, "WH")[0], "significant")
        self.assertEqual(t("disaster_response", "rare", self.NONE, None, "RT", 5)[0], "significant")
        self.assertEqual(t("disaster_response", "rare", self.NONE, None, "RT", 3)[0], "notable", "a small fire block")
        self.assertEqual(t("disaster_response", "rare", self.NONE, None, "RT")[0], "notable", "no radius given")
        self.assertEqual(t("hazard_to_people", "history_short", self.NONE, None, "WH")[0], "notable")
        self.assertEqual(t("disaster_response", "common", self.NONE, None, "RT")[0], "routine")
        self.assertEqual(t("security_and_law_enforcement", "rare", self.NONE, None, "RT")[0], "notable")
        self.assertEqual(t("military_and_test", "common", {"date_slips": 2}, None, "RD")[0], "notable")
        self.assertEqual(t("military_and_test", "common", {"date_slips": 1}, None, "RD")[0], "routine")
        self.assertEqual(t("military_and_test", "common", en, None, "RD"), ("notable", ["enlarged"]))
        self.assertEqual(t("military_and_test", "common", en, None, "WU")[0], "routine", "growth never lifts WU")
        self.assertEqual(t("unknown", "common", en, None, "RT")[0], "routine", "growth alone: unknown cause")
        self.assertEqual(t("scheduled_and_routine", "common", en, None, "RA")[0], "routine")
        self.assertEqual(t("unknown", "common", self.NONE, True, "RT")[0], "routine", "size alone: unknown cause")
        self.assertEqual(t("security_and_law_enforcement", "common", self.NONE, True, "RT")[0], "notable")
        self.assertEqual(t("security_and_law_enforcement", "common", self.NONE, True, "WU")[0], "routine")
        for g in ("unknown", "scheduled_and_routine", "military_and_test"):
            self.assertEqual(t(g, "rare", {"date_slips": 3, "enlarged": True}, True, "RP", 99)[0], "notable", g)

    def test_a_rare_disaster_response_over_the_whole_region_is_significant(self):
        b = sg.new_baseline("2026-08-01")
        b["first"] = {"UUWV": 0, "UU": 0}
        for radius, want in (("999", "significant"), ("5", "significant"), ("4", "notable")):
            f = feat("A0001/26", text="SEARCH AND RESCUE IN PROGRESS", radius=radius)
            self.assertEqual(sg.assess(f, b, {}, DAY0, country=None)["tier"], want, radius)

    def test_enlarged_needs_real_growth(self):
        def grew(r1, r2, fl1="100", fl2="100"):
            b, ch = sg.new_baseline("2026-11-19"), {}
            a = feat("C0001/26", text="SECURITY AREA", radius=r1, fl=fl1, lu="2026-11-19T01:00:00.000Z")
            r = feat("C0002/26", typ="R", refers="C0001/26", text="SECURITY AREA", radius=r2, fl=fl2,
                     lu="2026-11-19T02:00:00.000Z")
            sg.update(b, ch, [a, r], DAY0 + timedelta(days=1))
            s = sg.assess(r, b, ch, DAY0 + timedelta(days=1), country=None)
            self.assertEqual(s["tier"], "notable" if s["dynamics"]["enlarged"] else "routine")
            return s["dynamics"]["enlarged"]
        self.assertFalse(grew("0", "10"), "000 to 010 is a correction (B5387/26, MMFR)")
        self.assertFalse(grew("10", "11"), "too small")
        self.assertFalse(grew("2", "3"), "1 NM can be rounding, though the area is 2.25 times as large")
        self.assertFalse(grew("10", "12"), "2 NM, but the area is not 1.5 times as large")
        self.assertTrue(grew("10", "14"))
        self.assertTrue(grew("1", "3"))
        self.assertFalse(grew("10", "10", "100", "110"), "1,000 ft")
        self.assertTrue(grew("10", "10", "100", "120"), "2,000 ft")
        self.assertFalse(grew("10", "10", "010", "999"), "999 is no answer (Z7313/26, USTV: 100 m in the G) line both "
                                                         "times)")

    def test_the_ceiling_is_the_one_in_the_q_line(self):
        # R3092/25 and R3783/26 (LFPM): 000/010 in both Q) lines, while NMS's field went from 010 to 999
        a = feat("R3092/25", fir="LFFF", loc="LFPM", radius="3", fl="010", lu="2026-11-19T01:00:00.000Z")
        r = feat("R3783/26", typ="R", refers="R3092/25", fir="LFFF", loc="LFPM", radius="3", fl="010",
                 lu="2026-11-19T02:00:00.000Z")
        nms.meta(r)["maximumFl"] = "999"
        b, ch = sg.new_baseline("2026-11-19"), {}
        sg.update(b, ch, [a, r], DAY0)
        self.assertEqual({c["fl"] for c in ch.values()}, {10})
        self.assertFalse(sg.dynamics(ch["R3783/26|LFFF|LFPM"])["enlarged"])
        self.assertFalse(sg.enlarged({"a": sg._circle(3), "rq": 3, "fl": 999}, sg._circle(3), 10, 3),
                         "a chain begun earlier may hold NMS's 999")
        r["properties"]["coreNOTAMData"]["notamTranslation"] = []
        nms.meta(r)["maximumFl"] = "120"
        self.assertEqual(sg.ceiling(r), 120, "no Q) line: NMS's field")

    @staticmethod
    def later(number, refers, day):
        return feat(number, typ="R", refers=refers, lu=f"2026-11-{day}T01:00:00.000Z")

    def test_a_chain_of_three_keeps_its_first_number(self):
        b, ch, then = sg.new_baseline("2026-11-19"), {}, DAY0 + timedelta(days=5)
        sg.update(b, ch, [feat("C0001/26"), self.later("C0002/26", "C0001/26", 20),
                          self.later("C0003/26", "C0002/26", 21)], then)
        self.assertEqual([(c["n"], c["o"]) for c in ch.values()], [(n, "C0001/26") for n in (1, 2, 3)])
        # D0001/26 is not held, so the first of these three only names it
        ch = {}
        sg.update(b, ch, [self.later("D0002/26", "D0001/26", 20), self.later("D0003/26", "D0002/26", 21),
                          self.later("D0004/26", "D0003/26", 22)], then)
        self.assertEqual([(c["n"], c["o"]) for c in ch.values()], [(n, "D0001/26") for n in (1, 2, 3)])

    def test_a_chain_of_three_begun_under_0_1_has_no_first_number(self):
        # 0.1 did not record the number, and its chains do not say whether their NOTAM replaced another
        b, ch, then = sg.new_baseline("2026-11-19"), {}, DAY0 + timedelta(days=5)
        sg.update(b, ch, [feat("C0001/26"), self.later("C0002/26", "C0001/26", 20),
                          self.later("C0003/26", "C0002/26", 21), feat("D0001/26")], then)
        for c in ch.values():
            del c["o"]
        sg.update(b, ch, [self.later("C0004/26", "C0003/26", 22), self.later("C0005/26", "C0004/26", 23),
                          self.later("D0002/26", "D0001/26", 22), self.later("D0003/26", "D0002/26", 23)], then)
        o = {k.split("|")[0]: c.get("o") for k, c in ch.items()}
        self.assertEqual([o[n] for n in ("C0004/26", "C0005/26", "D0002/26", "D0003/26")], [None] * 4)

    def test_the_published_block(self):
        s = sg.assess(feat("A0001/26"), sg.new_baseline("2026-11-19"), {}, DAY0, country=None)
        self.assertEqual(set(s), {"tier", "method", "cause", "cause_group", "cause_basis", "rarity", "rarity_basis",
                                  "dynamics", "large_for_region", "large_basis", "reasons", "basis"})

    def test_a_chain_begun_under_the_older_rule(self):
        self.assertIsNone(sg.dynamics({"en": True})["enlarged"], "marked by 0.1 only: not known")
        self.assertIs(sg.dynamics({"en": False})["enlarged"], False)
        self.assertIs(sg.dynamics({"en": True, "eg": True})["enlarged"], True)
        one, ten = sg._circle(1), sg._circle(10)
        self.assertFalse(sg.enlarged({"a": one, "fl": 100}, ten, 100, 10), "its 1 NM area may stand for 000")
        self.assertTrue(sg.enlarged({"a": one, "fl": 100, "rq": 1}, ten, 100, 10))
        self.assertTrue(sg.enlarged({"a": ten, "fl": 100}, sg._circle(20), 100, 20))
        self.assertFalse(sg.enlarged({"a": sg._circle(3), "fl": 100}, sg._circle(4), 100, 4), "3 NM to 4 NM")

    def test_the_other_lanes_keep_the_first_rules(self):
        self.assertEqual(sg.METHOD, "tic-significance-0.1")
        self.assertNotIn("weather modification", [w[1] for w in sg.WORDS])
        self.assertEqual(sg.tier("disaster_response", "rare", self.NONE, None, "")[0], "significant",
                         "a Coast Guard zone for a disaster, rare in its state")


class Tier(unittest.TestCase):
    """tier(): the rule the lanes other than the NOTAM ranking use."""
    NONE = {"date_slips": 0, "enlarged": False}

    def test_rules(self):
        t = sg.tier
        self.assertEqual(t("hazard_to_people", "rare", self.NONE, None, "WH")[0], "significant")
        self.assertEqual(t("disaster_response", "rare", self.NONE, None, "RT")[0], "significant")
        self.assertEqual(t("hazard_to_people", "history_short", self.NONE, None, "WH")[0], "notable")
        self.assertEqual(t("disaster_response", "common", self.NONE, None, "RT")[0], "routine")
        self.assertEqual(t("security_and_law_enforcement", "rare", self.NONE, None, "RT")[0], "notable")
        self.assertEqual(t("military_and_test", "common", {"date_slips": 2, "enlarged": False}, None, "RD")[0],
                         "notable")
        self.assertEqual(t("military_and_test", "common", {"date_slips": 1, "enlarged": False}, None, "RD")[0],
                         "routine")
        self.assertEqual(t("military_and_test", "common", {"date_slips": 0, "enlarged": True}, None, "RD")[0],
                         "notable")
        self.assertEqual(t("unknown", "common", self.NONE, True, "RT")[0], "notable")
        self.assertEqual(t("unknown", "common", self.NONE, True, "WU")[0], "routine", "large lifts RT, RP, RD only")

    def test_caps(self):
        self.assertEqual(sg.tier("scheduled_and_routine", "rare", self.NONE, True, "RT")[0], "notable")
        self.assertEqual(sg.tier("unknown", "rare", {"date_slips": 3, "enlarged": True}, True, "RP")[0], "notable")

    def test_assess_and_basis(self):
        b, ch = sg.new_baseline("2026-11-19"), {}
        f = feat("A0001/26", q="QWHLW", text="BLASTING TO DEMOLISH THE BRIDGE")
        sg.update(b, ch, [f], DAY0 + timedelta(days=8))
        s = sg.assess(f, b, ch, DAY0 + timedelta(days=8), country=lambda _f: "Russia")
        self.assertEqual((s["tier"], s["method"], s["rarity"]), ("notable", "tic-significance-0.2", "history_short"))
        self.assertEqual(s["basis"], "blasting notice, Russia (UUWV); history short (0 days)")
        self.assertEqual(sg.assess(feat("A0003/26", q="QWHLW", text="BLASTING ACT"), b, ch, DAY0)["tier"], "routine")
        self.assertIsNone(sg.assess(feat("A0002/26", q="QRDCA", text="SPACE DEBRIS"), b, ch, DAY0))

    def test_country_without_a_q_line(self):
        for point, name in (((37.6, 55.7), "Russia"), ((-30.0, 30.0), None)):
            f = feat("A0001/26", point=point)
            f["properties"]["coreNOTAMData"]["notamTranslation"] = []
            self.assertEqual(sg.country_of(f), name)


class Lane(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.saved = (common.DATA, nms.CACHE, nms.STORE, nms.OUT)
        common.DATA = t / "data"
        nms.CACHE, nms.STORE, nms.OUT = t / "cache", t / "cache" / "store.json.gz", t / "cache" / "out"

    def tearDown(self):
        common.DATA, nms.CACHE, nms.STORE, nms.OUT = self.saved
        self.tmp.cleanup()

    def run_lane(self, faa, now):
        orig = nms.Client.__init__

        def init(c, env=None, opener=None, pause=0):
            orig(c, env, opener=faa, pause=0)
        nms.Client.__init__ = init
        try:
            return nms.collect(now, env=KEYS, fetch=lambda url: (_ for _ in ()).throw(OSError("offline")))
        finally:
            nms.Client.__init__ = orig

    def test_bulk_publishes_significant_json(self):
        bulk = {"INTERNATIONAL": [feat("A0001/26", q="QWHLW", text="UXO DISPOSAL, BLASTING"),
                                  feat("A0002/26", q="QWDLW", text="FIREWORK DISPLAY"),
                                  feat("A0003/26", q="QRDCA", text="SPACE DEBRIS RETURN"),
                                  feat("A0004/26", q="QFALC", text="AD CLSD")],
                "FDC": [], "MILITARY": [], "DOMESTIC": []}
        now = SEED + timedelta(hours=25)
        st, _ = self.run_lane(FakeFAA(bulk=bulk), now)
        self.assertEqual(st["significance"]["status"], "ok")
        self.assertEqual((st["significance"]["counts"]["new"], st["significance"]["counts"]["excluded"]), (2, 1))
        self.assertEqual(st["significance"]["tiers"], {"significant": 0, "notable": 1, "routine": 1, "excluded": 1})
        sig = json.loads((nms.OUT / "significant.json").read_text(encoding="utf-8"))
        self.assertEqual([nms.meta(f)["number"] for f in sig["features"]], ["A0001/26"])
        self.assertEqual(sig["features"][0]["properties"]["significance"]["cause"], "blasting")
        self.assertIn("Not FAA data", sig["source_note"])
        self.assertEqual(sig["method"], "tic-significance-0.2")
        idx = json.loads((nms.OUT / "index.json").read_text(encoding="utf-8"))
        self.assertEqual((idx["significance"]["file"], idx["significance"]["n"]), ("significant.json", 1))
        self.assertEqual(idx["significance"]["method"], sig["method"])
        self.assertIn("ranked by tic-significance-0.2", idx["significance"]["rule"])
        self.assertNotIn("significant", [s["name"] for s in idx["subsets"]], "not a subset a reader rebuilds from")
        b = json.loads((common.DATA / nms.SIG_BASELINE).read_text(encoding="utf-8"))
        self.assertEqual(b["start"], now.strftime("%Y-%m-%d"))
        self.assertTrue(nms.chains_path().exists())
        # the next run's delta repeats A0001: no second count
        st, _ = self.run_lane(FakeFAA(delta=[feat("A0001/26", q="QWHLW", text="UXO DISPOSAL, BLASTING")]),
                              now + timedelta(hours=1))
        self.assertEqual((st["significance"]["counts"]["new"], st["significance"]["counts"]["repeat"]), (0, 1))


class SelfBackfill(unittest.TestCase):
    """The lane builds the baseline from the archive's release day files itself (a fake releases API)."""

    def setUp(self):
        from test_nmsarchive import FakeGitHub
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.saved = (common.DATA, nms.CACHE, nms.STORE, nms.OUT)
        common.DATA = t / "data"
        nms.CACHE, nms.STORE, nms.OUT = t / "cache", t / "cache" / "store.json.gz", t / "cache" / "out"
        self.fake = FakeGitHub()
        self.gh = nmsarchive.GitHub("token", opener=self.fake)
        # two archived days: a blasting chain on 19 Nov, replaced on 20 Nov (a postponement), and a VIP closure
        self.days = [(DAY0, [feat("A0001/26", q="QWHLW", text="UXO DISPOSAL", start="2026-11-21T00:00:00.000Z",
                                  end="2026-11-21T06:00:00.000Z")]),
                     (DAY0 + timedelta(days=1),
                      [feat("A0002/26", q="QWHLW", typ="R", refers="A0001/26", text="UXO DISPOSAL",
                            start="2026-11-23T00:00:00.000Z", end="2026-11-23T06:00:00.000Z",
                            lu="2026-11-20T12:00:00.000Z"), feat("A0003/26", text="VIP FLT")])]
        for when, feats in self.days:
            nmsarchive.run(feats, "delta", when, env={}, gh=self.gh, directory=t / "archive-work")

    def tearDown(self):
        common.DATA, nms.CACHE, nms.STORE, nms.OUT = self.saved
        self.tmp.cleanup()

    def test_missing_baseline_is_built_from_the_archive(self):
        now = DAY0 + timedelta(days=1, hours=2)
        out = nms.update_significance(self.days[1][1], now, env={}, gh=self.gh)
        self.assertEqual(out["backfill"]["status"], "done")
        self.assertEqual((out["backfill"]["from"], out["backfill"]["days"]), ("2026-11-19", 2))
        self.assertEqual(out["counts"]["new"], 0, "this pull is already in the archive")
        b, ch = nms.load_significance()
        self.assertEqual((b["start"], b["backfill"]["done"]), ("2026-11-19", True))
        self.assertEqual(b["counts"], {"UUWV|WH|hazard_to_people": {"0": 1}, "UUWV|RT|scheduled_and_routine": {"1": 1}})
        self.assertEqual(sg.dynamics(ch["A0002/26|UUWV|UUWV"])["date_slips"], 1)
        # done: the next run reads no release
        calls = len(self.fake.calls)
        out = nms.update_significance([], now + timedelta(hours=1), env={}, gh=self.gh)
        self.assertNotIn("backfill", out)
        self.assertEqual(len(self.fake.calls), calls)

    def test_a_baseline_started_without_the_archive_is_rebuilt(self):
        nms.update_significance(self.days[1][1], DAY0 + timedelta(days=1), env={})    # no token: starts today
        b, _ = nms.load_significance()
        self.assertEqual((b["start"], b.get("backfill")), ("2026-11-20", None))
        out = nms.update_significance([], DAY0 + timedelta(days=1, hours=1), env={}, gh=self.gh)
        self.assertEqual(out["backfill"]["status"], "done")
        self.assertEqual(nms.load_significance()[0]["start"], "2026-11-19")

    def test_the_backfill_is_bounded_and_resumes(self):
        b, ch, rep = nms.backfill(None, None, DAY0 + timedelta(days=1), self.gh, budget_s=0.0)
        self.assertEqual((rep["status"], rep["days"], rep["to"]), ("partial", 1, "2026-11-19"), "one day a run")
        b, ch, rep = nms.backfill(b, ch, DAY0 + timedelta(days=1), self.gh)
        self.assertEqual((rep["status"], rep["days"], b["backfill"]["to"]), ("done", 1, "2026-11-20"))

    def test_a_failing_archive_never_fails_the_lane(self):
        self.fake.releases.clear()
        self.fake.blobs.clear()
        out = nms.update_significance([], DAY0, env={}, gh=nmsarchive.GitHub("t", opener=lambda *a, **k: 1 / 0))
        self.assertEqual(out["status"], "failing")
        self.assertFalse((common.DATA / nms.SIG_BASELINE).exists(), "nothing half-built is saved")


class NeverItsOwnBaseline(unittest.TestCase):
    """A NOTAM is never judged against its own count: several locations, lost chains, the bulk after a lost cache,
    and chains saved apart from the committed baseline."""
    BOMB = {"q": "QWDLW", "text": "BOMB DISPOSAL: ALERT AREA RADIUS 300M", "fir": "RJJJ", "point": (139.8, 35.6)}

    def setUp(self):
        self.b, self.ch = sg.new_baseline("2026-08-01"), {}
        self.b["first"] = {"RJJJ": 0, "RJ": 0}              # 110 days of history at DAY0, none of these before
        self.now = DAY0

    def bomb(self, loc, **kw):
        return feat("A0001/26", loc=loc, nid="N" + loc, **{**self.BOMB, **kw})

    def test_every_location_takes_the_first_judgement(self):
        r = sg.update(self.b, self.ch, [self.bomb("RJTT"), self.bomb("RJAA")], self.now)
        self.assertEqual((r["new"], r["other_location"]), (1, 1))
        self.assertEqual({c["ra"] for c in self.ch.values()}, {"rare"}, "the second location is the same NOTAM")
        store = {nms.key(f): f for f in (self.bomb("RJTT"), self.bomb("RJAA"))}
        out, tiers = sg.ranked(store, self.b, self.ch, self.now, country=None)
        self.assertEqual(tiers["significant"], 1)
        self.assertIn("0 earlier", out[0]["properties"]["significance"]["rarity_basis"])

    def test_rechained_after_lost_chains_keeps_its_rarity(self):
        f = self.bomb("RJTT")
        sg.update(self.b, self.ch, [f], self.now)
        self.assertEqual(sg.assess(f, self.b, self.ch, self.now, country=None)["tier"], "significant")
        lost = {}
        r = sg.update(self.b, lost, [f], self.now + timedelta(hours=2), counted_before=self.b["updated_at"])
        self.assertEqual(r["rechained"], 1)
        self.assertEqual(sg.assess(f, self.b, lost, self.now + timedelta(hours=2), country=None)["tier"],
                         "significant")
        # an older count of the same kind still counts: the NOTAM takes only its own count off
        self.b["counts"]["RJJJ|WD|hazard_to_people"]["50"] = 1
        self.assertEqual(sg.rarity(self.b, "RJJJ", "WD", "hazard_to_people", 110, own_day=110)[1][1], 1)

    def test_only_its_own_count_is_taken_off(self):
        # 0.1 read a VIP movement in this list of flights and counted the NOTAM there; the one count under "unknown" is
        # another NOTAM's
        f = feat("Q0001/26", q="QRPCA", fir="RJJJ", text="AIRSPACE CLSD. FLW FLT NOT AFFECTED: VIP FLT")
        self.b["counts"] = {"RJJJ|RP|scheduled_and_routine": {"110": 1}, "RJJJ|RP|unknown": {"60": 1}}
        self.assertEqual(sg.rarity(self.b, "RJJJ", "RP", "unknown", 120, own_day=110)[1][1], 1)
        lost, later = {}, self.now + timedelta(days=10)
        sg.update(self.b, lost, [f], later, counted_before=nms.iso(later))
        self.assertEqual(lost["Q0001/26|RJJJ|RJJJ"]["rn"][:2], ["RJJJ", 1])
        # a NOTAM issued just before midnight and counted after it is still not judged against itself
        night = self.bomb("RJTT", lu="2026-11-18T23:50:00.000Z")
        sg.update(self.b, {}, [night], self.now)
        lost = {}
        sg.update(self.b, lost, [night], later, counted_before=self.b["updated_at"])
        self.assertEqual(lost[nms.key(night)]["ra"], "rare")

    def test_unchained_after_lost_chains_is_judged_without_itself(self):
        f = self.bomb("RJTT")
        sg.update(self.b, self.ch, [f], self.now)
        self.b["rechain_before"] = self.b["updated_at"]
        s = sg.assess(f, self.b, {}, self.now + timedelta(hours=2), country=None)
        self.assertEqual((s["rarity"], s["tier"]), ("rare", "significant"))


class LostCacheLane(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.saved = (common.DATA, nms.CACHE, nms.STORE, nms.OUT)
        common.DATA = t / "data"
        nms.CACHE, nms.STORE, nms.OUT = t / "cache", t / "cache" / "store.json.gz", t / "cache" / "out"

    def tearDown(self):
        common.DATA, nms.CACHE, nms.STORE, nms.OUT = self.saved
        self.tmp.cleanup()

    def test_the_bulk_after_a_lost_cache_counts_nothing_twice(self):
        a, b2 = feat("A0001/26"), feat("A0002/26", lu="2026-11-19T13:00:00.000Z")
        nms.update_significance([a], DAY0, env={}, mode="bulk")
        nms.chains_path().unlink()                                      # the Actions cache is lost
        out = nms.update_significance([b2], DAY0 + timedelta(hours=2), env={}, mode="delta")
        self.assertTrue(out["chains_rebuilt"])
        out = nms.update_significance([a, b2], DAY0 + timedelta(hours=26), env={}, mode="bulk")
        self.assertEqual((out["counts"]["rechained"], out["counts"]["new"]), (1, 0))
        b, _ = nms.load_significance()
        self.assertEqual(b["counts"]["UUWV|RT|unknown"], {"0": 2}, "A0001 and A0002 once each")
        self.assertNotIn("rechain_before", b, "the bulk chained every held NOTAM again")

    def test_chains_saved_apart_from_the_baseline_are_lost_chains(self):
        a = feat("A0001/26")
        nms.update_significance([a], DAY0, env={}, mode="bulk")
        old = (common.DATA / nms.SIG_BASELINE).read_text(encoding="utf-8")
        out = nms.update_significance([feat("A0002/26", lu="2026-11-19T13:00:00.000Z")], DAY0 + timedelta(hours=1),
                                      env={}, mode="delta")
        self.assertNotIn("chains_rebuilt", out)
        (common.DATA / nms.SIG_BASELINE).write_text(old, encoding="utf-8")   # the data push failed; the cache saved
        self.assertIsNone(nms.load_significance()[1])
        out = nms.update_significance([feat("A0002/26", lu="2026-11-19T13:00:00.000Z")], DAY0 + timedelta(hours=2),
                                      env={}, mode="delta")
        self.assertTrue(out["chains_rebuilt"])
        self.assertEqual(out["counts"]["new"], 1, "A0002 counted now, where the failed push lost its count")

    def test_rebuild_from_published_keeps_the_ranked_notams(self):
        ranked = feat("A0009/26", q="QWHLW", text="UXO DISPOSAL")
        ranked["properties"]["significance"] = {"tier": "notable"}
        files = {"index.json": {"subsets": [{"name": "launch-areas", "file": "launch-areas.json"}],
                                "significance": {"file": "significant.json", "status": "ok"}},
                 "launch-areas.json": {"type": "FeatureCollection", "features": []},
                 "significant.json": {"type": "FeatureCollection", "features": [ranked]}}
        store, _ = nms.from_published(lambda url: files[url[len(nms.PUBLISHED):]])
        self.assertEqual(list(store), [nms.key(ranked)])
        self.assertNotIn("significance", store[nms.key(ranked)]["properties"], "judged again, not copied")


if __name__ == "__main__":
    unittest.main()
