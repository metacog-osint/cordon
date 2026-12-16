"""Defense Department releases that name an event with a public footprint, from DVIDS's news RSS (method
tic-significance-0.1, the official-release line of tic-doctrine's docs/significance.md).

Source: https://www.dvidshub.net/rss/news (no key). Checked 16 Dec 2026: the 20 newest news stories, about ten hours
of them, each with title, lead paragraph (then an image and the story's link), publication time with offset, link,
guid "news:<id>" and the author's name. Cordon runs every 30 minutes, so the window is read several times over; items
are held for HOLD_DAYS and every item read is archived (ARCHIVE, append-only, one line per story).

Terms: DVIDS's API terms (api.dvidshub.net/docs/tos) say its content is free for commercial use with attribution, and
its copyright page says DVIDS material is public domain unless marked. No terms page covers the RSS itself
(dvidshub.net/rss answers 404) and robots.txt does not disallow /rss. Cordon keeps the headline, the lead paragraph
and the link, credits DVIDS, and does not keep the author's name.

Which stories: most DVIDS news is unit life, training and ceremonies. A story is kept when its own words name a cause
from CAUSES (a detonation or explosion, a hazardous release, an evacuation, a fire, a disaster, a rescue, a crash, a
security incident) and a footprint on the public (PUBLIC: residents, closures, evacuation, an announcement, responders)
and neither its title nor its first sentence calls it training, an exercise, a ceremony, a court case or a digest
(DRILL). The cause group is the one significance.py uses.

Places: a dateline ("MIDDLETOWN, Iowa -") gives the state or country first, then state names in the title, then in
the lead. Places are named, never drawn: a release gives no outline, so an item is placed at the state (admin1) or
country level and its map visual is the story's page.

A release is a footprint, not a warning: the item stays routine in the feed. Its `significance` measure carries the
cause and its tier under significance.tier (rarity not measured), which COP joins with other lines at the same place.
"""
import html
import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from . import significance
from .common import DATA, fetch_or_none, now_utc
from tic_doctrine import geo

SOURCE_URL = "https://www.dvidshub.net/rss/news"
PAGE_URL = "https://www.dvidshub.net/news"
TERMS_URL = "https://api.dvidshub.net/docs/tos"
ARCHIVE = "dvids_releases.jsonl"
HOLD_DAYS = 14
MIN_ITEMS = 5          # DVIDS lists 20; fewer is a broken page, not a quiet day
HISTORY_START = "2026-12-16"

