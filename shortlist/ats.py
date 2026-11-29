"""Read job boards through the free public ATS APIs. No key needed.

A board is written as "<ats>:<slug>", for example "ashby:acme",
"greenhouse:acme" or "lever:acme". Discovering which boards exist is done by
the find-roles skill through Firecrawl search; this module only reads them.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.request

UA = {"User-Agent": "shortlist-job-search/0.1 (+https://github.com/topics/agent-skills)"}
URLS = {
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true",
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
}
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
BOARD_URL_RE = re.compile(
    r"(?:jobs\.ashbyhq\.com/(?P<ashby>[^/?#]+))|(?:(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?P<gh>[^/?#]+))|(?:jobs\.lever\.co/(?P<lever>[^/?#]+))"
)


def board_from_url(url: str) -> str | None:
    """Turn any posting or board URL into "<ats>:<slug>"."""
    m = BOARD_URL_RE.search(url or "")
    if not m or not SLUG_RE.match(next(g for g in m.groups() if g)):
        return None
    if m.group("ashby"):
        return f"ashby:{m.group('ashby')}"
    if m.group("gh") and m.group("gh") not in {"embed"}:
        return f"greenhouse:{m.group('gh')}"
    if m.group("lever"):
        return f"lever:{m.group('lever')}"
    return None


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
            "company": data.get("organizationName") or slug.replace("-", " ").title(), "title": (j.get("title") or "").strip(),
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
            "company": j.get("company_name") or slug.replace("-", " ").title(), "title": (j.get("title") or "").strip(),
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
            "company": slug.replace("-", " ").title(), "title": (j.get("text") or "").strip(), "location": cat.get("location", ""),
            "remote": (j.get("workplaceType") == "remote") or "remote" in cat.get("location", "").lower(),
            "posted": _iso(j.get("createdAt")), "url": j.get("hostedUrl", ""),
            "salary": f"{sal.get('min')}-{sal.get('max')} {sal.get('currency', '')}".strip() if sal else "",
            "description": (j.get("descriptionPlain") or "") + "\n" + lists,
            "ats": "Lever", "board": f"lever:{slug}",
        })
    return out


PARSERS = {"ashby": parse_ashby, "greenhouse": parse_greenhouse, "lever": parse_lever}


def fetch(board: str, timeout: int = 20) -> list[dict]:
    kind, _, slug = board.partition(":")
    if kind not in URLS or not SLUG_RE.match(slug):
        raise ValueError(f"bad board '{board}'; use ashby:, greenhouse: or lever: plus a plain slug")
    req = urllib.request.Request(URLS[kind].format(slug=slug), headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    return PARSERS[kind](data, slug)
