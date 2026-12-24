"""Cordon command line. Standard library only.

    python tools/cordon.py collect          fetch every source; update data/ (a failing source keeps its last data)
    python tools/cordon.py collect --skip nms   every source but the FAA NMS-API lane
    python tools/cordon.py collect --only nms   the FAA NMS-API lane alone (it uploads the archive with GITHUB_TOKEN)
    python tools/cordon.py build            write site/ (the map page, feed.geojson, map.json) from data/
    python tools/cordon.py check            lint the feed with the doctrine kit; check the registers
    python tools/cordon.py feeds            write site/feeds/ (Atom and JSON Feed) from site/data/feed.geojson
    python tools/cordon.py reviews <dir>    write one file per departure-status change to review (title, then body)
    python tools/cordon.py significance-backfill <dir>
                                            one-off: rebuild data/nms_significance.json (and the chains' working
                                            copy) from the NMS archive's day files in <dir>, every one from the first
                                            (gh release download nms-archive-YYYY-MM -R metacog-osint/cordon
                                            -p "nms-*.jsonl.gz" -D <dir>, for each month)
"""
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cordon import collect, easa, events, feed, gnss, navarea, nms  # noqa: E402
from cordon.common import load, read_jsonl  # noqa: E402
from tic_doctrine import contract, geo, registers  # noqa: E402
from tic_doctrine import feeds as tic_feeds  # noqa: E402

SRC, OUT = ROOT / "site_src", ROOT / "site"
LANES = {"advisories.json": "state-travel-advisories", "alerts.json": "us-embassy-alerts",
         "czibs.json": "easa-czib", "sibs.json": "easa-sib", "dvids.json": "dvids-news", "epa.json": "epa-response", "swx.json": "icao-swx-advisories", "fedreg.json": "fedreg-33cfr165",
         "navarea.json": "nga-navwarnings", "faa_nas.json": "faa-nas-status",
         "fcdo.json": "uk-fcdo-travel-advice", "tfr.json": "faa-tfr", "canada.json": "gac-travel-advisories",
         "cdc.json": "cdc-travel-notices", "safetravel.json": "nz-mfat-safetravel",
         "faa_prn.json": "faa-prohibitions-notices", "japan.json": "jp-mofa-overseas-safety",
         "netherlands.json": "nl-minbuza-travel-advice"}


def data() -> dict:
    """Every data file, each stamped with its source's last good fetch from health.json."""
    health = load("health.json", {})
    out = {"health": health}
    for name, src in LANES.items():
        d = dict(load(name, {}) or {})
        d["fetched_at"] = (health.get(src) or {}).get("last_ok")
        out[name] = d
    # The NMS lane's ranked NOTAMs and index, written by collect into the cached cache/nms/out/ (absent elsewhere).
    for name, key in ((nms.SIG_FILE, "notams"), ("index.json", "notam_index")):
        p = nms.OUT / name
        try:
            out[key] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        except ValueError:
            out[key] = None
    return out


