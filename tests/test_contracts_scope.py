from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from crypto_memory_automation.contracts import ContractError, load_contract
from crypto_memory_automation.git_changes import GitChange, GitSnapshot
from crypto_memory_automation.scope_guard import (
    ScopePatternError,
    evaluate_scope,
    normalize_repo_path,
    path_matches_any,
)


VALID_CONTRACT = """
version = 1

[scope]
allowed_paths = ["src/**", "tests/**", "README.md"]
max_changed_files = 3
fail_on_untracked_files = true

[execution]
default_mode = "plan"
minimal_environment = true

[[validation]]
name = "tests"
argv = ["python", "-m", "unittest"]
timeout_seconds = 30
"""


class ContractTests(unittest.TestCase):
    def load(self, text: str):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "maintainer.toml"
            path.write_text(text, encoding="utf-8")
            return load_contract(path)

    def test_loads_valid_contract(self) -> None:
        contract = self.load(VALID_CONTRACT)
        self.assertEqual(contract.version, 1)
        self.assertEqual(contract.scope.max_changed_files, 3)
        self.assertEqual(contract.validations[0].argv[0], "python")

    def test_rejects_malformed_toml(self) -> None:
        with self.assertRaises(ContractError):
            self.load("version = [")

    def test_rejects_missing_required_key(self) -> None:
        text = VALID_CONTRACT.replace("max_changed_files = 3\n", "")
        with self.assertRaisesRegex(ContractError, "max_changed_files"):
            self.load(text)

    def test_rejects_empty_argv(self) -> None:
        text = VALID_CONTRACT.replace(
            'argv = ["python", "-m", "unittest"]',
            "argv = []",
        )
        with self.assertRaisesRegex(ContractError, "argv"):
            self.load(text)

    def test_rejects_unknown_keys(self) -> None:
        text = VALID_CONTRACT.replace(
            "minimal_environment = true",
            "minimal_environment = true\nshell = true",
        )
        with self.assertRaisesRegex(ContractError, "unknown keys"):
            self.load(text)

    def test_rejects_duplicate_validation_names(self) -> None:
        text = VALID_CONTRACT + """
[[validation]]
name = "tests"
argv = ["python", "-V"]
timeout_seconds = 5
"""
        with self.assertRaisesRegex(ContractError, "duplicate"):
            self.load(text)


class PathNormalizationTests(unittest.TestCase):
    def test_normalizes_windows_separator(self) -> None:
        self.assertEqual(
            normalize_repo_path(r"src\package\module.py"),
            "src/package/module.py",
        )

    def test_rejects_parent_traversal(self) -> None:
        with self.assertRaises(ScopePatternError):
            normalize_repo_path("../secret.txt")

    def test_double_star_matches_nested_paths(self) -> None:
        self.assertTrue(path_matches_any("src/a/b.py", ("src/**",)))
        self.assertTrue(path_matches_any("README.md", ("README.md",)))
        self.assertFalse(path_matches_any("docs/a.md", ("src/**",)))


class ScopeEvaluationTests(unittest.TestCase):
    def snapshot(
        self,
        changes: tuple[GitChange, ...],
        untracked: tuple[str, ...] = (),
    ) -> GitSnapshot:
        return GitSnapshot(
            repository=Path("."),
            base_ref="base",
            head_ref="head",
            base_sha="a" * 40,
            head_sha="b" * 40,
            changes=changes,
            untracked_files=untracked,
        )

    def contract(self, *, max_files: int = 3, fail_untracked: bool = True):
        loaded = ContractTests().load(VALID_CONTRACT)
        return loaded.scope.__class__(
            allowed_paths=loaded.scope.allowed_paths,
            max_changed_files=max_files,
            fail_on_untracked_files=fail_untracked,
        )

    def test_allows_added_modified_and_deleted_paths(self) -> None:
        snapshot = self.snapshot(
            (
                GitChange("A", "src/new.py"),
                GitChange("M", "tests/test_new.py"),
                GitChange("D", "README.md"),
            )
        )
        result = evaluate_scope(snapshot, self.contract())
        self.assertTrue(result.allowed)

    def test_rename_requires_old_and_new_paths_allowed(self) -> None:
        snapshot = self.snapshot(
            (GitChange("R100", "src/new.py", old_path="docs/old.py"),)
        )
        result = evaluate_scope(snapshot, self.contract())
        self.assertFalse(result.allowed)
        self.assertIn(
            "docs/old.py",
            {item.path for item in result.violations},
        )

    def test_blocks_forbidden_path(self) -> None:
        snapshot = self.snapshot((GitChange("M", "secrets.txt"),))
        result = evaluate_scope(snapshot, self.contract())
        self.assertFalse(result.allowed)
        self.assertEqual(
            result.violations[0].reason_code,
            "path_outside_allowlist",
        )

    def test_blocks_max_file_count(self) -> None:
        snapshot = self.snapshot(
            (
                GitChange("M", "src/a.py"),
                GitChange("M", "src/b.py"),
            )
        )
        result = evaluate_scope(snapshot, self.contract(max_files=1))
        self.assertFalse(result.allowed)
        self.assertIn(
            "max_changed_files_exceeded",
            {item.reason_code for item in result.violations},
        )

    def test_blocks_untracked_when_policy_true(self) -> None:
        snapshot = self.snapshot((), ("src/new.py",))
        result = evaluate_scope(snapshot, self.contract(fail_untracked=True))
        self.assertFalse(result.allowed)
        self.assertEqual(
            result.violations[0].reason_code,
            "untracked_file_forbidden",
        )

    def test_allows_in_scope_untracked_when_policy_false(self) -> None:
        snapshot = self.snapshot((), ("src/new.py",))
        result = evaluate_scope(snapshot, self.contract(fail_untracked=False))
        self.assertTrue(result.allowed)
