"""One-off: replay the git snapshots of data/navarea.json (oldest first) into data/navarea_history.jsonl.

Run from the repo root on a full clone: python tools/navhistory_backfill.py. It stops if the store already has lines."""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cordon import navhistory  # noqa: E402


def git(*a) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True).stdout


def main() -> int:
    path = ROOT / "data" / navhistory.ARCHIVE
    if path.exists() and path.stat().st_size:
        print("store already has lines; nothing done")
        return 1
    revs = [ln.split(" ", 1) for ln in git("log", "--reverse", "--format=%H %cI", "--", "data/navarea.json").splitlines()]
    snaps = []
    for sha, when in revs:
        try:
            doc = json.loads(git("show", f"{sha}:data/navarea.json"))
        except (subprocess.CalledProcessError, ValueError):
            continue
        at = datetime.fromisoformat(when).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        snaps.append((at, doc.get("warnings") or []))
    print(f"{len(snaps)} snapshots, {navhistory.backfill(path, snaps)} lines written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
