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

# ---- Engine constants. They describe job postings, not any one user. ----

# Score penalties in shot(), out of 100.
PENALTY_PER_MISSING_YEAR = 20      # per year the posting asks for beyond the user's
PENALTY_MAX_FOR_YEARS = 60
PENALTY_STAFF_TITLE = 35           # staff or principal title, under STAFF_MIN_YEARS
PENALTY_SENIOR_TITLE = 20          # senior title, under SENIOR_MIN_YEARS
PENALTY_MANAGES_TEAM = 55          # posting manages people, user doesn't want that
PENALTY_REQUIREMENTS_SCALE = 80    # scales the shortfall under REQUIREMENTS_MATCH_TARGET
STAFF_MIN_YEARS = 7
SENIOR_MIN_YEARS = 4
REQUIREMENTS_MATCH_TARGET = 0.5
HOURS_PER_YEAR = 2080              # turns an hourly rate into a yearly one

LEVEL_WORDS = r"\b(senior|sr\.?|staff|lead|principal|junior|jr\.?|associate|i{1,3}|iv)\b"
PEOPLE_MANAGER = re.compile(r"^(senior |sr\.? )?manager\s*[,|-]|\bmanager of\b|\bengineering manager\b|\bteam lead\b", re.I)
YEARS_RE = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|to)\s*(\d{1,2}))?\s*\+?\s*years", re.I)
STOP = set("a an the and or of to in for with on at by from as is are be our you your we will this that who what".split())


LEGAL_SUFFIXES = r"\b(inc|incorporated|llc|ltd|limited|corp|corporation|co|company|pbc|plc|gmbh|ag|sa|bv)\b"


def norm_company(name: str) -> str:
    """Lowercase, legal suffixes dropped. Industry words like Robotics or AI stay: they tell companies apart."""
    raw = " ".join(re.sub(r"[^a-z0-9 ]", " ", (name or "").lower()).split())
    n = re.sub(r"^the\b", " ", raw)
    n = " ".join(re.sub(LEGAL_SUFFIXES, " ", n).split())
    return n or raw


def _board(url: str | None) -> str | None:
    from .ats import board_from_url
    return board_from_url(url or "")


def company_keys(name: str, board: str | None = None) -> set[str]:
    """Every key one company is known by: its ATS board when there is one, and its name."""
    keys = {"name:" + norm_company(name)} if (name or "").strip() else set()
    if board:
        keys.add("board:" + board.lower())
    return keys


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
        score -= int(min(PENALTY_MAX_FOR_YEARS, PENALTY_PER_MISSING_YEAR * gap))
        why.append(f"asks for {need}+ years; you have about {years}")
    title = role.get("title", "").lower()
    if re.search(r"\b(staff|principal)\b", title) and years < STAFF_MIN_YEARS:
        score -= PENALTY_STAFF_TITLE
        why.append("staff or principal level")
    elif re.search(r"\bsenior\b|\bsr\b", title) and years < SENIOR_MIN_YEARS:
        score -= PENALTY_SENIOR_TITLE
        why.append(f"senior title with under {SENIOR_MIN_YEARS} years")
    if MANAGES_RE.search(desc) and not profile.get("manages_people"):
        score -= PENALTY_MANAGES_TEAM
        why.append("manages a team")
    reqs = requirement_lines(desc)
    if reqs:
        fw = _content_words(facts.text)
        hit = sum(1 for r in reqs if len(_content_words(r) & fw) >= 2)
        frac = hit / len(reqs)
        if frac < REQUIREMENTS_MATCH_TARGET:
            score -= int((REQUIREMENTS_MATCH_TARGET - frac) * PENALTY_REQUIREMENTS_SCALE)
            why.append(f"matches {hit} of {len(reqs)} listed requirements")
    return max(0, score), why


# ---- Pay and place ----

MONEY_RE = re.compile(r"([$\u00a3\u20ac])\s?(\d[\d,]*(?:\.\d+)?)\s*([kK])?\s*(?:[-\u2013\u2014]|to)\s*[$\u00a3\u20ac]?\s?(\d[\d,]*(?:\.\d+)?)\s*([kK])?")
CURRENCY = {"$": "USD", "\u00a3": "GBP", "\u20ac": "EUR"}
SYMBOL = {v: k for k, v in CURRENCY.items()}


def _money(n: float, cur: str) -> str:
    sym = SYMBOL.get(cur)
    return f"{sym}{n:,.0f}" if sym else f"{n:,.0f} {cur}"
