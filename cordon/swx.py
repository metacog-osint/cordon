"""Official space weather notices: the ICAO space weather centres' advisories for aviation, NOAA SWPC's watches,
warnings and alerts, Space Weather Canada's watches and warnings, and the fast warning messages of SIDC (the Royal
Observatory of Belgium's regional warning centre).

Cordon does not fetch the centres or NOAA. Noisefloor collects them once for the suite and publishes one file
(contract nf-swx/1): https://noisefloor.theintelligence.company/data/swx/current.json. Cordon reads that file each
run and lists what an authority issued. The storm itself (the measured levels) is Elements' and Noisefloor's subject,
not Cordon's: no item here states a level of Cordon's own.

Read from the file:
  advisories  one record per advisory event of an ICAO centre (SWPC, PECASUS, ACFJ, CRC): the effect (GNSS, HF COM,
              SATCOM, RADIATION), the level the centre observed (MOD or SEV) or only forecast, the area as the centre
              stated it, when it began and ended, the advisory numbers that carried it and Noisefloor's kept copy of
              each bulletin. Noisefloor leaves the centres' tests out.
  alerts      NOAA SWPC's messages of the last 72 hours. Watches, warnings and alerts are kept, with their extensions
              and cancellations; summaries are not notices and are left out.
  notices     what two more authorities issued. Space Weather Canada (Natural Resources Canada): one notice per
              watch or warning statement, with the zone and window it gave; its notes of solar flares are left out.
              SIDC: each fast warning "PRESTO" message, which has no validity window; its "ALL QUIET" alert is
              information, not a watch or warning, and is left out. Neither authority says what a notice replaces,
              so "replaced" here means only that the authority has issued a later notice.

A read counts only when the file says it is nf-swx/1, is no older than MAX_AGE_H, and does not mark the source stale.
Otherwise the notices held are kept and the source is recorded as failing; after STALE_HOURS without a good read the
feed withholds them. No current reading never reads as "none in force".

The file does not say which message a NOAA cancellation cancels, so Cordon lists the cancellation as its own notice
and links nothing. An advisory's ending is the centre's own: status "ended" with the time it gave.
"""
import json
import re
from datetime import datetime, timedelta

from .common import fetch_or_none, now_utc

SOURCE_URL = "https://noisefloor.theintelligence.company/data/swx/current.json"
PAGE_URL = "https://noisefloor.theintelligence.company/#space"
CONTRACT = re.compile(r"^nf-swx/1(\.|$)")
NOAA_ID, ICAO_ID = "noaa-swpc-alerts", "icao-swx-advisories"
NOAA_UPSTREAM, ICAO_UPSTREAM = "noaa-swpc", "icao-swx-advisories"   # the file's own source ids
NRCAN_ID, SIDC_ID = "nrcan-swx-alerts", "sidc-presto"
NRCAN_UPSTREAM, SIDC_UPSTREAM = "nrcan-swx-atom", "sidc-rwc-products"
OTHER = {"NRCAN": (NRCAN_ID, NRCAN_UPSTREAM), "SIDC": (SIDC_ID, SIDC_UPSTREAM)}   # the file's issuer: ids
SOURCE_IDS = (ICAO_ID, NOAA_ID, NRCAN_ID, SIDC_ID)
MAX_AGE_H = 6        # the file is rebuilt about hourly; an older one is not a current list of notices
STALE_HOURS = 6      # no good read for this long: the notices are withheld
ENDED_HOLD_H = 72    # an ended advisory or notice stays listed this long after its end
PRESTO_HOLD_H = 72   # a SIDC fast warning has no window: it is listed this long after its issue
STATEMENT_KINDS = ("watch", "warning")   # the statements of another authority that are notices
NOTICE_KINDS = ("watch", "warning", "alert")
LEVELS = {"MOD": "moderate", "SEV": "severe"}
# The latitude bands of an ICAO advisory, as the advisory template names them (south and north edge, degrees).
BANDS = {"HNH": (60, 90), "MNH": (30, 60), "EQN": (0, 30), "EQS": (-30, 0), "MSH": (-60, -30), "HSH": (-90, -60)}
_T = "%Y-%m-%dT%H:%M:%SZ"
_ADV = ("centre", "centre_name", "effect", "effect_name", "level", "level_name", "forecast_level", "observed",
        "status", "area", "area_icao", "area_box", "valid_from", "valid_to", "issued", "updated", "next_due", "nr",
        "advisories", "files", "text", "in_force")
