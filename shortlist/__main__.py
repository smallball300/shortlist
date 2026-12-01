"""Command line used by the skills: python3 -m shortlist <command> ...

Every command prints JSON. Exit code 1 means a hard gate failed.
User data lives in $SHORTLIST_HOME (default ~/.shortlist), never in the repo.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import ats, config, derive, filters, gates, resume, tracker
from .facts import load_facts

HOME = Path(os.environ.get("SHORTLIST_HOME", Path.home() / ".shortlist"))
WATCH_COLS = ["company", "board", "source", "related_to", "added"]
TASTE_COLS = ["date", "company", "role", "action", "reason"]


def _p(name: str) -> Path:
    return HOME / name


def _print(obj) -> None:
    json.dump(obj, sys.stdout, indent=2, default=str)
    sys.stdout.write("\n")


def _read_csv(path: Path, cols: list[str]) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return [{c: tracker.cell_plain(r.get(c, "")) for c in cols} for r in csv.DictReader(f)]


def _write_csv(path: Path, cols: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows({c: tracker.cell_safe(r.get(c, "")) for c in cols} for r in rows)


def _profile(a) -> dict:
    """The resolved profile plus the user's rules.md additions."""
    prof = config.load_profile(getattr(a, "profile", None) or _p("profile.json"))
    return config.with_rules(prof, config.load_rules(_p("rules.md")))


def cmd_paths(a):
    _print({k: str(_p(v)) for k, v in {
        "home": "", "facts": "facts.md", "profile": "profile.json", "rules": "rules.md",
        "tracker_csv": "tracker.csv", "watchlist": "watchlist.csv", "taste": "taste.csv",
        "resume": "resume.json", "resumes": "resumes", "postings": "postings",
    }.items()})


def cmd_gate(a):
    facts = load_facts(a.facts or _p("facts.md"))
    job = Path(a.job).read_text(encoding="utf-8") if a.job else ""
    profile = _profile(a)
    text = Path(a.file).read_text(encoding="utf-8") if a.file != "-" else sys.stdin.read()
    found = gates.check(text, a.kind, facts, job, profile)
    ok = gates.passed(found)
    _print({"passed": ok, "findings": [f.as_dict() for f in found], "estimates_to_confirm": facts.estimates})
    return 0 if ok else 1


def cmd_classify(a):
    _print({"type": gates.classify_question(a.question)})


def cmd_years(a):
    _print({"years": load_facts(a.facts or _p("facts.md")).years_experience()})


def cmd_fetch(a):
    boards = [ats.board_from_url(b) or b if "://" in b else b for b in a.boards]
    names: dict[str, str] = {}
    if a.search:
        found = ats.names_from_search(json.loads(Path(a.search).read_text(encoding="utf-8")))
        names.update(found)
        boards += list(found)
    if a.watchlist:
        for r in _read_csv(_p("watchlist.csv"), WATCH_COLS):
            if r["board"]:
                boards.append(r["board"])
                if r["company"]:
                    names.setdefault(r["board"], r["company"])
    roles, errors = [], {}
    for b in dict.fromkeys(boards):
        try:
            for role in ats.fetch(b):
                # the board's own name wins; otherwise use the name Firecrawl or the watchlist gave
                if role.pop("company_guessed", False) and names.get(b):
                    role["company"] = names[b]
                roles.append(role)
        except Exception as e:  # one bad board never sinks the run
            errors[b] = str(e)
    if a.out:
        Path(a.out).write_text(json.dumps(roles, indent=2), encoding="utf-8")
        _print({"roles": len(roles), "boards": len(boards), "errors": errors, "out": a.out})
    else:
        _print({"roles": roles, "errors": errors})


def cmd_board(a):
    _print({u: ats.board_from_url(u) for u in a.urls})


def cmd_ats(a):
    if a.action == "list":
        _print(ats.listing())
    else:
        _print({c: ats.guess_boards(c, a.only) for c in a.companies})


def cmd_nudge(a):
    """Whether to show a one-time reminder today. Records that it was shown."""
    path = _p("state.json")
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    today = (a.today or dt.date.today().isoformat())
    key = f"nudge_{a.what}"
    show = state.get(key) != today
    if show and not a.peek:
        state[key] = today
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    _print({"show": show})


