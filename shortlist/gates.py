"""Quality gates. Every rule here comes from a real correction in the pilot.

check() returns findings. A finding with hard=True blocks the output: the
skill must fix the draft and re-run the gate before the user sees it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict

from . import config
from .facts import Facts

# Words a careful writer almost never uses; they read as machine-written.
BANNED_WORDS = [
    "delve", "leverage", "leveraged", "leveraging", "robust", "seamless", "seamlessly",
    "pivotal", "tapestry", "testament", "showcase", "showcasing", "spearhead",
    "spearheaded", "synergy", "synergies", "game-changer", "game-changing",
    "cutting-edge", "passionate", "utilize", "utilized", "meticulous", "holistic",
    "landscape", "realm", "embark", "unwavering", "thrilled", "excited to apply",
]
BANNED_PHRASES = [
    "i hope this email finds you", "i hope this finds you", "i am writing to express",
    "i'm writing to express", "i would be a great fit", "i believe i would be",
    "please do not hesitate", "let me know if you have any questions",
    "at the end of the day", "in today's", "it's worth noting",
]
# Never let output admit how it was made.
SELF_MENTION = [
    r"\bshortlist plugin\b", r"\bai[- ]generated\b", r"\bgenerated (by|with) ai\b",
    r"\bwritten (by|with) (an )?ai\b", r"\bas an ai\b", r"\bmy ai (assistant|agent)\b",
]
# Capitalised words that are never a claim.
COMMON = set(
    """I I'm I'd I've I'll A An The And But Or If So We You He She They It This That These Those My Our Your
    Hi Hello Dear Thanks Thank Best Regards Cheers Monday Tuesday Wednesday Thursday Friday Saturday Sunday
    January February March April May June July August September October November December
    US USA UK EU AI ML API SaaS B2B B2C CEO CTO COO CFO CMO VP HR PM KPI KPIs OKR OKRs EHR EMR RN MD
    Q1 Q2 Q3 Q4 LinkedIn Google Email PS""".split()
)

NUM_RE = re.compile(r"(?<![\w.])\$?\d[\d,]*(?:\.\d+)?[ \t]*(?:%|percent|[kKmM]\b|x\b)?")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9&'.-]*")


@dataclass
class Finding:
    rule: str
    hard: bool
    detail: str

    def as_dict(self) -> dict:
        return asdict(self)


def _norm_num(s: str) -> str:
    s = s.lower().replace("$", "").replace(",", "").replace("percent", "%")
    s = re.sub(r"\s+", "", s)
    s = s.rstrip(".")
    if s.endswith("x"):
        s = s[:-1]
    if s.endswith("k"):
        try:
            return str(int(float(s[:-1]) * 1000))
        except ValueError:
            return s
    if s.endswith("m"):
        try:
            return str(int(float(s[:-1]) * 1_000_000))
        except ValueError:
            return s
    return s.rstrip("%")


def _numbers(text: str) -> set[str]:
    return {_norm_num(m.group()) for m in NUM_RE.finditer(text)}


def sentences(text: str) -> list[str]:
    body = " ".join(l.strip() for l in text.splitlines() if l.strip() and not _is_signoff(l))
    return [s for s in SENT_SPLIT.split(body) if s.strip()]


def _is_signoff(line: str) -> bool:
    l = line.strip().rstrip(",").lower()
    return l.startswith(("hi ", "hello ", "dear ")) or l in {"best", "thanks", "thank you", "cheers", "regards"} or l.startswith("-")


def check(text: str, kind: str, facts: Facts, job_text: str = "", profile: dict | None = None) -> list[Finding]:
    """kind is one of: resume, note, answer."""
    profile = profile or {}
    out: list[Finding] = []
    low = text.lower()
    source = facts.text + "\n" + job_text + "\n" + "\n".join(facts.terms)
    source_low = source.lower()

    # 1. Wrong or invented fact: every number and proper noun must trace to the facts or the job post.
    allowed_nums = _numbers(source)
    for m in NUM_RE.finditer(text):
        n = _norm_num(m.group())
        if n and n not in allowed_nums:
            out.append(Finding("fact.number", True, f"'{m.group().strip()}' is not in the facts file or the job post"))
    for sent in sentences(text):
        words = WORD_RE.findall(sent)
        for i, w in enumerate(words):
            w = w.rstrip(".'")
            if i == 0 or not w[:1].isupper() or w in COMMON or len(w) < 2:
                continue
            if w.lower() not in source_low:
                out.append(Finding("fact.name", True, f"'{w}' is not in the facts file, the terms list or the job post"))

    # 2. Sounds like AI.
    if re.search(r"[—–]|\s--\s", text):
        out.append(Finding("style.dash", True, "contains an em or en dash"))
    for w in BANNED_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", low):
            out.append(Finding("style.banned_word", True, f"uses '{w}'"))
    for p in BANNED_PHRASES:
        if p in low:
            out.append(Finding("style.banned_phrase", True, f"uses '{p}'"))
    for m in re.finditer(r"\(([^)]*)\)", text):
        inner = m.group(1).strip()
        if not re.fullmatch(r"[A-Z][A-Z0-9&/.-]{1,9}s?", inner):
            out.append(Finding("style.parentheses", True, f"parentheses around '{inner}'; only acronyms go in parentheses"))
    if re.search(r"\bnot (just|only|merely)\b[^.]*\bbut\b", low) or re.search(r"\b(it'?s|this is|that'?s) not\b[^.]{0,60}[,;]\s*(it'?s|this is|that'?s)\b", low):
        out.append(Finding("style.not_x_but_y", True, "uses a not-X-but-Y contrast"))
    for m in re.finditer(r"\b([\w-]+(?: [\w-]+){0,2}), ([\w-]+(?: [\w-]+){0,2}),? and ([\w-]+)\b", text):
        out.append(Finding("style.triad", False, f"list of three: '{m.group()}'"))

    # 3. Disclosed something that hurts.
    for term in profile.get("never_mention", []):
        if term and re.search(rf"\b{re.escape(term.lower())}\b", low):
            out.append(Finding("disclosure.never_mention", True, f"mentions '{term}', which is on the never-mention list"))
    for pat in SELF_MENTION:
        if re.search(pat, low):
            out.append(Finding("disclosure.self_mention", True, "says or implies the text was written by AI"))

    # 4. Length caps.
    if kind == "note":
        n = len(sentences(text))
        cap = int(config.get(profile, "note_max_sentences"))
        if n > cap:
            out.append(Finding("length.note", True, f"{n} sentences; notes are {cap} or fewer"))
    if kind == "answer":
        n = len(WORD_RE.findall(text))
        cap = int(config.get(profile, "answer_max_words"))
        if n > cap:
            out.append(Finding("length.answer", True, f"{n} words; answers are {cap} or fewer"))

    # Dedupe identical findings.
    seen, uniq = set(), []
    for f in out:
        key = (f.rule, f.detail)
        if key not in seen:
            seen.add(key)
            uniq.append(f)
    return uniq


def passed(findings: list[Finding]) -> bool:
    return not any(f.hard for f in findings)


QUESTION_TYPES = {
    "why_us": [r"why (do you want|are you interested|us|this (role|company))", r"what (draws|excites|interests) you", r"why .* join"],
    "about_you": [r"tell us about (yourself|a time)", r"describe (a time|your experience)", r"walk us through", r"what (is|was) your"],
    "anything_else": [r"anything else", r"is there anything", r"additional (information|comments)"],
}


def classify_question(q: str) -> str:
    """Answer rules differ by type: why-us is about the company, about-you is
    about the user with one story, anything-else is one real question."""
    ql = q.lower()
    for t in ("anything_else", "why_us", "about_you"):
        if any(re.search(p, ql) for p in QUESTION_TYPES[t]):
            return t
    return "about_you"
