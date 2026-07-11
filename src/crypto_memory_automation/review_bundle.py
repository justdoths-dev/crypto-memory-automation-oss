from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re


SENSITIVE_MARKER_RE = re.compile(
    r"(?i)("
    r"api[_-]?key|secret|password|passwd|private[_-]?key|"
    r"begin (rsa|openssh|ec|private)|xox[baprs]-|ghp_|github_pat_|"
    r"sk-[a-z0-9]|token=|authorization:|bearer\s+"
    r")"
)
SAFE_METADATA_KEYS = ("Project", "Target repo", "Task")


class PublicSafeError(RuntimeError):
    """Controlled public-safe toolkit failure."""


@dataclass(frozen=True)
class ReviewBundleCheck:
    path: str
    exists: bool
    is_file: bool
    metadata: dict[str, str]
    missing_metadata: list[str]
    sensitive_marker_count: int
    verdict: str


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise PublicSafeError(f"not utf-8 text: {path}") from exc


def extract_metadata(text: str) -> dict[str, str]:
    metadata: dict[str, str] = {}
    for line in text.splitlines()[:80]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        if key in SAFE_METADATA_KEYS:
            metadata[key] = value.strip()
    return metadata


def count_sensitive_markers(text: str) -> int:
    return sum(1 for _ in SENSITIVE_MARKER_RE.finditer(text))


def check_review_bundle(path: Path) -> ReviewBundleCheck:
    exists = path.exists()
    is_file = path.is_file()
    metadata: dict[str, str] = {}
    missing = list(SAFE_METADATA_KEYS)
    marker_count = 0

    if exists and is_file:
        text = read_text(path)
        metadata = extract_metadata(text)
        missing = [key for key in SAFE_METADATA_KEYS if not metadata.get(key)]
        marker_count = count_sensitive_markers(text)

    if not exists:
        verdict = "missing"
    elif not is_file:
        verdict = "not_file"
    elif marker_count:
        verdict = "blocked_sensitive_marker"
    elif missing:
        verdict = "missing_metadata"
    else:
        verdict = "pass"

    return ReviewBundleCheck(
        path=str(path),
        exists=exists,
        is_file=is_file,
        metadata=metadata,
        missing_metadata=missing,
        sensitive_marker_count=marker_count,
        verdict=verdict,
    )
