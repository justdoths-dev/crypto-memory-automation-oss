from __future__ import annotations

import ast
from pathlib import Path
import re
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
DOCUMENT_PATHS = {
    "README": ROOT / "README.md",
    "CHANGELOG": ROOT / "CHANGELOG.md",
    "release notes": ROOT / "docs" / "v0.2.0-release-notes.md",
}
PRODUCT_REPOSITORY = "justdoths-dev/crypto-memory-automation-oss"
DOWNSTREAM_REPOSITORY = "justdoths-dev/github_ai_catchbot"
SAME_MAINTAINER_DISCLOSURE = (
    "a separate public downstream repository under the same maintainer"
)
FINAL_CHANGELOG_HEADING = "## [0.2.0] - 2026-07-12"
RELEASE_CANDIDATE_MARKERS = (
    "release candidate",
    "release-candidate notes",
    "future github release body",
    "package metadata release candidate",
    "tag and github release creation remain separate approved steps",
)


class ReleaseMetadataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.documents = {
            label: path.read_text(encoding="utf-8")
            for label, path in DOCUMENT_PATHS.items()
        }
        cls.all_documentation = "\n".join(cls.documents.values())

    def test_package_version_is_0_2_0(self) -> None:
        with (ROOT / "pyproject.toml").open("rb") as handle:
            metadata = tomllib.load(handle)
        self.assertEqual(metadata["project"]["version"], "0.2.0")

    def test_contract_allows_only_the_exact_release_notes_path(self) -> None:
        with (ROOT / ".cma" / "maintainer.toml").open("rb") as handle:
            contract = tomllib.load(handle)
        scope = contract["scope"]
        self.assertIn("docs/v0.2.0-release-notes.md", scope["allowed_paths"])
        self.assertNotIn("docs/**", scope["allowed_paths"])
        self.assertIs(scope["fail_on_untracked_files"], True)

    def test_public_identifiers_and_evidence_are_documented(self) -> None:
        for label, text in self.documents.items():
            with self.subTest(document=label):
                self.assertIn(PRODUCT_REPOSITORY, text)
                self.assertIn(DOWNSTREAM_REPOSITORY, text)
                self.assertIn(SAME_MAINTAINER_DISCLOSURE, text)

        for value in (
            "PR #2",
            "workflow run 29162265530",
            "969657abd2287be60b67480c156ef8467c80f60c",
            "0230354268a921a46437b94fa80a3c781ff6f682",
        ):
            with self.subTest(evidence=value):
                self.assertIn(value, self.all_documentation)

    def test_documentation_does_not_claim_unaffiliated_adoption(self) -> None:
        for phrase in (
            "independent external adoption",
            "third-party adoption",
            "external maintainer adoption",
            "community adoption",
            "external adoption",
            "unaffiliated adoption",
        ):
            with self.subTest(phrase=phrase):
                self.assertNotIn(phrase, self.all_documentation.casefold())

    def test_changelog_marks_0_2_0_as_a_final_dated_release(self) -> None:
        changelog = self.documents["CHANGELOG"]
        self.assertIn(FINAL_CHANGELOG_HEADING, changelog)
        self.assertNotIn("Release candidate (unreleased)", changelog)

    def test_release_notes_are_final_release_metadata(self) -> None:
        release_notes = self.documents["release notes"]
        self.assertEqual(
            re.findall(r"^# (.+)$", release_notes, re.MULTILINE),
            ["v0.2.0"],
        )
        self.assertIn("final reviewed-release", release_notes.casefold())
        for marker in RELEASE_CANDIDATE_MARKERS:
            with self.subTest(marker=marker):
                self.assertNotIn(marker, release_notes.casefold())
        self.assertNotRegex(
            release_notes,
            re.compile(
                r"https://github\.com/[^/\s]+/[^/\s]+/releases/(?:tag|download)/v0\.2\.0\b",
                re.IGNORECASE,
            ),
        )

    def test_documentation_does_not_claim_package_publication(self) -> None:
        for pattern in (
            r"\b(?:package|pypi)\s+(?:was |has been |is )?(?:published|released|available)\b",
            r"\b(?:published|released)\s+(?:to|on)\s+(?:pypi|a package index)\b",
        ):
            with self.subTest(pattern=pattern):
                self.assertNotRegex(
                    self.all_documentation,
                    re.compile(pattern, re.IGNORECASE),
                )

    def test_release_notes_have_required_sections(self) -> None:
        release_notes = self.documents["release notes"]
        for section in (
            "v0.2.0 overview",
            "product highlights",
            "Maintainer Contract Guard flow",
            "reusable GitHub Action",
            "self-dogfood and supported CI matrix",
            "verified public downstream consumption",
            "security and authority boundaries",
            "known limitations",
            "upgrade and compatibility notes",
            "validation summary",
        ):
            with self.subTest(section=section):
                self.assertRegex(
                    release_notes,
                    re.compile(rf"^## {re.escape(section)}$", re.MULTILINE | re.IGNORECASE),
                )

    def test_required_public_policy_files_exist(self) -> None:
        self.assertTrue((ROOT / "SECURITY.md").is_file())
        self.assertTrue((ROOT / "CONTRIBUTING.md").is_file())

    def test_metadata_test_uses_no_network_client(self) -> None:
        tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
        imported_roots = {
            alias.name.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        imported_roots.update(
            node.module.split(".", 1)[0]
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        )
        self.assertTrue(
            imported_roots.isdisjoint(
                {"http", "requests", "socket", "subprocess", "urllib"}
            )
        )


if __name__ == "__main__":
    unittest.main()
