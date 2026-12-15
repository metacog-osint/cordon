import json
import shutil
import subprocess
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "site_src" / "app.js"


class TestAgreementCount(unittest.TestCase):
    """The country view counts governments at their own highest level; it never ranks one scale against another."""

    def line(self, rows):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        js = APP.read_text(encoding="utf-8")
        code = js[js.index("function agreement("):js.index("function byIso(")] + f"console.log(agreement({json.dumps(rows)}));"
        return subprocess.run([node, "-e", code], capture_output=True, text=True, check=True, encoding="utf-8").stdout.strip()

    def test_counts_and_names_who_is_and_is_not(self):
        got = self.line([["US State Department", True, True], ["UK FCDO", True, True], ["Canada", True, False]])
        self.assertIn("2 of 3 governments (US State Department, UK FCDO). Not at theirs: Canada.", got)

    def test_an_unread_government_is_left_out_of_the_count(self):
        got = self.line([["US State Department", True, False], ["New Zealand", False, False]])
        self.assertIn("0 of 1 governments. Not read: New Zealand.", got)


if __name__ == "__main__":
    unittest.main()
