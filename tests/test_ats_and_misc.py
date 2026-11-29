import json
import re
import unittest
from pathlib import Path

from shortlist import ats, gates

ROOT = Path(__file__).resolve().parent.parent


class Ats(unittest.TestCase):
    def test_board_from_url(self):
        self.assertEqual(ats.board_from_url("https://jobs.ashbyhq.com/acme/123"), "ashby:acme")
        self.assertEqual(ats.board_from_url("https://job-boards.greenhouse.io/acme/jobs/9"), "greenhouse:acme")
        self.assertEqual(ats.board_from_url("https://boards.greenhouse.io/acme"), "greenhouse:acme")
        self.assertEqual(ats.board_from_url("https://jobs.lever.co/acme/abc"), "lever:acme")
        self.assertIsNone(ats.board_from_url("https://example.com/careers"))

    def test_parsers(self):
        a = ats.parse_ashby({"organizationName": "Acme", "jobs": [{"title": "Implementation Manager",
            "location": "Remote", "isRemote": True, "publishedAt": "2026-11-20T10:00:00Z",
            "jobUrl": "u", "descriptionPlain": "Requirements\n- 3+ years"}]}, "acme")
        g = ats.parse_greenhouse({"jobs": [{"title": "Ops Lead", "location": {"name": "New York"},
            "first_published": "2026-11-21T00:00:00Z", "absolute_url": "u", "content": "&lt;li&gt;3+ years&lt;/li&gt;"}]}, "acme")
        l = ats.parse_lever([{"text": "Deployment Lead", "categories": {"location": "Remote"},
            "createdAt": 1795000000000, "hostedUrl": "u", "descriptionPlain": "x", "lists": []}], "acme")
        self.assertEqual(a[0]["posted"], "2026-11-20")
        self.assertTrue(a[0]["remote"])
        self.assertEqual(g[0]["posted"], "2026-11-21")
        self.assertIn("- 3+ years", g[0]["description"])
        self.assertEqual(l[0]["ats"], "Lever")
        self.assertRegex(l[0]["posted"], r"^\d{4}-\d{2}-\d{2}$")


class Classify(unittest.TestCase):
    def test_types(self):
        self.assertEqual(gates.classify_question("Why do you want to work at Acme?"), "why_us")
        self.assertEqual(gates.classify_question("Tell us about a time you led a launch."), "about_you")
        self.assertEqual(gates.classify_question("Is there anything else you'd like us to know?"), "anything_else")


class Packaging(unittest.TestCase):
    def test_manifests_parse(self):
        for p in ["plugin.json", ".claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                  ".agents/plugins/marketplace.json"]:
            with self.subTest(p=p):
                data = json.loads((ROOT / p).read_text())
                if "version" in data:
                    self.assertEqual(data["version"], "0.1.0")

    def test_every_skill_has_frontmatter_matching_its_folder(self):
        skills = sorted((ROOT / "skills").iterdir())
        self.assertEqual({s.name for s in skills}, {"setup", "find-roles", "tailor", "reach-out", "answer"})
        for s in skills:
            text = (s / "SKILL.md").read_text()
            m = re.match(r"---\nname: (.+)\ndescription: (.+)\n---\n", text)
            self.assertIsNotNone(m, s.name)
            self.assertEqual(m.group(1), s.name)
            self.assertLessEqual(len(m.group(2)), 1024)

    def test_docs_follow_their_own_style_rules(self):
        """The README and skills must pass the same dash check the plugin enforces."""
        for p in [ROOT / "README.md", *sorted((ROOT / "skills").rglob("*.md"))]:
            with self.subTest(p=p.name):
                self.assertNotRegex(p.read_text(), "[—–]")


if __name__ == "__main__":
    unittest.main()


class SecurityTests(unittest.TestCase):
    def test_formula_cells_are_escaped_and_round_trip(self):
        from shortlist import tracker
        row = {**tracker.blank_row(), "Role": "=IMPORTXML(\"http://x\",\"//a\")", "Company": "+Acme", "Notes": "@team"}
        cells = tracker.to_sheets(row)
        self.assertTrue(all(not c.startswith(("=", "+", "-", "@")) for c in cells))
        self.assertEqual(tracker.from_sheets(cells), row)

    def test_formula_cells_escaped_in_csv(self):
        import tempfile, pathlib
        from shortlist import tracker
        row = {**tracker.blank_row(), "Role": "=1+1", "Company": "Acme"}
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "t.csv"
            tracker.write_csv(p, [row])
            self.assertIn("'=1+1", p.read_text())
            self.assertEqual(tracker.read_csv(p)[0]["Role"], "=1+1")

    def test_bad_slugs_rejected(self):
        from shortlist import ats
        self.assertIsNone(ats.board_from_url("https://jobs.ashbyhq.com/..%2fadmin"))
        with self.assertRaises(ValueError):
            ats.fetch("ashby:acme?x=1")
        with self.assertRaises(ValueError):
            ats.fetch("lever:../v1")
