import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cordon import epa, feed  # noqa: E402


def row(n, name, state="IA", updated="12/14/2026", field="Yes", rtype="Emergency", contact="A Person"):
    cells = [f'<a href="site_profile.aspx?site_id={n}">{name}</a>', "Middletown", state, contact, updated, field,
             rtype, "CERCLA", "Removal Assessment"]
    return "<tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr>"


PAGE = ("<table>" + row(17211, "IAAAP Lead Azide") + row(17200, "Smith Residence Mercury", rtype="Time-Critical")
        + row(9000, "Old Emergency") + row(17100, "No Field", field="No") + row(17150, "Plan", rtype="-")
        + "</table>").encode()
NOW = "2026-12-16T12:00:00Z"


class EpaTests(unittest.TestCase):
    def test_new_responses_are_kept_without_contacts_or_family_names(self):
        with tempfile.TemporaryDirectory() as d:
            arc = Path(d) / "a.jsonl"
            keep = lambda r, w: epa.archive(r, w, arc)  # noqa: E731
            state, read, err = epa.collect(None, NOW, fetch=lambda u, t: (PAGE, None), keep=keep)
            self.assertEqual((read, err, sorted(state["sites"])), (5, None, ["17200", "17211"]))
            self.assertEqual(state["sites"]["17211"]["significance"]["tier"], "notable")
            self.assertEqual(state["sites"]["17200"]["significance"]["tier"], "routine")
            self.assertEqual(state["sites"]["17200"]["name"], "residential site")
            text = arc.read_text(encoding="utf-8")
            self.assertNotIn("A Person", text)
            self.assertNotIn("Smith", text)
            self.assertEqual(epa.archive(epa.parse(PAGE), NOW, arc), 0)

    def test_read_interval_and_failures_keep_what_is_held(self):
        self.assertFalse(epa.due({"tried_at": NOW}, "2026-12-16T17:00:00Z"))
        self.assertTrue(epa.due({"tried_at": NOW}, "2026-12-16T18:00:00Z"))
        old = {"max_id": 5, "sites": {"1": {"updated": "2026-12-14"}}}
        for reply in ((None, "HTTP 500"), (b"<html></html>", None)):
            state, _, err = epa.collect(old, NOW, fetch=lambda u, t, r=reply: r, keep=lambda r, w: 0)
            self.assertTrue(err)
            self.assertEqual(state["sites"], old["sites"])

    def test_feed_items_pass_the_linter_and_are_withheld_when_stale(self):
        state, _, _ = epa.collect(None, NOW, fetch=lambda u, t: (PAGE, None), keep=lambda r, w: 0)
        health = {"epa-response": {"last_ok": NOW, "checked_at": NOW}}
        now = datetime(2026, 12, 16, 12, 30, tzinfo=timezone.utc)
        fc = feed.build({}, {}, {}, {}, now, health=health, sites=state)
        self.assertEqual([x for x in fc["dropped"] if "epa" in x["id"]], [])
        f = next(f for f in fc["features"] if f["properties"]["id"] == "cordon:epa:17211")
        self.assertEqual(f["properties"]["subdivisions"], ["US-IA"])
        self.assertEqual(f["properties"]["tier"], "routine")
        fc = feed.build({}, {}, {}, {}, datetime(2026, 12, 20, tzinfo=timezone.utc), health=health, sites=state)
        self.assertEqual(fc["health"]["epa-response"]["withheld"], 2)


if __name__ == "__main__":
    unittest.main()
