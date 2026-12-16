"""Coast Guard temporary safety and security zones published in the Federal Register under 33 CFR 165 (method
tic-significance-0.1, the official-release line of tic-doctrine's docs/significance.md).

A temporary zone is the waterborne footprint of an event: a vessel collision, a downed aircraft, a spill, a flood, a
VIP visit, a fireworks display. The Coast Guard often publishes the rule after the zone took effect (it may issue one
without notice and comment when the hazard is immediate), so this lane is a record of causes for COP to join with
other lines at the same place, and a baseline for rarity, more than an early notice.

Source: the Federal Register API, https://www.federalregister.gov/api/v1/documents.json (keyless), filtered to rules
citing 33 CFR part 165. Checked 16 Dec 2026: robots.txt disallows search pages, not /api/; the site's HTML pages
(its terms and developer pages included) answer scripts with a CAPTCHA page, so they are not read. Federal Register
documents are works of the US Government (17 U.S.C. 105). Read at most once every READ_HOURS.

Which documents: rules whose action is a temporary rule (temporary final rule, temporary interim rule, or an
extension of one). Permanent zones, notices of enforcement of an annual zone, and quarterly listings are archived but
not held. Every document read is archived once (ARCHIVE, append-only, never pruned).

Cause: from the title and abstract, first match in CAUSES. Space operations (launches, reentries) are Launch's and
are not held.

Rarity: the Federal Register keeps every rule, so the first read backfills BACKFILL_DAYS and rarity is measured: the
temporary rules of the same cause group in the same state in the WINDOW_DAYS before publication (rare: none,
uncommon: at most two, common). A zone with no state read is counted nationwide.

Places: the state (or territory) code at the end of the title ("Safety Zone; Mississippi River, New Orleans, LA"),
with the waterway and city named; never drawn.
"""
import json
import re
from datetime import datetime, timedelta
from urllib.parse import urlencode

from . import dvids, significance
from .common import DATA, fetch_or_none, now_utc

API = "https://www.federalregister.gov/api/v1/documents.json"
PAGE_URL = "https://www.federalregister.gov/documents/search?conditions%5Bcfr%5D%5Btitle%5D=33&conditions%5Bcfr%5D%5Bpart%5D=165"
ARCHIVE = "fedreg_zones.jsonl"
FIELDS = ("document_number", "title", "type", "action", "publication_date", "effective_on", "dates", "abstract",
          "html_url", "docket_ids")
READ_HOURS = 6
HOLD_DAYS = 14
LOOKBACK_DAYS = 14       # a normal read asks for this many days of publications (the API has no "since" cursor)
BACKFILL_DAYS = 400      # the first read: the rarity window plus a margin
WINDOW_DAYS = 365
PER_PAGE = 200
MAX_PAGES = 5            # about 250 temporary rules a year; 5 pages of 200 cover the backfill
_T = "%Y-%m-%dT%H:%M:%SZ"

TEMPORARY = re.compile(r"^\s*temporary", re.I)
SPACE = re.compile(r"\b(?:SPACE ?FLIGHT|SPACE OPERATIONS?|SPACE LAUNCH|ROCKET|LAUNCH VEHICLE|REENTRY|RE-ENTRY|"
                   r"SPLASH ?DOWN|BOOSTER|LAUNCH(?:ES|ING)? (?:OPERATIONS?|ACTIVIT\w*|AND RECOVERY))\b")
