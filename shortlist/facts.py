"""Read the user's facts file and profile.

facts.md is the only place claims come from. Each bullet carries a tag:
  [R] from the resume or LinkedIn, [U] told by the user, [E] an estimate the
  user has not confirmed yet. A "## Terms" section lists names the user is
  allowed to use (tools, certifications, schools) that may not appear in a bullet.

A role header looks like:
  - [R] Acme Health | Implementation Lead | 2021-03 to 2024-06
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

TAG_RE = re.compile(r"^\s*-\s*\[(R|U|E)\]\s*(.+)$")
SPAN_RE = re.compile(r"(\d{4})-(\d{2})\s+to\s+(present|\d{4}-\d{2})", re.I)


@dataclass
class Facts:
    text: str
    bullets: list[tuple[str, str]] = field(default_factory=list)  # (tag, text)
    terms: list[str] = field(default_factory=list)
    roles: list[tuple[str, str, dt.date, dt.date]] = field(default_factory=list)

    @property
    def estimates(self) -> list[str]:
        return [t for tag, t in self.bullets if tag == "E"]

    def years_experience(self, today: dt.date | None = None) -> float:
        """Total years across role spans, overlaps merged."""
        today = today or dt.date.today()
        spans = sorted((s, e if e else today) for _, _, s, e in self.roles)
        total, cur_s, cur_e = 0.0, None, None
        for s, e in spans:
            if cur_e is None or s > cur_e:
                if cur_e is not None:
                    total += (cur_e - cur_s).days
                cur_s, cur_e = s, e
            else:
                cur_e = max(cur_e, e)
        if cur_e is not None:
            total += (cur_e - cur_s).days
        return round(total / 365.25, 1)


def _month(y: str, m: str) -> dt.date:
    return dt.date(int(y), int(m), 1)


def parse_facts(text: str, today: dt.date | None = None) -> Facts:
    today = today or dt.date.today()
    f = Facts(text=text)
    in_terms = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_terms = line[3:].strip().lower() == "terms"
            continue
        if in_terms:
            for t in re.split(r"[,;]", line.strip("- \t")):
                if t.strip():
                    f.terms.append(t.strip())
            continue
        m = TAG_RE.match(line)
        if not m:
            continue
        tag, body = m.groups()
        f.bullets.append((tag, body.strip()))
        if body.count("|") >= 2:
            parts = [p.strip() for p in body.split("|")]
            span = SPAN_RE.search(parts[2])
            if span:
                y, mo, end = span.groups()
                start = _month(y, mo)
                stop = today if end.lower() == "present" else _month(*end.split("-"))
                f.roles.append((parts[0], parts[1], start, stop))
    return f


def load_facts(path: str | Path, today: dt.date | None = None) -> Facts:
    return parse_facts(Path(path).read_text(encoding="utf-8"), today)


DEFAULT_PROFILE = {
    "role_families": [],
    "min_years": 0,
    "max_years": 99,
    "excluded_title_words": ["director", "vice president", "vp", "head of", "chief", "principal"],
    "former_employers": [],
    "never_mention": [],
    "max_posting_age_days": 30,
    "shot_threshold": 50,
    "work_mode": [],
    "cities": [],
    "salary_floor": None,
    "tracker": "csv",
    "note_max_sentences": 4,
    "answer_max_words": 180,
}


def load_profile(path: str | Path | None) -> dict:
    prof = dict(DEFAULT_PROFILE)
    if path and Path(path).exists():
        prof.update(json.loads(Path(path).read_text(encoding="utf-8")))
    return prof
