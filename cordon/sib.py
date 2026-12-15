"""EASA Safety Information Bulletins (SIBs) on airspace and GNSS, from the list pages of EASA's Safety Publications
Tool (ad.easa.europa.eu/sib-docs). The tool has no machine export, so the HTML table is parsed. Its disclaimer
authorises reproduction with the source acknowledged.

Only bulletins EASA itself issued are read (the list also carries the FAA's, UK CAA's and others), and only those
whose title is about airspace, satellite navigation or a health risk to operations. A bulletin once read is kept
after it drops off the pages read; the list states no end of validity, so none is given."""
import html
import re
import time

from .common import fetch_or_none, now_utc

PAGE_URL = "https://ad.easa.europa.eu/sib-docs/page-1"
LIST_URL = "https://ad.easa.europa.eu/sib-docs/page-{}"
PAGES = 4
PAUSE = 2.0  # seconds between pages
TOPIC_RE = re.compile(r"\bGNSS\b|Global Navigation Satellite|\bGPS\b|\bSBAS\b|spoofing|jamming|airspace|conflict|"
                      r"volcanic|Operational Recommendations", re.I)
ROW_RE = re.compile(r"<tr onmouseover.*?(?=<tr onmouseover|</table>|\Z)", re.S)
NUM_RE = re.compile(r'href="(https://ad\.easa\.europa\.eu/ad/[^"]+)" class="easa_cd">([^<]+)<')
TITLE_RE = re.compile(r'title="Safety Information Bulletin">(.*?)</td>', re.S)


def base_number(number: str) -> str:
    """'2022-02R4' -> '2022-02'."""
    return re.sub(r"R\d+$", "", number.strip())


def parse(text: str) -> tuple[int, list[dict]]:
    """(rows read, the EASA bulletins on a watched topic)."""
    read, out = 0, []
    for row in ROW_RE.findall(text):
        num = NUM_RE.search(row)
        title = TITLE_RE.search(row)
        day = re.search(r'class="cell-date">\s*(\d{4}-\d\d-\d\d)', row)
        if not (num and title and day):
            continue
        read += 1
        issuer = re.search(r'flags/\w+\.gif" alt="([^"]*)"', row)
        subject = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title.group(1)))).strip()
        if not issuer or issuer.group(1) != "EU" or not TOPIC_RE.search(subject):
            continue
        number = num.group(2).strip()
        out.append({"id": base_number(number), "number": number, "subject": subject[:300], "issued": day.group(1),
                    "link": num.group(1)})
    return read, out


def diff(old: list[dict], new: list[dict], when: str) -> list[dict]:
    before = {b["id"]: b for b in old}
    changes = []
    for b in new:
        p = before.get(b["id"])
        base = {"at": when, "id": b["id"], "number": b["number"], "subject": b["subject"]}
        if p is None:
            if old:
                changes.append({**base, "kind": "new", "issued": b["issued"]})
        elif (p["number"], p["issued"]) != (b["number"], b["issued"]):
            changes.append({**base, "kind": "revised", "from": p["number"], "to": b["number"]})
    return changes


def collect(old: list[dict] | None, when: str | None = None, fetch=fetch_or_none, pause=time.sleep):
    """(bulletins held, changes, error). Every page must answer and parse, or the last good list is kept whole."""
    when = when or now_utc()
    found = {}
    for page in range(1, PAGES + 1):
        if page > 1:
            pause(PAUSE)
        body, err = fetch(LIST_URL.format(page), 40)
        if body is None:
            return old or [], [], err
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            text = body.decode("cp1252", "replace")  # titles carry Windows-1252 dashes, as the CZIB export does
        read, rows = parse(text)
        if not read:
            return old or [], [], f"no bulletins parsed on list page {page}"
        for b in rows:
            found.setdefault(b["id"], b)  # newest first: the first seen is the current revision
    held = {b["id"]: b for b in old or []}
    held.update(found)
    new = sorted(held.values(), key=lambda b: (b["issued"], b["id"]), reverse=True)
    return new, diff(old or [], new, when), None
