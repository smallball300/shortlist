#!/usr/bin/env python3
"""Fail if the repo contains personal data.

Always checks for phone numbers and real-looking email addresses. With
--denylist FILE (kept OUTSIDE the repo), also checks for each listed term,
case-sensitive and whole-word: a maintainer's name, employers, contacts.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PHONE = re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
OK_EMAIL_DOMAINS = {"example.com", "example.org", "anthropic.com"}


def files():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split()
    return [ROOT / f for f in out if (ROOT / f).is_file()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--denylist")
    a = ap.parse_args()
    terms = []
    if a.denylist:
        terms = [t.strip() for t in Path(a.denylist).read_text().splitlines() if t.strip() and not t.startswith("#")]
    bad = []
    for f in files():
        if f.name == "leakcheck.py":
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = f.relative_to(ROOT)
        for i, line in enumerate(text.splitlines(), 1):
            if PHONE.search(line):
                bad.append(f"{rel}:{i}: phone number")
            for m in EMAIL.finditer(line):
                if m.group(1).lower() not in OK_EMAIL_DOMAINS:
                    bad.append(f"{rel}:{i}: email address")
            for t in terms:
                if re.search(rf"(?<![A-Za-z0-9]){re.escape(t)}(?![A-Za-z0-9])", line):
                    bad.append(f"{rel}:{i}: denylisted term")
    for b in bad:
        print(b)
    print(f"{len(bad)} problems in {len(files())} files")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
