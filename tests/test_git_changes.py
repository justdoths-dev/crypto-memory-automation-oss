from __future__ import annotations

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from crypto_memory_automation.git_changes import (
    GitInspectionError,
    snapshot_changes,
)


class GitRepository:
    def __init__(self, root: Path):
        self.root = root
        self.run("init", "-q")
        self.run("config", "user.email", "tests@example.invalid")
        self.run("config", "user.name", "Tests")

    def run(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args],
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        return result.stdout.strip()

    def commit_all(self, message: str) -> str:
        self.run("add", "-A")
        self.run("commit", "-qm", message)
        return self.run("rev-parse", "HEAD")


class GitChangeTests(unittest.TestCase):
    def test_reports_add_modify_delete_and_rename(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = GitRepository(root)
            (root / "modify.txt").write_text("one\n", encoding="utf-8")
            (root / "delete.txt").write_text("delete\n", encoding="utf-8")
            (root / "old.txt").write_text("rename\n", encoding="utf-8")
            base = repo.commit_all("base")

            (root / "modify.txt").write_text("two\n", encoding="utf-8")
            (root / "delete.txt").unlink()
            repo.run("mv", "old.txt", "new.txt")
            (root / "added.txt").write_text("new\n", encoding="utf-8")
            head = repo.commit_all("head")

            snapshot = snapshot_changes(
                root, base_ref=base, head_ref=head
            )

        statuses = {item.status[:1] for item in snapshot.changes}
        self.assertEqual(statuses, {"A", "D", "M", "R"})
        rename = next(item for item in snapshot.changes if item.status.startswith("R"))
        self.assertEqual(rename.old_path, "old.txt")
        self.assertEqual(rename.path, "new.txt")

    def test_reports_untracked_files(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = GitRepository(root)
            (root / "tracked.txt").write_text("x\n", encoding="utf-8")
            commit = repo.commit_all("base")
            (root / "untracked.txt").write_text("x\n", encoding="utf-8")

            snapshot = snapshot_changes(
                root, base_ref=commit, head_ref=commit
            )

        self.assertEqual(snapshot.untracked_files, ("untracked.txt",))

    def test_invalid_base_ref_fails_closed(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = GitRepository(root)
            (root / "tracked.txt").write_text("x\n", encoding="utf-8")
            head = repo.commit_all("base")
            with self.assertRaisesRegex(GitInspectionError, "base ref"):
                snapshot_changes(
                    root,
                    base_ref="does-not-exist",
                    head_ref=head,
                )

    def test_invalid_head_ref_fails_closed(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = GitRepository(root)
            (root / "tracked.txt").write_text("x\n", encoding="utf-8")
            base = repo.commit_all("base")
            with self.assertRaisesRegex(GitInspectionError, "head ref"):
                snapshot_changes(
                    root,
                    base_ref=base,
                    head_ref="does-not-exist",
                )

    def test_not_a_git_repository_fails_closed(self) -> None:
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(
                GitInspectionError, "not a git repository"
            ):
                snapshot_changes(
                    Path(tmp),
                    base_ref="HEAD",
                    head_ref="HEAD",
                )
