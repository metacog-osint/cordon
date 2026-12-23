"""The append-only NGA warning history (cordon/navhistory.py): new, changed, gone and returned warnings."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cordon import navhistory  # noqa: E402


def warn(i, text="HAZARD", cancel=None):
    return {"id": i, "area": "NAVAREA IV", "number": f"NAVAREA IV {i}", "issued": "211920Z DEC 2026", "category": "other",
            "headline": text, "text": text, "geometry": None, "cancel_at": cancel}


class History(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.path = Path(self.d.name) / "h.jsonl"

    def tearDown(self):
        self.d.cleanup()

    def events(self):
        return [(r["key"], r["event"], r["archived_at"]) for r in navhistory.read(self.path)[1]]

    def test_first_run_writes_each_warning_once(self):
        out = navhistory.archive_warnings(self.path, [warn("a"), warn("b")], "T1")
        self.assertEqual(len(out), 2)
        self.assertEqual(navhistory.archive_warnings(self.path, [warn("a"), warn("b")], "T2"), [])

    def test_change_adds_a_line_and_keeps_the_old_one(self):
        navhistory.archive_warnings(self.path, [warn("a")], "T1")
        navhistory.archive_warnings(self.path, [warn("a", cancel="2026-12-22T00:00:00Z")], "T2")
        self.assertEqual(self.events(), [("a", "seen", "T1"), ("a", "changed", "T2")])

    def test_dropped_warning_is_kept_and_marked_gone_once(self):
        navhistory.archive_warnings(self.path, [warn("a"), warn("b")], "T1")
        navhistory.archive_warnings(self.path, [warn("b")], "T2")
        navhistory.archive_warnings(self.path, [warn("b")], "T3")
        self.assertEqual(self.events(), [("a", "seen", "T1"), ("b", "seen", "T1"), ("a", "gone", "T2")])
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(text.count('"text":"HAZARD"'), 2)  # both warnings' text still there

    def test_return_after_gone_is_written_again(self):
        navhistory.archive_warnings(self.path, [warn("a")], "T1")
        navhistory.archive_warnings(self.path, [], "T2")
        navhistory.archive_warnings(self.path, [warn("a")], "T3")
        self.assertEqual([e[1] for e in self.events()], ["seen", "gone", "changed"])

    def test_backfill_replays_in_order_and_unreadable_lines_are_skipped(self):
        n = navhistory.backfill(self.path, [("T1", [warn("a")]), ("T2", []), ("T3", [warn("a")])])
        self.assertEqual(n, 3)
        with self.path.open("a", encoding="utf-8") as f:
            f.write("not json\n")
        self.assertEqual(len(navhistory.read(self.path)[1]), 3)
        json.loads(self.path.read_text(encoding="utf-8").splitlines()[0])


if __name__ == "__main__":
    unittest.main()
