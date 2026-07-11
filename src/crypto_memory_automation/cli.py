from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Sequence

from .contracts import ContractError, load_contract
from .git_changes import GitInspectionError, snapshot_changes
from .redaction import redact_text
from .reports import (
    MaintainerReport,
    finalize_report,
    render_json,
    render_markdown,
    safe_contract_path,
    scope_payload,
    snapshot_payload,
    write_github_summary,
)
from .review_bundle import PublicSafeError, check_review_bundle
from .scope_guard import ScopePatternError, evaluate_scope
from .task_prompt import render_task_prompt
from .validation_runner import planned_validation, run_validation
from .workload import LIFECYCLE_FOLDERS, workload_report


def _print_json_dataclass(value: object) -> int:
    print(json.dumps(asdict(value), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


def _contract_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _controlled_error_report(
    *,
    repository: Path,
    contract_path: Path,
    base_ref: str,
    head_ref: str,
    reason_code: str,
) -> MaintainerReport:
    report = MaintainerReport(
        schema_version="maintainer_contract_guard.v1",
        verdict="fail",
        mode="plan",
        exit_code=2,
        reason_codes=(reason_code,),
        contract_path=safe_contract_path(contract_path, repository),
        contract_sha256="not_available",
        base_ref=base_ref,
        head_ref=head_ref,
        base_sha="not_available",
        head_sha="not_available",
        changed_files=(),
        untracked_files=(),
        scope={
            "allowed": False,
            "changed_file_count": 0,
            "max_changed_files": 0,
            "violations": [
                {"path": "<input>", "reason_code": reason_code}
            ],
        },
        validations=(),
        deterministic_digest="",
    )
    return finalize_report(report)


def run_maintainer_check(
    *,
    repository: Path,
    contract_path: Path,
    base_ref: str,
    head_ref: str,
    execute_validations: bool,
) -> MaintainerReport:
    repository = repository.resolve()
    if not contract_path.is_absolute():
        contract_path = repository / contract_path

    try:
        contract = load_contract(contract_path)
    except ContractError:
        return _controlled_error_report(
            repository=repository,
            contract_path=contract_path,
            base_ref=base_ref,
            head_ref=head_ref,
            reason_code="contract_invalid",
        )

    try:
        snapshot = snapshot_changes(
            repository,
            base_ref=base_ref,
            head_ref=head_ref,
        )
    except GitInspectionError as exc:
        reason = str(exc)
        if "base ref" in reason:
            code = "base_ref_invalid"
        elif "head ref" in reason:
            code = "head_ref_invalid"
        elif "not a git repository" in reason:
            code = "not_a_git_repository"
        else:
            code = "git_inspection_failed"
        return _controlled_error_report(
            repository=repository,
            contract_path=contract_path,
            base_ref=base_ref,
            head_ref=head_ref,
            reason_code=code,
        )

    try:
        scope = evaluate_scope(snapshot, contract.scope)
    except ScopePatternError:
        return _controlled_error_report(
            repository=repository,
            contract_path=contract_path,
            base_ref=base_ref,
            head_ref=head_ref,
            reason_code="scope_pattern_invalid",
        )

    if not scope.allowed:
        reason_codes = tuple(
            sorted({item.reason_code for item in scope.violations})
        )
        validations = tuple(planned_validation(item) for item in contract.validations)
        exit_code = 2
        verdict = "fail"
        mode = "plan"
    elif execute_validations:
        validations = tuple(
            run_validation(
                item,
                repository=repository,
                use_minimal_environment=contract.execution.minimal_environment,
            )
            for item in contract.validations
        )
        failures = [
            item for item in validations if item.status != "passed"
        ]
        verdict = "fail" if failures else "pass"
        exit_code = 3 if failures else 0
        reason_codes = tuple(
            sorted({item.reason_code for item in failures})
        )
        mode = "execute-validations"
    else:
        validations = tuple(planned_validation(item) for item in contract.validations)
        verdict = "pass"
        exit_code = 0
        reason_codes = ("scope_guard_passed",)
        mode = "plan"

    report = MaintainerReport(
        schema_version="maintainer_contract_guard.v1",
        verdict=verdict,
        mode=mode,
        exit_code=exit_code,
        reason_codes=reason_codes,
        contract_path=safe_contract_path(contract_path, repository),
        contract_sha256=_contract_digest(contract_path),
        base_ref=base_ref,
        head_ref=head_ref,
        base_sha=snapshot.base_sha,
        head_sha=snapshot.head_sha,
        changed_files=snapshot_payload(snapshot),
        untracked_files=snapshot.untracked_files,
        scope=scope_payload(scope),
        validations=validations,
        deterministic_digest="",
    )
    return finalize_report(report)


def _emit_report(report: MaintainerReport, format_name: str) -> None:
    if format_name == "json":
        sys.stdout.write(render_json(report))
        return
    rendered = render_markdown(report)
    sys.stdout.write(rendered)
    if format_name == "github":
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            write_github_summary(report, Path(summary))


def build_parser() -> argparse.ArgumentParser:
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

    maintainer = sub.add_parser("maintainer-check")
    maintainer.add_argument("--repo", default=".")
    maintainer.add_argument("--contract", required=True)
    maintainer.add_argument("--base-ref", required=True)
    maintainer.add_argument("--head-ref", required=True)
    maintainer.add_argument("--execute-validations", action="store_true")
    maintainer.add_argument(
        "--format",
        choices=("json", "markdown", "github"),
        default="json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "check-review-bundle":
            return _print_json_dataclass(check_review_bundle(Path(args.path)))
        if args.command == "workload":
            folders = tuple(
                part.strip()
                for part in args.folders.split(",")
                if part.strip()
            )
            return _print_json_dataclass(
                workload_report(Path(args.root), folders)
            )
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
        if args.command == "maintainer-check":
            report = run_maintainer_check(
                repository=Path(args.repo),
                contract_path=Path(args.contract),
                base_ref=args.base_ref,
                head_ref=args.head_ref,
                execute_validations=args.execute_validations,
            )
            _emit_report(report, args.format)
            return report.exit_code
    except PublicSafeError as exc:
        safe = redact_text(str(exc)).text
        print(f"error: {safe}", file=sys.stderr)
        return 2

    raise AssertionError(f"unhandled command: {args.command}")
