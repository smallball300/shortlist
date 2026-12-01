"""Work out settings from the user's own facts, so setup never has to ask.

Each derived value comes with a reason, so the confirm screen can show why.
A value the user set in profile.json always wins over a derived one.
"""

from __future__ import annotations

import datetime as dt
import re

from . import config
from .facts import Facts

# Years of experience at which a title level stops being a stretch.
# Engine constants, not user settings: they describe the job market, not one person.
LEVEL_BANDS = [
    # (under this many years, title words ruled out)
    (8, ["director", "vice president", "vp", "head of", "chief", "principal"]),
    (15, ["vice president", "vp", "chief"]),
]

MANAGED_RE = re.compile(
    r"\b(direct reports?|managed (a|an|the)?\s*(team|group)|managed \d+|led (a )?team of \d+|"
    r"hired and managed|people manager|manager of \d+|supervised \d+|built and led (a|the) team)\b",
    re.I,
)
US_STATE_RE = re.compile(r",\s*([A-Z]{2})\s*$")
US_STATES = set("""AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM
NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC""".split())


def excluded_titles(years: float) -> tuple[list[str], str]:
    for limit, words in LEVEL_BANDS:
        if years < limit:
            return words, f"about {years:g} years, so roles titled {', '.join(words)} are a stretch"
    return [], f"about {years:g} years, so no title level is ruled out"


def manages_people(facts: Facts) -> tuple[bool, str]:
    m = MANAGED_RE.search(facts.text)
    if m:
        return True, f"the facts file says \"{m.group(0)}\""
    return False, "nothing in the facts file says the user managed people"


def place(resume_spec: dict | None) -> tuple[dict, str]:
    """Country and city from the most recent job's location in resume.json."""
    if not resume_spec:
        return {}, "no resume.json to read a location from"
    for section in resume_spec.get("sections", []):
        for e in section.get("entries", []):
            loc = (e.get("location") or "").strip()
            if not loc or loc.lower() == "remote":
                continue
            city = loc.split(",")[0].strip()
            m = US_STATE_RE.search(loc)
            if m and m.group(1) in US_STATES:
                return {"country": "United States", "cities": [city]}, f"most recent job is in {loc}"
            country = loc.split(",")[-1].strip() if "," in loc else None
            out = {"cities": [city]}
            if country:
                out["country"] = country
            return out, f"most recent job is in {loc}"
    return {}, "no job location in resume.json"


def derive(facts: Facts, resume_spec: dict | None = None, today: dt.date | None = None) -> dict:
    """Suggested profile values with a reason each. Setup writes the ones the user confirms."""
    years = facts.years_experience(today)
    words, why_words = excluded_titles(years)
    manages, why_manages = manages_people(facts)
    where, why_where = place(resume_spec)
    values = {"excluded_title_words": words, "manages_people": manages, **where}
    reasons = {"excluded_title_words": why_words, "manages_people": why_manages}
    for k in where:
        reasons[k] = why_where
    return {"years": years, "values": values, "reasons": reasons}


def effective(profile: dict, facts: Facts, today: dt.date | None = None) -> dict:
    """The profile with derived values filled in where the user left them empty."""
    out = dict(profile)
    if config.get(profile, "excluded_title_words") is None:
        out["excluded_title_words"] = excluded_titles(facts.years_experience(today))[0]
    if config.get(profile, "manages_people") is None:
        out["manages_people"] = manages_people(facts)[0]
    return out
