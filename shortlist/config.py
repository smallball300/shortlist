"""The profile schema: the one place every user setting and its default lives.

profile.json holds only what setup derived or the user chose. Everything else
comes from here at load time, so a changed default reaches existing users.
Values a user set are never rewritten, including on migration.

Skills name settings (the `roles_per_run` setting) and never repeat numbers.
`shortlist profile schema` prints this table; `shortlist profile show` prints
the resolved values for the current user.
"""

from __future__ import annotations

import copy
import difflib
import json
import re
import sys
from pathlib import Path

SCHEMA_VERSION = 2

# key: (default, allowed types, description)
PROFILE_SCHEMA: dict[str, tuple] = {
    "schema_version": (SCHEMA_VERSION, (int,), "Profile format version. Set by Shortlist."),
    # What the user is looking for
    "role_families": ([], (list,), "Title words for the roles the user wants, like 'implementation' or 'deployment'."),
    "industries": ([], (list,), "Words that mark a role as in the user's industries, synonyms included. Empty means any industry."),
    "stages": ([], (list,), "Company stages the user wants. Used to pick VC portfolio boards."),
    "excluded_title_words": (None, (list, type(None)), "Title words that rule a role out. Empty (null) means work it out from the user's years."),
    "manages_people": (None, (bool, type(None)), "Whether the user wants people-manager roles. Null means work it out from the facts file."),
    "former_employers": ([], (list,), "Companies the user worked at. Never shown."),
    "never_mention": ([], (list,), "Words that must never appear in anything Shortlist writes."),
    "max_posting_age_days": (14, (int,), "Drop postings older than this many days."),
    "shot_threshold": (50, (int,), "Drop roles scoring under this 0 to 100 chance."),
    # Place and pay
    "work_mode": ([], (list,), "Any of remote, hybrid, on-site."),
    "cities": ([], (list,), "Cities the user can work on-site or hybrid in."),
    "city_aliases": ({}, (dict,), "Extra names for the user's cities, like {\"austin\": [\"atx\"]}."),
    "country": ("United States", (str,), "Country for country-wide postings, like a 'United States' location."),
    "salary_floor": (None, (int, float, type(None)), "Drop roles whose top pay is under this, in salary_currency."),
    "salary_currency": ("USD", (str,), "Currency of the salary floor. Pay in another currency is noted, not compared."),
    # How Shortlist runs
    "roles_per_run": (5, (int,), "How many roles find-roles shows each run."),
    "checkin_after_days": (7, (int,), "Ask about Applied or Interviewing roles with no update after this many days."),
    "taste_review_days": (14, (int,), "How often find-roles reviews the like and skip log."),
    "taste_max_changes": (3, (int,), "Most profile changes one taste review may make."),
    "lookalikes_per_company": (5, (int,), "Lookalike companies to watch for each company the user liked or applied to."),
    "key_requirements": (6, (int,), "Most requirements tailor lists from a posting."),
    "founder_contact_under": (50, (int,), "At companies under this many people, reach-out contacts the founder or function lead."),
    # Writing limits
    "note_max_sentences": (4, (int,), "Most sentences in an outreach note."),
    "answer_max_words": (180, (int,), "Most words in an application answer."),
    "why_us_max_sentences": (3, (int,), "Most sentences in a 'why us' answer."),
    # Resume
    "resume": ({"font": "Times New Roman", "body_pt": 10, "max_pages": 2}, (dict,), "Resume font, body size in points and page cap."),
    # Where things go
    "tracker": ("csv", (str,), "Where the tracker lives: csv, notion or sheets."),
    "resume_folder_id": (None, (str, type(None)), "Google Drive folder for tailored resumes."),
}

# Keys older profiles may hold that no longer do anything. Accepted silently.
DEPRECATED = {"min_years", "max_years"}

RESUME_KEYS = {"font": (str,), "body_pt": (int, float), "max_pages": (int, float)}


def defaults() -> dict:
    return {k: copy.deepcopy(v[0]) for k, v in PROFILE_SCHEMA.items()}


