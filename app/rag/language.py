"""Language detection for English, Hindi, and Hinglish queries."""

from __future__ import annotations

import re

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
LATIN_TOKEN = re.compile(r"[A-Za-z]+")
HINGLISH_MARKERS = frozenset(
    {
        "kya",
        "hai",
        "hain",
        "mera",
        "meri",
        "mere",
        "batao",
        "dikhao",
        "kitna",
        "kitne",
        "kaise",
        "nahi",
        "nahin",
        "mujhe",
        "apna",
        "apni",
        "kripya",
        "bataiye",
        "chahiye",
        "wala",
        "wali",
        "ka",
        "ki",
        "ke",
        "mein",
        "hun",
        "hoon",
        "karo",
        "bata",
    }
)


def detect_language(text: str) -> str:
    """Return en, hi, or hinglish for a user query."""
    if DEVANAGARI.search(text):
        return "hi"
    tokens = {token.lower() for token in LATIN_TOKEN.findall(text)}
    if tokens & HINGLISH_MARKERS:
        return "hinglish"
    return "en"
