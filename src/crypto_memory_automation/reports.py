from __future__ import annotations

from dataclasses import asdict, dataclass, replace
import hashlib
import html
import json
from pathlib import Path
from typing import Any

from .git_changes import GitSnapshot
from .scope_guard import ScopeEvaluation
from .validation_runner import ValidationResult


@dataclass(frozen=True)
class MaintainerReport:
    schema_version: str
    verdict: str
    mode: str
    exit_code: int
    reason_codes: tuple[str, ...]
    contract_path: str
    contract_sha256: str
    base_ref: str
    head_ref: str
    base_sha: str
    head_sha: str
    changed_files: tuple[dict[str, str | None], ...]
    untracked_files: tuple[str, ...]
    scope: dict[str, Any]
    validations: tuple[ValidationResult, ...]
    deterministic_digest: str


def _payload(report: MaintainerReport, *, include_digest: bool) -> dict[str, Any]:
    payload = asdict(report)
    if not include_digest:
        payload.pop("deterministic_digest", None)
    return payload


def finalize_report(report: MaintainerReport) -> MaintainerReport:
    canonical = json.dumps(
        _payload(report, include_digest=False),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return replace(report, deterministic_digest=digest)


def safe_contract_path(contract_path: Path, repository: Path) -> str:
    try:
        return contract_path.resolve().relative_to(repository.resolve()).as_posix()
    except ValueError:
        return contract_path.name


def snapshot_payload(snapshot: GitSnapshot) -> tuple[dict[str, str | None], ...]:
    return tuple(
        {
            "status": change.status,
            "path": change.path,
            "old_path": change.old_path,
        }
        for change in snapshot.changes
    )


def scope_payload(scope: ScopeEvaluation) -> dict[str, Any]:
    return {
        "allowed": scope.allowed,
        "changed_file_count": scope.changed_file_count,
        "max_changed_files": scope.max_changed_files,
        "violations": [asdict(item) for item in scope.violations],
    }


def render_json(report: MaintainerReport) -> str:
    return json.dumps(
        _payload(report, include_digest=True),
        indent=2,
        sort_keys=True,
        ensure_ascii=True,
    ) + "\n"


def _md(value: object) -> str:
    return html.escape(str(value), quote=False).replace("|", "\\|")




def _code_excerpt(value: str) -> str:
    return value.replace("```", "``\u200b`")

def render_markdown(report: MaintainerReport) -> str:
    lines = [
        "# Maintainer Contract Guard",
        "",
        f"- Verdict: **{_md(report.verdict.upper())}**",
        f"- Mode: `{_md(report.mode)}`",
        f"- Exit code: `{report.exit_code}`",
        f"- Contract: `{_md(report.contract_path)}`",
        f"- Base: `{_md(report.base_ref)}` → `{_md(report.base_sha)}`",
        f"- Head: `{_md(report.head_ref)}` → `{_md(report.head_sha)}`",
        f"- Deterministic digest: `{report.deterministic_digest}`",
        "",
        "## Reasons",
        "",
    ]
    if report.reason_codes:
        lines.extend(f"- `{_md(code)}`" for code in report.reason_codes)
    else:
        lines.append("- `none`")

    lines.extend(["", "## Changed files", ""])
    if report.changed_files:
        lines.extend(
            "- `{status}` `{old}{path}`".format(
                status=_md(item["status"]),
                old=(
                    f"{_md(item['old_path'])} → "
                    if item["old_path"] is not None
                    else ""
                ),
                path=_md(item["path"]),
            )
            for item in report.changed_files
        )
    else:
        lines.append("- none")

    lines.extend(["", "## Scope", ""])
    lines.append(f"- Allowed: `{str(report.scope['allowed']).lower()}`")
    lines.append(
        f"- Changed files: `{report.scope['changed_file_count']}` / "
        f"`{report.scope['max_changed_files']}`"
    )
    violations = report.scope.get("violations", [])
    if violations:
        for item in violations:
            lines.append(
                f"- `{_md(item['reason_code'])}`: `{_md(item['path'])}`"
            )
    else:
        lines.append("- Violations: none")

    lines.extend(["", "## Validations", ""])
    for result in report.validations:
        lines.extend(
            [
                f"### {_md(result.name)}",
                "",
                f"- Status: `{_md(result.status)}`",
                f"- Reason: `{_md(result.reason_code)}`",
                f"- Exit code: `{_md(result.exit_code)}`",
                f"- Timeout seconds: `{result.timeout_seconds:g}`",
                f"- Redactions: `{result.redaction_count}`",
            ]
        )
        if result.stdout_excerpt:
            lines.extend(
                ["", "Stdout excerpt:", "", "```text", _code_excerpt(result.stdout_excerpt), "```"]
            )
        if result.stderr_excerpt:
            lines.extend(
                ["", "Stderr excerpt:", "", "```text", _code_excerpt(result.stderr_excerpt), "```"]
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def write_github_summary(report: MaintainerReport, path: Path) -> None:
    rendered = render_markdown(report)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(rendered)