_ALERT = ("kind", "code", "issued", "headline", "source_url", "scale", "level", "valid_from", "valid_to")


def _time(s) -> datetime | None:
    try:
        return datetime.strptime(s, _T)
    except (TypeError, ValueError):
        return None


def key(raw: str) -> str:
    """A notice's id as a feed id part: letters, digits and hyphens ("SWPC-2026/41" becomes "SWPC-2026-41")."""
    return re.sub(r"[^A-Za-z0-9]+", "-", str(raw)).strip("-")


def is_notice(kind) -> bool:
    return isinstance(kind, str) and any(w in kind.lower() for w in NOTICE_KINDS)


def parse(body: bytes, when: str) -> tuple[dict | None, str | None]:
    """(the file, None) when it is a current nf-swx/1 file, else (None, why not)."""
    try:
        d = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, "not JSON"
    if not isinstance(d, dict) or not CONTRACT.match(str(d.get("contract") or "")):
        return None, f"contract is {d.get('contract') if isinstance(d, dict) else None!r}, not nf-swx/1"
    gen, now = _time(d.get("generated")), _time(when)
    if not gen:
        return None, "no generated time"
    if now - gen > timedelta(hours=MAX_AGE_H):
        return None, f"file generated {d['generated']}, over {MAX_AGE_H} h old: no current reading"
    return d, None


def source_error(d: dict, upstream: str) -> str | None:
    """Why the file's own source row rules a read out, or None."""
    row = next((s for s in d.get("sources") or [] if isinstance(s, dict) and s.get("id") == upstream), None)
    if row is None:
        return f"the file lists no source {upstream}"
    if row.get("stale"):
        return f"Noisefloor marks {upstream} stale (last read {row.get('fetched')})"
    return None


def advisories(d: dict, held: dict, when: str) -> dict:
    """{key: advisory}: every advisory in the file that is in force or ended within ENDED_HOLD_H."""
    cut = (_time(when) - timedelta(hours=ENDED_HOLD_H)).strftime(_T)
    out = {}
    for a in d.get("advisories") or []:
        if not isinstance(a, dict) or not a.get("id") or not a.get("centre") or not a.get("effect"):
            continue
        ended = not a.get("in_force")
        if ended and (a.get("valid_to") or a.get("updated") or a.get("issued") or "") < cut:
            continue
        k = key(a["id"])
        out[k] = {"id": a["id"], **{f: a.get(f) for f in _ADV},
                  "first_read": (held.get(k) or {}).get("first_read", when)}
    return dict(sorted(out.items()))


def alerts(d: dict, held: dict, when: str) -> dict:
    """{key: message}: NOAA's watches, warnings and alerts in the file, each once (the file can repeat a message)."""
    out = {}
    for a in d.get("alerts") or []:
        if not isinstance(a, dict) or not a.get("id") or not a.get("issued") or not is_notice(a.get("kind")):
            continue
        k = key(a["id"])
        out.setdefault(k, {"id": a["id"], **{f: a.get(f) for f in _ALERT},
                           "first_read": (held.get(k) or {}).get("first_read", when)})
    return dict(sorted(out.items()))


def notices_error(d: dict, upstream: str, when: str) -> str | None:
    """Why the file's notices of one authority are not a current reading, or None. The file gives the time of each
    authority's last good read, and marks an authority it could not read this run stale in its source row."""
    n = d.get("notices")
    if not isinstance(n, dict):
        return "the file carries no notices of other authorities"
    read = _time((n.get("read") or {}).get(upstream))
    if not read:
        return f"the file gives no read time for {upstream}"
    if _time(when) - read > timedelta(hours=MAX_AGE_H):
        return f"Noisefloor last read {upstream} at {n['read'][upstream]}, over {MAX_AGE_H} h ago"
    return source_error(d, upstream)


