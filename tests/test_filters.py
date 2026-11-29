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


class PayAndPlaceTests(unittest.TestCase):
    def setUp(self):
        from shortlist import facts
        self.facts = facts.parse_facts("# Facts\n## Experience\n- [R] Northwind | Implementation Lead | 2021-03 to 2025-08\n- [R] Led 14 go-lives.\n")
        self.profile = {"role_families": ["implementation"], "salary_floor": 120000,
                        "work_mode": ["remote", "hybrid"], "cities": ["New York"]}

    def role(self, **kw):
        base = {"company": "Acme", "title": "Implementation Manager", "posted": "2026-11-20", "url": kw.get("company", "a"),
                "salary": "", "remote": True, "location": "Remote", "description": ""}
        return {**base, **kw}

    def run_filter(self, roles):
        import datetime as dt
        from shortlist import filters
        return filters.filter_roles(roles, [], self.profile, self.facts, dt.date(2026, 11, 29))

    def test_salary(self):
        from shortlist import filters
        self.assertEqual(filters.salary_range({"salary": "$100K – $130K • Offers Equity • $15K – $20K Commission"}), (100000, 130000))
        self.assertEqual(filters.salary_range({"salary": "", "description": "Pay: $95,000 - $110,000 a year"}), (95000, 110000))
        self.assertEqual(filters.salary_range({"salary": "$55 - $65 per hour"}), (55 * 2080, 65 * 2080))
        res = self.run_filter([self.role(company="Low", salary="$95K – $110K"),
                               self.role(company="Ok", salary="$100K – $150K"),
                               self.role(company="Unknown")])
        kept = {r["company"]: r for r in res["kept"]}
        self.assertEqual(set(kept), {"Ok", "Unknown"})
        self.assertIn("no salary posted", kept["Unknown"]["shot_notes"])
        self.assertIn("under your $120,000 floor", [r for r in res["dropped"] if r["company"] == "Low"][0]["dropped_because"])

    def test_place(self):
        res = self.run_filter([
            self.role(company="SF", remote=False, location="San Francisco - Onsite"),
            self.role(company="NYC", remote=False, location="New York City, NY"),
            self.role(company="US", remote=False, location="United States"),
            self.role(company="Pref", description="We have a strong preference for candidates based in North Carolina or Texas."),
        ])
        kept = {r["company"]: r for r in res["kept"]}
        self.assertEqual(set(kept), {"NYC", "US", "Pref"})
        self.assertTrue(any("North Carolina" in n for n in kept["Pref"]["shot_notes"]))

    def test_remote_only_user(self):
        self.profile["work_mode"] = ["remote"]
        res = self.run_filter([self.role(company="NYC", remote=False, location="New York City, NY")])
        self.assertEqual(res["kept"], [])
