from __future__ import annotations

from typing import Sequence

from .review_bundle import PublicSafeError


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
    lines.extend(f"- {command}" for command in validations)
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
