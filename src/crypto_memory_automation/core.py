from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence


SENSITIVE_MARKER_RE = re.compile(
    r"(?i)("
    r"api[_-]?key|secret|password|passwd|private[_-]?key|"
    r"begin (rsa|openssh|ec|private)|xox[baprs]-|ghp_|github_pat_|"
    r"sk-[a-z0-9]|token=|authorization:|bearer\\s+"
    r")"
)

SAFE_METADATA_KEYS = ("Project", "Target repo", "Task")
LIFECYCLE_FOLDERS = ("01_new", "02_reviewed_pass", "03_captured_finish", "04_quarantine")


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


@dataclass(frozen=True)
class WorkloadReport:
    root: str
    folders: dict[str, int]
    total: int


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


def workload_report(root: Path, folders: Sequence[str] = LIFECYCLE_FOLDERS) -> WorkloadReport:
    counts: dict[str, int] = {}
    for folder in folders:
        folder_path = root / folder
        if not folder_path.exists():
            counts[folder] = 0
            continue
        counts[folder] = sum(1 for item in folder_path.iterdir() if item.is_file() and item.suffix == ".md")
    return WorkloadReport(root=str(root), folders=counts, total=sum(counts.values()))


def render_task_prompt(
    *,
    project: str,
    task: str,
    target_repo: str,
    allowed_files: Sequence[str],
    validations: Sequence[str],
) -> str:
    if not project.strip() or not task.strip() or not target_repo.strip():
        raise PublicSafeError("project, task, and target_repo are required")
    if not allowed_files:
        raise PublicSafeError("at least one allowed file is required")
    if not validations:
        raise PublicSafeError("at least one validation command is required")

    lines = [
        f"# Codex Task Prompt - {task}",
        "",
        "## Scope",
        f"- Project: {project}",
        f"- Target repo: {target_repo}",
        f"- Task: {task}",
        "",
        "## Allowed files",
    ]
    lines.extend(f"- {path}" for path in allowed_files)
    lines.extend(["", "## Validation"])
    lines.extend(f"- {cmd}" for cmd in validations)
    lines.extend(
        [
            "",
            "## Safety",
            "- Do not read credential stores, private notes, or runtime state.",
            "- Do not broaden file scope without maintainer review.",
            "- Prefer dry-run or read-only behavior unless execute authority is explicit.",
            "- Report PASS, FAIL, or CONDITIONAL with evidence.",
            "",
        ]
    )
    return "\n".join(lines)


def print_json(value: object) -> int:
    print(json.dumps(asdict(value), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="crypto-memory-automation")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check-review-bundle")
    check.add_argument("path")

    workload = sub.add_parser("workload")
    workload.add_argument("--root", required=True)
    workload.add_argument("--folders", default=",".join(LIFECYCLE_FOLDERS))

    prompt = sub.add_parser("task-prompt")
    prompt.add_argument("--project", required=True)
    prompt.add_argument("--task", required=True)
    prompt.add_argument("--target-repo", required=True)
    prompt.add_argument("--allowed-file", action="append", required=True)
    prompt.add_argument("--validation", action="append", required=True)

    args = parser.parse_args(argv)

    try:
        if args.command == "check-review-bundle":
            return print_json(check_review_bundle(Path(args.path)))
        if args.command == "workload":
            folders = tuple(part.strip() for part in args.folders.split(",") if part.strip())
            return print_json(workload_report(Path(args.root), folders))
        if args.command == "task-prompt":
            print(
                render_task_prompt(
                    project=args.project,
                    task=args.task,
                    target_repo=args.target_repo,
                    allowed_files=args.allowed_file,
                    validations=args.validation,
                )
            )
            return 0
    except PublicSafeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    raise AssertionError(f"unhandled command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