PLACE_PREF_RE = re.compile(r"(?:preference for candidates|prefer(?:ence for)? candidates|candidates must (?:be )?(?:located|based|live) in|must (?:be located|reside|live) in)([^.\n]{3,120})", re.I)
ANYWHERE = ("anywhere", "remote", "worldwide", "global")
COUNTRY_NAMES = {
    "united states": ["united states", "usa", "us", "u.s.", "u.s.a.", "north america"],
    "united kingdom": ["united kingdom", "uk", "u.k.", "great britain", "england"],
    "canada": ["canada", "north america"],
}
CITY_ALIASES = {"new york": ["nyc", "new york", "brooklyn", "manhattan"], "san francisco": ["sf", "san francisco", "bay area"],
                "washington": ["dc", "d.c.", "washington"], "los angeles": ["la", "los angeles"]}


def _amount(num: str, k: str | None) -> float:
    v = float(num.replace(",", ""))
    if k:
        v *= 1000
    if v < 1000:  # an hourly rate
        v *= HOURS_PER_YEAR
    return v


def salary_info(role: dict) -> tuple[float, float, str] | None:
    """(low, high, currency) of the first pay range in the salary field, else the description."""
    for text in (role.get("salary") or "", role.get("description") or ""):
        m = MONEY_RE.search(text)
        if m:
            lo, hi = _amount(m.group(2), m.group(3) or m.group(5)), _amount(m.group(4), m.group(5))
            return (min(lo, hi), max(lo, hi), CURRENCY[m.group(1)])
    return None


def salary_range(role: dict) -> tuple[float, float] | None:
    """The first pay range, in whatever currency it's posted in. Base pay comes first."""
    info = salary_info(role)
    return info[:2] if info else None


def _city_words(city: str, extra: dict | None = None) -> list[str]:
    c = city.lower().split(",")[0].strip()
    words = CITY_ALIASES.get(c, [c]) + [w.lower() for w in (extra or {}).get(c, [])]
    return list(dict.fromkeys(words))


def _in_cities(text: str, cities: list[str], extra: dict | None = None) -> bool:
    low = text.lower()
    return any(re.search(rf"\b{re.escape(w)}\b", low) for c in cities for w in _city_words(c, extra))


def _wide(loc: str, country: str) -> bool:
    """A posting open across the user's whole country, or anywhere."""
    low = loc.strip().lower().rstrip(".")
    c = country.strip().lower()
    names = next((v for k, v in COUNTRY_NAMES.items() if c == k or c in v), [c])
    places = ANYWHERE + tuple(names)
    return low in places or low.startswith(tuple(n for n in places if len(n) > 3))


def place_check(role: dict, profile: dict) -> tuple[str | None, str | None]:
    """(drop reason, gap note). Remote roles pass. On-site or hybrid roles must be in the user's cities."""
    modes = [m.lower() for m in config.get(profile, "work_mode")]
    cities = config.get(profile, "cities")
    aliases = {k.lower(): v for k, v in config.get(profile, "city_aliases").items()}
    loc = role.get("location") or ""
    wide = _wide(loc, config.get(profile, "country"))
    drop = None
    if not role.get("remote") and not wide:
        if modes and set(modes) <= {"remote"}:
            drop = f"not remote, in {loc}; you want remote only"
        elif cities and loc and not _in_cities(loc, cities, aliases):
            drop = f"in {loc}, outside your cities"
    note = None
    desc = role.get("description") or ""
    m = next((x for x in PLACE_PREF_RE.finditer(desc)
              if "roles listed as" not in desc[max(0, x.start() - 200):x.start()].lower()), None)
    if m and not drop and (not cities or not _in_cities(m.group(1), cities, aliases)):
        where = re.split(r",| and we | where | who ", m.group(1).strip(), maxsplit=1)[0].strip()
        where = re.sub(r"^(?:based |located )?in ", "", where)
        note = f"prefers candidates in {where[:80]}"
    return drop, note


def _industry_match(role: dict, words: list[str]) -> bool | None:
    """True if the role's text uses one of the user's industry words, None if there's no text to check."""
    text = " ".join(str(role.get(k) or "") for k in ("company", "title", "description"))
    if not (role.get("description") or "").strip():
        return None
    low = text.lower()
    return any(re.search(rf"\b{re.escape(w.lower())}", low) for w in words if w.strip())