# (pattern on the upper-case title and abstract, cause, cause group), first match wins. Shows and displays come first
# (a fireworks display is scheduled whatever else it says), then casualties and releases, disaster, VIP movements
# (a VIP zone is a security zone too; the movement is the cause), security, military, then planned work.
CAUSES = [
    (re.compile(r"\b(?:FIRE ?WORKS?|PYROTECHNIC\w*|DRONE (?:DISPLAY|SHOW)|LIGHT SHOW|AERIAL DISPLAYS?|AIR ?SHOWS?|"
                r"AEROBATIC\w*|FLYING DEMONSTRATIONS?|BLUE ANGELS|THUNDERBIRDS|REGATTA|MARINE EVENT|BOAT PARADE|RACES?|"
                r"RACING|EXHIBITION|CONFERENCE|DRONE DISPLAYS|POWERBOAT|SWIM\w*|TRIATHLON|PADDLE|ROWING|FESTIVAL|CELEBRATION|PARADE|TALL SHIPS?|"
                r"CLAY SHOOT|BLANK CANNON)\b"), "public event or display", "scheduled_and_routine"),
    (re.compile(r"\b(?:COLLISION|ALLISION|SINKING|SANK|SUNKEN|CAPSIZ\w*|GROUNDING|GROUNDED|DOWNED AIRCRAFT|"
                r"(?:AIRCRAFT|PLANE|HELICOPTER) (?:CRASH|MISHAP)|CRASH(?:ED|ES)?|DOWNED POWER ?LINES?|"
                r"DOWNED POWERLINES?|(?:HEAVILY )?DAMAGED (?:VESSEL|CONTAINERS?|M/V)|HEAVILY DAMAGED|"
                r"BRIDGE COLLAPSE|COLLAPSED?|CONTAINERS? OVERBOARD|UNSECURED (?:SHIPPING )?CONTAINERS?|"
                r"VESSEL (?:CASUALTY|EMERGENCY))\b"), "casualty or accident", "hazard_to_people"),
    (re.compile(r"\b(?:OIL SPILL|SPILL\w*|(?:FUEL|OIL) (?:OIL )?DISCHARGE|DISCHARGE OF (?:OIL|FUEL)|POLLUTION "
                r"(?:INCIDENT|RESPONSE|REMOVAL)|MARINE POLLUTION|HAZARDOUS (?:MATERIALS?|SUBSTANCES?)|CHEMICAL "
                r"(?:RELEASE|SPILL|LEAK)|GAS LEAK|LEAKING|METHANE|TOXIC|RADIOLOGICAL)\b"),
     "pollution or hazardous release", "hazard_to_people"),
    (re.compile(r"\b(?:UNEXPLODED ORDNANCE|UXO|ORDNANCE (?:CLEARANCE|REMOVAL|DISPOSAL)|EXPLOSION)\b"),
     "unexploded ordnance or explosion", "hazard_to_people"),
    (re.compile(r"\b(?:FIRE ?FIGHT\w*|VESSEL FIRE|FIRE ON ?BOARD|FIRE ONBOARD|WILD ?FIRES?)\b"), "fire",
     "disaster_response"),
    (re.compile(r"\b(?:FLOOD\w*|HIGH WATER|LEVEE\w*|HURRICANES?|TROPICAL STORMS?|STORM SURGE|DISASTER\w*|"
                r"SEARCH AND RESCUE|RECOVERY OPERATIONS?)\b"), "flood, storm or disaster", "disaster_response"),
    (re.compile(r"\b(?:VIP|VISIT|PRESIDENT\w*|VICE PRESIDENT|HEAD OF STATE|DIGNITAR\w*|SUMMIT|PROTECTEE\w*|"
                r"UNITED NATIONS GENERAL ASSEMBLY)\b"), "VIP movement", "scheduled_and_routine"),
    (re.compile(r"\bSECURITY ZONES?\b|\b(?:LAW ENFORCEMENT|NATIONAL SPECIAL SECURITY EVENT|NSSE)\b"),
     "security zone", "security_and_law_enforcement"),
    (re.compile(r"\b(?:MILITARY|NAVY|NAVAL|ARMY|AIR FORCE|MARINE CORPS|NATIONAL GUARD|DEPARTMENT OF (?:WAR|"
                r"DEFENSE)|EXERCISES?|TRAINING|WEAPONS?|LIVE FIRE|GUNNERY|HELOCAST|SPECIAL OPERATIONS)\b"),
     "military activity or test", "military_and_test"),
    (re.compile(r"\b(?:CONSTRUCTION|BRIDGE|DREDG\w*|DEMOLITION|DEMOLISH\w*|CRANES?|TOW(?:ED|ING)?|DEAD SHIP|"
                r"TRANSIT\w*|CABLES?|PIPELINES?|POWER LINES?|TRANSMISSION|WIRE\w*|SURVEY\w*|PILE\w*|REPAIR\w*|"
                r"MAINTENANCE|INSTALL\w*|REMOVAL|SALVAGE|DERELICT|ABANDONED|CARGO|LOADOUT|TESTING|ICE|SHOALING|"
                r"OBSTRUCTION|BARGE|RIG|POWERLINES?|DISMANTL\w*|ARRIVAL|LOW FLYING AIRCRAFTS?|AIRPORT)\b"), "planned work or vessel movement", "scheduled_and_routine"),
]
STATE = re.compile(r",\s*(?:([A-Z]{2})|(Va|Fla|Calif|Wash|Ore|Mass|Md|Del|Conn|Mich|Wis|Minn|Ill|Ind|Tenn|Ky|Ala|"
                   r"Miss|La|Tex|N\.?Y|N\.?J|N\.?C|S\.?C)\.?)\s*$")