# (pattern on the upper-case text, cause, cause group), first match wins.
CAUSES = [
    (re.compile(r"\b(?:CONTROLLED DETONATION|DETONAT\w*|EXPLOSIONS?|UNEXPLODED|UXO|DEGRADED EXPLOSIVE\w*|"
                r"MUNITIONS? (?:FIRE|EXPLOSION|INCIDENT))\b"), "detonation or explosion", "hazard_to_people"),
    (re.compile(r"\b(?:HAZMAT|HAZARDOUS (?:MATERIALS?|SUBSTANCES?|RELEASE)|CHEMICAL (?:RELEASE|SPILL|LEAK)|"
                r"(?:FUEL|OIL|JET FUEL) (?:SPILL|LEAK|RELEASE)|RADIOLOGICAL|RADIATION (?:RELEASE|LEAK)|TOXIC|PLUME|"
                r"GAS LEAK)\b"), "hazardous materials", "hazard_to_people"),
    (re.compile(r"\b(?:EVACUAT\w*|SHELTER[ -]IN[ -]PLACE)\b"), "evacuation", "hazard_to_people"),
    (re.compile(r"\b(?:(?:AIRCRAFT|HELICOPTER|VEHICLE|TRAINING) (?:MISHAP|ACCIDENT|CRASH)|CRASH(?:ED|ES)?)\b"),
     "crash or mishap", "hazard_to_people"),
    (re.compile(r"\b(?:WILD ?FIRES?|FOREST FIRES?|BRUSH FIRES?|GRASS FIRES?|STRUCTURE FIRES?|RANGE FIRES?|"
                r"FIREFIGHT\w*)\b"), "fire", "disaster_response"),
    (re.compile(r"\b(?:FLOOD(?:ING|S|ED|WATERS?)|FLOOD (?:RESPONSE|EMERGENCY|FIGHT\w*)|HURRICANES?|TYPHOONS?|TORNADO\w*|EARTHQUAKES?|TSUNAMIS?|WINTER STORMS?|BLIZZARDS?|"
                r"DISASTER\w*|STATE OF EMERGENCY|EMERGENCY DECLARATION)\b"), "disaster or relief", "disaster_response"),
    (re.compile(r"\b(?:SEARCH AND RESCUE|SEARCH-AND-RESCUE|RESCUED|RESCUES)\b"), "search and rescue",
     "disaster_response"),
    (re.compile(r"\b(?:LOCKDOWN|LOCKED DOWN|ACTIVE SHOOTER|SHOOTING INCIDENT|BOMB THREAT|SUSPICIOUS PACKAGE|"
                r"SECURITY INCIDENT|GATES? (?:CLOSED|CLOSURE))\b"), "security incident", "security_and_law_enforcement"),
]
PUBLIC = re.compile(r"\b(?:RESIDENTS?|NEIGHBO\w+|THE PUBLIC|PUBLIC NOTICE|ANNOUNC\w*|CLOS(?:ED|URES?)|"
                    r"EVACUAT\w*|SHELTER[ -]IN[ -]PLACE|(?:RELOCATION|EXCLUSION|SAFETY|EVACUATION) ZONE|"
                    r"FIRST RESPONDERS|EMERGENCY (?:RESPONDERS|CREWS|SERVICES|PERSONNEL|OFFICIALS)|LOCAL AUTHORITIES|"
                    r"ADVISED|AVOID THE AREA)\b")
DRILL = re.compile(r"\b(?:TRAIN\w*|EXERCISES?|DRILLS?|SIMULAT\w*|SCENARIOS?|COURSES?|CERTIF\w*|QUALIF\w*|"
                   r"COMPETITION|CHALLENGE|CEREMONY|AWARDS?|HONORS?|REMEMBER\w*|ANNIVERSARY|MEMORIAL|HISTORY|"
                   r"RETIRE\w*|PROMOT\w*|CHANGE OF COMMAND|PLEADS?|GUILTY|SENTENC\w*|CONVICT\w*|COURT[- ]MARTIAL|"
                   r"LOWDOWN|NEWSLETTER|DIGEST|ROUNDUP|PODCAST|EDITION|WEEK IN REVIEW)\b")
# A medical evacuation is a casualty flown out, not people moved away from a hazard (significance.MED_EVAC).
MED_EVAC = re.compile(r"\b(?:MEDEVAC|CASEVAC|(?:AEROMEDICAL|MEDICAL|PATIENT|CASUALTY) EVACUATION|"
                      r"EVACUATION (?:CARE|CAPABILIT\w*|PLATFORMS?|ROUTES?|TRAINING))\b")

# US state names and the AP dateline abbreviations DVIDS uses ("Calif.", "Wash."), to ISO 3166-2.
STATES = {"alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA", "colorado": "CO",
          "connecticut": "CT", "delaware": "DE", "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID",
          "illinois": "IL", "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
          "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
          "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
          "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY", "north carolina": "NC",
          "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
          "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
          "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA", "west virginia": "WV",
          "wisconsin": "WI", "wyoming": "WY", "district of columbia": "DC", "washington, d.c": "DC"}
