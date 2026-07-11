from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


LIFECYCLE_FOLDERS = (
    "01_new",
    "02_reviewed_pass",
    "03_captured_finish",
    "04_quarantine",
)


@dataclass(frozen=True)
class WorkloadReport:
    root: str
    folders: dict[str, int]
    total: int


def workload_report(
    root: Path,
    folders: Sequence[str] = LIFECYCLE_FOLDERS,
) -> WorkloadReport:
    counts: dict[str, int] = {}
    for folder in folders:
        folder_path = root / folder
        if not folder_path.exists():
            counts[folder] = 0
            continue
        counts[folder] = sum(
            1
            for item in folder_path.iterdir()
            if item.is_file() and item.suffix == ".md"
        )
    return WorkloadReport(
        root=str(root),
        folders=counts,
        total=sum(counts.values()),
    )
