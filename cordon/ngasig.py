"""Significance of an NGA navigational warning from its cause (method tic-significance-0.1, the parts Cordon can measure).

A warning's category (navarea.CATEGORIES, read from its wording) plays the part a TFR's legal basis plays: it is set
first, and the warning's own words (significance.WORDS) only refine the cause within the same cause group, never move
it to another ("EXPLOSIVE" in a gunnery warning is still a military operation). Categories with no cause group of
their own and no stated purpose (restricted areas, pollution with no spill words, other) take their cause from the
words. A navigational hazard category (a wreck, a shoal, cable work) is its own cause, group unknown: in those the
cause words were place names ("RACON AT RELIEF ISLET"). Addresses and links are removed before the words are read,
since NGA's "NAVSAFETY@NGA.MIL" read as a military word in every radio notice (14 Dec 2026 list).

Launch warnings are Launch's, and GNSS warnings Noisefloor's, as for NOTAMs: they carry no significance here.

Rarity is not measured yet: Cordon has held NGA warnings since HISTORY_START, short of significance.MIN_HISTORY_DAYS,
so no warning can reach `significant`. A tier is a measurement against published rules, never a warning or a
prediction.
"""
import re

from . import significance

HISTORY_START = "2026-11-14"
# Category: (cause, cause group). Mines and attacks on vessels are hazards to the people at sea in the area.
CATEGORY = {
    "mines": ("mines or unexploded ordnance", "hazard_to_people"),
    "security": ("attack or security incident at sea", "hazard_to_people"),
    "piracy": ("piracy or armed robbery", "security_and_law_enforcement"),
    "military": ("military operation", "military_and_test"),
    "search_and_rescue": ("search and rescue", "disaster_response"),
}
OWNED = {"launch", "gnss"}               # Launch's and Noisefloor's
ADDRESS = re.compile(r"\S*(?:@|://)\S*|\b[\w.-]+\.(?:MIL|GOV|COM|ORG|NET)(?:\.[A-Z]{2})?\b", re.I)
OPEN = {"restricted_area", "pollution", "other"}   # no cause group and no purpose of their own: the words decide
SPILL = re.compile(r"\b(?:OIL SPILL\w*|SPILL\w*|LEAK\w*|DISCHARGE\w*|PLUME)\b")
PLAIN = {"restricted_area": "restricted area, purpose not stated", "pollution": "pollution, no spill named",
         "ice": "ice", "port": "port restriction", "cable_pipeline": "cable or pipeline work", "wreck": "wreck",
         "hazard": "navigational hazard", "underwater_ops": "underwater operations",
         "drilling_survey": "drilling or survey", "shoal": "shoal", "aids_to_navigation": "aid to navigation",
         "radio_service": "radio service notice", "other": "other notice"}


def cause(w: dict) -> dict | None:
    """{cause, cause_group, cause_basis}, or None for a warning another program owns."""
    cat = w.get("category") or "other"
    if cat in OWNED:
        return None
    text = ADDRESS.sub(" ", (w.get("text") or "").upper())
    basis = [f"NGA warning category: {cat.replace('_', ' ')}"]
    if cat == "pollution" and (hit := SPILL.search(text)):
        return {"cause": "hazardous materials", "cause_group": "hazard_to_people", "cause_basis": basis + ["text: " + hit.group(0)]}
    fixed = CATEGORY.get(cat)
    words = significance.WORDS if fixed or cat in OPEN else []
    for pat, c, g in words:
        hit = pat.search(text)
        if hit and (fixed is None or g == fixed[1]):
            return {"cause": c, "cause_group": g, "cause_basis": basis + ["text: " + hit.group(0)]}
    if fixed:
        return {"cause": fixed[0], "cause_group": fixed[1], "cause_basis": basis}
    return {"cause": PLAIN.get(cat, cat.replace("_", " ")), "cause_group": "unknown",
            "cause_basis": basis + ["no cause words matched"]}


def assess(w: dict) -> dict | None:
    """The item's `significance` measure, or None for a launch or GNSS warning."""
    c = cause(w)
    if c is None:
        return None
    level, reasons = significance.tier(c["cause_group"], "history_short", {}, None, "")
    return {"tier": level, "method": significance.METHOD, **c, "rarity": "history_short",
            "rarity_basis": f"needs {significance.MIN_HISTORY_DAYS} days of warning history; Cordon's starts {HISTORY_START}",
            "dynamics": {}, "basis": ", ".join([c["cause"], *reasons, "rarity not measured yet"])}
