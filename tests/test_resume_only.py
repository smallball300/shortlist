"""Setup from a resume alone, no LinkedIn, through the real CLI.

Setup accepts a LinkedIn URL or a resume. This covers the resume-only path.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

FACTS = """# Facts
Name: Sam Rivera
## Experience
- [R] Northwind | Operations Lead | 2021-03 to 2025-08
- [R] Cut average launch time from 10 weeks to 6 across 14 go-lives by building one intake checklist.
- [R] Trained about 300 staff per site on scheduling and intake workflows.
## Terms
Salesforce, SQL
"""

ROLES = [
    {"company": "Acme Robotics", "title": "Operations Lead", "location": "Denver, CO", "remote": False,
     "posted": "2026-11-28", "url": "https://jobs.ashbyhq.com/acme/1", "board": "ashby:acme", "salary": "$110K - $140K",
     "description": "Requirements\n- 3+ years running launches and go-lives\n- Experience training staff on intake workflows"},
    {"company": "Faraway", "title": "Operations Lead", "location": "Boston, MA", "remote": False,
     "posted": "2026-11-28", "url": "https://jobs.lever.co/faraway/2", "board": "lever:faraway", "salary": "", "description": ""},
    {"company": "Bigco", "title": "Director of Operations", "location": "Remote", "remote": True,
     "posted": "2026-11-28", "url": "https://jobs.lever.co/bigco/3", "board": "lever:bigco", "salary": "", "description": ""},
]


class ResumeOnly(unittest.TestCase):
    def test_resume_to_roles(self):
        with tempfile.TemporaryDirectory() as home:
            h = Path(home)
            env = {**os.environ, "SHORTLIST_HOME": home}

            def cli(*args):
                r = subprocess.run([sys.executable, str(ROOT / "bin" / "shortlist"), *args],
                                   capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
                return json.loads(r.stdout)

            (h / "facts.md").write_text(FACTS)
            (h / "resume.json").write_text((ROOT / "tests" / "golden" / "resume.json").read_text())
            derived = cli("profile", "derive")
            self.assertEqual(derived["values"]["cities"], ["Denver"])
            self.assertEqual(derived["values"]["country"], "United States")
            self.assertFalse(derived["values"]["manages_people"])

            # setup writes only what it worked out or the user confirmed
            profile = {"role_families": ["operations"], "work_mode": ["hybrid", "on-site"], **derived["values"]}
            (h / "profile.json").write_text(json.dumps(profile))
            self.assertTrue(cli("profile", "validate")["ok"])

            (h / "roles.json").write_text(json.dumps(ROLES))
            res = cli("filter", "--roles", str(h / "roles.json"), "--today", "2026-12-01")
            self.assertEqual([r["company"] for r in res["kept"]], ["Acme Robotics"])
            reasons = {r["company"]: r["dropped_because"] for r in res["dropped"]}
            self.assertIn("outside your cities", reasons["Faraway"])
            self.assertIn("level", reasons["Bigco"])

            out = h / "Sam Rivera Resume.docx"
            built = cli("resume", "build", str(h / "resume.json"), "--out", str(out))
            self.assertTrue(out.exists())
            self.assertFalse(built["over_max_pages"])


if __name__ == "__main__":
    unittest.main()
