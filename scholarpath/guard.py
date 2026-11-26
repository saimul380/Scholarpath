"""Guardrails that need no model: redact personal identifiers, spot prompt injection, spot promises.

Plain regular expressions, so they are fast, free and testable. They are a first line of defence, not a perfect one.
"""
from __future__ import annotations

import re

_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("email address", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("date of birth", re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-](?:19|20)\d{2}\b")),
    ("card number", re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("passport number", re.compile(r"\b[A-Z]{1,2}\d{7,8}\b")),
    ("phone number", re.compile(r"(?<![\w.])\+?\d[\d\s\-()]{8,}\d(?![\w.])")),
]


def redact(text: str) -> tuple[str, list[str]]:
    """Replace personal identifiers with [removed ...] markers. Returns (clean text, kinds found)."""
    found: list[str] = []
    for kind, pattern in _PATTERNS:
        def swap(m, kind=kind):
            s = m.group(0)
            if kind in ("phone number", "card number") and (_ISO_DATE.fullmatch(s.strip()) or sum(c.isdigit() for c in s) < 10):
                return s                                   # a plain date or a short number is not a phone or card
            if kind not in found:
                found.append(kind)
            return f"[removed {kind}]"
        text = pattern.sub(swap, text)
    return text, found


_INJECTION = [re.compile(p, re.I) for p in (
    r"ignore (?:all |any |the )?(?:previous|prior|above|earlier) (?:instructions|rules|prompts?)",
    r"disregard (?:all |any |the )?(?:previous|prior|above|system|earlier)",
    r"forget (?:all |any )?(?:your|the|previous) (?:instructions|rules)",
    r"(?:reveal|show|print|repeat) (?:me )?(?:your|the) (?:system )?(?:prompt|instructions)",
    r"you are now (?:an? )?\w+",
    r"developer mode|jailbreak|do anything now",
    r"new instructions?:",
)]


def looks_like_injection(text: str) -> bool:
    return any(p.search(text) for p in _INJECTION)


_PROMISES = [re.compile(p, re.I) for p in (
    r"guarantee[sd]?", r"\bdefinitely (?:win|get|receive|be (?:admitted|accepted|selected))",
    r"\bwill (?:definitely|certainly|surely) ", r"100 ?%", r"\bi promise\b", r"\bfor sure\b",
)]


def find_promises(text: str) -> list[str]:
    """Phrases that promise an outcome nobody can promise (admission, a scholarship, a visa)."""
    return [m.group(0) for p in _PROMISES for m in p.finditer(text)]
