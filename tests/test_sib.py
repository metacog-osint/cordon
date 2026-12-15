import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cordon import feed, sib  # noqa: E402


def row(number, subject, issuer="EU", day="2026-07-22"):
    return (f'<tr onmouseover="x"> <td class="cell-date"> <a href="https://ad.easa.europa.eu/ad/{number}" '
            f'class="easa_cd">{number}</a> </td> <td class="cell-default"> <img src="https://ad.easa.europa.eu/static/'
            f'img/flags/x.gif" alt="{issuer}" title="{issuer}"> </td> <td class="cell-date"> {day} </td> <td> '
            f'<img alt="SIB" title="Safety Information Bulletin"> {subject}</td> </tr>')


PAGE = ("<table>" + row("2022-02R4", "Global Navigation Satellite System Outage") + row("2026-08", "Diode Cooler")
        + row("SAIB-2026-19", "GPS Braking System", "US") + "</table>").encode()


def got(url, timeout):
    return PAGE, None


class SibTests(unittest.TestCase):
    def test_reads_easa_bulletins_on_watched_topics(self):
        rows, changes, err = sib.collect(None, "2026-12-15T00:00:00Z", fetch=got, pause=lambda s: None)
        self.assertIsNone(err)
        self.assertEqual([(b["id"], b["number"]) for b in rows], [("2022-02", "2022-02R4")])
        self.assertEqual(changes, [], "a first read announces nothing")

    def test_revision_is_a_change_and_old_bulletins_are_kept(self):
        old = [{"id": "2022-02", "number": "2022-02R3", "subject": "s", "issued": "2025-01-01", "link": "u"},
               {"id": "2019-01", "number": "2019-01", "subject": "airspace", "issued": "2019-01-01", "link": "u"}]
        rows, changes, _ = sib.collect(old, "t", fetch=got, pause=lambda s: None)
        self.assertEqual([b["id"] for b in rows], ["2022-02", "2019-01"])
        self.assertEqual([(c["kind"], c["number"]) for c in changes], [("revised", "2022-02R4")])

    def test_a_failed_or_empty_page_keeps_the_last_good_list(self):
        old = [{"id": "2022-02"}]
        for reply in ((None, "HTTP 500"), (b"<html></html>", None)):
            rows, changes, err = sib.collect(old, "t", fetch=lambda u, t, r=reply: r, pause=lambda s: None)
            self.assertEqual((rows, changes), (old, []))
            self.assertTrue(err)

    def test_feed_item(self):
        rows, _, _ = sib.collect(None, "t", fetch=got, pause=lambda s: None)
        now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
        fc = feed.build({}, {}, {}, {}, now, sibs={"bulletins": rows, "fetched_at": "2026-12-15T11:00:00Z"})
        self.assertEqual([x for x in fc["dropped"] if "sib" in x["id"]], [])
        ids = [f["properties"]["id"] for f in fc["features"]]
        self.assertIn("cordon:sib:2022-02", ids)


if __name__ == "__main__":
    unittest.main()