def cmd_posting(a):
    """Full text of one posting, read through the free ATS API, saved for the gate."""
    board = ats.board_from_url(a.url)
    if not board:
        _print({"error": f"not a {', '.join(ats.NAMES)} posting URL"})
        return 1
    job_id = a.url.rstrip("/").split("?")[0].rsplit("/", 1)[-1]
    role = next((r for r in ats.fetch(board) if r["url"].rstrip("/") == a.url.rstrip("/").split("?")[0]
                 or job_id in r["url"]), None)
    if not role:
        _print({"error": "posting not found on the board; it may be closed"})
        return 1
    if a.company:
        role["company"] = a.company
    role.pop("company_guessed", None)
    text = f"{role['company']} | {role['title']}\n{role['location']}\n{role['salary']}\n\n{role['description']}\n"
    out = Path(a.out) if a.out else _p("postings") / f"{ats.SAFE_NAME_RE.sub('-', role['company'] + ' ' + role['title']).strip('-').lower()}.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    _print({k: role[k] for k in ("company", "title", "location", "salary", "posted", "url")} | {"out": str(out)})


def cmd_resume(a):
    if a.action == "build":
        if not a.out:
            _print({"error": "build needs --out"})
            return 1
        spec = resume.load(a.file)
        style = config.get(_profile(a), "resume")
        out = resume.build(spec, a.out, style)
        pages = resume.estimate_pages(spec)
        _print({"out": str(out), "est_pages": pages, "max_pages": style["max_pages"],
                "over_max_pages": pages > float(style["max_pages"])})
        return 0
    # check: structure against the base resume, then the gate on the tailored text
    spec = resume.load(a.file)
    base = resume.load(a.base or _p("resume.json"))
    problems = resume.check_structure(base, spec)
    facts = load_facts(a.facts or _p("facts.md"))
    job = Path(a.job).read_text(encoding="utf-8") if a.job else ""
    profile = _profile(a)
    found = gates.check(resume.text(spec), "resume", facts, job + "\n" + resume.known_text(base), profile)
    hard = [f.as_dict() for f in found if f.hard]
    ok = not problems and not hard
    _print({"passed": ok, "structure": problems, "findings": [f.as_dict() for f in found],
            "estimates_to_confirm": [e for e in facts.estimates if gates._numbers(e) & gates._numbers(resume.text(spec))],
            "est_pages": resume.estimate_pages(spec), "max_pages": config.get(profile, "resume")["max_pages"],
            "xyz": resume.xyz_gaps(spec)})
    return 0 if ok else 1


def cmd_filter(a):
    roles = [r for f in a.roles for r in json.loads(Path(f).read_text(encoding="utf-8"))]
    rows = tracker.read_csv(a.tracker or _p("tracker.csv"))
    profile = _profile(a)
    facts = load_facts(a.facts or _p("facts.md"))
    today = dt.date.fromisoformat(a.today) if a.today else None
    res = filters.filter_roles(roles, rows, profile, facts, today)
    for r in res["kept"] + res["dropped"]:
        r.pop("description", None)
    res["kept"] = res["kept"][: a.limit or int(config.get(profile, "roles_per_run"))]
    _print(res)


def cmd_profile(a):
    if a.action == "schema":
        _print({"schema_version": config.SCHEMA_VERSION, "settings": config.schema_table()})
        return 0
    if a.action == "derive":
        facts = load_facts(a.facts or _p("facts.md"))
        rpath = Path(a.resume) if a.resume else _p("resume.json")
        spec = resume.load(rpath) if rpath.exists() else None
        _print(derive.derive(facts, spec))
        return 0
    path = Path(a.profile) if a.profile else _p("profile.json")
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if a.action == "validate":
        problems = config.validate(raw)
        _print({"ok": not problems, "problems": problems, "profile": str(path)})
        return 0 if not problems else 1
    _print(config.load_profile(path, warn=None))
    return 0


def cmd_tracker(a):
    if a.action == "schema":
        _print({"notion": tracker.notion_schema(), "sheets_header": tracker.sheets_header(),
                "sheets_validation": tracker.sheets_validation()})
        return 0
    row = json.loads(Path(a.row).read_text(encoding="utf-8")) if a.row else {}
    row = {**tracker.blank_row(), **row}
    errs = tracker.validate(row)
    if errs:
        _print({"ok": False, "errors": errs})
        return 1
    if a.action == "notion":
        _print(tracker.to_notion(row))
    elif a.action == "sheets":
        _print(tracker.to_sheets(row))
    elif a.action == "upsert":
        path = a.csv or _p("tracker.csv")
        rows = tracker.upsert(tracker.read_csv(path), row)
        tracker.write_csv(path, rows)
        _print({"ok": True, "rows": len(rows), "csv": str(path)})
    return 0


def cmd_watch(a):
    path = _p("watchlist.csv")
    rows = _read_csv(path, WATCH_COLS)
    if a.action == "list":
        _print(rows)
        return 0
    have = {r["company"].lower() for r in rows}
    if a.company.lower() not in have:
        rows.append({"company": a.company, "board": a.board or "", "source": a.source,
                     "related_to": a.related_to or "", "added": dt.date.today().isoformat()})
        _write_csv(path, WATCH_COLS, rows)
    _print({"ok": True, "watching": len(rows)})


