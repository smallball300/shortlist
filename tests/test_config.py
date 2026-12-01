import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path

from shortlist import config, filters
from shortlist.facts import parse_facts

TODAY = dt.date(2026, 12, 1)
FACTS = parse_facts("# Facts\n## Experience\n- [R] Northwind | Operations Lead | 2021-03 to 2025-08\n- [R] Ran 14 launches.\n", TODAY)
# A profile exactly as setup wrote it on b6f0169.
V1 = {"role_families": [], "min_years": 0, "max_years": 6,
      "excluded_title_words": ["director", "vp", "head of", "chief", "principal"],
      "former_employers": [], "never_mention": [], "max_posting_age_days": 30, "shot_threshold": 50,
      "work_mode": [], "cities": [], "salary_floor": None, "industries": [], "stages": [], "tracker": "csv"}


def aged(days):
    return {"company": f"Co{days}", "title": "Operations Lead", "url": f"u{days}", "description": "",
            "posted": (TODAY - dt.timedelta(days=days)).isoformat()}


class Schema(unittest.TestCase):
    def test_default_posting_age_is_two_weeks(self):
        res = filters.filter_roles([aged(14), aged(15)], [], config.resolve({}), FACTS, TODAY)
        self.assertEqual([r["company"] for r in res["kept"]], ["Co14"])
        self.assertIn("15 days", res["dropped"][0]["dropped_because"])

    def test_v1_profile_keeps_its_own_values(self):
        prof = config.resolve(V1)
        self.assertEqual(prof["max_posting_age_days"], 30)
        self.assertEqual(prof["schema_version"], 2)
        res = filters.filter_roles([aged(20)], [], prof, FACTS, TODAY)
        self.assertEqual(len(res["kept"]), 1)

    def test_v1_profile_is_valid(self):
        self.assertEqual(config.validate(V1), [])

    def test_unknown_key_names_the_closest(self):
        problems = config.validate({"roles_per_rnu": 3})
        self.assertEqual(len(problems), 1)
        self.assertIn("roles_per_run", problems[0])

    def test_wrong_type(self):
        self.assertTrue(config.validate({"roles_per_run": "five"}))
        self.assertTrue(config.validate({"manages_people": "yes"}))
        self.assertEqual(config.validate({"manages_people": None}), [])

    def test_load_profile_warns_and_resolves(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "profile.json"
            p.write_text(json.dumps({"roles_per_rnu": 3, "resume": {"max_pages": 1}}))
            err = io.StringIO()
            prof = config.load_profile(p, warn=err)
        self.assertIn("roles_per_run", err.getvalue())
        self.assertEqual(prof["resume"], {"font": "Times New Roman", "body_pt": 10, "max_pages": 1})
        self.assertEqual(prof["roles_per_run"], 5)

    def test_non_defaults_writes_only_choices(self):
        prof = config.resolve({"cities": ["Austin"]})
        self.assertEqual(config.non_defaults(prof), {"schema_version": 2, "cities": ["Austin"]})

    def test_every_default_passes_its_own_type(self):
        self.assertEqual(config.validate(config.defaults()), [])


class Rules(unittest.TestCase):
    def test_rules_md_sections(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "rules.md"
            p.write_text("# Rules\nFree text the user wrote.\n## Banned phrases\n- circle back\n- \"move the needle\"\n"
                         "## Never mention\n- Side Project X\n## Other\n- ignored\n")
            rules = config.load_rules(p)
        self.assertEqual(rules, {"banned_phrases": ["circle back", "move the needle"], "never_mention": ["Side Project X"]})
        prof = config.with_rules(config.resolve({"never_mention": ["Tidepool"]}), rules)
        self.assertEqual(prof["never_mention"], ["Tidepool", "Side Project X"])

    def test_missing_rules_file(self):
        self.assertEqual(config.load_rules(None), {"banned_phrases": [], "never_mention": []})


if __name__ == "__main__":
    unittest.main()
