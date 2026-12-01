import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINT = ROOT / "tools" / "skilllint.py"


class SkillLint(unittest.TestCase):
    def run_lint(self, *files):
        return subprocess.run([sys.executable, str(LINT), *map(str, files)], capture_output=True, text=True)

    def test_repo_skills_are_clean(self):
        r = self.run_lint()
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_catches_hard_coded_numbers(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", dir=ROOT / "tests", delete=False) as f:
            f.write("Show 3 to 5 roles.\nRun `shortlist filter --limit 5`.\nUse the `roles_per_rnu` setting.\n"
                    '```json\n{"max_posting_age_days": 30}\n```\n'
                    "Show 5 by default (`roles_per_run`).\n")
        try:
            r = self.run_lint(f.name)
        finally:
            Path(f.name).unlink()
        self.assertEqual(r.returncode, 1)
        self.assertIn("3 to 5 roles", r.stdout)
        self.assertIn("--limit 5", r.stdout)
        self.assertIn("roles_per_rnu", r.stdout)
        self.assertIn("pastes profile JSON", r.stdout)
        self.assertIn("4 problems", r.stdout)


if __name__ == "__main__":
    unittest.main()
