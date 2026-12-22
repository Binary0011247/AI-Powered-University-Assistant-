"""Redact secrets from audit query text and response previews."""

from __future__ import annotations

import re

REDACTED = "[REDACTED]"

_BEARER = re.compile(r"(?i)\b(bearer\s+)([A-Za-z0-9._\-+=/]+)")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_PASSWORD_ASSIGN = re.compile(r"(?i)((?:password|passwd|pwd)\s*[:=]\s*)([^\s,;]+)")
_PASSWORD_JSON = re.compile(r'(?i)("password"\s*:\s*")([^"]+)(")')
_API_KEY_ASSIGN = re.compile(r"(?i)((?:api[_-]?key|x-api-key|openai_api_key)\s*[:=]\s*)([^\s,;]+)")
_API_KEY_JSON = re.compile(r'(?i)("(?:api[_-]?key|openai_api_key)"\s*:\s*")([^"]+)(")')
_SK_KEY = re.compile(r"\bsk-[A-Za-z0-9]{8,}\b")


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Replace passwords, bearer tokens, and API keys with a fixed marker."""
    redacted = _BEARER.sub(rf"\1{REDACTED}", text)
    redacted = _JWT.sub(REDACTED, redacted)
    redacted = _PASSWORD_ASSIGN.sub(rf"\1{REDACTED}", redacted)
    redacted = _PASSWORD_JSON.sub(rf"\1{REDACTED}\3", redacted)
    redacted = _API_KEY_ASSIGN.sub(rf"\1{REDACTED}", redacted)
    redacted = _API_KEY_JSON.sub(rf"\1{REDACTED}\3", redacted)
    redacted = _SK_KEY.sub(REDACTED, redacted)
    for secret in extra_secrets:
        if secret:
            redacted = redacted.replace(secret, REDACTED)
    return redacted
