from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable

from .contracts import ScopeContract
from .git_changes import GitChange, GitSnapshot


class ScopePatternError(ValueError):
    """A path or allowlist pattern is unsafe or unsupported."""


@dataclass(frozen=True)
class ScopeViolation:
    path: str
    reason_code: str


@dataclass(frozen=True)
class ScopeEvaluation:
    allowed: bool
    changed_file_count: int
    max_changed_files: int
    violations: tuple[ScopeViolation, ...]


_DRIVE_RE = re.compile(r"^[A-Za-z]:")


def normalize_repo_path(value: str, *, pattern: bool = False) -> str:
    if not isinstance(value, str) or not value:
        raise ScopePatternError("path must be a non-empty string")
    normalized = value.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    normalized = re.sub(r"/+", "/", normalized)

    if (
        not normalized
        or normalized.startswith("/")
        or _DRIVE_RE.match(normalized)
        or "\x00" in normalized
    ):
        raise ScopePatternError("absolute or invalid repository path")
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ScopePatternError("repository path traversal is not allowed")
    if pattern and any(part == "**" and index != len(parts) - 1
                       for index, part in enumerate(parts)):
        # Embedded ** is supported below; this branch intentionally does not
        # reject it. It exists only to keep path validation explicit.
        pass
    return normalized


def _glob_regex(pattern: str) -> re.Pattern[str]:
    safe = normalize_repo_path(pattern, pattern=True)
    output = ["^"]
    index = 0
    while index < len(safe):
        char = safe[index]
        if char == "*":
            if index + 1 < len(safe) and safe[index + 1] == "*":
                index += 2
                if index < len(safe) and safe[index] == "/":
                    output.append("(?:.*/)?")
                    index += 1
                else:
                    output.append(".*")
                continue
            output.append("[^/]*")
        elif char == "?":
            output.append("[^/]")
        else:
            output.append(re.escape(char))
        index += 1
    output.append("$")
    return re.compile("".join(output))


def path_matches_any(path: str, patterns: Iterable[str]) -> bool:
    safe_path = normalize_repo_path(path)
    return any(_glob_regex(pattern).fullmatch(safe_path) for pattern in patterns)


def evaluate_scope(
    snapshot: GitSnapshot,
    contract: ScopeContract,
) -> ScopeEvaluation:
    violations: list[ScopeViolation] = []
    changed_count = len(snapshot.changes) + len(snapshot.untracked_files)

    if changed_count > contract.max_changed_files:
        violations.append(
            ScopeViolation(
                path="<change-set>",
                reason_code="max_changed_files_exceeded",
            )
        )

    for change in snapshot.changes:
        for path in change.touched_paths:
            try:
                allowed = path_matches_any(path, contract.allowed_paths)
            except ScopePatternError as exc:
                raise ScopePatternError("invalid changed path or allowlist") from exc
            if not allowed:
                violations.append(
                    ScopeViolation(
                        path=normalize_repo_path(path),
                        reason_code="path_outside_allowlist",
                    )
                )

    if snapshot.untracked_files and contract.fail_on_untracked_files:
        for path in snapshot.untracked_files:
            violations.append(
                ScopeViolation(
                    path=normalize_repo_path(path),
                    reason_code="untracked_file_forbidden",
                )
            )
    elif snapshot.untracked_files:
        for path in snapshot.untracked_files:
            if not path_matches_any(path, contract.allowed_paths):
                violations.append(
                    ScopeViolation(
                        path=normalize_repo_path(path),
                        reason_code="untracked_path_outside_allowlist",
                    )
                )

    unique = tuple(
        sorted(
            set(violations),
            key=lambda item: (item.path, item.reason_code),
        )
    )
    return ScopeEvaluation(
        allowed=not unique,
        changed_file_count=changed_count,
        max_changed_files=contract.max_changed_files,
        violations=unique,
    )
