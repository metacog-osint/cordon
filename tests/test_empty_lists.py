"""site_src/empty-lists.js: an empty list or a zero says whether its sources were read (tic-doctrine).

The module is plain JavaScript with no DOM; these tests run it in Node (present on GitHub's runners).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
NOW = int(datetime(2026, 12, 31, 4, 0, tzinfo=timezone.utc).timestamp() * 1000)
AT = "2026-12-31T03:40:00Z"
READ = {"state": "fresh", "checked_at": AT, "last_ok": AT}
DOWN = {"state": "failing", "checked_at": AT, "last_ok": "2026-12-29T03:40:00Z"}

RUNNER = """
import * as m from "./empty-lists.mjs";
let raw = "";
process.stdin.on("data", (c) => { raw += c; });
process.stdin.on("end", () => {
  const [calls, names] = JSON.parse(raw);
  process.stdout.write(JSON.stringify({ lists: Object.keys(m.LISTS), out: calls.map(([fn, args]) => m[fn](...args)) }));
});
"""


def run(calls: list) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        js = (ROOT / "site_src" / "empty-lists.js").read_text(encoding="utf-8").replace("./tic-doctrine.js", "./kit.mjs")
        (Path(tmp) / "empty-lists.mjs").write_text(js, encoding="utf-8")
        shutil.copyfile(ROOT / "doctrine" / "kit" / "js" / "tic-doctrine.js", Path(tmp) / "kit.mjs")
        (Path(tmp) / "run.mjs").write_text(RUNNER, encoding="utf-8")
        p = subprocess.run([NODE, "run.mjs"], cwd=tmp, input=json.dumps([calls, []]), capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        if p.returncode:
            raise AssertionError(p.stderr)
        return json.loads(p.stdout)


@unittest.skipUnless(NODE, "node is not installed")
class EmptyListsTest(unittest.TestCase):
    def test_one_source_down(self):
        health = {"faa-tfr": DOWN, "faa-nas-status": READ, "icao-swx-advisories": READ, "noaa-swpc-alerts": READ,
                  "nrcan-swx-alerts": DOWN, "sidc-presto": READ}
        got = run([["check", [health, k, NOW]] for k in ("tfr", "faa", "swx", "cdc")]
                  + [["allRead", [health, "tfr", NOW]], ["allRead", [health, "faa", NOW]]])["out"]
        self.assertEqual([r["state"] for r in got[:4]], ["not_read", "nothing_found", "partly_read", "not_read"])
        self.assertEqual(got[4:], [False, True])
        self.assertIn("An empty list here does not mean that nothing happened.", got[2]["sentence"])

    def test_every_list_the_page_names_exists(self):
        import re
        page = (ROOT / "site_src" / "app.js").read_text(encoding="utf-8")
        named = set(re.findall(r'(?:emptyNode\(d|allRead\(d\.health), "(\w+)"', page))
        named |= set(re.findall(r'count\("(\w+)"', page))
        self.assertTrue(named)
        self.assertEqual(named - set(run([])["lists"]), set())
