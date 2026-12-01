"""Read job boards through the free public ATS APIs. No key needed.

A board is written as "<ats>:<slug>", for example "ashby:acme".
REGISTRY is the one list of supported job boards; the tracker, the CLI and the
skills (through `shortlist ats list`) all read it. Discovering which boards
exist is done by the find-roles skill through web search; this module only
reads them.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.parse
import urllib.request

from . import __version__

UA = {"User-Agent": f"shortlist-job-search/{__version__} (+https://github.com/topics/agent-skills)"}
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9]+")
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,99}$")  # Ashby allows spaces, like "Hippocratic AI"
BOARD_URL_RE = re.compile(
    r"(?:jobs\.ashbyhq\.com/(?P<ashby>[^/?#]+))|(?:(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?P<gh>[^/?#]+))|(?:jobs\.lever\.co/(?P<lever>[^/?#]+))"
)


def board_from_url(url: str) -> str | None:
    """Turn any posting or board URL into "<ats>:<slug>"."""
    m = BOARD_URL_RE.search(url or "")
    if not m:
        return None
    slug = urllib.parse.unquote(next(g for g in m.groups() if g))
    if not SLUG_RE.match(slug) or slug != slug.strip():
        return None
    if m.group("ashby"):
        return f"ashby:{slug}"
    if m.group("gh") and slug not in {"embed"}:
        return f"greenhouse:{slug}"
    if m.group("lever"):
        return f"lever:{slug}"
    return None


def _guess(slug: str) -> str:
    return slug.replace("-", " ").title()


def company_from_title(title: str) -> str | None:
    """The company name in a search result title, the way each ATS writes it.

    Ashby: "Operations Lead @ Acme Robotics"
    Greenhouse: "Job Application for Operations Lead at Acme Robotics"
    Lever: "Acme Robotics - Operations Lead"
    """
    t = (title or "").strip()
    if " @ " in t:
        return t.rsplit(" @ ", 1)[1].strip() or None
    if t.lower().startswith("job application for ") and " at " in t:
        return t.rsplit(" at ", 1)[1].strip() or None
    if " - " in t:
        return t.split(" - ", 1)[0].strip() or None
    return None


def names_from_search(results) -> dict[str, str]:
    """Map each board to its real company name, from Firecrawl search results."""
    if isinstance(results, dict):
        results = (results.get("data") or results).get("web", [])
    names = {}
    for r in results or []:
        board = board_from_url(r.get("url", ""))
        name = company_from_title(r.get("title", ""))
        if board and name and board not in names:
            names[board] = name
    return names


def _strip_html(s: str) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"<\s*li[^>]*>", "\n- ", s, flags=re.I)
    s = re.sub(r"<\s*(br|/p|/h\d|/div)[^>]*>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def _iso(s) -> str | None:
    if not s:
        return None
    if isinstance(s, (int, float)):
        return dt.datetime.fromtimestamp(s / 1000, dt.timezone.utc).date().isoformat()
    return str(s)[:10]


def parse_ashby(data: dict, slug: str) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        comp = (j.get("compensation") or {}).get("compensationTierSummary")
        out.append({
            "company": data.get("organizationName") or _guess(slug), "company_guessed": not data.get("organizationName"), "title": (j.get("title") or "").strip(),
            "location": j.get("location", ""), "remote": bool(j.get("isRemote")),
            "posted": _iso(j.get("publishedAt")), "url": j.get("jobUrl", ""),
            "salary": comp or "", "description": j.get("descriptionPlain") or _strip_html(j.get("descriptionHtml", "")),
            "ats": "Ashby", "board": f"ashby:{slug}",
        })
    return out


def parse_greenhouse(data: dict, slug: str) -> list[dict]:
    out = []
    for j in data.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        out.append({
            "company": j.get("company_name") or _guess(slug), "company_guessed": not j.get("company_name"), "title": (j.get("title") or "").strip(),
            "location": loc, "remote": "remote" in loc.lower(),
            "posted": _iso(j.get("first_published") or j.get("updated_at")), "url": j.get("absolute_url", ""),
            "salary": "", "description": _strip_html(j.get("content", "")),
            "ats": "Greenhouse", "board": f"greenhouse:{slug}",
        })
    return out


def parse_lever(data: list, slug: str) -> list[dict]:
    out = []
    for j in data or []:
        cat = j.get("categories") or {}
        lists = "\n".join(
            f"{l.get('text', '')}\n" + _strip_html(l.get("content", "")) for l in j.get("lists", [])
        )
        sal = j.get("salaryRange") or {}
        out.append({
            "company": _guess(slug), "company_guessed": True, "title": (j.get("text") or "").strip(), "location": cat.get("location", ""),
            "remote": (j.get("workplaceType") == "remote") or "remote" in cat.get("location", "").lower(),
            "posted": _iso(j.get("createdAt")), "url": j.get("hostedUrl", ""),
            "salary": f"{sal.get('min')}-{sal.get('max')} {sal.get('currency', '')}".strip() if sal else "",
            "description": (j.get("descriptionPlain") or "") + "\n" + lists,
            "ats": "Lever", "board": f"lever:{slug}",
        })
    return out


# The supported job boards. Add a board here and everything else picks it up.
REGISTRY = {
    "ashby": {"name": "Ashby", "site": "jobs.ashbyhq.com", "parser": parse_ashby,
              "api": "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"},
    "greenhouse": {"name": "Greenhouse", "site": "job-boards.greenhouse.io", "parser": parse_greenhouse,
                   "api": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"},
    "lever": {"name": "Lever", "site": "jobs.lever.co", "parser": parse_lever,
              "api": "https://api.lever.co/v0/postings/{slug}?mode=json"},
}
URLS = {k: v["api"] for k, v in REGISTRY.items()}
PARSERS = {k: v["parser"] for k, v in REGISTRY.items()}
NAMES = [v["name"] for v in REGISTRY.values()]


def listing() -> list[dict]:
    return [{"id": k, "name": v["name"], "search_site": v["site"]} for k, v in REGISTRY.items()]


def guess_boards(company: str, only: str | None = None) -> list[str]:
    """Likely board ids for a company name, for checking boards that search can't find."""
    words = re.sub(r"[^a-z0-9 ]", " ", (company or "").lower()).split()
    if not words:
        return []
    raw = " ".join((company or "").split())
    slugs = dict.fromkeys(["".join(words), "-".join(words), words[0], raw] +
                          (["".join(words[:-1])] if len(words) > 1 else []))
    kinds = [only] if only else list(REGISTRY)
    return [f"{k}:{s}" for k in kinds for s in slugs if s and SLUG_RE.match(s)]


def fetch(board: str, timeout: int = 20) -> list[dict]:
    kind, _, slug = board.partition(":")
    if kind not in URLS or not SLUG_RE.match(slug):
        raise ValueError(f"bad board '{board}'; use {', '.join(k + ':' for k in REGISTRY)} plus a plain slug")
    req = urllib.request.Request(URLS[kind].format(slug=urllib.parse.quote(slug)), headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    return PARSERS[kind](data, slug)