AP = {"ala": "AL", "ariz": "AZ", "ark": "AR", "calif": "CA", "colo": "CO", "conn": "CT", "del": "DE", "fla": "FL",
      "ga": "GA", "ill": "IL", "ind": "IN", "kan": "KS", "kans": "KS", "ky": "KY", "la": "LA", "md": "MD",
      "mass": "MA", "mich": "MI", "minn": "MN", "miss": "MS", "mo": "MO", "mont": "MT", "neb": "NE", "nev": "NV",
      "n.h": "NH", "n.j": "NJ", "n.m": "NM", "n.y": "NY", "n.c": "NC", "n.d": "ND", "okla": "OK", "ore": "OR",
      "pa": "PA", "r.i": "RI", "s.c": "SC", "s.d": "SD", "tenn": "TN", "va": "VA", "vt": "VT", "wash": "WA",
      "w.va": "WV", "wis": "WI", "wyo": "WY", "d.c": "DC"}
# State names that also name something else in DVIDS's text: read only in a dateline.
DATELINE_ONLY = {"georgia", "washington"}
TERRITORIES = {"guam": "GU", "puerto rico": "PR", "u.s. virgin islands": "VI", "american samoa": "AS",
               "northern mariana islands": "MP"}
DATELINE = re.compile(r"^\s*([A-Z][A-Z .'’-]{1,60}),\s*([^–—-]{2,40}?)\s*[–—-]+\s")
_COUNTRIES = None


def _countries() -> dict:
    global _COUNTRIES
    if _COUNTRIES is None:
        _COUNTRIES = {n.lower(): cc for cc, n in geo._names().items() if n and len(n) > 3}
        _COUNTRIES.update({"south korea": "KR", "republic of korea": "KR", "north korea": "KP", "russia": "RU",
                           "syria": "SY", "iran": "IR", "vietnam": "VN", "taiwan": "TW", "turkey": "TR",
                           "turkiye": "TR", "czech republic": "CZ", "united kingdom": "GB", "england": "GB",
                           "scotland": "GB", "wales": "GB"})
        _COUNTRIES.update(TERRITORIES)
    return _COUNTRIES


def _clean(s: str) -> str:
    s = re.sub(r"<!\[CDATA\[|\]\]>", "", s or "")
    s = re.sub(r"<br\s*/?>.*$", "", s, flags=re.S | re.I)  # the lead ends at the image and link DVIDS appends
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _tag(item: str, tag: str) -> str:
    m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", item, re.S)
    return m.group(1) if m else ""


def _state_or_country(word: str) -> tuple[str | None, str | None]:
    """('US-IA', None), (None, 'JP') or (None, None) for one place word from a dateline."""
    w = word.strip().strip(".").lower().replace("’", "'")
    if w in STATES:
        return f"US-{STATES[w]}", None
    if w in AP or w.rstrip(".") in AP:
        return f"US-{AP.get(w) or AP[w.rstrip('.')]}", None
    cc = _countries().get(w)
    return (None, cc) if cc else (None, None)


def places(title: str, lead: str) -> dict:
    """{countries, subdivisions, place_basis}: the dateline first, else state names in the title, then the lead."""
    m = DATELINE.match(lead or "")
    if m:
        sub, cc = _state_or_country(m.group(2))
        if sub:
            return {"countries": ["US"], "subdivisions": [sub], "place_basis": f"dateline: {m.group(0).strip(' –—-')}"}
        if cc:
            return {"countries": [cc], "subdivisions": [], "place_basis": f"dateline: {m.group(0).strip(' –—-')}"}
    for where, text in (("title", title), ("lead", lead)):
        low = " " + re.sub(r"[^a-z.' ]+", " ", (text or "").lower().replace("’", "'")) + " "
        subs = sorted({f"US-{c}" for n, c in STATES.items()
                       if n not in DATELINE_ONLY and "," not in n and f" {n} " in low
                       and not (n == "virginia" and " west virginia " in low and low.count(" virginia ") ==
                                low.count(" west virginia "))})
        if subs:
            return {"countries": ["US"], "subdivisions": subs, "place_basis": f"state named in the {where}"}
    return {"countries": [], "subdivisions": [], "place_basis": "no place read"}


