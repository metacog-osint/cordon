"""What the page, the README and the method say about Cordon's own sources and review matches what the program does."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cordon import feed  # noqa: E402

READERS = ["README.md", "site_src/index.html", "doctrine/method.md", "doctrine/sources.json", "doctrine/assumptions.json"]


def text(name: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / name).read_text(encoding="utf-8"))


def script(name: str) -> str:
    """One two-space-indented function of the page script, as written."""
    src = (ROOT / "site_src" / "app.js").read_text(encoding="utf-8")
    return re.search(rf"^  function {name}\(.*?^  }}", src, re.S | re.M).group(0)


class PostureLog(unittest.TestCase):
    TEXT = {"lane": "state", "kind": "text", "at": "2026-11-04T18:05:49Z"}

    def test_the_log_counts_embassy_changes_of_any_age(self):
        moved = {"lane": "state", "kind": "posture", "at": "2026-11-20T10:00:00Z"}
        later = {**moved, "at": "2027-03-01T10:00:00Z"}
        other = {"lane": "easa", "kind": "posture", "at": "2027-04-01T00:00:00Z"}
        self.assertEqual(feed.posture_log([later, self.TEXT, moved, other]),
                         {"since": "2026-11-04T18:05:49Z", "count": 2, "latest": "2027-03-01T10:00:00Z"})

    def test_a_log_with_no_embassy_change_still_says_when_it_began(self):
        self.assertEqual(feed.posture_log([self.TEXT]), {"since": "2026-11-04T18:05:49Z", "count": 0, "latest": None})
        self.assertEqual(feed.posture_log([]), {"since": None, "count": 0, "latest": None})


@unittest.skipUnless(shutil.which("node"), "needs node")
class PageSentences(unittest.TestCase):
    def say(self, name: str, value) -> str:
        js = ("var T = { format: function (iso) { return iso.slice(0, 10); } };\n" + script(name)
              + f"\nconsole.log({name}({json.dumps(value)}));")
        return subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=120, check=True).stdout.strip()

    def test_the_status_sentence_follows_the_log(self):
        log = {"since": "2026-11-04T18:05:49Z", "count": 0, "latest": None}
        self.assertEqual(self.say("postureLog", log),
                         "No change of status has been recorded since the log began on 2026-11-04.")
        self.assertEqual(self.say("postureLog", {**log, "count": 1, "latest": "2027-01-05T00:00:00Z"}),
                         "The log began on 2026-11-04 and holds 1 change of status, the latest on 2027-01-05.")
        self.assertEqual(self.say("postureLog", None), "")

    def test_the_embassy_count_is_read_from_the_health_line(self):
        self.assertEqual(self.say("alertsRoute", "23 of 55 posts answered (20 only through Google News search); e.g. HTTP 403"),
                         "At the last check, Cordon had an answer for 23 of 55 posts, 20 of them only through the search.")
        self.assertEqual(self.say("alertsRoute", "55 of 55 posts answered"),
                         "At the last check, Cordon had an answer for 55 of 55 posts, 0 of them only through the search.")
        self.assertEqual(self.say("alertsRoute", "no data"), "")

    def test_collect_still_writes_the_line_the_page_reads(self):
        src = text("cordon/collect.py")
        self.assertIn("posts answered{searched}", src)
        self.assertIn('f" ({len(via)} only through Google News search)"', src)


class Statements(unittest.TestCase):
    def test_the_embassy_route_is_named_wherever_the_lane_is_described(self):
        for name in READERS:
            with self.subTest(file=name):
                self.assertIn("Google News", text(name))
                self.assertRegex(text(name), r"(?i)silence from a post is not evidence of calm")

    def test_sentences_that_claimed_too_much_are_gone(self):
        for name in READERS + ["doctrine/indicators.json", "cordon/review.py"]:
            with self.subTest(file=name):
                self.assertNotRegex(text(name), r"each post's RSS|goes to a person|no judgment of its own|straight from the issuing")

    def test_the_stated_pace_is_about_every_half_hour(self):
        for name in READERS[:3]:
            with self.subTest(file=name):
                self.assertIn("about every half hour", text(name))
                self.assertNotRegex(text(name), r"(?i)every hour|runs hourly|\(hourly,")

    def test_the_changes_table_says_that_it_groups_text_revisions_by_day(self):
        self.assertIn("grouped into one row for each day", text("site_src/index.html"))


if __name__ == "__main__":
    unittest.main()
