"""Backward-compatible public entrypoint.

The implementation is split into focused modules. Existing imports from
``crypto_memory_automation.core`` remain supported.
"""

from .cli import main
from .review_bundle import (
    PublicSafeError,
    ReviewBundleCheck,
    check_review_bundle,
    count_sensitive_markers,
    extract_metadata,
    read_text,
)
from .task_prompt import render_task_prompt
from .workload import LIFECYCLE_FOLDERS, WorkloadReport, workload_report

__all__ = [
    "LIFECYCLE_FOLDERS",
    "PublicSafeError",
    "ReviewBundleCheck",
    "WorkloadReport",
    "check_review_bundle",
    "count_sensitive_markers",
    "extract_metadata",
    "main",
    "read_text",
    "render_task_prompt",
    "workload_report",
]


if __name__ == "__main__":
    raise SystemExit(main())
