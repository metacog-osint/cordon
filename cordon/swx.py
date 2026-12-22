"""Official space weather notices: the ICAO space weather centres' advisories for aviation and NOAA SWPC's watches,
warnings and alerts.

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
MAX_AGE_H = 6        # the file is rebuilt about hourly; an older one is not a current list of notices
STALE_HOURS = 6      # no good read for this long: the notices are withheld
ENDED_HOLD_H = 72    # an ended advisory stays listed this long after its end
NOTICE_KINDS = ("watch", "warning", "alert")
LEVELS = {"MOD": "moderate", "SEV": "severe"}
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


def collect(old: dict | None, when: str | None = None, fetch=fetch_or_none):
    """(state {advisories, alerts}, {source id: error or None}, {source id: detail}). A source that could not be read
    keeps what was held."""
    when = when or now_utc()
    old = old or {}
    state = {"advisories": old.get("advisories") or {}, "alerts": old.get("alerts") or {}}
    body, err = fetch(SOURCE_URL, 40)
    d = None
    if body is not None:
        d, err = parse(body, when)
    if d is None:
        return state, {ICAO_ID: err, NOAA_ID: err}, {}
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
    return state, errs, detail


def level_words(a: dict) -> str:
    """The centre's level in words: observed, or forecast only (never shown as observed)."""
    if a.get("level"):
        return f"{a.get('level_name') or LEVELS.get(a['level'], a['level'])} ({a['level']}) observed"
    if a.get("forecast_level"):
        return f"{LEVELS.get(a['forecast_level'], a['forecast_level'])} ({a['forecast_level']}) forecast, none observed"
    return "no level stated"


def alert_status(a: dict, when: str) -> str:
    """in force, upcoming, ended, or issued (a message with no validity window)."""
    kind = (a.get("kind") or "").lower()
    if kind.startswith("cancel"):
        return "cancellation"
    start, end = a.get("valid_from"), a.get("valid_to")
    if not start and not end:
        return "issued"
    if end and end < when:
        return "ended"
    if start and start > when:
        return "upcoming"
    return "in force"
