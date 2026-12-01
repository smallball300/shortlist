"""Decide which roles a user sees.

A role is dropped if it is already in the tracker, too old, at a former
employer, the wrong level, or one the user has no real shot at. Everything
dropped comes back with a reason, so the user can check the filter.
"""

from __future__ import annotations

import datetime as dt
import re

from . import config, derive
from .facts import Facts

LEVEL_WORDS = r"\b(senior|sr\.?|staff|lead|principal|junior|jr\.?|associate|i{1,3}|iv)\b"
PEOPLE_MANAGER = re.compile(r"^(senior |sr\.? )?manager\s*[,|-]|\bmanager of\b|\bengineering manager\b|\bteam lead\b", re.I)
YEARS_RE = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*(\d{1,2}))?\s*\+?\s*years", re.I)
STOP = set("a an the and or of to in for with on at by from as is are be our you your we will this that who what".split())


def norm_company(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]", " ", (name or "").lower())
    n = re.sub(r"\b(inc|llc|ltd|corp|co|health|ai|labs|technologies|the)\b", " ", n)
    return " ".join(n.split())


def title_family(title: str) -> str:
    t = re.sub(r"[^a-z ]", " ", (title or "").lower())
    t = re.sub(LEVEL_WORDS, " ", t)
    return " ".join(sorted(set(t.split()) - STOP))


def _date(s) -> dt.date | None:
    if not s:
        return None
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def required_years(text: str) -> int | None:
    found = [int(m.group(1)) for m in YEARS_RE.finditer(text or "") if int(m.group(1)) < 30]
    return min(found) if found else None


def _content_words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9+#-]{2,}", s.lower()) if w not in STOP}


HEADING_RE = re.compile(r"^[^a-z]{3,80}$|^.{3,80}:$")
REQ_HEAD_RE = re.compile(r"(requirements|qualifications|you have|you.ll bring|you bring|about you|must have|looking for)", re.I)
MANAGES_RE = re.compile(r"(manage and develop|direct reports|lead (a|our) [\w-]+[- ]person team|player[- ]coach|people manager|hire and manage|lead a team of)", re.I)