def migrate(raw: dict) -> dict:
    """Bring an older profile up to SCHEMA_VERSION. Values the user set stay as they are."""
    out = dict(raw)
    version = out.get("schema_version", 1)
    if version < 2:
        # v1 profiles were written by setup with every default spelled out, so
        # whatever they hold counts as the user's choice and is kept as is.
        out["schema_version"] = 2
    return out


def validate(raw: dict) -> list[str]:
    """Problems with a profile, as plain sentences. Unknown keys get a nearest match."""
    problems = []
    for key, value in raw.items():
        if key in DEPRECATED or key.startswith("_"):
            continue
        if key not in PROFILE_SCHEMA:
            close = difflib.get_close_matches(key, PROFILE_SCHEMA.keys(), n=1)
            hint = f"; did you mean '{close[0]}'?" if close else ""
            problems.append(f"unknown setting '{key}'{hint}")
            continue
        types = PROFILE_SCHEMA[key][1]
        if isinstance(value, bool) and bool not in types:
            problems.append(f"'{key}' should be {_type_names(types)}, not true/false")
        elif not isinstance(value, types):
            problems.append(f"'{key}' should be {_type_names(types)}, not {type(value).__name__}")
        elif key == "resume":
            for rk, rv in value.items():
                if rk not in RESUME_KEYS:
                    problems.append(f"unknown resume setting '{rk}'")
                elif not isinstance(rv, RESUME_KEYS[rk]):
                    problems.append(f"'resume.{rk}' should be {_type_names(RESUME_KEYS[rk])}")
    return problems


def _type_names(types) -> str:
    names = {"NoneType": "empty", "str": "text", "int": "a number", "float": "a number",
             "list": "a list", "dict": "a map", "bool": "true or false"}
    return " or ".join(dict.fromkeys(names.get(t.__name__, t.__name__) for t in types))


def resolve(raw: dict | None) -> dict:
    """Defaults, overlaid with the user's values. Nested resume settings merge key by key."""
    prof = defaults()
    raw = migrate(raw or {})
    for key, value in raw.items():
        if key == "resume" and isinstance(value, dict):
            prof["resume"] = {**prof["resume"], **value}
        else:
            prof[key] = value
    return prof


def load_profile(path: str | Path | None, warn=sys.stderr) -> dict:
    raw = {}
    if path and Path(path).exists():
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if warn is not None:
        for p in validate(raw):
            print(f"shortlist: profile.json: {p}", file=warn)
    return resolve(raw)


def get(profile: dict, key: str):
    """A setting's value, falling back to the schema default for partial dicts."""
    if key in profile:
        return profile[key]
    return copy.deepcopy(PROFILE_SCHEMA[key][0])


def schema_table() -> list[dict]:
    return [{"key": k, "default": v[0], "type": _type_names(v[1]), "description": v[2]}
            for k, v in PROFILE_SCHEMA.items()]


def non_defaults(profile: dict) -> dict:
    """Only the values that differ from the defaults: what setup should write."""
    d = defaults()
    return {k: v for k, v in profile.items() if k == "schema_version" or d.get(k) != v}


# ---- rules.md: user additions to the product rules ----

RULE_SECTIONS = {"banned phrases": "banned_phrases", "never mention": "never_mention"}


def load_rules(path: str | Path | None) -> dict:
    """Bullets under '## Banned phrases' and '## Never mention' in rules.md. Other text is ignored."""
    out = {v: [] for v in RULE_SECTIONS.values()}
    if not path or not Path(path).exists():
        return out
    section = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            section = RULE_SECTIONS.get(line[3:].strip().lower())
            continue
        m = re.match(r"^\s*[-*]\s+(.+?)\s*$", line)
        if section and m:
            out[section].append(m.group(1).strip().strip('"').strip())
    return out


def with_rules(profile: dict, rules: dict) -> dict:
    """The profile plus rules.md additions. Additions only extend, never replace."""
    out = dict(profile)
    out["never_mention"] = list(dict.fromkeys(list(get(profile, "never_mention")) + rules.get("never_mention", [])))
    out["extra_banned_phrases"] = rules.get("banned_phrases", [])
    return out