def other_notices(d: dict, issuer: str, held: dict, when: str) -> dict:
    """{key: notice} for one authority (NRCAN or SIDC). Space Weather Canada: one per watch or warning statement, in
    force, upcoming, or ended or replaced within ENDED_HOLD_H. SIDC: its fast warning messages of the last
    PRESTO_HOLD_H hours."""
    now = _time(when)
    out = {}
    for it in (d.get("notices") or {}).get("items") or []:
        if not isinstance(it, dict) or it.get("issuer") != issuer or not it.get("id") or not _time(it.get("issued")):
            continue
        base = {"issuer": issuer, "issuer_name": it.get("issuer_name"), "product": it.get("product"),
                "product_name": it.get("product_name"), "issued": it["issued"], "source_url": it.get("source_url"),
                "credit": it.get("credit"), "file": it.get("file"), "newest": bool(it.get("newest")),
                "superseded_by": it.get("superseded_by")}
        if issuer == "SIDC":
            if it.get("product") != "presto" or now - _time(it["issued"]) > timedelta(hours=PRESTO_HOLD_H):
                continue
            k = key(it["id"])
            out[k] = {"id": it["id"], **base, "type": "fast warning", "text": it.get("text"),
                      "first_read": (held.get(k) or {}).get("first_read", when)}
            continue
        for i, s in enumerate(it.get("statements") or [], 1):
            if not isinstance(s, dict) or s.get("type") not in STATEMENT_KINDS:
                continue
            row = {"id": f"{it['id']}-{i}", **base, "type": s["type"], "phenomenon": s.get("phenomenon"),
                   "stated": s.get("stated"), "zone": s.get("zone"), "valid_from": s.get("valid_from"),
                   "valid_to": s.get("valid_to"), "times_as_issued": s.get("times_as_issued"),
                   "times_unread": s.get("times_unread"), "text": s.get("text") or it.get("text")}
            if notice_status(row, when) in ("ended", "replaced"):
                last = _time(row["valid_to"]) or _time(it["issued"])
                if now - last > timedelta(hours=ENDED_HOLD_H):
                    continue
            k = key(row["id"])
            out[k] = {**row, "first_read": (held.get(k) or {}).get("first_read", when)}
    return dict(sorted(out.items()))


def notice_status(n: dict, when: str) -> str:
    """A notice of another authority at a time: issued (a message with no window), in force, upcoming, ended (its
    window has passed, or the authority words it as past), or replaced (the authority has issued a later notice;
    each of Space Weather Canada's notices states what was in effect when it was issued)."""
    if n.get("issuer") == "SIDC":
        return "issued"
    end = n.get("valid_to")
    if (end and end < when) or (n.get("stated") and n["stated"] != "is in effect"):
        return "ended"
    if not n.get("newest"):
        return "replaced"
    if n.get("valid_from") and n["valid_from"] > when:
        return "upcoming"
    return "in force"


def collect(old: dict | None, when: str | None = None, fetch=fetch_or_none):
    """(state {advisories, alerts, notices}, {source id: error or None}, {source id: detail}). A source that could
    not be read keeps what was held."""
    when = when or now_utc()
    old = old or {}
    state = {"advisories": old.get("advisories") or {}, "alerts": old.get("alerts") or {},
             "notices": old.get("notices") or {}}
    body, err = fetch(SOURCE_URL, 40)
    d = None
    if body is not None:
        d, err = parse(body, when)
    if d is None:
        return state, {sid: err for sid in SOURCE_IDS}, {}
    errs, detail = {}, {}
    errs[ICAO_ID] = source_error(d, ICAO_UPSTREAM)
    if not errs[ICAO_ID]:
        state["advisories"] = advisories(d, state["advisories"], when)
        n = sum(1 for a in state["advisories"].values() if a.get("in_force"))
        detail[ICAO_ID] = f"{n} in force, {len(state['advisories']) - n} ended; file of {d['generated']}"
    errs[NOAA_ID] = source_error(d, NOAA_UPSTREAM)
    if not errs[NOAA_ID]:
        state["alerts"] = alerts(d, state["alerts"], when)
        detail[NOAA_ID] = f"{len(state['alerts'])} watches, warnings and alerts; file of {d['generated']}"
    kept = {}
    for issuer, (sid, upstream) in OTHER.items():
        mine = {k: n for k, n in state["notices"].items() if n.get("issuer") == issuer}
        errs[sid] = notices_error(d, upstream, when)
        if not errs[sid]:
            mine = other_notices(d, issuer, mine, when)
            what = "fast warning messages" if issuer == "SIDC" else "watch and warning statements"
            detail[sid] = f"{what}: {len(mine)}; read {d['notices']['read'][upstream]}"
        kept.update(mine)
    state["notices"] = dict(sorted(kept.items()))
    return state, errs, detail