def filter_roles(roles: list[dict], tracker_rows: list[dict], profile: dict, facts: Facts,
                 today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    profile = derive.effective(profile, facts, today)
    seen: set[tuple[str, str]] = set()
    for r in tracker_rows:
        fam = title_family(r.get("Role", ""))
        seen |= {(k, fam) for k in company_keys(r.get("Company", ""), _board(r.get("Link")))}
    seen_urls = {r.get("Link") for r in tracker_rows if r.get("Link")}
    former = {"name:" + norm_company(c) for c in config.get(profile, "former_employers")}
    excluded = [w.lower() for w in profile.get("excluded_title_words") or []]
    max_age = int(config.get(profile, "max_posting_age_days"))
    threshold = int(config.get(profile, "shot_threshold"))
    families = [f.lower().split() for f in config.get(profile, "role_families") if f.strip()]
    industries = [w for w in config.get(profile, "industries") if w.strip()]
    floor = float(config.get(profile, "salary_floor") or 0)
    currency = str(config.get(profile, "salary_currency")).upper()
    manages = bool(profile.get("manages_people"))

    kept, dropped = [], []
    for role in roles:
        keys = company_keys(role.get("company", ""), role.get("board") or _board(role.get("url")))
        fam = title_family(role.get("title", ""))
        reason = None
        title = role.get("title", "")
        posted = _date(role.get("posted"))
        industry = _industry_match(role, industries) if industries else True
        if role.get("url") in seen_urls or any((k, fam) in seen for k in keys):
            reason = "already in the tracker or this feed"
        elif keys & former:
            reason = "former employer"
        elif posted and (today - posted).days > max_age:
            reason = f"posted {(today - posted).days} days ago"
        elif families and not any(all(w in title.lower() for w in f) for f in families):
            reason = "outside your role families"
        elif (PEOPLE_MANAGER.search(title) and not manages) or any(
                re.search(rf"\b{re.escape(w)}\b", title.lower()) for w in excluded):
            reason = "wrong level for this search"
        elif industry is False:
            reason = "outside your industries"
        pay = salary_info(role)
        place_drop, place_note = place_check(role, profile)
        if not reason and floor and pay and pay[2] == currency and pay[1] < floor:
            reason = f"pays up to {_money(pay[1], currency)}, under your {_money(floor, currency)} floor"
        elif not reason and place_drop:
            reason = place_drop
        if reason:
            dropped.append({**role, "dropped_because": reason})
            continue
        s, why = shot(role, facts, profile, today)
        if s < threshold:
            dropped.append({**role, "shot": s, "dropped_because": "low shot: " + "; ".join(why)})
            continue
        seen |= {(k, fam) for k in keys}
        if floor and not pay:
            why = why + ["no salary posted"]
        elif floor and pay and pay[2] != currency:
            why = why + [f"pay in {pay[2]}, not compared to your {currency} floor"]
        if place_note:
            why = why + [place_note]
        if industry is None:
            why = why + ["no description to check the industry"]
        kept.append({**role, "shot": s, "shot_notes": why, "posted_unknown": posted is None,
                     "salary_range": list(pay[:2]) if pay else None, "salary_currency": pay[2] if pay else None,
                     "_keys": sorted(keys)})
    kept.sort(key=lambda r: r.get("posted") or "", reverse=True)  # newest first...
    kept.sort(key=lambda r: -r["shot"])  # ...within each shot score
    best, companies = [], set()
    for r in kept:  # one role per company per run
        keys = set(r.pop("_keys"))
        if keys & companies:
            dropped.append({**r, "dropped_because": "one role per company per run"})
        else:
            companies |= keys
            best.append(r)
    return {"kept": best, "dropped": dropped, "summary": summarize(roles, best, dropped)}


def summarize(roles: list[dict], kept: list[dict], dropped: list[dict]) -> dict:
    """Counts for checking the filter and comparing search sources."""
    by_reason: dict[str, int] = {}
    for r in dropped:
        why = r["dropped_because"]
        key = "low shot" if why.startswith("low shot") else re.sub(r"\d[\d,]*", "N", why)
        by_reason[key] = by_reason.get(key, 0) + 1
    by_source: dict[str, dict] = {}
    for r in roles:
        src = r.get("source") or r.get("ats") or "unknown"
        by_source.setdefault(src, {"found": 0, "kept": 0})["found"] += 1
    for r in kept:
        src = r.get("source") or r.get("ats") or "unknown"
        by_source.setdefault(src, {"found": 0, "kept": 0})["kept"] += 1
    return {"found": len(roles), "kept": len(kept), "dropped": len(dropped),
            "dropped_by_reason": by_reason, "by_source": by_source}
