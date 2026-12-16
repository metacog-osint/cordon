"""Subscribable feeds (tools/cordon.py build_feeds): every file valid, every kind and country always written, the
levels view, and the kind list in step with cordon/. Run as a plain script or with unittest."""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("cordon_cli", ROOT / "tools" / "cordon.py")   # not the cordon package
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)          # it puts the package and the doctrine kit on the path
from tic_doctrine import feeds as tic_feeds  # noqa: E402


def item(subject, tier, countries, stage=None):
    p = {"id": subject, "subject_id": subject, "kind": "observation", "tier": tier, "countries": countries,
         "title": subject, "published_at": "2026-12-15T06:00:00Z", "event_start": "2026-12-15T00:00:00Z"}
    if stage:
        p["response_stage"] = stage
    return {"type": "Feature", "geometry": None, "properties": p}


FEED = {"type": "FeatureCollection", "contract": "tic-feed/2", "program": "cordon", "licence": "test",
        "generated_at": "2026-12-15T06:00:00Z", "features": [
            item("cordon:advisory:UA", "anomaly", ["UA"], "state_travel_advisory:level_4"),
            item("cordon:posture:AF", "routine", ["AF"], "state_post_posture:suspended_operations"),
            item("cordon:navwarn:NAVAREA-XII-123-26", "routine", ["US"]),
        ]}


class Feeds(unittest.TestCase):
    def test_build(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d)
            (site / "data").mkdir()
            (site / "data" / "feed.geojson").write_text(json.dumps(FEED), encoding="utf-8")
            cli.build_feeds(site)
            self.assertEqual(tic_feeds.check_dir(site / "feeds"), [])
            n = {f["path"]: f["entries"] for f in json.loads((site / "feeds" / "index.json").read_text())["feeds"]}
            self.assertEqual(n["feeds/feed.xml"], 3)
            self.assertEqual(n["feeds/levels.xml"], 2)
            self.assertEqual(n["feeds/anomalies.xml"], 1)
            self.assertEqual(n["feeds/kind/navwarn.xml"], 1)
            self.assertEqual(n["feeds/country/ua.xml"], 1)
            self.assertEqual(n["feeds/country/fi.xml"], 0)          # written with no item
            for k in cli.FEED_KINDS:
                self.assertIn(f"feeds/kind/{k}.xml", n)

    def test_kinds_match_package(self):
        found = set()
        for p in (ROOT / "cordon").glob("*.py"):
            found |= set(re.findall(r'cordon:([a-z0-9-]+):', p.read_text(encoding="utf-8")))
        self.assertEqual(sorted(found - set(cli.FEED_KINDS)), [], "add these to FEED_KINDS in tools/cordon.py")


if __name__ == "__main__":
    unittest.main()