def _num(v, lo, hi) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def area_rects(box, as_issued) -> list[list[float]]:
    """The rectangles an advisory's area covers when the centre stated it as latitude bands: [[south, north, west,
    east]], with east counted past 180 when the area crosses the antimeridian (west 150, east 210). The bands are
    read from the centre's own area text (`as_issued`, for example "HNH HSH E150 - W150") and the longitudes from
    the file's `area_box`; bands that touch are joined, and bands that do not (HNH and HSH) stay apart. No
    longitudes stated means every longitude. Returns [] for any other kind of area (a polygon, the dayside or the
    nightside), and when the two readings of the bands disagree: an area Cordon cannot state exactly is not drawn."""
    if not isinstance(box, dict) or box.get("kind") != "bands":
        return []
    codes = [b for b in BANDS if re.search(rf"\b{b}\b", str(as_issued or ""))]
    lat = box.get("lat")
    if not codes or not isinstance(lat, list) or len(lat) != 2:
        return []
    if [min(BANDS[b][0] for b in codes), max(BANDS[b][1] for b in codes)] != lat:
        return []
    lon = box.get("lon")
    if lon is None:
        west, east = -180, 180
    elif isinstance(lon, list) and len(lon) == 2 and all(_num(v, -180, 180) for v in lon):
        west, east = lon
        if east <= west:
            east += 360
    else:
        return []
    runs = []
    for south, north in sorted(BANDS[b] for b in codes):
        if runs and runs[-1][1] == south:
            runs[-1][1] = north
        else:
            runs.append([south, north])
    return [[south, north, west, east] for south, north in runs]


def level_words(a: dict) -> str:
    """The centre's level in words: observed, or forecast only (never shown as observed)."""
    if a.get("level"):
        return f"{a.get('level_name') or LEVELS.get(a['level'], a['level'])} ({a['level']}) observed"
    if a.get("forecast_level"):
        return f"{LEVELS.get(a['forecast_level'], a['forecast_level'])} ({a['forecast_level']}) forecast, none observed"
    return "no level stated"


def continued_by(a: dict, held: dict) -> str | None:
    """The id of the newest later message that continues this one: the same NOAA code and the same start time, worded
    as a continued or extended message. None when there is none."""
    later = [b for b in held.values() if b.get("code") == a.get("code") and b["issued"] > a["issued"]
             and a.get("valid_from") and b.get("valid_from") == a["valid_from"]
             and re.match(r"continu|exten", b.get("kind") or "", re.I)]
    return max(later, key=lambda b: b["issued"])["id"] if later else None


def alert_status(a: dict, when: str, held: dict | None = None) -> str:
    """in force, upcoming, ended, replaced (a later message in `held` continues it), or issued (NOAA gave no end: an
    alert says a threshold was reached, not that the condition still holds)."""
    kind = (a.get("kind") or "").lower()
    if kind.startswith("cancel"):
        return "cancellation"
    start, end = a.get("valid_from"), a.get("valid_to")
    if continued_by(a, held or {}):
        return "replaced"
    if end and end < when:
        return "ended"
    if start and start > when:
        return "upcoming"
    return "in force" if end else "issued"
