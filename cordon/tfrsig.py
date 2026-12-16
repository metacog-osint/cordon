"""Significance of an FAA TFR from its cause (method tic-significance-0.1, the parts Cordon can measure today).

A TFR's `impact` (tfr.py) is what it does to air traffic. This is about the event behind it: a small, low closure for a
detonation matters to the people nearby and not to aviation. The cause comes from the legal basis the FAA cites, then
from the notice's own words; words never override a legal basis from another group. Rarity is not measured yet: the
rule needs MIN_HISTORY_DAYS of history for a place, and Cordon has held TFRs since HISTORY_START. So no TFR can reach
`significant` here.

14 CFR 91.137(a)(1) alone does not lift a TFR. Between 14 Nov and 14 Dec 2026 it covered 50 newly issued restrictions,
most of them gas venting, mine blasting and avalanche control. Until rarity can tell those from an unusual one, a
hazard counts only when the notice names it and it is not PLANNED_WORK.

Date slips come from tfr.stamp_slips (a re-issue that took over and moved the start later, not a renewal). Two or more
make a TFR notable, as for NOTAMs; they never lift planned work or an unnamed hazard. A tier is a measurement against published rules, never a warning or a prediction.
"""
import re

from . import significance, tfr

HISTORY_START = "2026-11-14"
# The FAA's legal basis, first match wins: (pattern on the regulation, cause when no word names one, cause group).
LEGAL = [
    (re.compile(r"91\.137\(a\)\(1\)", re.I), "hazard on the ground", "hazard_to_people"),
    (re.compile(r"91\.137\(a\)\([23]\)", re.I), "disaster or hazard response", "disaster_response"),
    (re.compile(r"91\.141"), "VIP movement", "scheduled_and_routine"),
    (re.compile(r"91\.145"), "public event", "scheduled_and_routine"),
    (re.compile(r"44812"), "unmanned aircraft restriction", "scheduled_and_routine"),
    (re.compile(r"99\.7"), "security area", "security_and_law_enforcement"),
]
SPACE = re.compile(r"91\.143")
SPACE_TEXT = re.compile(r"\bSPACE (?:OPS|OPERATIONS|LAUNCH)\b")
# Work that closes the same kind of airspace week after week: a hazard by its legal basis, routine until it is rare.
PLANNED_WORK = re.compile(r"\b(?:(?:MINE )?BLASTING|AVALANCHE CONTROL|GAS VENTING|BLOWDOWN|"
                          r"(?:NATURAL )?GAS (?:PIPELINE )?RELEASE)\b")
VOLCANO = re.compile(r"\b(?:VOLCANIC ERUPTION|VOLCANIC ACTIVITY|ERUPTING)\b")
CITATION = re.compile(r"\b(?:PURSUANT TO|IAW)\b.{0,12}?\bCFR\s+(?:SECTION|PART)?\s*[\d.]+(?:\([A-Z0-9]\))*", re.I)


def cause(rec: dict) -> dict | None:
    """{cause, cause_group, cause_basis, named}, or None for a TFR another program owns (space operations: Launch) or one
    whose detail has not been read. named: the notice's own words name a hazard that is not PLANNED_WORK."""
    d = rec.get("detail") or {}
    reg = d.get("regulation") or ""
    if not d or SPACE.search(reg) or rec.get("type") == "SPACE OPERATIONS":
        return None
    if d.get("statutory"):
        return {"named": False, "cause": "public event", "cause_group": "scheduled_and_routine",
                "cause_basis": ["the standing rule for stadiums and other events set by law"]}
    text = CITATION.sub(" ", f"{d.get('purpose') or ''} {d.get('text') or ''}".upper())
    if SPACE_TEXT.search(text):
        return None
    legal = next(((c, g) for pat, c, g in LEGAL if pat.search(reg)), None)
    work = PLANNED_WORK.search(text)
    if legal and legal[1] == "hazard_to_people" and work:
        return {"cause": "planned hazardous work", "cause_group": legal[1], "named": False,
                "cause_basis": [f"14 CFR {reg}", "text: " + work.group(0)]}
    for pat, c, g in [(VOLCANO, "volcanic eruption", "hazard_to_people"), *significance.WORDS]:
        hit = pat.search(text)
        if hit and (legal is None or g == legal[1]):
            return {"cause": c, "cause_group": g, "named": g == "hazard_to_people",
                    "cause_basis": ([f"14 CFR {reg}"] if legal else []) + ["text: " + hit.group(0)]}
    if legal:
        return {"cause": legal[0], "cause_group": legal[1], "named": False, "cause_basis": [f"14 CFR {reg}"]}
    return {"cause": "unknown", "cause_group": "unknown", "named": False, "cause_basis": ["no legal basis or cause words matched"]}


def assess(rec: dict, again: dict | None) -> dict | None:
    """The item's `significance` measure. again is tfr.reissue()'s answer for this TFR, or None."""
    c = cause(rec)
    if c is None:
        return None
    dyn = {"enlarged": bool(again and again["enlarged"]), "date_slips": rec.get("slips") or 0}
    label = "history_short"
    named = c.pop("named")
    level, reasons = significance.tier(c["cause_group"], label, dyn, None, "")
    if c["cause_group"] == "hazard_to_people" and not named and not dyn["enlarged"]:
        level, reasons = "routine", []
    # One slip is reported but does not count toward the tier (significance.tier counts two or more).
    slip_note = ["date moved once"] if dyn["date_slips"] == 1 else []
    return {"tier": level, "method": significance.METHOD, **c, "rarity": label,
            "rarity_basis": f"needs {significance.MIN_HISTORY_DAYS} days of TFR history; Cordon's starts {HISTORY_START}",
            "dynamics": dyn, "basis": ", ".join([c["cause"], *reasons, *slip_note, "rarity not measured yet"])}


def stands_out(sig: dict | None, fresh: bool) -> bool:
    """Whether a TFR joins the feed's anomaly tier on its cause: newly issued (not a plain re-issue) and notable as a
    hazard to people. A range closed for years keeps its measure and stays routine."""
    return bool(sig and fresh and sig["cause_group"] == "hazard_to_people" and sig["tier"] != "routine")
