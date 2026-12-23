"""Append-only history of every NGA navigational warning Cordon has read (data/navarea_history.jsonl).

NGA drops a warning from its daily lists once it is cancelled or old, and data/navarea.json holds only what the lists
carry now, so a warning in force for 2-3 days leaves no trace after that. This store keeps each warning as read: one
line when it is first seen, another when its content changes, and a `gone` line when it leaves the lists. Lines are
never rewritten or pruned. A warning's first seen is the `archived_at` of its first line; its last seen is the
`archived_at` of its `gone` line (or the run time while it is still listed); its cancel time is `cancel_at`."""
import hashlib
import json
from pathlib import Path

ARCHIVE = "navarea_history.jsonl"
FORMAT = "cordon-navarea-history-1"
KEYS = ("id", "area", "subregion", "number", "issued", "authority", "category", "sea", "place", "headline", "text",
        "geometry", "cancel_at", "radius_m", "corridor_half_width_m")


def digest(w: dict) -> str:
    """A short hash of the warning's content (the fields the history keeps)."""
    body = {k: w.get(k) for k in KEYS}
    return hashlib.sha1(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def read(path) -> tuple[dict, list]:
    """The latest line per warning id in the store, and the lines read (unreadable lines are skipped)."""
    path = Path(path)
    last, lines = {}, []
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for ln in fh:
                try:
                    row = json.loads(ln)
                    last[row["key"]] = row
                    lines.append(row)
                except (ValueError, KeyError, TypeError):
                    continue
    return last, lines


def archive_warnings(path, warnings: list, at: str) -> list:
    """Append what changed since the store's last line for each warning, and return the lines written.

    `warnings` is the list as read now (navarea.collect's output). A warning is written when first seen, again when
    its content changes (or when it returns after a `gone` line), and a `gone` line is written once when an id the
    store holds as listed is no longer in `warnings`."""
    path = Path(path)
    last, _ = read(path)
    out, now_ids = [], set()
    for w in sorted(warnings or [], key=lambda x: x.get("id") or ""):
        key = w.get("id")
        if not key:
            continue
        now_ids.add(key)
        dg = digest(w)
        prev = last.get(key)
        if prev and prev.get("event") != "gone" and prev.get("digest") == dg:
            continue
        out.append({"format": FORMAT, "archived_at": at, "key": key, "event": "seen" if not prev else "changed",
                    "digest": dg, "warning": {k: w[k] for k in KEYS if k in w}})
    for key, prev in sorted(last.items()):
        if key not in now_ids and prev.get("event") != "gone":
            out.append({"format": FORMAT, "archived_at": at, "key": key, "event": "gone", "digest": prev.get("digest")})
    if out:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            for line in out:
                fh.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")
    return out


def backfill(path, snapshots) -> int:
    """Replay (time, warnings) snapshots, oldest first, into the store; returns the lines written."""
    return sum(len(archive_warnings(path, ws, at)) for at, ws in snapshots)
