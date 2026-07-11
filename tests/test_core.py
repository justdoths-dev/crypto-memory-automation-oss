from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from crypto_memory_automation.core import (
    check_review_bundle,
    render_task_prompt,
    workload_report,
)


class ReviewBundleCheckTests(unittest.TestCase):
    def test_passes_synthetic_bundle(self) -> None:
        result = check_review_bundle(Path("examples/synthetic-review-bundle.md"))
        self.assertEqual(result.verdict, "pass")
        self.assertEqual(result.metadata["Project"], "example-project")
        self.assertEqual(result.sensitive_marker_count, 0)

    def test_blocks_sensitive_marker(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bundle.md"
            marker = "api" + "_key=not-real"
            path.write_text(
                f"Project: p\nTarget repo: owner/repo\nTask: t\n{marker}\n",
                encoding="utf-8",
            )
            result = check_review_bundle(path)
            self.assertEqual(result.verdict, "blocked_sensitive_marker")
            self.assertGreater(result.sensitive_marker_count, 0)

    def test_missing_metadata(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bundle.md"
            path.write_text("Project: p\nTask: t\n", encoding="utf-8")
            result = check_review_bundle(path)
            self.assertEqual(result.verdict, "missing_metadata")
            self.assertIn("Target repo", result.missing_metadata)


class WorkloadReportTests(unittest.TestCase):
    def test_counts_markdown_files_by_folder(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder in ("01_new", "02_reviewed_pass", "03_captured_finish", "04_quarantine"):
                (root / folder).mkdir()
            (root / "01_new" / "a.md").write_text("x", encoding="utf-8")
            (root / "01_new" / "ignore.txt").write_text("x", encoding="utf-8")
            (root / "02_reviewed_pass" / "b.md").write_text("x", encoding="utf-8")

            report = workload_report(root)

            self.assertEqual(report.folders["01_new"], 1)
            self.assertEqual(report.folders["02_reviewed_pass"], 1)
            self.assertEqual(report.total, 2)


class TaskPromptTests(unittest.TestCase):
    def test_renders_bounded_prompt(self) -> None:
        rendered = render_task_prompt(
            project="example",
            task="add-test",
            target_repo="owner/repo",
            allowed_files=("src/example.py",),
            validations=("python3 -m unittest tests.test_example -v",),
        )

        self.assertIn("Project: example", rendered)
        self.assertIn("src/example.py", rendered)
        self.assertIn("python3 -m unittest", rendered)
        self.assertIn("Do not read credential stores", rendered)
        self.assertIn("\n\n## Scope\n", rendered)
        self.assertNotIn("\\n", rendered)


if __name__ == "__main__":
    unittest.main()


class LegacyCliRegressionTests(unittest.TestCase):
    def test_existing_core_main_remains_importable(self) -> None:
        from crypto_memory_automation.core import main
        self.assertTrue(callable(main))
