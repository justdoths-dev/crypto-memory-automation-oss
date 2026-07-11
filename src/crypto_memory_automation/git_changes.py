from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess

from .validation_runner import minimal_environment


class GitInspectionError(RuntimeError):
    """Git state cannot be inspected safely."""


@dataclass(frozen=True)
class GitChange:
    status: str
    path: str
    old_path: str | None = None

    @property
    def touched_paths(self) -> tuple[str, ...]:
        if self.old_path is None:
            return (self.path,)
        return (self.old_path, self.path)


@dataclass(frozen=True)
class GitSnapshot:
    repository: Path
    base_ref: str
    head_ref: str
    base_sha: str
    head_sha: str
    changes: tuple[GitChange, ...]
    untracked_files: tuple[str, ...]


def _git_bytes(repository: Path, argv: list[str], timeout: int = 30) -> bytes:
    try:
        result = subprocess.run(
            ["git", *argv],
            cwd=repository,
            env=minimal_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitInspectionError("git inspection failed") from exc
    if result.returncode != 0:
        raise GitInspectionError("git command failed")
    return result.stdout


def _git_text(repository: Path, argv: list[str], timeout: int = 30) -> str:
    return _git_bytes(repository, argv, timeout).decode(
        "utf-8", errors="replace"
    ).strip()


def _resolve_ref(repository: Path, ref: str, label: str) -> str:
    if not ref or "\x00" in ref:
        raise GitInspectionError(f"{label} ref is invalid")
    try:
        return _git_text(
            repository,
            ["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
        )
    except GitInspectionError as exc:
        raise GitInspectionError(f"{label} ref is invalid") from exc


def _parse_name_status(raw: bytes) -> tuple[GitChange, ...]:
    tokens = raw.split(b"\x00")
    if tokens and tokens[-1] == b"":
        tokens.pop()

    changes: list[GitChange] = []
    index = 0
    try:
        while index < len(tokens):
            status = tokens[index].decode("ascii", errors="strict")
            index += 1
            code = status[:1]
            if code in {"R", "C"}:
                old_path = tokens[index].decode("utf-8", errors="strict")
                new_path = tokens[index + 1].decode("utf-8", errors="strict")
                index += 2
                changes.append(
                    GitChange(status=status, path=new_path, old_path=old_path)
                )
            else:
                path = tokens[index].decode("utf-8", errors="strict")
                index += 1
                changes.append(GitChange(status=status, path=path))
    except (IndexError, UnicodeDecodeError) as exc:
        raise GitInspectionError("git changed-file output was malformed") from exc

    return tuple(
        sorted(
            changes,
            key=lambda item: (item.path, item.old_path or "", item.status),
        )
    )


def snapshot_changes(
    repository: Path,
    *,
    base_ref: str,
    head_ref: str,
) -> GitSnapshot:
    repository = repository.resolve()
    if not repository.is_dir():
        raise GitInspectionError("repository path is not a directory")

    try:
        top_level = Path(
            _git_text(repository, ["rev-parse", "--show-toplevel"])
        ).resolve()
    except GitInspectionError as exc:
        raise GitInspectionError("not a git repository") from exc
    if top_level != repository:
        raise GitInspectionError("repository must be the git top level")

    base_sha = _resolve_ref(repository, base_ref, "base")
    head_sha = _resolve_ref(repository, head_ref, "head")
    raw_changes = _git_bytes(
        repository,
        [
            "diff",
            "--name-status",
            "-z",
            "--find-renames",
            base_sha,
            head_sha,
            "--",
        ],
    )
    changes = _parse_name_status(raw_changes)

    raw_untracked = _git_bytes(
        repository,
        ["ls-files", "--others", "--exclude-standard", "-z"],
    )
    untracked = tuple(
        sorted(
            entry.decode("utf-8", errors="strict")
            for entry in raw_untracked.split(b"\x00")
            if entry
        )
    )

    return GitSnapshot(
        repository=repository,
        base_ref=base_ref,
        head_ref=head_ref,
        base_sha=base_sha,
        head_sha=head_sha,
        changes=changes,
        untracked_files=untracked,
    )
