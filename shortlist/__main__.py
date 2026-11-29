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

from . import ats, filters, gates, tracker
from .facts import load_facts, load_profile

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


def cmd_paths(a):
    _print({k: str(_p(v)) for k, v in {
        "home": "", "facts": "facts.md", "profile": "profile.json", "rules": "rules.md",
        "tracker_csv": "tracker.csv", "watchlist": "watchlist.csv", "taste": "taste.csv",
    }.items()})


def cmd_gate(a):
    facts = load_facts(a.facts or _p("facts.md"))
    job = Path(a.job).read_text(encoding="utf-8") if a.job else ""
    profile = load_profile(a.profile or _p("profile.json"))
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
    boards = list(a.boards)
    if a.watchlist:
        boards += [r["board"] for r in _read_csv(_p("watchlist.csv"), WATCH_COLS) if r["board"]]
    roles, errors = [], {}
    for b in dict.fromkeys(boards):
        try:
            roles += ats.fetch(b)
        except Exception as e:  # one bad board never sinks the run
            errors[b] = str(e)
    if a.out:
        Path(a.out).write_text(json.dumps(roles, indent=2), encoding="utf-8")
        _print({"roles": len(roles), "boards": len(boards), "errors": errors, "out": a.out})
    else:
        _print({"roles": roles, "errors": errors})


def cmd_board(a):
    _print({u: ats.board_from_url(u) for u in a.urls})


def cmd_filter(a):
    roles = json.loads(Path(a.roles).read_text(encoding="utf-8"))
    rows = tracker.read_csv(a.tracker or _p("tracker.csv"))
    profile = load_profile(a.profile or _p("profile.json"))
    facts = load_facts(a.facts or _p("facts.md"))
    today = dt.date.fromisoformat(a.today) if a.today else None
    res = filters.filter_roles(roles, rows, profile, facts, today)
    for r in res["kept"] + res["dropped"]:
        r.pop("description", None)
    res["kept"] = res["kept"][: a.limit]
    _print(res)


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
    g.add_argument("--kind", choices=["resume", "note", "answer"], required=True)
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
    f.add_argument("--out")
    f.set_defaults(fn=cmd_fetch)

    b = sub.add_parser("board", help="turn posting URLs into ats:slug")
    b.add_argument("urls", nargs="+")
    b.set_defaults(fn=cmd_board)

    fl = sub.add_parser("filter", help="drop duplicates, old posts, former employers, wrong level, low shot")
    fl.add_argument("--roles", required=True)
    fl.add_argument("--tracker"), fl.add_argument("--profile"), fl.add_argument("--facts"), fl.add_argument("--today")
    fl.add_argument("--limit", type=int, default=5)
    fl.set_defaults(fn=cmd_filter)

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