def cmd_taste(a):
    path = _p("taste.csv")
    rows = _read_csv(path, TASTE_COLS)
    if a.action == "log":
        rows.append({"date": dt.date.today().isoformat(), "company": a.company, "role": a.role or "",
                     "action": a.what, "reason": a.reason or ""})
        _write_csv(path, TASTE_COLS, rows)
        _print({"ok": True, "entries": len(rows)})
    else:
        _print(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="shortlist")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("paths").set_defaults(fn=cmd_paths)

    g = sub.add_parser("gate", help="run the quality gates on a draft")
    g.add_argument("file", help="draft file, or - for stdin")
    g.add_argument("--kind", choices=["resume", "note", "answer", "why_us"], required=True)
    g.add_argument("--facts"), g.add_argument("--job"), g.add_argument("--profile")
    g.set_defaults(fn=cmd_gate)

    c = sub.add_parser("classify", help="question type for /answer")
    c.add_argument("question")
    c.set_defaults(fn=cmd_classify)

    y = sub.add_parser("years")
    y.add_argument("--facts")
    y.set_defaults(fn=cmd_years)

    f = sub.add_parser("fetch", help="read boards through the free ATS APIs")
    f.add_argument("boards", nargs="*")
    f.add_argument("--watchlist", action="store_true")
    f.add_argument("--search", help="web search results JSON (Firecrawl or built-in); reads boards and real company names from it")
    f.add_argument("--out")
    f.set_defaults(fn=cmd_fetch)

    b = sub.add_parser("board", help="turn posting URLs into ats:slug")
    b.add_argument("urls", nargs="+")
    b.set_defaults(fn=cmd_board)

    at = sub.add_parser("ats", help="the supported job boards, or likely boards for a company name")
    at.add_argument("action", choices=["list", "guess"])
    at.add_argument("companies", nargs="*")
    at.add_argument("--only", choices=list(ats.REGISTRY), help="guess for one job board only")
    at.set_defaults(fn=cmd_ats)

    nu = sub.add_parser("nudge", help="whether to show a reminder today; shows each one at most once a day")
    nu.add_argument("what", choices=["firecrawl"])
    nu.add_argument("--peek", action="store_true", help="check without recording")
    nu.add_argument("--today")
    nu.set_defaults(fn=cmd_nudge)

    po = sub.add_parser("posting", help="save one posting's full text for tailor and the gate")
    po.add_argument("url"), po.add_argument("--out"), po.add_argument("--company", help="real company name, from the tracker")
    po.set_defaults(fn=cmd_posting)

    rs = sub.add_parser("resume", help="check a tailored resume against the base, or build the .docx")
    rs.add_argument("action", choices=["check", "build"])
    rs.add_argument("file", help="a resume.json")
    rs.add_argument("--out"), rs.add_argument("--base"), rs.add_argument("--job")
    rs.add_argument("--facts"), rs.add_argument("--profile")
    rs.set_defaults(fn=cmd_resume)

    fl = sub.add_parser("filter", help="drop duplicates, old posts, former employers, wrong level, low shot")
    fl.add_argument("--roles", required=True, nargs="+", help="one or more fetch outputs")
    fl.add_argument("--tracker"), fl.add_argument("--profile"), fl.add_argument("--facts"), fl.add_argument("--today")
    fl.add_argument("--limit", type=int, help="overrides the roles_per_run setting")
    fl.set_defaults(fn=cmd_filter)

    pf = sub.add_parser("profile", help="the settings schema, or the current user's resolved settings")
    pf.add_argument("action", choices=["schema", "show", "validate", "derive"])
    pf.add_argument("--profile"), pf.add_argument("--facts"), pf.add_argument("--resume")
    pf.set_defaults(fn=cmd_profile)

    t = sub.add_parser("tracker")
    t.add_argument("action", choices=["schema", "notion", "sheets", "upsert"])
    t.add_argument("--row"), t.add_argument("--csv")
    t.set_defaults(fn=cmd_tracker)

    w = sub.add_parser("watch", help="the company watchlist")
    w.add_argument("action", choices=["add", "list"])
    w.add_argument("--company", default=""), w.add_argument("--board"), w.add_argument("--related-to")
    w.add_argument("--source", default="user")
    w.set_defaults(fn=cmd_watch)

    ta = sub.add_parser("taste", help="the like and skip log")
    ta.add_argument("action", choices=["log", "list"])
    ta.add_argument("--company", default=""), ta.add_argument("--role"), ta.add_argument("--reason")
    ta.add_argument("--what", choices=["like", "skip", "applied"], default="like")
    ta.set_defaults(fn=cmd_taste)

    a = ap.parse_args(argv)
    return a.fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