def map_data(d: dict, fc: dict) -> dict:
    """The compact picture the map page draws."""
    adv = d["advisories.json"].get("advisories") or {}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    nga = fc["health"].get("nga-navwarnings") or {}
    old_areas = navarea.held_too_long(nga.get("held_areas"), now, feed.STALE_HOURS)
    shown = [w for w in d["navarea.json"].get("warnings") or [] if w.get("geometry") and navarea.in_force(w, now)
             and w.get("area") not in old_areas and nga.get("state") not in ("stale", "never")]
    leads, merged = navarea.rebroadcasts(shown)  # a warning NGA also broadcast in another series is drawn once
    return {
        "generated_at": fc["generated_at"],
        "advisories": [{"key": k, "iso": r["iso"], "name": r["name"], "level": r["level"], "level_text": r["level_text"],
                        "link": r["link"], "updated": r.get("updated"), "posture": r["posture"]["state"],
                        "sentence": r["posture"]["sentence"], "since": r["posture"].get("effective")} for k, r in sorted(adv.items())],
        "czibs": [b for b in d["czibs.json"].get("bulletins") or [] if easa.in_force(b, now)],
        # A stale warning list is not drawn: the Sources table says why (see feed.source_health).
        "warnings": [{**{k: w.get(k) for k in ("id", "number", "category", "headline", "sea", "place", "issued",
                                               "geometry", "cancel_at")},
                      **({"also": [r["number"] for r in leads[w["id"]]]} if w["id"] in leads else {})}
                     for w in shown if w["id"] not in merged],
        "alerts": d["alerts.json"].get("posts") or {},
        "changes": sorted(read_jsonl("changes.jsonl"), key=lambda c: c.get("at", ""), reverse=True)[:60],
        "health": fc["health"],
        # FAA programs as published in the feed (a stale list is withheld there, so it is not drawn either).
        "faa": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                 "until": f["properties"].get("valid_until"), **{k: f["properties"]["measures"].get(k) for k in
                 ("program", "airport", "airport_name", "reason", "start", "notam", "avg_delay_min", "core30")},
                 "subdivisions": f["properties"].get("subdivisions") or [],
                 "coordinates": f["geometry"]["coordinates"] if f["geometry"] and f["geometry"]["type"] == "Point" else None}
                for f in fc["features"] if f["properties"]["id"].startswith("cordon:faa:")],
        # The FCDO's advice as published in the feed (withheld there when stale, so not listed either).
        # TFRs with an area, as published in the feed (withheld there when stale, so not drawn either).
        "tfr": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                 "until": f["properties"].get("valid_until"), "link": f["properties"]["link"], "geometry": f["geometry"],
                 "subdivisions": f["properties"].get("subdivisions") or [],
                 **{k: f["properties"]["measures"].get(k) for k in ("notam_id", "type", "effective", "floor", "ceiling",
                                                                    "impact", "impact_basis", "area_km2",
                                                                    "nearest_core30", "reissue_of")}}
                for f in fc["features"] if f["properties"]["id"].startswith("cordon:tfr:") and f["geometry"]],
        "fcdo": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                  "link": f["properties"]["link"], "countries": f["properties"]["countries"],
                  **{k: f["properties"]["measures"].get(k) for k in ("alert_status", "advice", "change", "updated", "new",
                                                                     "from_advice")}}
                 for f in fc["features"] if f["properties"]["id"].startswith("cordon:fcdo:")],
        # CDC's travel health notices as published in the feed (withheld there when stale, so not listed either).
        "cdc": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                 "link": f["properties"]["link"], "countries": f["properties"]["countries"],
                 **{k: f["properties"]["measures"].get(k) for k in ("level", "level_text", "summary", "published", "date",
                                                                    "new", "change", "from_level")}}
                for f in fc["features"] if f["properties"]["id"].startswith("cordon:cdc:")],
        # Canada's advisories as published in the feed (withheld there when stale, so not listed either).
        "canada": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                    "link": f["properties"]["link"], "countries": f["properties"]["countries"],
                    **{k: f["properties"]["measures"].get(k) for k in ("level", "advisory", "regional", "update_type",
                                                                       "update", "updated", "new", "from_advice",
                                                                       "from_regional")}}
                   for f in fc["features"] if f["properties"]["id"].startswith("cordon:canada:")],
        # New Zealand's advice as published in the feed (withheld there when stale, so not listed either).
        "safetravel": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                        "link": f["properties"]["link"], "countries": f["properties"]["countries"],
                        **{k: f["properties"]["measures"].get(k) for k in ("level", "advice", "regional_note", "updated",
                                                                           "new", "from_advice", "from_regional_note")}}
                       for f in fc["features"] if f["properties"]["id"].startswith("cordon:safetravel:")],
        # Japan's danger levels and notices, and the Netherlands' colour codes, as published in the feed.
        "japan": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                   "link": f["properties"]["link"], "countries": f["properties"]["countries"],
                   **{k: f["properties"]["measures"].get(k) for k in ("level", "levels", "advice", "advice_ja", "title_ja",
                                                                      "updated", "updated_day", "new", "declared_move", "from_advice",
                                                                      "from_levels", "type_en", "lead_ja", "issued")}}
                  for f in fc["features"] if f["properties"]["id"].startswith(("cordon:japan:", "cordon:japannotice:"))],
        "netherlands": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                         "link": f["properties"]["link"], "countries": f["properties"]["countries"],
                         **{k: f["properties"]["measures"].get(k) for k in ("colour", "colour_nl", "colours", "advice",
                                                                            "regional", "intro_nl", "updated", "new",
                                                                            "from_advice", "from_colours",
                                                                            "unread_since")}}
                        for f in fc["features"] if f["properties"]["id"].startswith("cordon:netherlands:")],
        # The FAA's prohibitions and advisories as published in the feed (withheld there when stale).
        "swx": [{"id": f["properties"]["id"], "title": f["properties"]["title"], "link": f["properties"]["link"],
                 "issuer": f["properties"]["sources"][0]["publisher"],
                 "until": f["properties"].get("valid_until"), **f["properties"]["measures"]}
                for f in fc["features"] if f["properties"]["id"].startswith(("cordon:swxadvisory:", "cordon:swxalert:", "cordon:swxnotice:"))],
        "faaprn": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                    "link": f["properties"]["link"], "countries": f["properties"]["countries"],
                    **{k: f["properties"]["measures"].get(k) for k in ("strongest", "entries", "firs", "new", "added",
                                                                       "removed")}}
                   for f in fc["features"] if f["properties"]["id"].startswith("cordon:faaprn:")],
        # International NOTAMs ranked notable or significant, as published in the feed (withheld there when stale).
        "notams": [{"id": f["properties"]["id"], "tier": f["properties"]["tier"], "title": f["properties"]["title"],
                    "until": f["properties"].get("valid_until"), "start": f["properties"].get("event_start"),
                    "geometry": f["geometry"], "precision": f["properties"]["precision_class"],
                    "countries": f["properties"]["countries"],
                    **{k: f["properties"]["measures"].get(k) for k in ("number", "fir", "location", "subject", "q_code",
                                                                       "lower", "upper", "window_mode",
                                                                       "geometry_basis", "text", "new")},
                    "significance": {k: (f["properties"]["measures"].get("significance") or {}).get(k)
                                     for k in ("tier", "cause", "cause_group", "rarity", "reasons", "basis")}}
                   for f in fc["features"] if f["properties"]["id"].startswith("cordon:notam:")],
        "points": {f["properties"]["id"]: f["geometry"]["coordinates"] for f in fc["features"]
                   if f["geometry"] and f["geometry"]["type"] == "Point" and f["properties"]["id"].startswith("cordon:advisory:")},
    }


