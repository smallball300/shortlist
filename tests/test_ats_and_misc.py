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
        self.assertEqual(ats.board_from_url("https://jobs.ashbyhq.com/Hippocratic%20AI/32a71060"), "ashby:Hippocratic AI")
        self.assertIn("ashby:Hippocratic AI", ats.guess_boards("Hippocratic AI", "ashby"))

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


class TailorFlowTests(unittest.TestCase):
    def test_number_at_line_end_and_own_name_pass_gate(self):
        from shortlist import facts, gates
        f = facts.parse_facts("# Facts\nName: Jordan Reyes\n## Experience\n- [R] Northwind | Lead | 2021-03 to 2025-08\n- [R] Led 14 go-lives.\n")
        draft = "# Jordan Reyes\n### Northwind | Lead | 2021 to 2025\n- Led 14 go-lives.\n"
        hard = [x for x in gates.check(draft, "resume", f) if x.hard]
        self.assertEqual(hard, [])

    def _base(self):
        return {"name": "Jordan Reyes", "contact": ["Austin, TX", "jordan@example.com", "linkedin.com/in/jordanreyes"],
                "sections": [
                    {"title": "EXPERIENCE", "entries": [
                        {"org": "Northwind Clinics", "location": "Austin, TX", "title": "Implementation Lead",
                         "title_options": ["Implementation Manager"], "dates": "Mar 2021 - Aug 2025",
                         "bullets": ["Led 14 clinic go-lives, cutting average launch time from 10 weeks to 6."]},
                        {"org": "Bluebird Health", "location": "Dallas, TX", "title": "Analyst", "dates": "2018 - 2021",
                         "bullets": ["Built weekly reports for 9 clinics."]}]},
                    {"title": "EDUCATION", "entries": [
                        {"org": "State University", "location": "Austin, TX", "title": "B.S. Biology", "dates": "2018", "bullets": []}]},
                    {"title": "SKILLS", "lines": ["Tools: Epic, Salesforce & <more>"]}]}

    def test_resume_docx_is_valid_harvard_layout(self):
        import tempfile, zipfile, pathlib
        from xml.dom import minidom
        from shortlist import resume
        with tempfile.TemporaryDirectory() as d:
            out = resume.build(self._base(), pathlib.Path(d) / "r.docx")
            with zipfile.ZipFile(out) as z:
                xml = z.read("word/document.xml").decode()
                rels = z.read("word/_rels/document.xml.rels").decode()
            minidom.parseString(xml), minidom.parseString(rels)
            self.assertIn("Times New Roman", zipfile.ZipFile(out).read("word/styles.xml").decode())
            self.assertIn('w:val="right"', xml)        # location and dates right-aligned
            self.assertIn("<w:i/>", xml)               # italic title line
            self.assertIn('<w:u w:val="single"/>', xml)  # underlined headings
            self.assertIn("mailto:jordan@example.com", rels)
            self.assertIn("&amp; &lt;more&gt;", xml)

    def test_structure_check_allows_fine_tuning(self):
        import copy
        from shortlist import resume
        base = self._base()
        t = copy.deepcopy(base)
        e = t["sections"][0]["entries"][0]
        e["title"] = "Implementation Manager"
        e["bullets"] = ["Cut launch time from 10 weeks to 6 across 14 clinic go-lives."]
        del t["sections"][0]["entries"][1]          # dropping an old job is fine
        self.assertEqual(resume.check_structure(base, t), [])

    def test_structure_check_blocks_rewrites(self):
        import copy
        from shortlist import resume
        base = self._base()
        t = copy.deepcopy(base)
        t["sections"][0]["entries"][0]["dates"] = "Mar 2020 - Aug 2025"
        t["sections"][0]["entries"][0]["title"] = "Director of Implementation"
        t["sections"][0]["entries"].append({"org": "Made Up Inc", "location": "", "title": "VP", "dates": "2025", "bullets": []})
        t["contact"] = ["Austin, TX"]
        problems = " | ".join(resume.check_structure(base, t))
        for word in ("contact", "Northwind", "Made Up Inc"):
            self.assertIn(word, problems)


class CompanyNameTests(unittest.TestCase):
    def test_company_from_search_titles(self):
        from shortlist import ats
        self.assertEqual(ats.company_from_title("Implementation Manager @ Rad AI"), "Rad AI")
        self.assertEqual(ats.company_from_title("Job Application for Implementation Manager at Foundation Health"), "Foundation Health")
        self.assertEqual(ats.company_from_title("Acme Health - Implementation Manager"), "Acme Health")
        res = {"data": {"web": [
            {"url": "https://jobs.ashbyhq.com/radai/abc", "title": "Senior Implementation Project Manager @ Rad AI"},
            {"url": "https://jobs.ashbyhq.com/radai/def", "title": "Engineer @ Rad AI"},
            {"url": "https://example.com/x", "title": "Not a board"}]}}
        self.assertEqual(ats.names_from_search(res), {"ashby:radai": "Rad AI"})

    def test_parsers_flag_guessed_names(self):
        from shortlist import ats
        roles = ats.parse_ashby({"jobs": [{"title": "PM", "jobUrl": "u"}]}, "foundationhealthcareers")
        self.assertTrue(roles[0]["company_guessed"])
        roles = ats.parse_ashby({"organizationName": "Acme", "jobs": [{"title": "PM", "jobUrl": "u"}]}, "acme")
        self.assertFalse(roles[0]["company_guessed"])


class XyzTests(unittest.TestCase):
    def test_bullets_without_numbers_are_listed(self):
        from shortlist import resume
        spec = {"sections": [
            {"title": "EXPERIENCE", "entries": [{"bullets": [
                "Cut launch time from 10 weeks to 6 across 14 go-lives by building one intake checklist.",
                "Ran weekly status meetings with clinic directors."]}]},
            {"title": "EDUCATION", "entries": [{"bullets": ["Dean's list"]}]}]}
        self.assertEqual(resume.xyz_gaps(spec), ["Ran weekly status meetings with clinic directors."])
