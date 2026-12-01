#!/usr/bin/env python3
"""Keep tuning numbers out of the skills.

A number that's really a setting (roles per run, days, page caps) belongs in
shortlist/config.py, and the skill should name the setting. This fails when:

- a line in a skill or the README states a tuning number and names no setting
- a skill names "the `x` setting" and x isn't in the schema
- a skill pastes profile JSON instead of calling `shortlist profile schema`

Fenced code blocks and quoted examples are skipped. A line may state a default
if it also names the setting, like "5 by default (`roles_per_run`)".

    python3 tools/skilllint.py [files...]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from shortlist.config import PROFILE_SCHEMA  # noqa: E402

TUNING = [
    re.compile(r"\b\d+\s+to\s+\d+\s+(new\s+)?(roles|lookalikes|requirements|sentences|companies)\b", re.I),
    re.compile(r"\b\d+\s+(days|weeks)\b", re.I),
    re.compile(r"\bevery\s+\d+\s+(days|weeks)\b", re.I),
    re.compile(r"--limit\s+\d", re.I),
    re.compile(r"\b\d+\s+(or\s+\d+\s+)?sentences\b", re.I),
    re.compile(r"\b\d+\s+pages\b", re.I),
    re.compile(r"\bat most\s+\d+\b", re.I),
    re.compile(r"\bunder (about )?\d+ people\b", re.I),
]
SETTING_REF = re.compile(r"`([a-z_]+)` setting")
PROFILE_JSON = re.compile(r'"(%s)"\s*:' % "|".join(k for k in PROFILE_SCHEMA if k != "resume"))
QUOTED = re.compile(r'"[^"\n]*"')


def lint(path: Path) -> list[str]:
    problems, fenced = [], False
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        where = f"{path.relative_to(ROOT)}:{n}"
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if PROFILE_JSON.search(line):
            problems.append(f"{where}: pastes profile JSON; call `shortlist profile schema` instead")
        if fenced:
            continue
        for key in SETTING_REF.findall(line):
            if key not in PROFILE_SCHEMA:
                problems.append(f"{where}: names a setting that doesn't exist: {key}")
        names_setting = any(f"`{k}`" in line for k in PROFILE_SCHEMA)
        plain = QUOTED.sub('""', line)
        for pat in TUNING:
            m = pat.search(plain)
            if m and not names_setting:
                problems.append(f"{where}: '{m.group(0)}' looks like a setting; name it from the profile schema")
    return problems


def main(argv: list[str]) -> int:
    files = [Path(a).resolve() for a in argv] or sorted((ROOT / "skills").rglob("*.md")) + [ROOT / "README.md"]
    problems = [p for f in files for p in lint(f)]
    for p in problems:
        print(p)
    print(f"{len(problems)} problems in {len(files)} files")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