def requirement_lines(description: str) -> list[str]:
    """Lines under the first requirements-style heading, up to the next heading."""
    lines, grab = [], False
    for raw in (description or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        bullet = line.startswith(("-", "*", "\u2022"))
        heading = not bullet and (HEADING_RE.match(line) is not None or len(line) < 60 and line.endswith(":"))
        if heading and REQ_HEAD_RE.search(line):
            grab = True
            continue
        if grab and heading and lines:
            break
        if grab and len(line) < 300:
            lines.append(line.lstrip("-*\u2022 "))
    return lines


def shot(role: dict, facts: Facts, profile: dict, today: dt.date) -> tuple[int, list[str]]:
    """0 to 100: how real the user's chance is. Reasons explain each penalty."""
    score, why = 100, []
    years = facts.years_experience(today)
    desc = role.get("description", "")
    need = required_years(desc)
    if need is not None and need > years + 1:
        gap = need - years
        score -= int(min(60, 20 * gap))
        why.append(f"asks for {need}+ years; you have about {years}")
    title = role.get("title", "").lower()
    if re.search(r"\b(staff|principal)\b", title) and years < 7:
        score -= 35
        why.append("staff or principal level")
    elif re.search(r"\bsenior\b|\bsr\b", title) and years < 4:
        score -= 20
        why.append("senior title with under 4 years")
    if MANAGES_RE.search(desc) and not profile.get("manages_people"):
        score -= 55
        why.append("manages a team")
    reqs = requirement_lines(desc)
    if reqs:
        fw = _content_words(facts.text)
        hit = sum(1 for r in reqs if len(_content_words(r) & fw) >= 2)
        frac = hit / len(reqs)
        if frac < 0.5:
            score -= int((0.5 - frac) * 80)
            why.append(f"matches {hit} of {len(reqs)} listed requirements")
    return max(0, score), why


# ---- Pay and place ----

MONEY_RE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s*([kK])?\s*(?:[-\u2013\u2014]|to)\s*\$?\s?(\d[\d,]*(?:\.\d+)?)\s*([kK])?")
PLACE_PREF_RE = re.compile(r"(?:preference for candidates|prefer(?:ence for)? candidates|candidates must (?:be )?(?:located|based|live) in|must (?:be located|reside|live) in)([^.\n]{3,120})", re.I)
WIDE_PLACES = ("united states", "usa", "us", "u.s.", "anywhere", "north america", "remote")
CITY_ALIASES = {"new york": ["nyc", "new york", "brooklyn", "manhattan"], "san francisco": ["sf", "san francisco", "bay area"],
                "washington": ["dc", "d.c.", "washington"], "los angeles": ["la", "los angeles"]}


def _amount(num: str, k: str | None) -> float:
    v = float(num.replace(",", ""))
    if k:
        v *= 1000
    if v < 1000:  # an hourly rate
        v *= 2080
    return v


def salary_range(role: dict) -> tuple[float, float] | None:
    """The first pay range in the salary field, else in the description. Base pay comes first."""
    for text in (role.get("salary") or "", role.get("description") or ""):
        m = MONEY_RE.search(text)
        if m:
            lo, hi = _amount(m.group(1), m.group(2) or m.group(4)), _amount(m.group(3), m.group(4))
            return (min(lo, hi), max(lo, hi))
    return None


def _city_words(city: str) -> list[str]:
    c = city.lower().split(",")[0].strip()
    return CITY_ALIASES.get(c, [c])


def _in_cities(text: str, cities: list[str]) -> bool:
    low = text.lower()
    return any(re.search(rf"\b{re.escape(w)}\b", low) for c in cities for w in _city_words(c))


def place_check(role: dict, profile: dict) -> tuple[str | None, str | None]:
    """(drop reason, gap note). Remote roles pass. On-site or hybrid roles must be in the user's cities."""
    modes = [m.lower() for m in profile.get("work_mode", [])]
    cities = profile.get("cities", [])
    loc = role.get("location") or ""
    wide = loc.strip().lower().rstrip(".") in WIDE_PLACES or loc.lower().startswith(("united states", "remote"))
    drop = None
    if not role.get("remote") and not wide:
        if modes and set(modes) <= {"remote"}:
            drop = f"not remote, in {loc}; you want remote only"
        elif cities and loc and not _in_cities(loc, cities):
            drop = f"in {loc}, outside your cities"
    note = None
    desc = role.get("description") or ""
    m = next((x for x in PLACE_PREF_RE.finditer(desc)
              if "roles listed as" not in desc[max(0, x.start() - 200):x.start()].lower()), None)
    if m and not drop and (not cities or not _in_cities(m.group(1), cities)):
        where = re.split(r",| and we | where | who ", m.group(1).strip(), maxsplit=1)[0].strip()
        where = re.sub(r"^(?:based |located )?in ", "", where)
        note = f"prefers candidates in {where[:80]}"
    return drop, note


def filter_roles(roles: list[dict], tracker_rows: list[dict], profile: dict, facts: Facts,
                 today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    profile = derive.effective(profile, facts, today)
    seen = {(norm_company(r.get("Company", "")), title_family(r.get("Role", ""))) for r in tracker_rows}
    seen_urls = {r.get("Link") for r in tracker_rows if r.get("Link")}
    former = {norm_company(c) for c in profile.get("former_employers", [])}
    excluded = [w.lower() for w in profile.get("excluded_title_words", [])]
    max_age = int(config.get(profile, "max_posting_age_days"))
    threshold = int(config.get(profile, "shot_threshold"))
    families = [f.lower().split() for f in profile.get("role_families", []) if f.strip()]
    floor = float(profile.get("salary_floor") or 0)

    kept, dropped = [], []
    for role in roles:
        key = (norm_company(role.get("company", "")), title_family(role.get("title", "")))
        reason = None
        title = role.get("title", "")
        posted = _date(role.get("posted"))
        if role.get("url") in seen_urls or key in seen:
            reason = "already in the tracker or this feed"
        elif key[0] in former:
            reason = "former employer"
        elif posted and (today - posted).days > max_age:
            reason = f"posted {(today - posted).days} days ago"
        elif families and not any(all(w in title.lower() for w in fam) for fam in families):
            reason = "outside your role families"
        elif PEOPLE_MANAGER.search(title) or any(re.search(rf"\b{re.escape(w)}\b", title.lower()) for w in excluded):
            reason = "wrong level for this search"
        pay = salary_range(role)
        place_drop, place_note = place_check(role, profile)
        if not reason and floor and pay and pay[1] < floor:
            reason = f"pays up to ${pay[1]:,.0f}, under your ${floor:,.0f} floor"
        elif not reason and place_drop:
            reason = place_drop
        if reason:
            dropped.append({**role, "dropped_because": reason})
            continue
        s, why = shot(role, facts, profile, today)
        if s < threshold:
            dropped.append({**role, "shot": s, "dropped_because": "low shot: " + "; ".join(why)})
            continue
        seen.add(key)
        if floor and not pay:
            why = why + ["no salary posted"]
        if place_note:
            why = why + [place_note]
        kept.append({**role, "shot": s, "shot_notes": why, "posted_unknown": posted is None,
                     "salary_range": list(pay) if pay else None})
    kept.sort(key=lambda r: r.get("posted") or "", reverse=True)  # newest first...
    kept.sort(key=lambda r: -r["shot"])  # ...within each shot score
    best, companies = [], set()
    for r in kept:  # one role per company per run
        c = norm_company(r.get("company", ""))
        if c in companies:
            dropped.append({**r, "dropped_because": "one role per company per run"})
        else:
            companies.add(c)
            best.append(r)
    return {"kept": best, "dropped": dropped}
