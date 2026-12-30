"""Significance of international NOTAMs (method tic-significance-0.2, Cordon's part: cause, rarity, dynamics, tier).

The method is tic-doctrine's docs/significance.md: a closure or warning is the footprint of an event, so it is ranked
by the event (what caused it, how rare that is here, how the chain behaves), not by its shape. This module does the
first part for the FAA NMS-API's international NOTAMs (classification INTL), from what Cordon alone knows. Coincidence
(other lines at the same place and time) and consequence (people and sites inside) come later, from COP, so the tier
here never uses them.

Which NOTAMs: international ones whose ICAO Q-code subject (letters 2-3 of NMS's selectionCode, else of the Q) line)
is a restriction or warning in SUBJECTS. Everything else is out of scope and never ranked.

Steps, each writing its reasons:
  - cause(): the Q-code subject comes first. WM, WE, RD and RA are military and test (CODE_CAUSE), but an RA area whose
    words give a search and rescue, another disaster response or weather modification takes that cause. WH, WD and WR
    are a hazard to people only with ordnance, structure-demolition, evacuation or release words (CODE_HAZARD) and
    without a routine-work or training word. Else quarry, mine, avalanche, construction and survey blasting and
    spraying are scheduled and routine (CODE_ROUTINE), a military or training word makes the notice military and test
    (CODE_MILITARY), and the rest take CODE_DEFAULT. RT, RR, RP and WU take their cause from the NOTAM's own words
    alone (NOTAM_WORDS, in order). In RT, RR and RA a military word before a hazard or disaster word wins
    (MILITARY_FIRST), and before a public event or a VIP movement only a stated military purpose does (MIL_PURPOSE). A
    medical evacuation is no evacuation (MED_EVAC), and the flights in a list that a NOTAM lets through set no cause
    (unexempt()). Fireworks under WD or WH are scheduled and routine. Space words (nms.LAUNCH_WORDS, see space())
    make it space operations, which Launch owns, and a GNSS subject (G) is Noisefloor's: both are excluded from the
    ranking.
  - the baseline (new_baseline(), update(); small, committed, never pruned): counts of new NOTAMs per (region,
    subject, cause group) per day, where the region is the FIR (affectedFir, else location) and the wider scope its
    ICAO prefix (first two letters; a prefix, not a country; its count is the sum of its regions'); each scope's
    first day (its history starts the first day any international NOTAM is seen there); half-octave histograms of
    area and duration per (region, subject).
  - the chains (working state, beside the baseline, pruned CHAIN_KEEP_DAYS after a chain ends; rebuildable from the
    permanent archive): one entry per ranked NOTAM held, keyed as the store keys it (number, FIR, location). "o" is
    the number of the chain's first NOTAM, None when it is not known; it is recorded and not published. A NOTAM counts
    once, when its chain starts: the same version seen again, a later version, a copy for another location, or a
    replacement of a NOTAM already chained does not count again.
  - rarity(): rare (none), uncommon (at most two) or common, for the same subject and cause group, against the 365
    days before the NOTAM was first seen (or the whole history, if shorter), at the narrowest scope with at least
    MIN_HISTORY_DAYS of history; before that, history_short with the count and the days held.
  - dynamics along a chain: a replacing NOTAM (type R, naming the one it replaces) or a cancel (type C): date_slips
    (start moved later before the earlier start was reached: a postponement, not a day-by-day re-activation),
    extended (end moved later), enlarged (the Q) radius at least ENLARGE_NM larger and the area at least ENLARGE_AREA
    times as large, never from a 000 radius; or the ceiling at least ENLARGE_FL higher, never from or to 999),
    cancelled_early.
  - large(): area (the Q) line circle) above the (region, subject)'s 95th percentile, once the region has
    MIN_HISTORY_DAYS of history and MIN_SIZE_N are held.
  - notam_tier(): significant only for a rare hazard-to-people cause, or a rare disaster response with a Q) radius of
    at least SIG_DISASTER_RADIUS_NM (999, a whole flight region, included); notable for rare, a hazard-to-people cause,
    two or more date slips, or (for a known cause that is not scheduled) enlarged (not WU) or large for region on an
    RT, RP or RD area; scheduled and unknown causes never above notable; the rest routine.
  - country_of(): the country a reader is told is the one at the centre the Q) line gives (see centre()).

The radius, the ceiling and the centre come from the Q) line of the ICAO text, and from NMS's own fields only when that
line does not give them: NMS puts 999 in maximumFl for most notices, whatever their Q) line says.

Method 0.2 (30 Dec 2026) corrects these faults of 0.1. A word in a list of flights a NOTAM lets through set the cause
(unexempt()). A search for a missing person or a weather-modification flight in an RA area read as military, and so
did a presidential movement (14 CFR 91.141). A hospital named Royal read as a VIP movement. A corrected radius, a small
change or the 999 in maximumFl read as "enlarged". The country was read under the first point of the drawn circle.

Other lanes (tfrsig.py, ngasig.py, fedreg.py, epa.py, dvids.py) use METHOD, WORDS and tier(), which stay as 0.1 has
them. The NOTAM ranking uses NOTAM_METHOD, NOTAM_WORDS and notam_tier().

Rarity and size are judged once, when a NOTAM is first seen, against the history before it, and kept on its chain,
so a later burst of the same kind does not make the first one common after the fact.

Standard library only, except that centre() and country_of() use the tic_doctrine kit's geography. Pure functions: the
lane (cordon/nms.py) loads, updates and stores the baseline and chains.
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta

from . import nms

METHOD = "tic-significance-0.1"          # what the other lanes use: WORDS and tier()
NOTAM_METHOD = "tic-significance-0.2"    # the NOTAM ranking
FORMAT = "cordon-significance-baseline/2"
MIN_HISTORY_DAYS = 90      # a scope's rarity label needs this much history (the note's rule)
WINDOW_DAYS = 365          # rarity counts over the year before (or the whole history, if shorter)
MIN_SIZE_N = 30            # "large for region" needs this many NOTAMs of the subject held in the region (and the
                           # region MIN_HISTORY_DAYS of history)
LARGE_PCT = 0.95           # ... and means an area above their 95th percentile
ENLARGE_NM = 2             # "enlarged": the radius grew by at least 2 NM (Q) lines give whole NM, so 1 can be rounding)
ENLARGE_AREA = 1.5         # ... and the area to at least 1.5 times, ...
ENLARGE_FL = 20            # ... or the ceiling rose by at least 20 flight levels (2,000 ft)
SIG_DISASTER_RADIUS_NM = 5  # a disaster-response NOTAM is significant only over at least this Q) radius
CHAIN_KEEP_DAYS = 16     # an ended chain is kept as long as the store keeps an ended NOTAM (nms.ENDED_KEEP_DAYS)
NM_KM = 1.852

# The ICAO Q-code subjects ranked (restrictions and warnings; the note's table, counts on 19 Nov 2026).
SUBJECTS = {"RT": "temporary restricted area", "WU": "unmanned aircraft", "RD": "danger area", "RR": "restricted area",
            "RA": "airspace reservation", "WE": "exercise", "WM": "missile, gun or rocket firing", "WH": "blasting",
            "RP": "prohibited area", "WD": "demolition of explosives", "WR": "radioactive or toxic materials"}
# Subjects whose code sets the cause (the publisher chose it, as a US regulation number does).
CODE_CAUSE = {"WH": ("blasting", "hazard_to_people"), "WD": ("demolition of explosives", "hazard_to_people"),
              "WR": ("radioactive or toxic materials", "hazard_to_people"),
              "WM": ("missile, gun or rocket firing", "military_and_test"), "WE": ("exercise", "military_and_test"),
              "RD": ("danger area", "military_and_test"), "RA": ("airspace reservation", "military_and_test")}
AREA_SUBJECTS = ("RT", "RP", "RD")   # "large for region" lifts these to notable

FIREWORKS = re.compile(r"\b(?:FIRE ?WORKS?|PYROTECHNIC\w*)\b")
# Words in the NOTAM's own text, first match wins: (pattern, cause, cause group). Fireworks come first (a display is
# scheduled, whatever else it says), then hazard to people, disaster response, scheduled events and VIP movements (a
# VIP closure often says "security" too; the movement is the cause), security, then military.
WORDS = [
    (FIREWORKS, "fireworks", "scheduled_and_routine"),
    (re.compile(r"\b(?:DETONAT\w*|EXPLOSI\w*|DEMOLITION|BLASTING|UXO|UNEXPLODED|ORDNANCE DISPOSAL|BOMB DISPOSAL)\b"),
     "detonation or demolition", "hazard_to_people"),
    (re.compile(r"\b(?:HAZMAT|CHEMICAL\w*|RADIOLOGICAL|RADIOACTIVE|TOXIC|PLUME)\b"), "hazardous materials",
     "hazard_to_people"),
    (re.compile(r"\b(?:EVACUAT\w*|SHELTER IN PLACE)\b"), "evacuation", "hazard_to_people"),
    (re.compile(r"\b(?:FIRE ?FIGHT\w*|FOREST FIRES?|WILD ?FIRES?|BUSH ?FIRES?)\b"), "fire", "disaster_response"),
    (re.compile(r"\b(?:SEARCH AND RESCUE|SAR OPS?|RESCUE OPS?|RESCUE OPERATIONS?)\b"), "search and rescue",
     "disaster_response"),
    (re.compile(r"\b(?:DISASTER|RELIEF|HUMANITARIAN|FLOOD\w*|EARTHQUAKE)\b"), "relief operations",
     "disaster_response"),
    (re.compile(r"\b(?:VIP|VVIP|HEAD OF STATE|PRESIDENT\w*|PRIME MINISTER|STATE VISIT|ROYAL|SUMMIT)\b"),
     "VIP movement", "scheduled_and_routine"),
    (re.compile(r"\b(?:AIR ?SHOWS?|AIR DISPLAY|AEROBATIC\w*|SPORTS?|FOOTBALL|STADIUM|MARATHON|FESTIVAL|PARADE|"
                r"CELEBRATION\w*|CEREMONY|CONCERT|OLYMPIC\w*)\b"), "public event", "scheduled_and_routine"),
    (re.compile(r"\b(?:LAW ENFORCEMENT|POLICE)\b"), "law enforcement operation", "security_and_law_enforcement"),
    (re.compile(r"\b(?:SECURITY|COUNTER ?TERROR\w*|ANTI-?TERROR\w*)\b"), "security area",
     "security_and_law_enforcement"),
    (re.compile(r"\b(?:MILITARY|MIL|MISSILES?|GUNNERY|FIRING|FRNG|LIVE FIRE|ARTILLERY|MORTAR|EXERCISES?|EXER|"
                r"MANOEUVRES?|MANEUVERS?|AIR DEFEN[CS]E|SHOOTING|BOMBING)\b"), "military operation",
     "military_and_test"),
]
# The NOTAM ranking reads four things in the words differently: the FAA's legal basis for a presidential movement (its
# notice for West Palm Beach also names firefighting and military aircraft, among those it lets in: A3173/26, KZMA),
# more ways to say a search and rescue, weather modification, and "royal" only for a movement of the royal family (the
# Royal Perth Hospital in F4644/26, YMMM, is an address).
_VIP_BASIS = (re.compile(r"\b(?:14 CFR (?:SECTION |PART )?)?91\.141\b"), "VIP movement", "scheduled_and_routine")
_SAR = (re.compile(r"\b(?:SEARCH AND RESCUE|SEARCH & RESCUE|SAR OPS?|SAR ACT\w*|RESCUE OPS?|RESCUE OPERATIONS?|"
                   r"MISSING PERSONS?|PERSONS? IN THE WATER)\b"), "search and rescue", "disaster_response")
_WEATHER = (re.compile(r"\b(?:WEATHER MODIFICATION|CLOUD SEEDING|RAIN ENHANCEMENT|RAINMAKING)\b"),
            "weather modification", "scheduled_and_routine")
_VIP = (re.compile(r"\b(?:VIP|VVIP|HEAD OF STATE|PRESIDENT\w*|PRIME MINISTER|STATE VISIT|SUMMIT|"
                   r"ROYAL (?:VISIT|FAMILY|MOVEMENT|FLIGHT|FLT))\b"), "VIP movement", "scheduled_and_routine")
NOTAM_WORDS = [_VIP_BASIS] + [x for w in WORDS for x in ([_WEATHER, _VIP] if w[1] == "VIP movement" else
                                                         [_SAR] if w[1] == "search and rescue" else [w])]
# WH (blasting), WD (demolition of explosives) and WR (radioactive or toxic materials) are a hazard to people only
# with words for ordnance, the demolition of a structure, an evacuation or a release; without them most are quarry,
# mine and avalanche-control blasting, explosives training, or forest and crop spraying (measured 19-25 Nov 2026:
# 102 of 111 such notices). Then, in order: routine work words (scheduled and routine), military words (military and
# test), else CODE_DEFAULT.
CODE_HAZARD = re.compile(r"\b(?:DETONAT\w*|UXO|UXB|UNEXPLODED|ORDNANCE|BOMBS?|MUNITIONS?|AMMUNITIONS?|EOD|"
                         r"DEMOLITION OF (?:THE|A|AN)\b|DEMOLISH\w*|CHIMNEYS?|COOLING TOWERS?|BUILDINGS?|BRIDGES?|"
                         r"STRUCTURES?|EVACUAT\w*|SHELTER IN PLACE|LEAK\w*|PLUME|SPILL\w*|HAZMAT)\b")
CODE_ROUTINE = [
    (re.compile(r"\b(?:QUARR\w*|MINES?|MINING|OPEN PIT|OPENCAST)\b"), "quarry or mine blasting"),
    (re.compile(r"\bAVALANCHE\b"), "avalanche control"),
    (re.compile(r"\b(?:ROADS?|CONSTRUCTION|TUNNEL\w*|SEISMIC|SURVEY)\b"), "construction or survey blasting"),
    (re.compile(r"\b(?:FOREST TREATMENT|AERIAL TREATMENT|TREATMENT|SPRAY\w*|AGRICULTUR\w*|PLANTATIONS?|CROPS?|"
                r"PESTICIDE\w*|LOCUST\w*)\b"), "forest or crop spraying"),
]
CODE_MILITARY = re.compile(r"\b(?:MILITARY|MIL|TRG|TRAINING|FIRING|FRNG|EXERCISES?|EXER|RANGE)\b")
TRAINING = re.compile(r"\b(?:TRG|TRAINING)\b")
# A medical evacuation (a casualty flown out) is not an evacuation of people from a hazard: "MEDICAL EMERG EVACUATION
# (MEDEVAC)" in an Australian military area's list of purposes (E4492/26, YMMM, 26 Nov 2026). MEDEVAC, CASEVAC and
# AEROMEDICAL are single words and never match EVACUAT. The phrase is set aside before the cause words are read.
MED_EVAC = re.compile(r"\b(?:MEDICAL|AEROMEDICAL|AERO-MEDICAL|MED|CASUALTY|CASUALTIES|PATIENTS?)\s+"
                      r"(?:(?:EMERG\w*|AIR)\s+)?EVACUAT\w*")
# RT, RR and RA areas: a military word before the hazard-to-people or disaster word names the area's use, and the
# hazard word is something done inside it ("ACT DUE MIL FLYING ... FOR SAR, ... FLOOD OR FIRE RELIEF"; "THIS NOTAM
# APPLIES ONLY TO THE MIL ACFT EQUIPPED WITH EED (ELECTRO EXPLOSIVE DEVICE)", E4739/26, RKRR).
MILITARY_FIRST = ("RT", "RR", "RA")
# Before a public event or a VIP movement only a stated military purpose does so: "'CRUCEY' FOR MIL ACT ... ACT
# SUSPENDED: AEROBATICS 6206" (R3114/26, LFFF). The purpose has to name an activity: a military parade is an event.
MIL_PURPOSE = re.compile(
    r"\b(?:FOR|DUE(?:\s+TO)?)\s+(?:MIL|MILITARY)\s+(?:(?:AIR|ACFT|AIRCRAFT|AVIATION|UAS|UAV|UNMANNED|PJE|LIVE)\s+)*"
    r"(?:ACT|ACTIVIT(?:Y|IES)|EXER|EXERCISES?|OPS|OPERATIONS?|TRG|TRAINING|FLYING|FIRING|FRNG)\b")
CODE_DEFAULT = {"WH": ("blasting, no hazard words", "scheduled_and_routine"),
                "WD": ("demolition of explosives, no hazard words", "military_and_test"),
                "WR": ("radioactive or toxic materials, no hazard words", "unknown")}
# nms.LAUNCH_WORDS (Launch's candidate words) also catch military firing ("MISSILE", "ROCKET"), model rockets, the
# "SPACE FLT" inside "AIRSPACE FLT" and "STAGE". A launch-word hit makes a NOTAM space operations only when it is
# one of the space phrases themselves, or a rocket launch, or a rocket with a stage.
WEAK_LAUNCH = {"MISSILE", "ROCKET", "STAGE"}
ROCKET_LAUNCH = re.compile(r"\bROCKET\b.{0,40}\bLAUNCH|\bLAUNCH\w*\b.{0,40}\bROCKET\b", re.S)
MODEL_ROCKET = re.compile(r"\bMODEL ROCKETS?\b")


# ---------- one NOTAM ----------

def subject(m: dict, text: str | None = None) -> str:
    """The Q-code subject (letters 2-3): NMS's selectionCode, else the ICAO text's Q) line."""
    sc = (m.get("selectionCode") or "").strip()
    if len(sc) >= 3:
        return sc[1:3].upper()
    hit = nms.QLINE.search(text or "")
    return hit.group(1)[1:3] if hit else ""


def candidate(f: dict) -> bool:
    """An international NOTAM (classification INTL) of a ranked subject, not a cancellation."""
    m = nms.meta(f)
    return m.get("classification") == "INTL" and m.get("type") != "C" and subject(m, nms.icao_text(f)) in SUBJECTS


def space(text: str) -> str | None:
    """The launch words that make a NOTAM space operations (Launch's), or None. See WEAK_LAUNCH."""
    t = (text or "").upper()
    hits = []
    for h in nms.LAUNCH_WORDS.finditer(t):
        w = h.group(0)
        if w.startswith("SPACE") and t[max(0, h.start() - 3):h.start()] == "AIR":
            continue                                    # AIRSPACE FLT, AIRSPACE VEHICLE...
        hits.append(w)
    strong = [w for w in hits if w not in WEAK_LAUNCH]
    if strong:
        return strong[0]
    if "ROCKET" in hits and not MODEL_ROCKET.search(t) and ("STAGE" in hits or ROCKET_LAUNCH.search(t)):
        return "ROCKET LAUNCH" if ROCKET_LAUNCH.search(t) else "ROCKET, STAGE"
    return None


# ---------- the flights a NOTAM lets through ----------
#
# Exemptions and permissions name flights a NOTAM does not stop, and those are not its cause: "RESTRICTIONS NOT AFFECT:
# - VIP FLT AND SUPPORTING FLT" (H6295/26, UUWV), "OVERFLIGHT CLEARED ONLY ... CORPS OF STATE SECURITY" (D6812/26,
# LECB), "EXCEPT STATE, SPECIAL, HUMANITARIAN, SAR ... FLT" (D4489/26, LRBB), "MIL/POLICE/HOSP/SAR EXEMPTED" (A8733/26,
# ENOR). In Cordon's archive to 15 Dec 2026, 23 of 25 disaster-response causes came from such lists. unexempt() finds
# the lists and blanks the words in them that can name a flight (KIND). Every other word still counts, so a hazard to
# people or an exercise named beside the flights keeps its reading.

_FLIGHT = r"(?:FLTS?|FLIGHTS?|ACFTS?|AIRCRAFT|TFCS?|TRAFFIC|HEL|HELICOPTERS?|MISSIONS?|HEMS|MEDEVAC)\b"
# A line runs on when it ends in a comma, a slash or one of these words, or when the next one starts with AND or OR. Any
# other line break can end an item.
BREAK = re.compile(r"(?<![,/])(?<![ /](?:OR|TO|OF|BY|IN|WI|FM))(?<![ /](?:AND|FOR|THE))\n(?!(?:AND|OR)\b)")
# The cause words that name a flight by themselves, and those that do so only before a word for flights, alone or in a
# list with AND or OR on the same line ("EVACUATION AND FIRE FIGHTING FLT"). The name of another area is no cause either
# ("EXC ZRT 'LE TOUQUET AIR SHOW'", R2484/26, LFXX).
_KIND = (r"\b(?:V?VIP|HEAD OF STATE|PRESIDENT\w*|PRIME MINISTER|ROYAL|LAW ENFORCEMENT|POLICE|SECURITY|MIL|MILITARY|"
         r"AIR DEFEN[CS]E|SEARCH (?:AND|&) RESCUE|SAR|RESCUE|(?:(?:FOREST|WILD|BUSH) ?)?FIRE ?(?:FIGHT|BOMB)\w*|"
         r"FIGHTING \w+ FIRES?|DISASTER|(?:FLOOD )?RELIEF|HUMANITARIAN)\b")
_ITEM = rf"(?:{_KIND}|STATE|HOSP\w*|MED\w*|EMERG\w*)"
_BEFORE_FLIGHTS = (r"\b(?:EVACUAT\w*|EOD|(?:BOMB|ORDNANCE|UXO) DISPOSAL|HAZMAT|TRG|TRAINING|SURVEY|SPRAY\w*|"
                   rf"AGRICULTUR\w*|SPORTS?)(?=(?:(?: ?[,/] ?{_ITEM})* (?:AND|OR) {_ITEM})? {_FLIGHT})")
# A list can also state the cause, and then these words still count. The first form is the rest of an item after DUE,
# REASON or a word for a closure. The second is a kind of flight with a word for an event ("VIP MOVEMENT", "MIL TRG").
# The third is a kind of flight at work, at the start of a line or a sentence ("SAR OPS").
_EVENT = (r"(?:ACT|ACTIONS?|ACTIVIT(?:Y|IES)|OPERATION|TRG|TRAINING|FLYING|MOVEMENTS?|MOV|VISITS?|EVENTS?|THREATS?|"
          r"AREA|ZONE|REASONS?|MEASURES|EXPECTED|IN PROGRESS|(?:WILL )?TAK(?:E|ING) PLACE)\b")
_BETWEEN = rf"\s(?:(?:AIR|AVIATION|UAS|UAV|UNMANNED|PJE|LIVE|OPS|OPERATIONS|{_FLIGHT})\s)*"
KIND = re.compile(
    rf"(?P<stated>\b(?:DUE\b(?!\s+REGARD)|(?:REASON|CLSD|CLOSED|PROHIBITED|FORBIDDEN|SUSPENDED)\b)"
    rf"(?:(?!{BREAK.pattern})[^,;])*|{_KIND}{_BETWEEN}{_EVENT}(?! {_FLIGHT})|"
    rf"(?:^|(?<=\. )|(?<={BREAK.pattern})){_KIND}{_BETWEEN}(?:OPS|OPERATIONS|OPR|OPERATING|WORKING)\b)|"
    rf"{_KIND}|{_BEFORE_FLIGHTS}|\b(?:AREA|CTR|TMA|ZONE|ZRT)\s'[^']{{1,40}}'")
# What stands right after an opening phrase, right after a list mark or right before a closing phrase is let through,
# whatever it says: "EXC SAR OPS", "NOT AFFECT: 1. VIP MOVEMENT", "SAR OPS ARE EXEMPTED".
FIRST = re.compile(rf"(?:[\s:(*-]|\b(?:FOR|TO|THE|ONLY)\b)*{_KIND}")
MARKED = re.compile(rf"(?:\d ?[.)]|\n[-*]) ?{_KIND}")
LAST = re.compile(rf"{_KIND}(?:{_BETWEEN}\w+)?\s*$")
# The phrases. Those of the first group close a list ("FIRE FIGHTING AND HOSP FLT ... ARE NOT AFFECTED", E2969/26,
# LIBB) unless a colon or the flights follow them. The others open one. "NO ENTRY PERMITTED FOR" lets nothing through.
_NOT = r"(?:NOT|\w+N'T)\s+(?:BE\s+)?"
EXEMPT = re.compile(
    r"\b(?:(?P<closes>(?:(?:IS|ARE|WILL|SHALL)\s+)?(?:EXCEPTED|EXCLUDED|EXEMPT(?:ED)?|"
    rf"{_NOT}(?:AFFECTED|RESTRICTED)|ALREADY\s+HAVE\s+PRIOR\s+COORDINATION)"
    r"(?= ?(?:[.,;)\n]|$|(?:AFTER|AND|BY|DUE|DURING|FM|FROM|IF|IN|ON|WHEN|WITH)\b))"
    r"(?![^.,;\n]*:|\n(?:[-*]|1 ?[.)])))|"
    r"EXCL?\b\.?|(?:EXCEPT(?:ED|ING|IONS?)?|EXCLUD(?:ED|ING)|EXEMPT(?:ED|IONS?)?|OTHER\s+THAN|"
    rf"{_NOT}(?:APPL(?:Y|IED|ICABLE)|AFFECT(?:S|ED|ING)?|RESTRICTED)|"
    r"(?P<no>NO\s+(?:\w+\s+){0,3})?(?:OVERFL(?:IGHTS?|YING)|ENTRY|ACCESS|TRANSIT|PENETRATION)\s+"
    r"(?:(?:IS|ARE|ONLY)\s+)*(?:CLEARED|AUTHORI[SZ]ED|PERMITTED|ALLOWED)\s+(?:ONLY|FOR|TO))\b)")
# Days and hours left out of a schedule are no exemption: "DAILY 0600-1430 EXC SUN AND PUBLIC HOL ...: MISSILE FRNG"
# (A3190/26, FAJA).
_MONTH = (r"(?:JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUNE?|JULY?|AUG(?:UST)?|SEPT?(?:EMBER)?|"
          r"OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)")
SCHEDULE = re.compile(
    r"\s+(?:(?:ON|THE|FOR|FROM|FM|BTN|BETWEEN|DURING|DAILY|DLY|AND|PUBLIC|PUB|NATIONAL|LEGAL|BANK|STATE|LOCAL|"
    rf"RELIGIOUS|\d{{4}}|{_MONTH})\s+)*(?:(?:MON|TUES?|WED(?:NES)?|THU(?:RS)?|FRI|SAT(?:UR)?|SUN)(?:DAYS?|S)?|"
    rf"HOL(?:S|IDAYS?)?|WEEK-?ENDS?|{_MONTH}\s+\d{{1,2}}|\d{{1,2}}(?:\s*(?:[-,/]|AND|TO)\s*\d{{1,2}})*\s+{_MONTH}|"
    r"\d{2}:?\d{2}\s*(?:UTC|Z)?\s*(?:-|TO|AND)\s*\d{2}:?\d{2})\b")
# A list ends at the number of a list or of a line, at a full stop that closes a word, or at a blank line. A list with
# numbers or dashes of its own goes on while its next item follows ("1. VIP FLT ... SUPPORT. 2. INTL AND DOM FLT").
_NUMBER = r"(?<![^\s,;:])(?:\d{1,2}\s?\.|(?<!\d\s)\d{1,2}\s?\))(?=\s*[A-Z'(-])"
STOP = re.compile(rf"{_NUMBER}|(?<=[^\s.])\.(?=\s|$)|\n[ \t\r]*\n|"
                  r"\n[ \t]*(?:\d{1,2}\s*[-/]|\d{1,2}(?:\.\d{1,2})+\b[.)-]?)\s*(?=[A-Z'(])")
ABBREVIATION = re.compile(r"(?:\b(?:NO|NR|TEL|ART|ST)|\.[A-Z])$")
_MARK = r"(?:(\d{1,2})\s?([.)])|([-*]|(?<=\s)\.))\s*(?=[A-Z'(])"
OWN_LIST = re.compile(rf"(?:(?:(?!\n\s*\n|\bRMK\b)[^.:]){{0,60}}:)?\s*{_MARK}")
NEXT_ITEM = re.compile(rf"\.?\s*{_MARK}")
# The words that name flights, and a line that starts with a kind of flight of its own ("SKED FLT NOT AFFECTED").
NAMED = re.compile(rf"{_KIND}|\b{_FLIGHT}")
ANOTHER = re.compile(rf"(?!{_FLIGHT})[^,;]*\b{_FLIGHT}")
# The words that say what is closed. No list is read back over them: "AIRSPACE CLSD FOR VIP FLT, SKED FLT NOT
# AFFECTED" is a VIP movement.
CLOSED = re.compile(r"\b(?:CLSD|CLOSED|CLOSURE|PROHIBITED|FORBIDDEN|SUSPENDED|RESTRICT(?:ED|IONS?)|RESERVED|SEGREGATED|"
                    r"DANGER(?:OUS)?|(?<!THE )(?:AREAS?|AIRSPACE|ZONES?)|ESTABLISHED|ACTIVATED|DUE)\b")
# Lines that start with a dash and name flights, scheduled, international or domestic ones among them, are such a list
# without any phrase (Q4024/26, ULLL).
_LINE = r"(?:(?!\.[ \t]+\S)[^\n])*"
FLIGHT_LINES = re.compile(rf"(?:(?:^|\n)[ \t]*-{_LINE}\b{_FLIGHT}{_LINE}){{2,}}")
SCHEDULED = re.compile(r"\b(?:SKED|SCHEDULED|INTL|INTERNATIONAL|DOM|DOMESTIC)\b")


def _list_start(text: str, a: int) -> int:
    """Where the list that a phrase at a closes starts: at the phrase's own line, or at its sentence when the lines
    before are part of the list, and never before the words for a closure. The lines before are part of it when the
    last of them runs on. They also are when they name two flights or more, unless they hold no comma and the phrase's
    own line starts with another kind of flight."""
    lo = max([0] + [c.end() for c in re.compile(r":\s+(?=\S)|[,;\n] ?(?:ALL )?OTHER\b").finditer(text, 0, a)] +
             [s.end() for s in STOP.finditer(text, 0, a) if not ABBREVIATION.search(text, 0, s.start())])
    line = text.rfind("\n", lo, a) + 1
    before, own = text[lo:line], text[line:a]
    named = [i for i in re.split(r"[,/(]|\b(?:AND|OR)\b", before) if NAMED.search(i)]
    if line and own.strip() and BREAK.match(text, line - 1) and (
            len(named) < 2 or "," not in before and ANOTHER.match(own)):
        lo = line
    for c in CLOSED.finditer(text, lo, a):
        item = re.compile(rf"[,;]|\s-\s|{BREAK.pattern}").search(text, c.end(), a)
        lo = item.end() if item else a
    return lo


def _list_end(text: str, phrase: re.Match) -> int:
    """Where the list that a phrase opens ends (see STOP), at the latest at the bracket that the phrase stands in."""
    own = OWN_LIST.match(text, phrase.end())
    n = int(own[1] or 0) if own else 0
    end = len(text)
    for s in STOP.finditer(text, own.end() if own else phrase.end()):
        nxt = NEXT_ITEM.match(text, s.start())
        if own and nxt and (nxt[2] or nxt[3]) == (own[2] or own[3]) and int(nxt[1] or n) in (n, n + 1):
            n = int(nxt[1] or n)
        elif not ABBREVIATION.search(text, phrase.end(), s.start()):
            end = s.start()
            break
    if text.rfind("(", 0, phrase.start()) > text.rfind(")", 0, phrase.start()):
        depth = 0
        for i in range(phrase.end(), end):
            depth += (text[i] == "(") - (text[i] == ")")
            if depth < 0:
                return i
    return end


def unexempt(text: str) -> str:
    """The text with the kinds of flight blanked in its lists of flights let through (runs of blanks become one)."""
    text = "\n".join(" ".join(line.split()) for line in text.strip().split("\n"))
    out = list(text)

    def blank(a: int, b: int) -> None:
        out[a:b] = [c if c == "\n" else " " for c in out[a:b]]

    lists = [m.span() for m in FLIGHT_LINES.finditer(text) if SCHEDULED.search(m[0]) and not CLOSED.search(m[0])]
    for m in EXEMPT.finditer(text):
        if m["closes"]:
            lists.append((_list_start(text, m.start()), m.start()))
            edges = [LAST.search(text, *lists[-1])]
        elif m["no"] or SCHEDULE.match(text, m.end()):
            continue
        else:
            lists.append((m.end(), _list_end(text, m)))
            edges = [FIRST.match(text, *lists[-1]), *MARKED.finditer(text, *lists[-1])]
        for e in filter(None, edges):
            blank(*e.span())
    for a, b in lists:
        for k in KIND.finditer(text, a, b):
            if not k["stated"]:
                blank(*k.span())
    return "".join(out)


def cause(f: dict) -> dict:
    """{cause, cause_group, cause_basis, excluded}: the Q-code subject first, then the NOTAM's own words.
    excluded names the program that owns the NOTAM (Launch for space operations, Noisefloor for GNSS), else None."""
    m, icao = nms.meta(f), nms.icao_text(f)
    subj = subject(m, icao)
    text = (m.get("text") or icao or "").upper()
    code = f"Q-code {subj}" + (f" ({SUBJECTS[subj]})" if subj in SUBJECTS else "")
    if subj[:1] == "G":
        return {"cause": "GNSS", "cause_group": "gnss", "cause_basis": [code], "excluded": "noisefloor"}
    sp = space(text)
    if sp:
        return {"cause": "space operations", "cause_group": "space_operations",
                "cause_basis": [code, "text: " + sp], "excluded": "launch"}
    text = unexempt(MED_EVAC.sub(" MEDEVAC ", text))
    words = None
    for pat, c, g in NOTAM_WORDS:
        hit = pat.search(text)
        if hit:
            words = (c, g, "text: " + hit.group(0))
            break
    if words and subj in MILITARY_FIRST and words[1] != "military_and_test":
        pat, c, g = NOTAM_WORDS[-1]
        mil = (pat.search(text) if words[1] in ("hazard_to_people", "disaster_response") else
               MIL_PURPOSE.search(text) if words[0] in ("public event", "VIP movement") else None)
        if mil and mil.start() < hit.start():
            words = (c, g, "text: " + mil.group(0))
    if subj in CODE_CAUSE:
        c, g = CODE_CAUSE[subj]
        if subj in ("WD", "WH") and words and words[0] == "fireworks":
            return {"cause": "fireworks", "cause_group": "scheduled_and_routine", "cause_basis": [code, words[2]],
                    "excluded": None}
        if subj in CODE_DEFAULT:
            return dict(_hazard_code(subj, c, code, text), excluded=None)
        if subj == "RA" and words and (words[1] == "disaster_response" or words[0] == "weather modification"):
            # an airspace reservation is held for many uses: a search for a missing person (A4391/26, LGGG;
            # M5322/26, EHXX) or weather-modification flights (A4429/26, WIIF) are not military
            return {"cause": words[0], "cause_group": words[1], "cause_basis": [code, words[2]], "excluded": None}
        basis = [code] + ([words[2]] if words and words[1] == g else [])   # words never override the code's group
        return {"cause": c, "cause_group": g, "cause_basis": basis, "excluded": None}
    if words:
        return {"cause": words[0], "cause_group": words[1], "cause_basis": [code, words[2]], "excluded": None}
    return {"cause": "unknown", "cause_group": "unknown", "cause_basis": [code, "no cause words"], "excluded": None}


def _hazard_code(subj: str, c: str, code: str, text: str) -> dict:
    """WH, WD, WR: a hazard to people only with hazard words and no routine work or training words (see
    CODE_HAZARD); else routine work, military, or CODE_DEFAULT."""
    hz = CODE_HAZARD.search(text)
    routine = next(((pat.search(text), name) for pat, name in CODE_ROUTINE if pat.search(text)), None)
    mil = CODE_MILITARY.search(text)
    if hz and not routine and not TRAINING.search(text):
        return {"cause": c, "cause_group": "hazard_to_people", "cause_basis": [code, "text: " + hz.group(0)]}
    if routine:
        return {"cause": routine[1], "cause_group": "scheduled_and_routine",
                "cause_basis": [code, "text: " + routine[0].group(0)]}
    if mil:
        return {"cause": c + " (military)", "cause_group": "military_and_test", "cause_basis": [code, "text: " +
                                                                                               mil.group(0)]}
    dc, dg = CODE_DEFAULT[subj]
    return {"cause": dc, "cause_group": dg, "cause_basis": [code, "no hazard words"]}


def region(m: dict) -> str:
    """The FIR (affectedFir), else the location."""
    return (m.get("affectedFir") or m.get("location") or m.get("icaoLocation") or "").strip().upper()


def prefix(reg: str) -> str:
    """The wider scope: the region's first two ICAO letters (an ICAO prefix, not a country)."""
    return reg[:2]


Q_CENTRE = re.compile(r"(?<!\d)(\d{2})(\d{2})([NS])(\d{3})(\d{2})([EW])(\d{3})?")


def _q_line(f: dict) -> str:
    """The Q) line of the ICAO text (FIR/code/traffic/purpose/scope/lower/upper/centre and radius), or ""."""
    hit = re.search(r"Q\)[^\n]*", nms.icao_text(f) or "")
    return hit[0].upper() if hit else ""


def q_radius(f: dict) -> int | None:
    """The radius as the Q) line gives it, in NM, else NMS's radius field. 999 stands for the whole flight region."""
    hit = Q_CENTRE.search(_q_line(f))
    try:
        r = int(str(hit[7] if hit and hit[7] else nms.meta(f).get("radius")).strip())
    except ValueError:
        return None
    return r if 0 <= r <= 999 else None


def radius_nm(f: dict) -> int | None:
    """The Q) radius in NM as a size: None when there is none, and for 999, the whole flight region."""
    r = q_radius(f)
    return None if r == 999 else r


def area_km2(f: dict) -> float | None:
    """Area of the Q) line circle in km2 (the radius ICAO's Q) line gives; the drawn shape may be smaller)."""
    r = radius_nm(f)
    return _circle(r) if r is not None else None


def _circle(r: int) -> float:
    return round(math.pi * (max(r, 1) * NM_KM) ** 2, 1)


def _min(s) -> int | None:
    d = nms._dt(s) if s and not str(s).upper().startswith("PERM") else None
    return int(d.timestamp() // 60) if d else None


def hours(m: dict) -> float | None:
    """effectiveStart to effectiveEnd in hours; None for a permanent NOTAM."""
    a, b = _min(m.get("effectiveStart")), _min(m.get("effectiveEnd"))
    return round((b - a) / 60, 1) if a is not None and b is not None and b >= a else None


def ceiling(f: dict) -> int | None:
    """The upper limit as a flight level: the Q) line's, else NMS's maximumFl. (NMS gives 999 in most notices, whatever
    their Q) line says.) 999 stands for no limit and for no answer."""
    q = nms.QLINE.search(nms.icao_text(f) or "")
    v = int(q[3]) if q else nms._fl(nms.meta(f).get("maximumFl"), -1)
    return v if v >= 0 else None


# ---------- the baseline (committed, small) and the chains (working state) ----------

def new_baseline(start: str) -> dict:
    """An empty baseline whose history starts on day start (YYYY-MM-DD). Days are counted from start."""
    return {"format": FORMAT, "method": NOTAM_METHOD, "start": start, "updated_at": None, "first": {}, "counts": {},
            "sizes": {}}


def dumps(b: dict) -> str:
    """The baseline as committed: compact JSON with one region or scope per line, so a run's diff is a few lines."""
    lines = ["{"]
    keys = list(b)
    for i, k in enumerate(keys):
        end = "," if i < len(keys) - 1 else ""
        v = b[k]
        if isinstance(v, dict) and v and k in ("first", "counts", "sizes"):
            items = [f" {json.dumps(kk)}:{json.dumps(v[kk], separators=(',', ':'), sort_keys=True)}"
                     for kk in sorted(v)]
            lines.append(f"{json.dumps(k)}:{{")
            lines.append(",\n".join(items))
            lines.append("}" + end)
        else:
            lines.append(f"{json.dumps(k)}:{json.dumps(v, separators=(',', ':'))}{end}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def day_of(b: dict, when: datetime) -> int:
    """Days since the baseline's start."""
    return (when.date() - datetime.fromisoformat(b["start"]).date()).days


def _bin(v: float) -> int:
    """Half-octave bin of a positive value (bin k holds 2^(k/2) to 2^((k+1)/2))."""
    return math.floor(2 * math.log2(max(v, 1e-3)))


def _edge(k: int) -> float:
    return round(2 ** ((k + 1) / 2), 1)


def _p95_bin(hist: dict) -> tuple[int, int]:
    """(the bin holding the 95th percentile, the count)."""
    n = sum(hist.values())
    run = 0
    for k in sorted(hist, key=int):
        run += hist[k]
        if run >= LARGE_PCT * n:
            return int(k), n
    return 0, n


def _history(b: dict, scope: str, day: int) -> int | None:
    first = b["first"].get(scope)
    return day - first if first is not None else None


def large(b: dict, reg: str, subj: str, area: float | None, day: int) -> tuple[bool | None, list]:
    """Whether the area (the Q) line circle) is above the (region, subject)'s 95th percentile among the NOTAMs held
    before this one: None until the region has MIN_HISTORY_DAYS of history (as rarity) and MIN_SIZE_N are held. The
    numbers: [[p95, n]] when above, else [[n, days held]]."""
    hist = (b["sizes"].get(f"{reg}|{subj}") or {}).get("a") or {}
    n, held = sum(hist.values()), _history(b, reg, day) or 0
    if area is None or n < MIN_SIZE_N or held < MIN_HISTORY_DAYS:
        return None, [[n, held]]
    k, n = _p95_bin(hist)
    return (True, [[_edge(k), n, area]]) if _bin(area) > k else (False, [[n, held]])


def large_text(flag: bool | None, nums: list, subj: str, reg: str) -> str:
    if flag is None:
        n, held = nums[0][:2]
        return (f"{n} {subj} NOTAMs held in {reg} over {held} days; size is judged from {MIN_SIZE_N} and "
                f"{MIN_HISTORY_DAYS} days")
    if not flag:
        return f"area not above the 95th percentile of {subj} NOTAMs in {reg}"
    p, n, area = nums[0]
    return f"area {area:g} km2, above the 95th percentile (about {p:g} km2) of {n} {subj} NOTAMs in {reg}"


def _key(scope: str, subj: str, group: str) -> str:
    return f"{scope}|{subj}|{group}"


def _count(b: dict, scope: str, subj: str, group: str, lo: int, hi: int) -> int:
    """New NOTAMs of a subject and cause group in a scope from day lo to day hi. Counts are kept per region only; a
    prefix's count is the sum of its regions'."""
    if len(scope) == 2:
        tail = f"|{subj}|{group}"
        keys = [k for k in b["counts"] if k.startswith(scope) and k.endswith(tail)]
    else:
        keys = [_key(scope, subj, group)]
    return sum(v for k in keys for d, v in (b["counts"].get(k) or {}).items() if lo <= int(d) <= hi)


def rarity(b: dict, reg: str, subj: str, group: str, day: int, own_day: int | None = None) -> tuple[str, list]:
    """(label, [scope, count, days]) for a NOTAM of this subject and cause group first seen in this region on this
    day, against what the baseline held before it (the same day's earlier ones included): the region if it has
    MIN_HISTORY_DAYS of history, else its ICAO prefix if that has, else history_short with the region's count and days
    held. A scope's history starts the first day an international NOTAM of any subject was seen there.

    own_day: the day the baseline already counted this NOTAM itself (it is judged again after the chains were lost).
    That one count is taken off, so a NOTAM is never judged against itself, but only when this region, subject and
    group has a count on that day: 0.1 may have counted the NOTAM under another group."""
    counted = own_day is not None and str(own_day) in (b["counts"].get(_key(reg, subj, group)) or {})

    def count(scope: str, lo: int) -> int:
        n = _count(b, scope, subj, group, lo, day)
        return n - 1 if counted and lo <= own_day <= day else n
    for scope in (reg, prefix(reg)):
        held = _history(b, scope, day)
        if held is None or held < MIN_HISTORY_DAYS:
            continue
        win = min(WINDOW_DAYS, held)
        n = count(scope, day - win)
        return ("rare" if n == 0 else "uncommon" if n <= 2 else "common"), [scope, n, win]
    held = _history(b, reg, day) or 0
    return "history_short", [reg, count(reg, day - held), held]


def own_day(b: dict, m: dict, counted_before: str | None, key: str = "") -> int | None:
    """The baseline day a NOTAM issued before counted_before (the baseline's time when the chains were lost) was
    counted on: its issue day, no earlier than the baseline's first day. A NOTAM issued just before midnight may have
    been counted after it, so the next day is taken when only that one has a count under key (region, subject and cause
    group). None when the NOTAM was not counted before."""
    when = m.get("issued") or m.get("lastUpdated")
    if not counted_before or not when or when >= counted_before:
        return None
    d = nms._dt(when)
    if d is None:
        return None
    day, held = max(0, day_of(b, d)), b["counts"].get(key) or {}
    return day + 1 if str(day) not in held and str(day + 1) in held else day


def rarity_text(label: str, nums: list, subj: str, reg: str, group: str = "") -> str:
    scope, n, days = nums
    where = scope if scope == reg else f"ICAO prefix {scope}"
    what = f"{subj} NOTAMs" + (f" ({group.replace('_', ' ')})" if group else "")
    if label == "history_short":
        return f"{n} earlier {what} in {where} in the {days} days held; rarity needs {MIN_HISTORY_DAYS} days of history"
    return f"{n} earlier {what} in {where} in {days} days"


def _note_first(b: dict, reg: str, day: int) -> None:
    for scope in (reg, prefix(reg)):
        if scope and (b["first"].get(scope) is None or day < b["first"][scope]):
            b["first"][scope] = day


def _add(b: dict, reg: str, subj: str, group: str, day: int, area: float | None, hrs: float | None) -> None:
    c = b["counts"].setdefault(_key(reg, subj, group), {})
    c[str(day)] = c.get(str(day), 0) + 1
    s = b["sizes"].setdefault(f"{reg}|{subj}", {})
    for name, v in (("a", area), ("d", hrs)):
        if v is not None:
            h = s.setdefault(name, {})
            k = str(_bin(v))
            h[k] = h.get(k, 0) + 1


def _order(f: dict) -> tuple:
    m = nms.meta(f)
    return (m.get("lastUpdated") or m.get("issued") or "", m.get("issued") or "", m.get("number") or "")


def _permanent(m: dict) -> bool:
    return str(m.get("effectiveEnd") or "").upper().startswith("PERM")


def update(b: dict, chains: dict, feats: list[dict], now: datetime, counted_before: str | None = None) -> dict:
    """One pull's features into the baseline and the chains (sorted by lastUpdated here). Every international NOTAM
    starts its scopes' history; a ranked one starts or continues a chain and counts once, when its chain starts,
    under its cause group. A NOTAM already chained (the same version again, or a later version) is not counted
    again; a replacing one continues the chain it names (its dynamics) and is not counted; a cancel closes its chain.
    Space and GNSS NOTAMs (other programs') are neither chained nor counted.

    A date slip is a start moved later while the earlier NOTAM had not yet started (a postponement); a replacement
    issued after the earlier start (a standing area re-activated day by day) is not a slip.

    counted_before: when the chains were lost (an Actions cache miss), the baseline's last update time; a NOTAM
    issued before it was counted then, so it is chained without counting again. A NOTAM NMS lists once per location
    (one number and FIR, several locations) is one chain per location and counts once. Returns counts."""
    day = day_of(b, now)
    out = {"seen": 0, "new": 0, "replaced": 0, "cancelled": 0, "repeat": 0, "rechained": 0, "other_location": 0,
           "excluded": 0}
    held: dict = {}                                    # number|FIR -> a chain of that NOTAM
    for kk in sorted(chains):
        held.setdefault(kk.rsplit("|", 1)[0], kk)
    for f in sorted(feats, key=_order):
        m = nms.meta(f)
        if m.get("classification") != "INTL":
            continue
        reg = region(m)
        if not reg:
            continue
        _note_first(b, reg, day)
        typ, ref = m.get("type"), nms.refers(f)
        if typ == "C":
            ch = chains.get(ref) if ref else None
            if ch and ch.get("x") is None:
                t = _min(m.get("effectiveStart") or m.get("issued"))
                ch["x"] = t if t is not None else int(now.timestamp() // 60)
                ch["ce"] = bool(ch.get("e") is not None and ch["x"] < ch["e"])
                out["cancelled"] += 1
            continue
        subj = subject(m, nms.icao_text(f))
        if subj not in SUBJECTS:
            continue
        out["seen"] += 1
        k = nms.key(f)
        if k in chains:
            chains[k]["id"] = m.get("id")
            out["repeat"] += 1
            continue
        c = cause(f)
        if c["excluded"]:
            out["excluded"] += 1
            continue
        a, h, rq = area_km2(f), hours(m), radius_nm(f)
        s, e, fl = _min(m.get("effectiveStart")), _min(m.get("effectiveEnd")), ceiling(f)
        old = chains.get(ref) if typ == "R" and ref else None
        if old is not None:
            issued = _min(m.get("issued")) or int(now.timestamp() // 60)
            slip = bool(s is not None and old.get("s") is not None and s > old["s"] and issued < old["s"])
            first = old.get("o")
            ch = {**old, "id": m.get("id"), "o": first, "s": s, "e": e, "a": a, "fl": fl, "rq": rq,
                  "n": old.get("n", 1) + 1, "sl": old.get("sl", 0) + (1 if slip else 0),
                  "ex": bool(old.get("ex") or (e is not None and old.get("e") is not None and e > old["e"])
                             or (_permanent(m) and old.get("e") is not None)),
                  "eg": bool(old.get("eg") or enlarged(old, a, fl, rq))}
            ch.pop("x", None)
            ch.pop("ce", None)
            if old.get("x") is None:
                old["x"] = int(now.timestamp() // 60)      # the replaced NOTAM ends where its replacement is seen
            chains[k] = ch
            held.setdefault(k.rsplit("|", 1)[0], k)
            out["replaced"] += 1
            continue
        # a new chain, judged against the history before it; another location of a NOTAM already held is the same
        # NOTAM, so it takes that chain's judgement (judged again, it would count the first location against itself)
        g, nf = c["cause_group"], k.rsplit("|", 1)[0]
        sib = chains.get(held.get(nf, ""))
        if sib is not None and "ra" in sib:
            lab, rn, big, ln = sib["ra"], sib["rn"], sib.get("lg"), sib.get("ln")
        else:
            lab, rn = rarity(b, reg, subj, g, day, own_day=own_day(b, m, counted_before, _key(reg, subj, g)))
            big, ln = large(b, reg, subj, a, day)
        first = ref.split("|", 1)[0] if typ == "R" and ref else m.get("number")
        chains[k] = {"id": m.get("id"), "o": first, "r": reg, "q": subj, "g": g, "d": day, "s": s, "e": e,
                     "a": a, "fl": fl, "rq": rq, "n": 1, "sl": 0, "ex": False, "eg": False, "ra": lab, "rn": rn,
                     "lg": big, "ln": ln}
        if nf in held:
            out["other_location"] += 1                  # counted under its first location
            continue
        held[nf] = k
        if counted_before and (m.get("issued") or m.get("lastUpdated") or "9") < counted_before:
            out["rechained"] += 1                       # counted before the chains were lost
            continue
        _add(b, reg, subj, g, day, a, h)
        out["new"] += 1
    b["updated_at"] = nms.iso(now)
    return out


def _radius_of(area: float | None) -> int | None:
    """The whole NM whose circle has this area; None for 1 NM, which is also what a radius of 000 was stored as."""
    r = round(math.sqrt(area / math.pi) / NM_KM) if area else 0
    return r if r > 1 else None


def enlarged(old: dict, area: float | None, fl: int | None, rq: int | None) -> bool:
    """Whether a replacing NOTAM really grew. Either its Q) radius is at least ENLARGE_NM larger than that of the one
    it replaces, and its area at least ENLARGE_AREA times as large, or its ceiling is at least ENLARGE_FL higher. A
    radius given as 000 is no size, so a Q) line corrected from 000 to 010, with 10 NM in the E) text both times, is
    not growth (B5387/26, MMFR). Neither is a ceiling of 999, which stands for no limit and for no answer (Z7313/26,
    USTV, corrected it from 010 with 100 m in the G) line both times). A chain begun under 0.1 kept no radius, so it is
    worked out from the area."""
    was = old["rq"] if "rq" in old else _radius_of(old.get("a"))
    if was and rq and area is not None and rq >= was + ENLARGE_NM and area >= ENLARGE_AREA * _circle(was):
        return True
    return bool(fl is not None and old.get("fl") is not None and old["fl"] + ENLARGE_FL <= fl < 999)


def prune(chains: dict, now: datetime) -> dict:
    """Drop chains ended (or closed) over CHAIN_KEEP_DAYS ago. Only the chains are pruned: they are working state,
    rebuildable from the permanent archive. The baseline's daily counts are never pruned (all data is kept)."""
    cut = int((now - timedelta(days=CHAIN_KEEP_DAYS)).timestamp() // 60)
    gone = [k for k, ch in chains.items()
            if (ch["x"] if ch.get("x") is not None else ch.get("e")) is not None
            and (ch["x"] if ch.get("x") is not None else ch["e"]) < cut]
    for k in gone:
        del chains[k]
    return {"chains_dropped": len(gone), "chains": len(chains)}


def replay(pulls, b: dict | None = None, chains: dict | None = None, deadline: float | None = None
           ) -> tuple[dict | None, dict, dict]:
    """The baseline and chains from archived pulls: an iterable of (pulled_at, features) in time order (each
    archive day file, grouped by its records' pulled_at). For the backfill. Returns (baseline, chains, counts)."""
    chains = {} if chains is None else chains
    total: dict = {}
    now = last_prune = None
    for t, feats in pulls:
        now = nms._dt(t)
        if b is None:
            b = new_baseline(now.strftime("%Y-%m-%d"))
        for k, v in update(b, chains, feats, now).items():
            total[k] = total.get(k, 0) + v
        if last_prune is None or now - last_prune > timedelta(days=1):
            prune(chains, now)
            last_prune = now
    if b is not None and now is not None:
        prune(chains, now)
    return b, chains, total


# ---------- dynamics, tier, basis ----------

def dynamics(ch: dict | None) -> dict:
    """date_slips, extended, enlarged, cancelled_early, and how many NOTAMs the chain has had. enlarged is None for a
    chain that only the 0.1 rule marked ("en"): that rule counted corrections, and the sizes it compared are gone."""
    ch = ch or {}
    grew = True if ch.get("eg") else None if ch.get("en") else False
    return {"date_slips": ch.get("sl", 0), "extended": bool(ch.get("ex")), "enlarged": grew,
            "cancelled_early": bool(ch.get("ce")), "notams": ch.get("n", 1)}


def tier(group: str, rarity_label: str, dyn: dict, large_flag: bool | None, subj: str) -> tuple[str, list[str]]:
    """(tier, reasons) from what Cordon alone knows (no coincidence or consequence; those come from COP). The 0.1 rule,
    which the lanes other than the NOTAM ranking use."""
    reasons = []
    if rarity_label == "rare":
        reasons.append("rare here")
    if group == "hazard_to_people":
        reasons.append("hazard to people")
    if dyn.get("date_slips", 0) >= 2:
        reasons.append(f"date moved {dyn['date_slips']} times")
    if dyn.get("enlarged"):
        reasons.append("enlarged")
    if large_flag and subj in AREA_SUBJECTS:
        reasons.append("large for the region")
    t = "notable" if reasons else "routine"
    if group in ("hazard_to_people", "disaster_response") and rarity_label == "rare":
        t = "significant"
    if group in ("scheduled_and_routine", "unknown") and t == "significant":
        t = "notable"                                # the caps (unreachable by these rules; kept for COP's)
    return t, reasons


SIZE_ONLY_NOT = ("unknown", "scheduled_and_routine")   # causes that growth or size alone never lift


def notam_tier(group: str, rarity_label: str, dyn: dict, large_flag: bool | None, subj: str,
               radius: int | None = None) -> tuple[str, list[str]]:
    """(tier, reasons) for an international NOTAM (method 0.2). Growth ("enlarged") and size ("large for the region")
    lift it to notable only when its cause is known and not scheduled, and growth never lifts an unmanned-aircraft (WU)
    notice. A disaster response is significant only when rare and at least SIG_DISASTER_RADIUS_NM in Q) radius, so a
    small fire block is notable. No other cause than a hazard to people or a disaster response is ever significant."""
    reasons = []
    sized = group not in SIZE_ONLY_NOT
    if rarity_label == "rare":
        reasons.append("rare here")
    if group == "hazard_to_people":
        reasons.append("hazard to people")
    if dyn.get("date_slips", 0) >= 2:
        reasons.append(f"date moved {dyn['date_slips']} times")
    if dyn.get("enlarged") and sized and subj != "WU":
        reasons.append("enlarged")
    if large_flag and subj in AREA_SUBJECTS and sized:
        reasons.append("large for the region")
    wide = group == "disaster_response" and radius is not None and radius >= SIG_DISASTER_RADIUS_NM
    if rarity_label == "rare" and (group == "hazard_to_people" or wide):
        return "significant", reasons
    return ("notable" if reasons else "routine"), reasons


def _phrase(c: dict, subj: str) -> str:
    name = SUBJECTS.get(subj, subj)
    if c["cause_group"] == "unknown":
        return f"{name} notice, cause not stated"
    if c["cause"] == name:
        return f"{name} notice"
    return f"{c['cause']} notice ({name})"


def basis(c: dict, subj: str, reg: str, country: str | None, rar: str, rnums: list, dyn: dict,
          big: bool | None, held_days: int | None = None) -> str:
    """One plain sentence, e.g. "blasting notice, Russia (UUWV); history short (8 days)". A short history is
    given as the days held now (held_days), which is what a reader weighs; rarity_basis keeps the first-seen count."""
    parts = [_phrase(c, subj) + ", " + (f"{country} ({reg})" if country else reg)]
    scope, n, days = rnums
    if rar == "history_short":
        parts.append(f"history short ({days if held_days is None else held_days} days)")
    else:
        where = scope if scope == reg else "ICAO prefix " + scope
        parts.append(f"{rar} ({n} in {where} in {days} days)")
    if dyn.get("date_slips"):
        parts.append(f"date moved {dyn['date_slips']} time{'s' if dyn['date_slips'] > 1 else ''}")
    for w in ("enlarged", "extended"):
        if dyn.get(w):
            parts.append(w)
    if big and subj in AREA_SUBJECTS:
        parts.append("large for the region")
    return "; ".join(parts)


def centre(f: dict) -> tuple[float, float] | None:
    """(lat, lon) of the middle of a NOTAM's area: the centre its Q) line gives, else NMS's coordinates field (in both,
    0000N00000E is a blank), else the middle of the shape NMS gives. NMS's circle is often drawn about the aerodrome
    the NOTAM is filed under, so the issuer's own centre comes first."""
    from tic_doctrine import geo
    for text in (_q_line(f), str(nms.meta(f).get("coordinates") or "").upper()):
        hit = Q_CENTRE.search(text)
        if hit:
            lat, lon = int(hit[1]) + int(hit[2]) / 60, int(hit[4]) + int(hit[5]) / 60
            if (lat or lon) and lat <= 90 and lon <= 180:
                return (-lat if hit[3] == "S" else lat), (-lon if hit[6] == "W" else lon)
    pts = geo.geometry_points(f.get("geometry"))        # the kit gives (lat, lon)
    if not pts:
        return None
    lats = [p[0] for p in pts]
    lons = [(p[1] - pts[0][1] + 180) % 360 - 180 for p in pts]      # from the first point, across 180 degrees
    return (min(lats) + max(lats)) / 2, (pts[0][1] + (min(lons) + max(lons)) / 2 + 180) % 360 - 180


def country_of(f: dict) -> str | None:
    """The country at the centre of the NOTAM's area (the kit's Natural Earth outlines), by name; None at sea."""
    from tic_doctrine import geo
    at = centre(f)
    cc = geo.country_at(*at) if at else None
    return (geo.name(cc) or cc) if cc else None


def assess(f: dict, b: dict, chains: dict, now: datetime, country=country_of) -> dict | None:
    """The significance block for one held NOTAM, or None when it is out of scope or excluded (space, GNSS)."""
    if not candidate(f):
        return None
    m = nms.meta(f)
    c = cause(f)
    if c["excluded"]:
        return None
    reg, subj = region(m), subject(m, nms.icao_text(f))
    ch = chains.get(nms.key(f))
    if ch is None:
        # not seen through the chains (a store rebuilt from the published files): judged now, without its own count
        # when the baseline counted it before the chains were lost
        lab, rn = rarity(b, reg, subj, c["cause_group"], day_of(b, now),
                         own_day=own_day(b, m, b.get("rechain_before"), _key(reg, subj, c["cause_group"])))
        big, ln = large(b, reg, subj, area_km2(f), day_of(b, now))
        ch = {"ra": lab, "rn": rn, "lg": big, "ln": ln}
    dyn = dynamics(ch)
    t, reasons = notam_tier(c["cause_group"], ch["ra"], dyn, ch.get("lg"), subj, q_radius(f))
    return {"tier": t, "method": NOTAM_METHOD, "cause": c["cause"], "cause_group": c["cause_group"],
            "cause_basis": c["cause_basis"], "rarity": ch["ra"],
            "rarity_basis": rarity_text(ch["ra"], ch["rn"], subj, reg, ch.get("g") or c["cause_group"]),
            "dynamics": dyn, "large_for_region": ch.get("lg"),
            "large_basis": large_text(ch.get("lg"), ch["ln"], subj, reg), "reasons": reasons,
            "basis": basis(c, subj, reg, country(f) if country and t != "routine" else None, ch["ra"], ch["rn"],
                           dyn, ch.get("lg"), day_of(b, now) - b["first"].get(reg, day_of(b, now)))}


def active(f: dict, now: datetime) -> bool:
    """In force or still to come: not past its end (a permanent NOTAM stays active)."""
    e = nms.meta(f).get("effectiveEnd")
    if not e or str(e).upper().startswith("PERM"):
        return True
    d = nms._dt(e)
    return d is None or d >= now


def ranked(store: dict, b: dict, chains: dict, now: datetime, country=country_of) -> tuple[list[dict], dict]:
    """The held international NOTAMs, active, that are notable or significant: each its trimmed NMS feature plus
    properties.significance, significant first, newest issued first within a tier; and the count of each tier. A
    NOTAM NMS lists once per location appears once: its first chained location in key order, else its first."""
    out, tiers = [], {"significant": 0, "notable": 0, "routine": 0, "excluded": 0}
    pick: dict = {}
    for k, f in sorted(store.items()):
        if not candidate(f) or not active(f, now):
            continue
        nf = k.rsplit("|", 1)[0]
        if nf not in pick or (pick[nf][0] not in chains and k in chains):
            pick[nf] = (k, f)
    for k, f in pick.values():
        s = assess(f, b, chains, now, country=country)
        if s is None:
            tiers["excluded"] += 1
            continue
        tiers[s["tier"]] += 1
        if s["tier"] == "routine":
            continue
        g = nms.trim(f)
        g["properties"]["significance"] = s
        out.append(g)
    out.sort(key=lambda g: (nms.meta(g).get("issued") or "", nms.meta(g).get("number") or ""), reverse=True)
    out.sort(key=lambda g: g["properties"]["significance"]["tier"] != "significant")
    return out, tiers
