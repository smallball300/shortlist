"""Three users who are nothing alike. Shortlist must not assume any of them is its author."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from shortlist import config, derive, filters, gates, resume
from shortlist.facts import parse_facts

TODAY = dt.date(2026, 12, 1)
ROOT = Path(__file__).resolve().parent

HEALTH_IC = parse_facts("""# Facts
## Experience
- [R] Northwind Clinics | Implementation Lead | 2021-03 to 2025-08
- [R] Led 14 clinic go-lives and trained clinical staff on scheduling workflows.
""", TODAY)
FINTECH_EM = parse_facts("""# Facts
## Experience
- [R] Ledgerline | Engineering Manager | 2014-01 to present
- [R] Managed 8 direct reports across payments and platform teams.
""", TODAY)
LONDON_ANALYST = parse_facts("""# Facts
## Experience
- [R] Brightside | Operations Analyst | 2024-09 to present
- [R] Built the weekly operations report for 3 regional teams.
""", TODAY)


def role(company, title, location="Remote", remote=None, desc="", salary="", board=None, url=None):
    return {"company": company, "title": title, "location": location,
            "remote": (location == "Remote") if remote is None else remote,
            "posted": (TODAY - dt.timedelta(days=3)).isoformat(), "url": url or f"https://x/{company}/{title}",
            "description": desc, "salary": salary, "board": board}


def run(roles, facts, **profile):
    return filters.filter_roles(roles, [], config.resolve(profile), facts, TODAY)


class CompanyIdentity(unittest.TestCase):
    def test_health_and_ai_tell_companies_apart(self):
        self.assertNotEqual(filters.norm_company("Rad AI"), filters.norm_company("Rad Health"))
        res = run([role("Rad AI", "Operations Lead"), role("Rad Health", "Operations Lead")], HEALTH_IC)
        self.assertEqual(len(res["kept"]), 2)

    def test_name_made_only_of_suffix_words_is_not_empty(self):
        self.assertNotEqual(filters.norm_company("Labs Co"), "")
        self.assertEqual(filters.norm_company("Acme, Inc."), "acme")
        self.assertEqual(filters.norm_company("The Acme Company"), "acme")

    def test_same_board_is_one_company_whatever_the_name(self):
        res = run([role("Acme", "Operations Lead", board="ashby:acme"),
                   role("Acme Robotics", "Program Manager", board="ashby:acme")], HEALTH_IC)
        self.assertEqual(len(res["kept"]), 1)
        self.assertIn("one role per company", res["dropped"][0]["dropped_because"])

    def test_tracker_link_matches_by_board(self):
        rows = [{"Company": "Acme Robotics Inc", "Role": "Operations Lead", "Link": "https://jobs.ashbyhq.com/acme/1"}]
        res = filters.filter_roles([role("Acme", "Operations Lead", board="ashby:acme", url="other")], rows,
                                   config.resolve({}), HEALTH_IC, TODAY)
        self.assertEqual(res["kept"], [])


class ManagersAndLevel(unittest.TestCase):
    ROLES = [role("Payflow", "Engineering Manager", "Austin, TX", remote=False),
             role("Cardstack", "Senior Manager, Platform", "Austin, TX", remote=False)]

    def test_manager_persona_keeps_manager_roles(self):
        self.assertTrue(derive.manages_people(FINTECH_EM)[0])
        res = run(self.ROLES, FINTECH_EM, cities=["Austin"], work_mode=["on-site"])
        self.assertEqual({r["company"] for r in res["kept"]}, {"Payflow", "Cardstack"})

    def test_individual_contributor_drops_them(self):
        res = run(self.ROLES, HEALTH_IC, cities=["Austin"], work_mode=["on-site"])
        self.assertEqual(res["kept"], [])
        self.assertTrue(all("level" in r["dropped_because"] for r in res["dropped"]))

    def test_explicit_setting_beats_derived(self):
        res = run(self.ROLES, FINTECH_EM, cities=["Austin"], manages_people=False)
        self.assertEqual(res["kept"], [])

    def test_senior_people_can_see_director_roles(self):
        self.assertNotIn("director", derive.excluded_titles(FINTECH_EM.years_experience(TODAY))[0])
        res = run([role("Payflow", "Director of Platform")], FINTECH_EM)
        self.assertEqual(len(res["kept"]), 1)
        res = run([role("Payflow", "Director of Platform")], HEALTH_IC)
        self.assertEqual(res["kept"], [])


class PayAndPlaceOutsideTheUS(unittest.TestCase):
    def test_pound_pay_is_read(self):
        self.assertEqual(filters.salary_info({"salary": "£45,000 - £55,000"}), (45000, 55000, "GBP"))
        self.assertEqual(filters.salary_info({"salary": "€70k-€90k"}), (70000, 90000, "EUR"))

    def test_other_currency_is_noted_not_compared(self):
        res = run([role("Brightway", "Operations Analyst", salary="£30,000 - £40,000")], LONDON_ANALYST,
                  salary_floor=60000)
        self.assertEqual(len(res["kept"]), 1)
        self.assertIn("pay in GBP, not compared to your USD floor", res["kept"][0]["shot_notes"])

    def test_floor_in_the_users_currency(self):
        res = run([role("Low", "Operations Analyst", salary="£30,000 - £40,000"),
                   role("Ok", "Operations Analyst", salary="£50,000 - £60,000")], LONDON_ANALYST,
                  salary_floor=45000, salary_currency="GBP")
        self.assertEqual({r["company"] for r in res["kept"]}, {"Ok"})
        self.assertIn("£", res["dropped"][0]["dropped_because"])

    def test_london_and_uk_wide_roles_pass(self):
        res = run([role("CityCo", "Operations Analyst", "London, UK", remote=False),
                   role("UKCo", "Operations Analyst", "United Kingdom", remote=False),
                   role("NYCo", "Operations Analyst", "New York, NY", remote=False)],
                  LONDON_ANALYST, cities=["London"], country="United Kingdom", work_mode=["hybrid"])
        self.assertEqual({r["company"] for r in res["kept"]}, {"CityCo", "UKCo"})

    def test_city_aliases_from_the_profile(self):
        res = run([role("Atx", "Operations Analyst", "ATX", remote=False)], LONDON_ANALYST,
                  cities=["Austin"], city_aliases={"austin": ["atx"]})
        self.assertEqual(len(res["kept"]), 1)

    def test_country_short_names(self):
        res = run([role("UKCo", "Operations Analyst", "United Kingdom", remote=False)], LONDON_ANALYST,
                  cities=["London"], country="UK")
        self.assertEqual(len(res["kept"]), 1)
        where, _ = derive.place({"sections": [{"entries": [{"location": "London, UK"}]}]})
        self.assertEqual(where, {"cities": ["London"], "country": "UK"})

    def test_us_default_still_works(self):
        res = run([role("US", "Operations Lead", "United States", remote=False)], HEALTH_IC, cities=["Denver"])
        self.assertEqual(len(res["kept"]), 1)


class Industries(unittest.TestCase):
    def test_off_industry_role_is_dropped(self):
        roles = [role("Databricks", "Deployment Strategist", desc="Bridge a customer's business problem and our data platform."),
                 role("Charta", "Deployment Strategist", desc="Deploy generative AI for health systems and clinical teams.")]
        res = run(roles, HEALTH_IC, industries=["health", "clinical", "hospital", "patient"])
        self.assertEqual([r["company"] for r in res["kept"]], ["Charta"])
        self.assertEqual(res["dropped"][0]["dropped_because"], "outside your industries")

    def test_no_description_is_kept_with_a_note(self):
        res = run([role("Mystery", "Deployment Strategist")], HEALTH_IC, industries=["health"])
        self.assertIn("no description to check the industry", res["kept"][0]["shot_notes"])

    def test_no_industries_means_any(self):
        res = run([role("Databricks", "Deployment Strategist", desc="Data platform.")], HEALTH_IC)
        self.assertEqual(len(res["kept"]), 1)

    def test_summary_counts(self):
        res = run([role("A", "Ops Lead"), role("A", "Ops Lead II", url="dup")], HEALTH_IC)
        self.assertEqual(res["summary"]["found"], 2)
        self.assertEqual(res["summary"]["kept"], 1)


class WritingRules(unittest.TestCase):
    def test_rules_md_phrase_fails_the_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "rules.md"
            p.write_text("## Banned phrases\n- circle back\n")
            prof = config.with_rules(config.resolve({}), config.load_rules(p))
        found = gates.check("Happy to circle back next week.", "note", HEALTH_IC, "", prof)
        self.assertTrue(any("circle back" in f.detail for f in found if f.hard))

    def test_domain_acronyms_come_from_terms(self):
        self.assertNotIn("EHR", gates.COMMON)
        no_terms = gates.check("Ran 14 go-lives on the EHR.", "resume", HEALTH_IC, "", config.resolve({}))
        self.assertIn("fact.name", {f.rule for f in no_terms})
        with_terms = parse_facts(HEALTH_IC.text + "## Terms\nEHR\n", TODAY)
        found = gates.check("Ran 14 go-lives on the EHR.", "resume", with_terms, "", config.resolve({}))
        self.assertNotIn("fact.name", {f.rule for f in found})

    def test_why_us_cap(self):
        text = "Acme builds tools for clinics. Its customers are small practices. It just raised a Series A. I like that."
        found = gates.check(text, "why_us", HEALTH_IC, "", config.resolve({}))
        self.assertIn("length.why_us", {f.rule for f in found if f.hard})


class ResumeLayout(unittest.TestCase):
    def test_defaults_match_the_golden_copy(self):
        spec = json.loads((ROOT / "golden" / "resume.json").read_text())
        xml, _ = resume.to_document_xml(spec, config.resolve({})["resume"])
        self.assertEqual(xml, (ROOT / "golden" / "resume_document.xml").read_text())
        self.assertEqual(resume.styles_xml(), (ROOT / "golden" / "resume_styles.xml").read_text())

    def test_font_and_size_from_profile(self):
        spec = json.loads((ROOT / "golden" / "resume.json").read_text())
        xml, _ = resume.to_document_xml(spec, {"font": "Garamond", "body_pt": 11, "max_pages": 1})
        self.assertIn('w:val="24"', xml)  # name at 12pt
        self.assertIn('w:ascii="Garamond"', resume.styles_xml("Garamond", 22))


if __name__ == "__main__":
    unittest.main()