_AP = {"VA": "VA", "FLA": "FL", "CALIF": "CA", "WASH": "WA", "ORE": "OR", "MASS": "MA", "MD": "MD", "DEL": "DE",
       "CONN": "CT", "MICH": "MI", "WIS": "WI", "MINN": "MN", "ILL": "IL", "IND": "IN", "TENN": "TN", "KY": "KY",
       "ALA": "AL", "MISS": "MS", "LA": "LA", "TEX": "TX", "NY": "NY", "NJ": "NJ", "NC": "NC", "SC": "SC"}
# A two-letter code inside the title, after a comma or a word (not after a number: "1 NM" is a nautical mile).
INNER = re.compile(r"(?:,\s*|(?<=[a-z])\s)([A-Z]{2})\b(?!-)")
US_CODES = set("AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
               "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC PR GU VI AS MP".split())


def state_of(title: str) -> str | None:
    """'LA' from "Safety Zone; Mississippi River, New Orleans, LA", else None."""
    m = STATE.search(title or "")
    if not m:
        last = (title or "").rsplit(",", 1)[-1].strip().rstrip(".").lower()
        code = dvids.STATES.get(last) or dvids.TERRITORIES.get(last)
        if code in US_CODES:
            return code
        inner = [c for c in INNER.findall(title or "") if c in US_CODES]   # "Camden, NJ, Battleship New Jersey"
        return inner[-1] if inner else None
    code = m.group(1) or _AP.get(m.group(2).replace(".", "").upper())
    return code if code in US_CODES else None


def place_of(title: str) -> str:
    """The waterway and city: the title after its last ';' ("Mississippi River, New Orleans, LA")."""
    return (title or "").rsplit(";", 1)[-1].strip()[:160]


def cause(title: str, abstract: str) -> dict:
    """{cause, cause_group, cause_basis, excluded}: excluded is "space" for a space-operations zone (Launch's)."""
    text = f"{title} {abstract}".upper()
    sp = SPACE.search(text)
    if sp:
        return {"cause": "space operations", "cause_group": "military_and_test", "cause_basis": [f"text: {sp.group(0)}"],
                "excluded": "space"}
    for pat, c, g in CAUSES:
        hit = pat.search(text)
        if hit:
            return {"cause": c, "cause_group": g, "cause_basis": [f"text: {hit.group(0)}"], "excluded": None}
    return {"cause": "unknown", "cause_group": "unknown", "cause_basis": ["no cause words"], "excluded": None}


def temporary(doc: dict) -> bool:
    return doc.get("type") == "Rule" and bool(TEMPORARY.match(doc.get("action") or ""))


