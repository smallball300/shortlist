import datetime as dt
import unittest

from shortlist import filters
from shortlist.facts import parse_facts, load_profile

TODAY = dt.date(2026, 11, 29)
FACTS = parse_facts("""# Facts
## Experience
- [R] Northwind Clinics | Implementation Lead | 2021-03 to 2025-08
- [R] Led 14 clinic go-lives and trained clinical staff on scheduling workflows.
""", TODAY)


def role(company, title, days=5, desc="", url=None):
    return {"company": company, "title": title, "posted": (TODAY - dt.timedelta(days=days)).isoformat(),
            "url": url or f"https://example.com/{company}/{title}".replace(" ", "-"), "description": desc}


class Filter(unittest.TestCase):
    def setUp(self):
        self.profile = load_profile(None)
        self.profile["former_employers"] = ["Northwind Clinics"]
        self.tracker = [
            {"Company": "Brightpath", "Role": "Implementation Manager", "Link": ""},
            {"Company": "Railyard", "Role": "Operations Lead", "Link": ""},
            {"Company": "Fernway", "Role": "Deployment Strategist", "Link": ""},
        ]

    def test_feed_of_ten_keeps_the_right_six(self):
        feed = [
            role("Brightpath", "Senior Implementation Manager"),  # duplicate of a tracker row
            role("Mesa", "Implementation Manager", days=90),        # 90 days old
            role("Northwind Clinics", "Implementation Lead"),       # former employer
            role("Arbor Care", "Manager, Implementation"),          # people manager
            role("Ledgerly", "Implementation Manager"),
            role("Homestead", "Launch Manager"),
            role("Tally", "Implementation Specialist"),
            role("Oakline", "Deployment Lead"),
            role("Rxly", "Customer Onboarding Lead"),
            role("Vale", "Clinical Implementation Manager"),
        ]
        res = filters.filter_roles(feed, self.tracker, self.profile, FACTS, TODAY)
        self.assertEqual({r["company"] for r in res["kept"]},
                         {"Ledgerly", "Homestead", "Tally", "Oakline", "Rxly", "Vale"})
        reasons = {r["company"]: r["dropped_because"] for r in res["dropped"]}
        self.assertIn("tracker", reasons["Brightpath"])
        self.assertIn("90 days", reasons["Mesa"])
        self.assertEqual(reasons["Northwind Clinics"], "former employer")
        self.assertIn("level", reasons["Arbor Care"])

    def test_duplicates_inside_the_feed(self):
        feed = [role("Ledgerly", "Implementation Manager"), role("Ledgerly", "Implementation Manager II", url="x")]
        res = filters.filter_roles(feed, [], self.profile, FACTS, TODAY)
        self.assertEqual(len(res["kept"]), 1)

    def test_no_shot_is_dropped(self):
        desc = "Requirements\n- 10+ years leading enterprise implementations\n- Deep Kubernetes expertise\n- Managed a team of 20 engineers"
        res = filters.filter_roles([role("Quarry", "Implementation Manager", desc=desc)], [], self.profile, FACTS, TODAY)
        self.assertEqual(res["kept"], [])
        self.assertTrue(res["dropped"][0]["dropped_because"].startswith("low shot"))

    def test_good_shot_is_kept(self):
        desc = "Requirements\n- 3+ years leading clinic go-lives\n- Experience training clinical staff on scheduling workflows"
        res = filters.filter_roles([role("Quarry", "Implementation Manager", desc=desc)], [], self.profile, FACTS, TODAY)
        self.assertEqual(len(res["kept"]), 1)
        self.assertGreaterEqual(res["kept"][0]["shot"], 80)

    def test_role_families(self):
        self.profile["role_families"] = ["implementation", "deployment"]
        feed = [role("Ledgerly", "Implementation Manager"), role("Tally", "Regulatory Reporting Manager"),
                role("Oakline", "Deployment Strategist")]
        res = filters.filter_roles(feed, [], self.profile, FACTS, TODAY)
        self.assertEqual({r["company"] for r in res["kept"]}, {"Ledgerly", "Oakline"})

    def test_one_role_per_company(self):
        feed = [role("Ledgerly", "Implementation Manager"), role("Ledgerly", "Deployment Strategist")]
        res = filters.filter_roles(feed, [], self.profile, FACTS, TODAY)
        self.assertEqual(len(res["kept"]), 1)
        self.assertIn("one role per company", res["dropped"][0]["dropped_because"])

    def test_team_manager_dropped(self):
        desc = "ABOUT THE ROLE\nThis is a player-coach role: you'll manage and develop the team."
        res = filters.filter_roles([role("Quarry", "Lead Implementation Manager", desc=desc)], [], self.profile, FACTS, TODAY)
        self.assertEqual(res["kept"], [])
        self.assertIn("manages a team", res["dropped"][0]["dropped_because"])

    def test_required_years(self):
        self.assertEqual(filters.required_years("3-5 years of experience"), 3)
        self.assertEqual(filters.required_years("5+ years"), 5)
        self.assertIsNone(filters.required_years("no years mentioned"))

    def test_years_experience(self):
        self.assertAlmostEqual(FACTS.years_experience(TODAY), 4.4, delta=0.1)


if __name__ == "__main__":
    unittest.main()
