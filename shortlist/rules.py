"""Shortlist's product rules for anything it writes. Users can add to these in
rules.md (see config.load_rules), never remove them.

Every rule here comes from a real correction in the pilot.
"""

from __future__ import annotations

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
    US USA UK EU AI ML API SaaS B2B B2C CEO CTO COO CFO CMO VP HR PM KPI KPIs OKR OKRs
    Q1 Q2 Q3 Q4 LinkedIn Google Email PS""".split()
)
# Domain terms (EHR, HIPAA, ICD-10 and the like) are not listed here. They come
# from the Terms section of the user's own facts.md.

# Settings beyond these product rules live in config.PROFILE_SCHEMA.
