import unittest

from shortlist import tracker

ROWS = [
    {**tracker.blank_row(), "Role": "Implementation Manager", "Company": "Brightpath", "Status": "Applied",
     "Stage": "Series A", "ATS": "Ashby", "Link": "https://jobs.ashbyhq.com/brightpath/1", "Applied": "2026-11-20",
     "Source": "Accel portfolio, Tier 1", "Notes": "2026-11-20 applied"},
    {**tracker.blank_row(), "Role": "Operations Lead", "Company": "Railyard", "Status": "Prospect"},
    {**tracker.blank_row(), "Role": "Deployment Strategist", "Company": "Fernway", "Status": "Approved",
     "Contact": "A. Founder, CEO", "Contact email": "founder@example.com (unconfirmed)"},
]


class Tracker(unittest.TestCase):
    def test_nineteen_columns(self):
        self.assertEqual(len(tracker.NAMES), 19)

    def test_notion_and_sheets_end_identical(self):
        """The shared adapter test: the same rows through both trackers come back identical."""
        for row in ROWS:
            with self.subTest(row=row["Company"]):
                self.assertEqual(tracker.validate(row), [])
                via_notion = tracker.from_notion(tracker.to_notion(row))
                via_sheets = tracker.from_sheets(tracker.to_sheets(row))
                self.assertEqual(via_notion, row)
                self.assertEqual(via_sheets, row)
                self.assertEqual(via_notion, via_sheets)

    def test_validate_rejects_bad_status_and_date(self):
        bad = {**tracker.blank_row(), "Role": "X", "Company": "Y", "Status": "Ghosted", "Applied": "11/20"}
        errs = tracker.validate(bad)
        self.assertTrue(any("Status" in e for e in errs))
        self.assertTrue(any("Applied" in e for e in errs))

    def test_upsert_updates_and_appends_notes(self):
        rows = tracker.upsert([], ROWS[0], today="2026-11-20")
        rows = tracker.upsert(rows, {"Role": "Implementation Manager", "Company": "Brightpath",
                                     "Status": "Interviewing", "Notes": "2026-11-28 first screen"}, today="2026-11-28")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Status"], "Interviewing")
        self.assertIn("applied", rows[0]["Notes"])
        self.assertIn("first screen", rows[0]["Notes"])
        self.assertEqual(rows[0]["Last update"], "2026-11-28")

    def test_csv_round_trip(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.csv")
            tracker.write_csv(p, ROWS)
            self.assertEqual(tracker.read_csv(p), ROWS)

    def test_schema_dropdowns(self):
        schema = tracker.notion_schema()
        self.assertIn("title", schema["Role"])
        self.assertEqual([o["name"] for o in schema["Status"]["select"]["options"]], tracker.STATUS)
        self.assertEqual(tracker.sheets_validation()["C"]["values"], tracker.STATUS)


if __name__ == "__main__":
    unittest.main()
