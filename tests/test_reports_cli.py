from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from crypto_memory_automation.cli import main, run_maintainer_check
from crypto_memory_automation.reports import (
    MaintainerReport,
    finalize_report,
    render_json,
    render_markdown,
    write_github_summary,
)
from crypto_memory_automation.validation_runner import ValidationResult


CONTRACT = """
version = 1

[scope]
allowed_paths = ["src/**", "tests/**", ".cma/**"]
max_changed_files = 10
fail_on_untracked_files = false

[execution]
default_mode = "plan"
minimal_environment = true

[[validation]]
name = "pass"
argv = ["{python}", "-c", "print('pass')"]
timeout_seconds = 5
"""


class GitRepository:
    def __init__(self, root: Path):
        self.root = root
        self.run("init", "-q")
        self.run("config", "user.email", "tests@example.invalid")
        self.run("config", "user.name", "Tests")

    def run(self, *args: str) -> str:
        return subprocess.run(
            ["git", *args],
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        ).stdout.strip()

    def commit_all(self, message: str) -> str:
        self.run("add", "-A")
        self.run("commit", "-qm", message)
        return self.run("rev-parse", "HEAD")


class MaintainerCheckTests(unittest.TestCase):
    def make_repo(self, root: Path) -> tuple[GitRepository, str, str]:
        repo = GitRepository(root)
        (root / "src").mkdir()
        (root / "tests").mkdir()
        (root / ".cma").mkdir()
        (root / "src" / "module.py").write_text("x = 1\n", encoding="utf-8")
        (root / ".cma" / "maintainer.toml").write_text(
            CONTRACT.format(python=sys.executable.replace("\\", "\\\\")),
            encoding="utf-8",
        )
        base = repo.commit_all("base")
        (root / "src" / "module.py").write_text("x = 2\n", encoding="utf-8")
        head = repo.commit_all("head")
        return repo, base, head

    def test_plan_mode_passes_scope_without_running_validations(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, base, head = self.make_repo(root)
            report = run_maintainer_check(
                repository=root,
                contract_path=Path(".cma/maintainer.toml"),
                base_ref=base,
                head_ref=head,
                execute_validations=False,
            )
        self.assertEqual(report.verdict, "pass")
        self.assertEqual(report.mode, "plan")
        self.assertEqual(report.validations[0].status, "planned")

    def test_execute_validations_passes(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, base, head = self.make_repo(root)
            report = run_maintainer_check(
                repository=root,
                contract_path=Path(".cma/maintainer.toml"),
                base_ref=base,
                head_ref=head,
                execute_validations=True,
            )
        self.assertEqual(report.verdict, "pass")
        self.assertEqual(report.exit_code, 0)
        self.assertEqual(report.validations[0].status, "passed")

    def test_invalid_base_ref_returns_controlled_report(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, _, head = self.make_repo(root)
            report = run_maintainer_check(
                repository=root,
                contract_path=Path(".cma/maintainer.toml"),
                base_ref="bad-ref",
                head_ref=head,
                execute_validations=False,
            )
        self.assertEqual(report.exit_code, 2)
        self.assertIn("base_ref_invalid", report.reason_codes)

    def test_deterministic_report_for_same_inputs(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, base, head = self.make_repo(root)
            first = run_maintainer_check(
                repository=root,
                contract_path=Path(".cma/maintainer.toml"),
                base_ref=base,
                head_ref=head,
                execute_validations=False,
            )
            second = run_maintainer_check(
                repository=root,
                contract_path=Path(".cma/maintainer.toml"),
                base_ref=base,
                head_ref=head,
                execute_validations=False,
            )
        self.assertEqual(render_json(first), render_json(second))
        self.assertEqual(
            first.deterministic_digest,
            second.deterministic_digest,
        )

    def test_json_and_markdown_do_not_contain_raw_secret(self) -> None:
        report = finalize_report(
            MaintainerReport(
                schema_version="maintainer_contract_guard.v1",
                verdict="pass",
                mode="plan",
                exit_code=0,
                reason_codes=("ok",),
                contract_path=".cma/maintainer.toml",
                contract_sha256="a" * 64,
                base_ref="base",
                head_ref="head",
                base_sha="a" * 40,
                head_sha="b" * 40,
                changed_files=(),
                untracked_files=(),
                scope={
                    "allowed": True,
                    "changed_file_count": 0,
                    "max_changed_files": 1,
                    "violations": [],
                },
                validations=(),
                deterministic_digest="",
            )
        )
        self.assertNotIn("api_key", render_json(report))
        self.assertNotIn("api_key", render_markdown(report))

    def test_github_summary_escapes_html_and_pipe(self) -> None:
        report = finalize_report(
            MaintainerReport(
                schema_version="maintainer_contract_guard.v1",
                verdict="fail",
                mode="plan",
                exit_code=2,
                reason_codes=("bad|<value>",),
                contract_path=".cma/maintainer.toml",
                contract_sha256="a" * 64,
                base_ref="base",
                head_ref="head",
                base_sha="a" * 40,
                head_sha="b" * 40,
                changed_files=(),
                untracked_files=(),
                scope={
                    "allowed": False,
                    "changed_file_count": 0,
                    "max_changed_files": 1,
                    "violations": [],
                },
                validations=(),
                deterministic_digest="",
            )
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "summary.md"
            write_github_summary(report, path)
            text = path.read_text(encoding="utf-8")
        self.assertIn("bad\\|&lt;value&gt;", text)


    def test_markdown_neutralizes_code_fence_in_excerpt(self) -> None:
        validation = ValidationResult(
            name="fence",
            argv=("python",),
            timeout_seconds=1,
            status="failed",
            exit_code=1,
            reason_code="validation_nonzero_exit",
            stdout_excerpt="```injected",
            stderr_excerpt="",
            redaction_count=0,
            redaction_classifications=(),
        )
        report = finalize_report(
            MaintainerReport(
                schema_version="maintainer_contract_guard.v1",
                verdict="fail",
                mode="execute-validations",
                exit_code=3,
                reason_codes=("validation_nonzero_exit",),
                contract_path=".cma/maintainer.toml",
                contract_sha256="a" * 64,
                base_ref="base",
                head_ref="head",
                base_sha="a" * 40,
                head_sha="b" * 40,
                changed_files=(),
                untracked_files=(),
                scope={
                    "allowed": True,
                    "changed_file_count": 0,
                    "max_changed_files": 1,
                    "violations": [],
                },
                validations=(validation,),
                deterministic_digest="",
            )
        )
        rendered = render_markdown(report)
        self.assertNotIn("```injected", rendered)
        self.assertIn("``\u200b`injected", rendered)

    def test_cli_json_contract(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, base, head = self.make_repo(root)
            stdout = io.StringIO()
            with mock.patch("sys.stdout", stdout):
                exit_code = main(
                    [
                        "maintainer-check",
                        "--repo",
                        str(root),
                        "--contract",
                        ".cma/maintainer.toml",
                        "--base-ref",
                        base,
                        "--head-ref",
                        head,
                    ]
                )
        payload = json.loads(stdout.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["schema_version"], "maintainer_contract_guard.v1")
        self.assertEqual(payload["verdict"], "pass")