def state_boxes(rings: list) -> list[list[float]]:
    """[west, south, east, north] boxes for a state's rings, one for its rings east of 0 degrees and one for those
    west of it, so a state across 180 degrees (Alaska) gets two boxes instead of one around the world."""
    out = {}
    for ring in rings:
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        b = [min(xs), min(ys), max(xs), max(ys)]
        side = "e" if b[0] >= 0 else "w"
        o = out.get(side)
        out[side] = b if o is None else [min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])]
    return [out[k] for k in sorted(out)]


def build() -> dict:
    d = data()
    fc = feed.build(d["advisories.json"], d["alerts.json"], d["czibs.json"], d["navarea.json"],
                    datetime.now(timezone.utc), d["health"], d["faa_nas.json"], uk=d["fcdo.json"], tfrs=d["tfr.json"],
                    ca=d["canada.json"], health_notices=d["cdc.json"], nz=d["safetravel.json"],
                    prn=d["faa_prn.json"], jp=d["japan.json"], nl=d["netherlands.json"], dropped_log=ROOT / "data" / "history" / "dropped.jsonl",
                    sibs=d["sibs.json"], releases=d["dvids.json"], sites=d["epa.json"], zones=d["fedreg.json"], swx_notices=d["swx.json"],
                    notams=d["notams"], notam_index=d["notam_index"])
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    (OUT / "data").mkdir(exist_ok=True)
    subs = json.loads(geo.SUBDIVISIONS.read_text(encoding="utf-8"))["subdivisions"]
    (OUT / "geo" / "states.json").write_text(json.dumps(
        {"source": "doctrine kit geo/subdivisions.json (Natural Earth 1:10m, public domain): code, name and boxes only "
                   "(one box per side of 180 degrees, so Alaska's Aleutians do not make a box around the world)",
         "states": [{"code": s["code"], "name": s["name"], "boxes": state_boxes(s["rings"])} for s in subs]},
        separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    (OUT / "data" / "feed.geojson").write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")) + "\n",
                                               encoding="utf-8", newline="\n")
    (OUT / "data" / "map.json").write_text(json.dumps(map_data(d, fc), ensure_ascii=False, separators=(",", ":")) + "\n",
                                           encoding="utf-8", newline="\n")
    ev = events.build(d["czibs.json"].get("bulletins") or [], read_jsonl("changes.jsonl"),
                      canada=d["canada.json"].get("countries") or {})
    (OUT / "data" / "events.json").write_text(json.dumps(ev, indent=1, ensure_ascii=False) + "\n",
                                              encoding="utf-8", newline="\n")
    # NOTAM subsets from the NMS lane (cordon/nms.py), written by collect into the cached cache/nms/out/.
    if (nms.OUT / "index.json").exists():
        shutil.copytree(nms.OUT, OUT / "data" / "notams")
    # GPS/GNSS NOTAMs for Noisefloor (cordon/gnss.py), written by collect into the cached cache/nms/archive/gnss/.
    # With no local copy and the published one unreadable, stop before the deploy: never publish less than the site holds.
    g = (load(nms.STATE, {}) or {}).get("gnss") or {}
    if g.get("status") == "unreachable":
        raise RuntimeError(f"GNSS NOTAM files not written ({g.get('error')}): not deploying a site without them")
    for rel, body in gnss.site_files(nms.gnss_dir()).items():
        (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
        (OUT / rel).write_text(body, encoding="utf-8", newline="\n")
    return fc


SITE_URL = "https://cordon.theintelligence.company"
# The kinds of item (the second part of a subject_id) that get a feed of their own even when none is in the feed this
# run, so a subscription never breaks. tests/test_feeds.py fails if cordon/ writes a kind missing here.
FEED_KINDS = ("advisory", "alert", "canada", "cdc", "czib", "dvids", "epa", "faa", "faaprn", "fcdo", "fedreg", "japan",
              "japannotice", "navwarn", "netherlands", "notam", "posture", "safetravel", "sib", "swxadvisory", "swxalert", "swxnotice",
              "tfr")
# The "levels" feed: the items whose level is their status (the State Department's advisory level, an embassy's
# posture, an EASA conflict-zone bulletin), so a reader sees each level change.
LEVEL_KINDS = ("advisory", "posture", "czib")


def build_feeds(site: Path = OUT) -> dict:
    """Atom and JSON Feed files under site/feeds/ from site/data/feed.geojson (the doctrine kit's feed builder): every
    item, the level changes, one pair per kind and one per country (every country in the kit's outlines, items or
    not). Run after the history step, so each item carries last_change."""
    fc = json.loads((site / "data" / "feed.geojson").read_text(encoding="utf-8"))
    ccs = sorted({c["cc"] for c in geo._countries() if c.get("cc")})
    return tic_feeds.build(fc, site / "feeds", site=SITE_URL, title="Cordon",
                           by=[("kind", "id:2"), ("country", "countries")],
                           views=[("levels", "id:2", list(LEVEL_KINDS)), ("anomalies", "tier", ["anomaly", "warning"])],
                           known={"kind": list(FEED_KINDS), "country": ccs})


def check() -> list[str]:
    errs = [f"registers: {e}" for e in registers.check(ROOT / "doctrine")]
    d = data()
    fc = feed.build(d["advisories.json"], d["alerts.json"], d["czibs.json"], d["navarea.json"], health=d["health"],
                    nas=d["faa_nas.json"], uk=d["fcdo.json"], tfrs=d["tfr.json"], ca=d["canada.json"],
                    health_notices=d["cdc.json"], nz=d["safetravel.json"], prn=d["faa_prn.json"], jp=d["japan.json"],
                    nl=d["netherlands.json"], sibs=d["sibs.json"], releases=d["dvids.json"], sites=d["epa.json"],
                    zones=d["fedreg.json"], swx_notices=d["swx.json"],
                    notams=d["notams"], notam_index=d["notam_index"])
    errs += [f"dropped {x['id']}: {x['errors']}" for x in fc["dropped"]]
    regs = registers.ids(ROOT / "doctrine")
    for f in fc["features"]:
        errs += [f"{f['properties']['id']}: {m}" for _, sev, m in contract.check(f, regs) if sev == "error"]
    return errs


def archive_pulls(paths):
    """(pulled_at, features) for each pull in the NMS archive's day files, in time order."""
    for p in sorted(paths, key=lambda x: x.name):
        yield from nms.archive_pulls(p.read_bytes())


def significance_backfill(directory: Path):
    """The manual backfill (the lane backfills itself from the releases; this is for a local run): the baseline and
    chains replayed from every archive day file in directory, which must hold every day from the archive's first,
    saved where the lane keeps them (data/nms_significance.json, the chains' working copy under cache/nms/archive/)
    and marked done, so the lane does not rebuild it."""
    from cordon import significance
    paths = sorted(directory.glob("nms-????-??-??.jsonl.gz"))
    if not paths:
        raise SystemExit(f"no nms-YYYY-MM-DD.jsonl.gz files in {directory}")
    b, chains, total = significance.replay(archive_pulls(paths))
    b["backfill"] = {"from": paths[0].name[4:14], "to": paths[-1].name[4:14], "done": True,
                     "at": b["updated_at"]}
    nms.save_significance(b, chains)
    return b, chains, total, len(paths)


def main(argv=None) -> int:
    cmd = (argv or sys.argv[1:] or ["help"])[0]
    if cmd == "collect":
        rest = (argv or sys.argv[1:])[1:]
        part = {("--skip", "nms"): "base", ("--only", "nms"): "nms", (): "all"}.get(tuple(rest))
        if part is None:
            print("usage: cordon.py collect [--skip nms | --only nms]", file=sys.stderr)
            return 2
        for k, v in collect.run(part=part).items():
            print(f"{k}: {v}")
        return 0
    if cmd == "build":
        fc = build()
        print(f"site/ written: {len(fc['features'])} feed items, {len(fc['dropped'])} dropped")
        return 0
    if cmd == "feeds":
        idx = build_feeds()
        errs = tic_feeds.check_dir(OUT / "feeds")
        print(f"site/feeds/ written: {len(idx['feeds'])} files" + (f"; problems: {errs[:5]}" if errs else ""))
        return 1 if errs else 0
    if cmd == "reviews":
        from cordon import review
        out = Path((argv or sys.argv[1:])[1] if len(argv or sys.argv[1:]) > 1 else "reviews")
        out.mkdir(parents=True, exist_ok=True)
        items = review.pending(read_jsonl("changes.jsonl"))
        for i, r in enumerate(items):
            (out / f"{i:03d}.md").write_text(r["title"] + "\n" + r["body"], encoding="utf-8", newline="\n")
        print(f"{len(items)} review(s) written to {out}")
        return 0
    if cmd == "significance-backfill":
        args = (argv or sys.argv[1:])[1:]
        if not args:
            print("usage: python tools/cordon.py significance-backfill <dir with nms-YYYY-MM-DD.jsonl.gz files>")
            return 2
        b, chains, total, files = significance_backfill(Path(args[0]))
        print(f"{files} day files: {total}; baseline from {b['start']} to {b['updated_at']}, "
              f"{(nms.common.DATA / nms.SIG_BASELINE).stat().st_size} bytes; {len(chains)} chains")
        return 0
    if cmd == "check":
        errs = check()
        for e in errs[:50]:
            print("  -", e)
        print("Cordon check:", "PASS" if not errs else f"FAIL ({len(errs)} problems)")
        return 1 if errs else 0
    print(__doc__)
    return 0 if cmd == "help" else 2


if __name__ == "__main__":
    sys.exit(main())
