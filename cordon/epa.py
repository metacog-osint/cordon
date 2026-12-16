"""EPA on-scene coordinator response sites (method tic-significance-0.1, the official-release line of tic-doctrine's
docs/significance.md). EPA opens a site page for a release it is responding to or assessing.

Source: https://response.epa.gov/site/region_list.aspx?region=0 (no key): the 25 sites of all regions updated most
recently, each with name, city, state, the date the page was updated, field activity, response type, legal authority
and incident category. Checked 16 Dec 2026: robots.txt disallows /svc/ (the per-site RSS) and /rss/, not /site/, so
only the list is read. No reuse terms were found on the site; it is a US federal government website. Read at most
once every READ_HOURS.

The list's contact column (an EPA employee's name) is never read into an item or the archive.

Which sites: field activity "Yes", response type Emergency or Time-Critical, and a site recently opened. The list
gives no opening date, but site numbers rise as sites are opened, so "recently" is a number within NEW_SPAN of the
highest seen (about two to three weeks in December 2026). An older site whose page is edited is not news.
"""
import html
import json
import re
from datetime import datetime, timedelta

from . import significance
from .common import DATA, fetch_or_none, now_utc

SOURCE_URL = "https://response.epa.gov/site/region_list.aspx?region=0"
SITE_URL = "https://response.epa.gov/site/site_profile.aspx?site_id={}"
ARCHIVE = "epa_sites.jsonl"
READ_HOURS = 6
HOLD_DAYS = 14
NEW_SPAN = 200
MIN_ROWS = 5            # the list shows 25; fewer is a broken page, not a quiet week
HISTORY_START = "2026-12-16"
TYPES = ("Emergency", "Time-Critical")
# A site named for a home may carry a family's name, which is not published.
HOME = re.compile(r"\b(?:RESIDEN\w*|HOME|HOUSE)\b", re.I)
_T = "%Y-%m-%dT%H:%M:%SZ"


def _cell(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse(body: bytes) -> list[dict]:
    """Every row listed: {id, name, city, state, updated, field_activity, response_type, authority, category}."""
    s = body.decode("utf-8", "replace")
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", s, re.S):
        m = re.search(r"site_profile\.aspx\?site_id=(\d+)", row)
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if not m or len(cells) != 9:
            continue
        name, city, state, _contact, updated, field, rtype, authority, category = (_cell(c) for c in cells)
        try:
            updated = datetime.strptime(updated, "%m/%d/%Y").strftime("%Y-%m-%d")
        except ValueError:
            continue
        if HOME.search(name):
            name = "residential site"
        out.append({"id": int(m.group(1)), "name": name[:200], "city": city[:120], "state": state.upper(),
                    "updated": updated, "field_activity": field, "response_type": rtype, "authority": authority,
                    "category": category})
    return out


def assess(row: dict) -> dict:
    """The item's `significance` measure. An Emergency response is a hazard to people; a Time-Critical removal is
    mostly a planned cleanup and stays routine. Rarity is not measured."""
    if row["response_type"] == "Emergency":
        level, reasons = significance.tier("hazard_to_people", "history_short", {}, None, "")
        group = "hazard_to_people"
    else:
        level, reasons, group = "routine", ["planned cleanup"], "scheduled_and_routine"
    return {"tier": level, "method": significance.METHOD, "cause": "hazardous materials", "cause_group": group,
            "cause_basis": [f"EPA response type: {row['response_type']}", f"authority: {row['authority']}"],
            "rarity": "history_short",
            "rarity_basis": f"not measured for response sites; Cordon reads them from {HISTORY_START}",
            "basis": ", ".join(["hazardous materials (EPA response site)", *reasons, "rarity not measured"])}


def keep_row(row: dict, max_id: int) -> bool:
    return row["field_activity"] == "Yes" and row["response_type"] in TYPES and row["id"] > max_id - NEW_SPAN


def archive(rows: list[dict], when: str, path=None) -> int:
    """Append rows not archived before (by site and update date). Returns the number written. Never pruned."""
    path = path or DATA / ARCHIVE
    seen = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                seen.add((r["id"], r["updated"]))
            except (ValueError, KeyError):
                continue
    new = [r for r in rows if (r["id"], r["updated"]) not in seen]
    if new:
        with path.open("a", encoding="utf-8", newline="\n") as f:
            for r in new:
                f.write(json.dumps({"read_at": when, **r}, ensure_ascii=False, separators=(",", ":")) + "\n")
    return len(new)


def due(state: dict, when: str) -> bool:
    last = state.get("tried_at")
    return not last or datetime.strptime(when, _T) - datetime.strptime(last, _T) >= timedelta(hours=READ_HOURS)


def collect(old: dict | None, when: str | None = None, fetch=fetch_or_none, keep=archive):
    """(state {tried_at, max_id, sites {id: site}}, rows read, error). Call only when due(). On error the sites held
    are kept. A site is held HOLD_DAYS from the last update Cordon read."""
    when = when or now_utc()
    old = old or {}
    state = {"tried_at": when, "max_id": old.get("max_id", 0), "sites": old.get("sites") or {}}
    body, err = fetch(SOURCE_URL, 40)
    if body is None:
        return state, 0, err
    rows = parse(body)
    if len(rows) < MIN_ROWS:
        return state, 0, f"only {len(rows)} sites listed"
    keep(rows, when)
    state["max_id"] = max(state["max_id"], *(r["id"] for r in rows))
    cut = (datetime.strptime(when, _T) - timedelta(days=HOLD_DAYS)).strftime("%Y-%m-%d")
    held = {k: v for k, v in state["sites"].items() if v["updated"] >= cut}
    for r in rows:
        key = str(r["id"])
        if r["updated"] >= cut and (keep_row(r, state["max_id"]) or (key in held and r["response_type"] in TYPES)):
            held[key] = {**r, "significance": assess(r), "first_read": held.get(key, {}).get("first_read", when)}
    state["sites"] = dict(sorted(held.items()))
    return state, len(rows), None