def cause(title: str, lead: str) -> dict | None:
    """{cause, cause_group, cause_basis} when the story names an event with a public footprint, else None."""
    t = title.upper()
    first = re.split(r"(?<=[a-z0-9)])\.\s", lead or "", maxsplit=1)[0].upper()  # the lead's first sentence
    if DRILL.search(t) or DRILL.search(first):
        return None
    text = MED_EVAC.sub(" ", f"{t} {lead.upper()}")
    for pat, c, g in CAUSES:
        hit = pat.search(text)
        if hit:
            pub = PUBLIC.search(text[:hit.start()] + " " + text[hit.end():])  # a second word, not the cause itself
            if not pub:
                return None
            return {"cause": c, "cause_group": g, "cause_basis": [f"text: {hit.group(0)}", f"public: {pub.group(0)}"]}
    return None


def assess(c: dict) -> dict:
    """The item's `significance` measure (rarity not measured: Cordon reads DVIDS from HISTORY_START)."""
    level, reasons = significance.tier(c["cause_group"], "history_short", {}, None, "")
    return {"tier": level, "method": significance.METHOD, **c, "rarity": "history_short",
            "rarity_basis": f"not measured for releases; Cordon reads DVIDS from {HISTORY_START}",
            "basis": ", ".join([f"{c['cause']} (Defense Department release)", *reasons, "rarity not measured"])}


def parse(body: bytes) -> list[dict]:
    """Every story listed: {id, title, lead, published, link}. The author is not kept."""
    s = body.decode("utf-8", "replace")
    if "<rss" not in s[:600]:
        raise ValueError("not an RSS feed")
    out = []
    for item in re.findall(r"<item>(.*?)</item>", s, re.S):
        guid, link = _clean(_tag(item, "guid")), _clean(_tag(item, "link"))
        m = re.match(r"news:(\d+)$", guid) or re.search(r"/news/(\d+)", link)
        if not m:
            continue
        try:
            pub = parsedate_to_datetime(_clean(_tag(item, "pubDate"))).astimezone(timezone.utc)
            published = pub.strftime("%Y-%m-%dT%H:%M:%SZ")
        except (TypeError, ValueError):
            published = None
        out.append({"id": m.group(1), "title": _clean(_tag(item, "title"))[:300],
                    "lead": _clean(_tag(item, "description"))[:700], "published": published, "link": link})
    return out


def release(story: dict) -> dict | None:
    """A story kept as a release (with cause, places and significance), or None."""
    c = cause(story["title"], story["lead"])
    if c is None:
        return None
    return {**story, **places(story["title"], story["lead"]), "significance": assess(c)}


def archive(stories: list[dict], when: str, path=None) -> int:
    """Append stories not archived before (by id). Returns the number written. The archive is never pruned."""
    path = path or DATA / ARCHIVE
    seen = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                seen.add(json.loads(line)["id"])
            except (ValueError, KeyError):
                continue
    new = [s for s in stories if s["id"] not in seen]
    if new:
        with path.open("a", encoding="utf-8", newline="\n") as f:
            for s in new:
                f.write(json.dumps({"read_at": when, **s}, ensure_ascii=False, separators=(",", ":")) + "\n")
    return len(new)


def collect(old: dict | None, when: str | None = None, fetch=fetch_or_none, keep=archive):
    """(releases held {id: release}, stories read, error). On error the caller keeps the old set. Releases are held
    HOLD_DAYS from publication; a story read again keeps its first reading."""
    when = when or now_utc()
    old = old or {}
    body, err = fetch(SOURCE_URL, 30)
    if body is None:
        return old, 0, err
    try:
        stories = parse(body)
    except (ValueError, UnicodeDecodeError) as e:
        return old, 0, f"unreadable: {type(e).__name__}"
    if len(stories) < MIN_ITEMS:
        return old, 0, f"only {len(stories)} stories listed"
    keep(stories, when)
    cut = (datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ") - timedelta(days=HOLD_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    held = {k: v for k, v in old.items() if (v.get("published") or v.get("first_read") or "") >= cut}
    for s in stories:
        r = release(s)
        if r and s["id"] not in held and (s["published"] or when) >= cut:
            held[s["id"]] = {**r, "first_read": when}
    return dict(sorted(held.items())), len(stories), None
