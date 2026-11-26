"""One collection run: every source independently. A failing source keeps its last good data and is recorded in
data/health.json; nothing here stops the others. Data files hold content only (fetch times live in health.json),
so the hourly workflow commits only when something changed."""
from datetime import datetime, timedelta

from . import (canada, cdc, dvids, easa, embassy, epa, faa, fedreg, faaprn, fcdo, japan, navarea, navhistory, netherlands, nms, safetravel,
               sib, state, swx, tfr)
from . import common
from .common import append_jsonl, health, load, now_utc, save


def recent_cut(when: str, hours: int) -> str:
    return (datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ") - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


PARTS = ("all", "base", "nms")


def run(when: str | None = None, part: str = "all") -> dict:
    """One collection run. part "base" runs every lane but the FAA NMS-API one, "nms" runs only that lane, "all"
    both. The workflow runs the two apart so that only the NMS lane, which uploads the archive's day assets, has the
    workflow's token in its environment; health.json is read and written per source, so the two runs add up."""
    if part not in PARTS:
        raise ValueError(f"part must be one of {PARTS}, not {part!r}")
    when = when or now_utc()
    summary = {}
    if part == "nms":
        return _nms(summary, when)

    advisories, changes, err = state.collect(load("advisories.json", {}).get("advisories"), when)
    if err:
        health("state-travel-advisories", False, err, when)
    else:
        save("advisories.json", {"source": state.SOURCE_URL, "advisories": advisories})
        append_jsonl("changes.jsonl", [{**c, "lane": "state"} for c in changes])
        health("state-travel-advisories", True, f"{len(advisories)} advisories", when)
    summary["state"] = err or f"{len(advisories)} advisories, {len(changes)} changes"

    prev_alerts = load("alerts.json", {}).get("posts", {})
    alerts, errors, via = embassy.collect(advisories, prev_alerts, when)
    tried = len(embassy.posts(advisories))
    ok = tried - len(errors)
    searched = f" ({len(via)} only through Google News search)" if via else ""
    save("alerts.json", {"posts": alerts})
    health("us-embassy-alerts", ok > 0, f"{ok} of {tried} posts answered{searched}"
           + (f"; e.g. {next(iter(errors.values()))}" if errors else ""), when)
    summary["embassy"] = f"{ok} of {tried} posts{searched}"

    czibs, cz_changes, err = easa.collect(load("czibs.json", {}).get("bulletins"), when)
    if err:
        health("easa-czib", False, err, when)
    else:
        save("czibs.json", {"source": easa.SOURCE_URL, "bulletins": czibs})
        append_jsonl("changes.jsonl", [{**c, "lane": "easa"} for c in cz_changes])
        past = len(easa.lapsed(czibs, when))
        health("easa-czib", True, f"{sum(easa.in_force(b, when) for b in czibs)} active"
               + (f"; {past} more listed as active but past their validity date, not shown as in force" if past else ""),
               when)
    summary["easa"] = err or f"{len(czibs)} bulletins, {len(cz_changes)} changes"

    sibs, sib_changes, err = sib.collect(load("sibs.json", {}).get("bulletins"), when)
    if err:
        health("easa-sib", False, err, when)
    else:
        save("sibs.json", {"source": sib.PAGE_URL, "fetched_at": when, "bulletins": sibs})
        append_jsonl("changes.jsonl", [{**c, "lane": "easa_sib"} for c in sib_changes])
        health("easa-sib", True, f"{len(sibs)} airspace and GNSS bulletins held", when)
    summary["easa_sib"] = err or f"{len(sibs)} bulletins, {len(sib_changes)} changes"

    # DVIDS: Defense Department releases that name an event with a public footprint (cordon/dvids.py). Every story
    # read is archived (data/dvids_releases.jsonl, append-only) before the releases held are cut to dvids.HOLD_DAYS.
    rel, read, err = dvids.collect(load("dvids.json", {}).get("releases"), when)
    if err:
        health("dvids-news", False, err, when)
    else:
        save("dvids.json", {"source": dvids.SOURCE_URL, "releases": rel})
        health("dvids-news", True, f"{read} stories read; {len(rel)} releases naming an event with a public footprint "
               f"held from the last {dvids.HOLD_DAYS} days", when)
    summary["dvids"] = err or f"{read} stories, {len(rel)} releases held"

    # EPA response sites (cordon/epa.py), read at most every epa.READ_HOURS; data/epa_sites.jsonl keeps every row.
    old_epa = load("epa.json", {})
    if epa.due(old_epa, when or now_utc()):
        state_, read, err = epa.collect(old_epa, when)
        save("epa.json", {"source": epa.SOURCE_URL, **state_})
        health("epa-response", not err, err or f"{read} sites listed; {len(state_['sites'])} new responses held", when)
        summary["epa"] = err or f"{read} sites, {len(state_['sites'])} held"
    else:
        summary["epa"] = "not due"

    # Official space weather notices (cordon/swx.py): the ICAO centres' advisories, NOAA SWPC's watches, warnings and
    # alerts, Space Weather Canada's watches and warnings and SIDC's fast warning messages, read from Noisefloor's
    # published file every run. One health line per issuer.
    swx_state, swx_errs, swx_detail = swx.collect(load("swx.json", {}), when)
    save("swx.json", {"source": swx.SOURCE_URL, **swx_state})
    for sid in swx.SOURCE_IDS:
        health(sid, not swx_errs.get(sid), swx_errs.get(sid) or swx_detail.get(sid, ""), when)
    summary["swx"] = "; ".join(f"{sid}: {swx_errs.get(sid) or swx_detail.get(sid)}" for sid in swx.SOURCE_IDS)

    # Coast Guard temporary zones in the Federal Register (cordon/fedreg.py), read at most every fedreg.READ_HOURS;
    # data/fedreg_zones.jsonl keeps every 33 CFR 165 rule read (the first read backfills fedreg.BACKFILL_DAYS).
    old_fr = load("fedreg.json", {})
    if fedreg.due(old_fr, when or now_utc()):
        state_, read, err = fedreg.collect(old_fr, when)
        save("fedreg.json", {"source": fedreg.API, **state_})
        health("fedreg-33cfr165", not err, err or f"{read} rules read; {len(state_['zones'])} temporary zones held "
               f"from the last {fedreg.HOLD_DAYS} days", when)
        summary["fedreg"] = err or f"{read} rules, {len(state_['zones'])} held"
    else:
        summary["fedreg"] = "not due"

    nga_lists = {}
    warnings, err, source, held = navarea.collect(load("navarea.json", {}).get("warnings"), when, lists=nga_lists)
    newest = navarea.newest(warnings)  # of what is held now, new or kept: the feed reads staleness from this
    if err:
        health("nga-navwarnings", False, err, when, newest_item=newest)
    else:
        save("navarea.json", {"source": source, "warnings": warnings})
        # Append-only history (data/navarea_history.jsonl): a warning NGA drops from its lists is kept here.
        navhistory.archive_warnings(common.DATA / navhistory.ARCHIVE, warnings, when or now_utc())
        # An area whose file failed keeps its earlier warnings; `since` is when its file last answered.
        before = (load("health.json", {}).get("nga-navwarnings") or {}).get("held_areas") or {}
        held_areas = {a: {"error": e, "since": (before.get(a) or {}).get("since") or when} for a, e in held.items()}
        kept = "".join(f"; {a} kept from the list of {h['since']} ({h['error']})" for a, h in held_areas.items())
        shown = [w for w in warnings if w.get("geometry") and navarea.in_force(w, when)]
        placed = len(shown) - len(navarea.rebroadcasts(shown)[1])  # a warning NGA also broadcast elsewhere is drawn once
        # list_as_of: the oldest date NGA put on the lists read this run (None when its API answered instead)
        health("nga-navwarnings", True, navarea.health_detail(warnings, placed, when, nga_lists) + kept, when,
               newest_item=newest, held_areas=held_areas, list_as_of=navarea.oldest_list(nga_lists), lists=nga_lists)
    summary["nga"] = err or f"{len(warnings)} warnings"

    programs, airports, err = faa.collect(when)
    if err:
        health("faa-nas-status", False, err, when)
    else:
        known = {**(load("faa_nas.json", {}).get("airports") or {}), **airports}  # keep places seen before
        save("faa_nas.json", {"source": faa.SOURCE_URL, "programs": programs, "airports": dict(sorted(known.items()))})
        n = faa.counts(programs)
        append_jsonl("faa_counts.jsonl", [{"at": when, **n}])  # Cordon's own baseline of concurrent programs
        health("faa-nas-status", True, f"{n['ground_stop']} ground stops, {n['ground_delay']} ground delay programs, "
                                       f"{n['closure']} closures", when)
    summary["faa"] = err or f"{len(programs)} programs"

    countries, uk_changes, err, read, failed = fcdo.collect(load("fcdo.json", {}).get("countries"), when)
    if err:
        health("uk-fcdo-travel-advice", False, err, when)
    else:
        save("fcdo.json", {"source": fcdo.SOURCE_URL, "countries": countries})
        append_jsonl("changes.jsonl", [{**c, "lane": "fcdo"} for c in uk_changes])
        unread = sum(1 for r in countries.values() if r.get("alert_status") is None)
        against = sum(1 for r in countries.values() if r.get("alert_status"))
        health("uk-fcdo-travel-advice", True, f"{len(countries)} countries, {against} with advice against some travel; "
               f"{read} country pages re-read this run" + (f", {failed} failed" if failed else "")
               + (f", {unread} not yet read" if unread else ""), when)
    summary["fcdo"] = err or f"{len(countries)} countries, {len(uk_changes)} changes, {read} pages read"

    places, ca_changes, generated, err = canada.collect(load("canada.json", {}).get("countries"), when)
    if err:
        health("gac-travel-advisories", False, err, when)
    else:
        save("canada.json", {"source": canada.SOURCE_URL, "generated": generated, "countries": places})
        append_jsonl("changes.jsonl", [{**c, "lane": "canada"} for c in ca_changes])
        n = {lv: sum(1 for r in places.values() if r["level"] == lv) for lv in canada.LEVELS}
        regional = sum(1 for r in places.values() if r["regional"])
        health("gac-travel-advisories", True, f"{len(places)} places: {n[3]} avoid all travel, {n[2]} avoid "
               f"non-essential travel, {n[1]} high degree of caution, {regional} with regional advisories; index "
               f"generated {generated or 'at an unstated time'}", when)
    summary["canada"] = err or f"{len(places)} places, {len(ca_changes)} changes"

    dests, nz_changes, err, read, failed = safetravel.collect(load("safetravel.json", {}).get("countries"), when)
    if err:
        health("nz-mfat-safetravel", False, err, when)
    else:
        save("safetravel.json", {"source": safetravel.SOURCE_URL, "countries": dests})
        append_jsonl("changes.jsonl", [{**c, "lane": "safetravel"} for c in nz_changes])
        n = {lv: sum(1 for r in dests.values() if r["level"] == lv) for lv in safetravel.LEVELS}
        regional = sum(1 for r in dests.values() if r.get("regional_note"))
        unread = sum(1 for r in dests.values() if not r.get("page_for"))
        health("nz-mfat-safetravel", True, f"{len(dests)} destinations: {n['avoid']} do not travel, {n['high']} avoid "
               f"non-essential travel, {n['medium']} increased caution, {regional} with other levels in some areas; "
               f"{read} country pages re-read this run" + (f", {failed} failed" if failed else "")
               + (f", {unread} not yet read" if unread else ""), when)
    summary["safetravel"] = err or f"{len(dests)} destinations, {len(nz_changes)} changes, {read} pages read"

    held_jp = load("japan.json", {})
    # Every notice is archived (data/japan_notices.jsonl, append-only) before japan.json drops those over 14 days.
    jp, jp_changes, err, read, failed = japan.collect(
        held_jp, when, archive=lambda ns: japan.archive_notices(common.DATA / japan.ARCHIVE, ns, when))
    if err:
        health("jp-mofa-overseas-safety", False, err, when)
    else:
        save("japan.json", {"source": japan.NEW_URL, **jp})
        append_jsonl("changes.jsonl", [{**c, "lane": "japan"} for c in jp_changes])
        cs = jp["countries"]
        recent = sum(1 for n in jp["notices"].values() if n["at"] >= recent_cut(when, 72))
        unplaced = sum(1 for n in jp["notices"].values() if not n.get("iso"))
        health("jp-mofa-overseas-safety", True,
               f"{len(jp['notices'])} notices held ({recent} in the last 72 hours" +
               (f", {unplaced} naming no country" if unplaced else "") + f"); danger levels for {len(cs)} of "
               f"{japan.READABLE} countries: {sum(1 for r in cs.values() if r['max_level'] >= 4)} at level 4, "
               f"{sum(1 for r in cs.values() if r['max_level'] == 3)} at level 3, "
               f"{sum(1 for r in cs.values() if r['max_level'] == 2)} at level 2; {read} country files re-read this run"
               + (f", {failed} failed" if failed else ""), when)
    summary["japan"] = err or f"{len(jp['notices'])} notices, {len(jp['countries'])} countries, {len(jp_changes)} changes, {read} files read"

    nl_docs, nl_changes, err = netherlands.collect(load("netherlands.json", {}).get("countries"), when)
    if err:
        health("nl-minbuza-travel-advice", False, err, when)
    else:
        save("netherlands.json", {"source": netherlands.API, "countries": nl_docs})
        append_jsonl("changes.jsonl", [{**c, "lane": "netherlands"} for c in nl_changes])
        n = {c: sum(1 for r in nl_docs.values() if r["colour"] == c) for c in netherlands.ORDER}
        regional = sum(1 for r in nl_docs.values() if r.get("regional"))
        unread = sum(1 for r in nl_docs.values() if r.get("unread_since"))
        no_code = sum(1 for r in nl_docs.values() if not r.get("iso"))
        health("nl-minbuza-travel-advice", True, f"{len(nl_docs)} destinations: {n['rood']} red, {n['oranje']} orange, "
               f"{n['geel']} yellow, {n['groen']} green; {regional} with more than one colour"
               + (f"; {unread} whose colour could not be read (last reading kept)" if unread else "")
               + (f"; {no_code} with no country code (not placed)" if no_code else ""), when)
    summary["netherlands"] = err or f"{len(nl_docs)} destinations, {len(nl_changes)} changes"

    notices, cdc_changes, err = cdc.collect(load("cdc.json", {}).get("notices"), when)
    if err:
        health("cdc-travel-notices", False, err, when)
    else:
        save("cdc.json", {"source": cdc.SOURCE_URL, "notices": notices})
        append_jsonl("changes.jsonl", [{**c, "lane": "cdc"} for c in cdc_changes])
        n = {lv: sum(1 for r in notices.values() if r["level"] == lv) for lv in cdc.LEVELS}
        unplaced = sum(1 for r in notices.values() if not r["countries"])
        health("cdc-travel-notices", True, f"{len(notices)} notices: {n[4]} level 4, {n[3]} level 3, {n[2]} level 2, "
               f"{n[1]} level 1" + (f"; {unplaced} matched no country" if unplaced else ""), when)
    summary["cdc"] = err or f"{len(notices)} notices, {len(cdc_changes)} changes"


    held_tfr = load("tfr.json", {})
    tfrs, err, read, failed = tfr.collect(held_tfr.get("tfrs"), when)
    if err:
        health("faa-tfr", False, err, when)
    else:
        gone = tfr.remember(held_tfr.get("tfrs"), tfrs, held_tfr.get("gone"), when)
        save("tfr.json", {"source": tfr.LIST_URL, "tfrs": tfrs, "gone": gone})
        health("faa-tfr", True, tfr.health_detail(tfrs, read, failed), when)
    summary["tfr"] = err or f"{len(tfrs)} TFRs, {read} details read"

    sections, prn_changes, err = faaprn.collect(load("faa_prn.json", {}).get("sections"), when)
    if err:
        health("faa-prohibitions-notices", False, err, when)
    else:
        save("faa_prn.json", {"source": faaprn.SOURCE_URL, "sections": sections})
        append_jsonl("changes.jsonl", [{**c, "lane": "faaprn"} for c in prn_changes])
        health("faa-prohibitions-notices", True, faaprn.summary(sections), when)
    summary["faaprn"] = err or f"{len(sections)} sections, {len(prn_changes)} changes"
    return summary if part == "base" else _nms(summary, when)


def _nms(summary: dict, when: str) -> dict:
    # FAA NMS-API: the suite's one NOTAM reader (cordon/nms.py). It publishes subset files for other programs and
    # launch.json for Launch; the feed's NOTAM items (feed.notam_items) are built from its significant.json. Health is
    # written only when a request was made, so "waiting" (no keys) and the bulk-window wait leave the feed's health
    # block untouched.
    st, asked = nms.collect()
    if asked:
        health("faa-nms", st.get("status") == "ok", st.get("error") or
               f"{st.get('mode')}; {(st.get('counts') or {}).get('held', 0)} held; subsets {st.get('subsets')}; "
               f"launch {st.get('launch')}", when)
    summary["nms"] = (f"{st.get('status')} ({st.get('mode') or '-'}): " +
                      (st.get("error") or st.get("note") or f"subsets {st.get('subsets')}, {st.get('requests')} requests"))
    return summary
