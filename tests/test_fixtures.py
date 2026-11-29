"""Every fixture case must produce exactly the hard failures it expects."""
import json
import unittest
from pathlib import Path

from shortlist import gates
from shortlist.facts import load_facts, load_profile

FIX = Path(__file__).parent / "fixtures"


class FixtureGates(unittest.TestCase):
    def test_at_least_ten_fixtures(self):
        self.assertGreaterEqual(len([d for d in FIX.iterdir() if d.is_dir()]), 10)

    def test_cases(self):
        profile = load_profile(None)
        profile["never_mention"] = ["Tidepool"]
        n = 0
        for d in sorted(p for p in FIX.iterdir() if p.is_dir()):
            facts = load_facts(d / "facts.md")
            job = (d / "job.md").read_text()
            for i, case in enumerate(json.loads((d / "cases.json").read_text())):
                n += 1
                with self.subTest(fixture=d.name, case=i):
                    found = gates.check(case["text"], case["kind"], facts, job, profile)
                    hard = {f.rule for f in found if f.hard}
                    warn = {f.rule for f in found if not f.hard}
                    self.assertEqual(hard, set(case["fails"]), [f.as_dict() for f in found])
                    for w in case.get("warns", []):
                        self.assertIn(w, warn)
                    if "estimates" in case:
                        self.assertEqual(len(facts.estimates), case["estimates"])
        self.assertGreaterEqual(n, 20)


if __name__ == "__main__":
    unittest.main()