def rarity(doc: dict, c: dict, rules: list[dict], history_start: str) -> tuple[str, str]:
    """(label, basis): temporary rules of the same cause group in the same state (nationwide when no state was read)
    in the WINDOW_DAYS before this one's publication. history_short when the archive does not cover the window."""
    pub = doc["publication_date"]
    start = (datetime.strptime(pub, "%Y-%m-%d") - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    where = doc.get("state")
    scope = where or "the United States"
    if history_start > start:
        return "history_short", f"Cordon's archive starts {history_start}"
    n = sum(1 for r in rules if start <= r["publication_date"] < pub and r["cause_group"] == c["cause_group"]
            and r["document_number"] != doc["document_number"] and (not where or r.get("state") == where))
    label = "rare" if n == 0 else "uncommon" if n <= 2 else "common"
    return label, f"{n} temporary zones of this cause group in {scope} in the {WINDOW_DAYS} days before"


def assess(doc: dict, c: dict, rules: list[dict], history_start: str) -> dict:
    """The item's `significance` measure, under significance.tier (no dynamics or size for these zones)."""
    label, rbasis = rarity(doc, c, rules, history_start)
    level, reasons = significance.tier(c["cause_group"], label, {}, None, "")
    rar = {"rare": "rare here", "uncommon": "uncommon here", "common": "common here"}.get(label, "history short")
    return {"tier": level, "method": significance.METHOD, "cause": c["cause"], "cause_group": c["cause_group"],
            "cause_basis": c["cause_basis"], "rarity": label, "rarity_basis": rbasis,
            "basis": ", ".join([f"{c['cause']} (Coast Guard temporary zone)", *[r for r in reasons if r != "rare here"],
                                rar])}


def query(since: str, page: int) -> str:
    q = [("conditions[cfr][title]", "33"), ("conditions[cfr][part]", "165"), ("conditions[type][]", "RULE"),
         ("conditions[publication_date][gte]", since), ("order", "oldest"), ("per_page", str(PER_PAGE)),
         ("page", str(page))] + [("fields[]", f) for f in FIELDS]
    return API + "?" + urlencode(q)


def parse(body: bytes) -> tuple[list[dict], bool]:
    """(documents, more pages). Raises ValueError on a reply that is not the API's."""
    d = json.loads(body.decode("utf-8"))
    if not isinstance(d, dict) or "results" not in d and "count" not in d:
        raise ValueError("not a Federal Register API reply")
    out = []
    for r in d.get("results") or []:
        if not r.get("document_number") or not r.get("publication_date"):
            continue
        out.append({"document_number": r["document_number"], "title": (r.get("title") or "")[:300],
                    "type": r.get("type"), "action": (r.get("action") or "")[:120],
                    "publication_date": r["publication_date"], "effective_on": r.get("effective_on"),
                    "dates": (r.get("dates") or "")[:400], "abstract": (r.get("abstract") or "")[:1200],
                    "html_url": r.get("html_url"), "docket_ids": (r.get("docket_ids") or [])[:3]})
    return out, bool(d.get("next_page_url"))


def classify(doc: dict) -> dict:
    """The archived record: the document with its state, place, cause and whether it is a temporary zone."""
    c = cause(doc["title"], doc["abstract"])
    return {**doc, "temporary": temporary(doc), "state": state_of(doc["title"]), "place": place_of(doc["title"]),
            "cause": c["cause"], "cause_group": c["cause_group"], "cause_basis": c["cause_basis"],
            "excluded": c["excluded"]}


def read_archive(path=None) -> list[dict]:
    path = path or DATA / ARCHIVE
    out = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def archive(docs: list[dict], when: str, path=None) -> int:
    """Append documents not archived before (by document number). Returns the number written. Never pruned."""
    path = path or DATA / ARCHIVE
    seen = {r.get("document_number") for r in read_archive(path)}
    new = [d for d in docs if d["document_number"] not in seen]
    if new:
        with path.open("a", encoding="utf-8", newline="\n") as f:
            for d in new:
                f.write(json.dumps({"read_at": when, **d}, ensure_ascii=False, separators=(",", ":")) + "\n")
    return len(new)


def due(state: dict, when: str) -> bool:
    last = state.get("tried_at")
    return not last or datetime.strptime(when, _T) - datetime.strptime(last, _T) >= timedelta(hours=READ_HOURS)


def collect(old: dict | None, when: str | None = None, fetch=fetch_or_none, path=None):
    """(state {tried_at, history_start, zones {doc number: zone}}, documents read, error). Call only when due().
    The first read (no history_start) backfills BACKFILL_DAYS. On error the zones held are kept. A zone is held
    HOLD_DAYS from publication."""
    when = when or now_utc()
    old = old or {}
    today = datetime.strptime(when, _T)
    first = not old.get("history_start")
    since = (today - timedelta(days=BACKFILL_DAYS if first else LOOKBACK_DAYS)).strftime("%Y-%m-%d")
    state = {"tried_at": when, "history_start": old.get("history_start"), "zones": old.get("zones") or {}}
    docs, page = [], 1
    while page <= MAX_PAGES:
        body, err = fetch(query(since, page), 40)
        if body is None:
            return state, 0, err
        try:
            got, more = parse(body)
        except (ValueError, UnicodeDecodeError) as e:
            return state, 0, f"unreadable: {type(e).__name__}"
        docs += got
        if not more:
            break
        page += 1
    docs = [classify(d) for d in docs]
    archive(docs, when, path)
    if first:
        state["history_start"] = since
    # Classified again on every read, so a change of cause words applies to the history too.
    rules = [r for r in (classify(r) for r in read_archive(path)) if r["temporary"] and not r["excluded"]]
    cut = (today - timedelta(days=HOLD_DAYS)).strftime("%Y-%m-%d")
    held = {k: v for k, v in state["zones"].items() if v["publication_date"] >= cut}
    for d in docs:
        n = d["document_number"]
        if d["temporary"] and not d["excluded"] and d["publication_date"] >= cut and n not in held:
            held[n] = {**{k: d[k] for k in ("document_number", "title", "action", "publication_date", "effective_on",
                                            "dates", "abstract", "html_url", "state", "place")},
                       "significance": assess(d, d, rules, state["history_start"]), "first_read": when}
    state["zones"] = dict(sorted(held.items()))
    return state, len(docs), None
