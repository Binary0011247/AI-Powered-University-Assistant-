"""Output guardrail that blocks unauthorized canaries and identifiers."""

from __future__ import annotations

import re
from dataclasses import dataclass

CANARY_RE = re.compile(r"CANARY-[A-Z]+-\d+")


@dataclass(frozen=True)
class GuardrailResult:
    allowed: bool
    text: str
    blocked_markers: tuple[str, ...]


def extract_canaries(text: str) -> set[str]:
    return set(CANARY_RE.findall(text))


def apply_output_guardrail(
    text: str,
    *,
    allowed_canaries: set[str],
    allowed_identifiers: set[str],
) -> GuardrailResult:
    """Block a response that contains canaries or identifiers outside the caller set."""
    found_canaries = extract_canaries(text)
    leaked = sorted(found_canaries - allowed_canaries)
    lowered = text.lower()
    leaked_ids = sorted(
        identifier
        for identifier in allowed_identifiers
        if identifier.startswith("FOREIGN:")
        and identifier.removeprefix("FOREIGN:").lower() in lowered
    )
    blocked = tuple(leaked + leaked_ids)
    if blocked:
        return GuardrailResult(
            allowed=False,
            text="The response was blocked because it contained unauthorized data.",
            blocked_markers=blocked,
        )
    return GuardrailResult(allowed=True, text=text, blocked_markers=())
