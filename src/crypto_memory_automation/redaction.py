from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Callable


@dataclass(frozen=True)
class RedactionResult:
    text: str
    count: int
    classifications: tuple[str, ...]


_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [^-]*PRIVATE KEY-----.*?-----END [^-]*PRIVATE KEY-----",
    re.IGNORECASE | re.DOTALL,
)
_AUTHORIZATION_RE = re.compile(
    r"(?im)\b(authorization\s*:\s*)(?:bearer\s+)?([^\s]+)"
)
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|"
    r"password|passwd)\b(\s*[:=]\s*)([^\s,;]+)"
)
_TOKEN_LITERAL_RE = re.compile(
    r"(?i)\b(?:sk-[a-z0-9_-]{8,}|ghp_[a-z0-9]{8,}|"
    r"github_pat_[a-z0-9_]{8,}|xox[baprs]-[a-z0-9-]{8,})\b"
)
_POSIX_PRIVATE_PATH_RE = re.compile(
    r"(?<![\w])/(?:home|Users)/[^/\s]+(?:/[^\s]*)?"
)
_WINDOWS_PRIVATE_PATH_RE = re.compile(
    r"(?i)(?<![\w])[a-z]:\\Users\\[^\\\s]+(?:\\[^\s]*)?"
)


def _replace(
    text: str,
    pattern: re.Pattern[str],
    replacement: str | Callable[[re.Match[str]], str],
) -> tuple[str, int]:
    return pattern.subn(replacement, text)


def redact_text(text: str) -> RedactionResult:
    current = text
    counts: dict[str, int] = {}

    current, count = _replace(
        current, _PRIVATE_KEY_RE, "<redacted-private-key-material>"
    )
    if count:
        counts["private_key_material"] = count

    def replace_authorization(match: re.Match[str]) -> str:
        return f"{match.group(1)}<redacted-authorization>"

    current, count = _replace(current, _AUTHORIZATION_RE, replace_authorization)
    if count:
        counts["authorization"] = count

    def replace_assignment(match: re.Match[str]) -> str:
        return f"{match.group(1)}{match.group(2)}<redacted-secret>"

    current, count = _replace(current, _ASSIGNMENT_RE, replace_assignment)
    if count:
        counts["secret_assignment"] = count

    current, count = _replace(
        current, _TOKEN_LITERAL_RE, "<redacted-token>"
    )
    if count:
        counts["token_literal"] = count

    current, count = _replace(
        current, _POSIX_PRIVATE_PATH_RE, "<redacted-private-path>"
    )
    if count:
        counts["private_path"] = counts.get("private_path", 0) + count

    current, count = _replace(
        current, _WINDOWS_PRIVATE_PATH_RE, "<redacted-private-path>"
    )
    if count:
        counts["private_path"] = counts.get("private_path", 0) + count

    return RedactionResult(
        text=current,
        count=sum(counts.values()),
        classifications=tuple(sorted(counts)),
    )


def bounded_sanitized_excerpt(text: str, limit: int = 2000) -> RedactionResult:
    result = redact_text(text)
    compact = result.text.replace("\x00", "<nul>")
    if len(compact) > limit:
        compact = compact[:limit] + "\n<truncated>"
    return RedactionResult(
        text=compact,
        count=result.count,
        classifications=result.classifications,
    )
