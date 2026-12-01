"""One tracker schema, three adapters: local CSV, Notion and Google Sheets.

The skills write through an MCP connector (Notion or Google Drive). These
functions build exactly what goes over the wire, so both trackers end up
with identical rows. The local CSV doubles as the duplicate check.
"""

from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

STATUS = ["Prospect", "Approved", "Applied", "Interviewing", "Offer", "Rejected", "Passed"]
STAGE = ["Pre-seed", "Seed", "Series A", "Series B", "Later"]
from .ats import NAMES as _ATS_NAMES  # noqa: E402

ATS = _ATS_NAMES + ["Email", "Other"]

# (column, type, options). type is one of title, text, select, date, url, email.
COLUMNS = [
    ("Role", "title", None),
    ("Company", "text", None),
    ("Status", "select", STATUS),
    ("Stage", "select", STAGE),
    ("Role type", "select", None),
    ("ATS", "select", ATS),
    ("Source", "text", None),
    ("Location", "text", None),
    ("Salary range", "text", None),
    ("Posted", "date", None),
    ("Fit and gap", "text", None),
    ("Link", "url", None),
    ("Resume", "url", None),
    ("Contact", "text", None),
    ("Contact email", "text", None),
    ("Note sent", "date", None),
    ("Applied", "date", None),
    ("Last update", "date", None),
    ("Notes", "text", None),
]
NAMES = [c for c, _, _ in COLUMNS]
TYPES = {c: t for c, t, _ in COLUMNS}


def blank_row() -> dict:
    return {c: "" for c in NAMES}


def validate(row: dict) -> list[str]:
    errs = []
    for col, typ, opts in COLUMNS:
        v = row.get(col, "")
        if col not in row:
            errs.append(f"missing column {col}")
        elif opts and v and v not in opts:
            errs.append(f"{col} '{v}' is not one of {opts}")
        elif typ == "date" and v:
            try:
                dt.date.fromisoformat(v)
            except ValueError:
                errs.append(f"{col} '{v}' is not YYYY-MM-DD")
    for k in row:
        if k not in TYPES:
            errs.append(f"unknown column {k}")
    if not row.get("Role") or not row.get("Company"):
        errs.append("Role and Company are required")
    return errs


def key(row: dict) -> tuple[str, str]:
    return (row.get("Company", "").strip().lower(), row.get("Role", "").strip().lower())


# ---- Spreadsheet safety ----

FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def cell_safe(v) -> str:
    """Stop text from job posts running as a formula in Sheets or Excel."""
    v = "" if v is None else str(v)
    return "'" + v if v.startswith(FORMULA_START) else v


def cell_plain(v) -> str:
    v = "" if v is None else str(v)
    return v[1:] if v.startswith("'") and v[1:].startswith(FORMULA_START) else v


# ---- CSV ----

def read_csv(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as f:
        return [{c: cell_plain(r.get(c, "") or "") for c in NAMES} for r in csv.DictReader(f)]


def write_csv(path: str | Path, rows: list[dict]) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=NAMES)
        w.writeheader()
        for r in rows:
            w.writerow({c: cell_safe(r.get(c, "")) for c in NAMES})


def upsert(rows: list[dict], row: dict, today: str | None = None) -> list[dict]:
    """Insert or update by (Company, Role). Notes are appended, never replaced."""
    row = {**blank_row(), **row}
    row["Last update"] = today or dt.date.today().isoformat()
    out, done = [], False
    for r in rows:
        if key(r) == key(row):
            merged = {**r, **{k: v for k, v in row.items() if v}}
            if r.get("Notes") and row.get("Notes") and row["Notes"] not in r["Notes"]:
                merged["Notes"] = r["Notes"] + "\n" + row["Notes"]
            out.append(merged)
            done = True
        else:
            out.append(r)
    if not done:
        out.append(row)
    return out


# ---- Notion ----

def notion_schema() -> dict:
    """Properties for creating the database through the Notion connector."""
    props = {}
    for col, typ, opts in COLUMNS:
        if typ == "title":
            props[col] = {"title": {}}
        elif typ == "select":
            props[col] = {"select": {"options": [{"name": o} for o in (opts or [])]}}
        elif typ == "date":
            props[col] = {"date": {}}
        elif typ == "url":
            props[col] = {"url": {}}
        else:
            props[col] = {"rich_text": {}}
    return props


def to_notion(row: dict) -> dict:
    props = {}
    for col, typ, _ in COLUMNS:
        v = row.get(col, "")
        if typ == "title":
            props[col] = {"title": [{"text": {"content": v}}]}
        elif typ == "select":
            props[col] = {"select": {"name": v} if v else None}
        elif typ == "date":
            props[col] = {"date": {"start": v} if v else None}
        elif typ == "url":
            props[col] = {"url": v or None}
        else:
            props[col] = {"rich_text": [{"text": {"content": v}}] if v else []}
    return props


def from_notion(props: dict) -> dict:
    row = blank_row()
    for col, typ, _ in COLUMNS:
        p = props.get(col) or {}
        if typ == "title":
            row[col] = "".join(t["text"]["content"] for t in p.get("title", []))
        elif typ == "select":
            row[col] = (p.get("select") or {}).get("name", "")
        elif typ == "date":
            row[col] = (p.get("date") or {}).get("start", "")
        elif typ == "url":
            row[col] = p.get("url") or ""
        else:
            row[col] = "".join(t["text"]["content"] for t in p.get("rich_text", []))
    return row


# ---- Google Sheets ----

def sheets_header() -> list[str]:
    return list(NAMES)


def sheets_validation() -> dict:
    """Column letter -> allowed values, for data validation dropdowns."""
    out = {}
    for i, (col, _, opts) in enumerate(COLUMNS):
        if opts:
            out[chr(ord("A") + i)] = {"column": col, "values": opts}
    return out


def to_sheets(row: dict) -> list[str]:
    return [cell_safe(row.get(c, "")) for c in NAMES]


def from_sheets(values: list[str]) -> dict:
    values = list(values) + [""] * (len(NAMES) - len(values))
    return {k: cell_plain(v) for k, v in zip(NAMES, values)}
