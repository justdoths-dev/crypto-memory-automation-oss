# Changelog

All notable changes to this project are documented here.

## [Unreleased]

## [0.2.0] - Release candidate (unreleased)

### Added

- Versioned TOML Maintainer Contract Guard.
- Git base/head inventory for add, modify, delete, rename, and untracked files,
  with allowed-path and maximum-change-set guards.
- Explicit argv-list validations using `shell=False`, timeouts, process-tree
  cleanup, and a minimal environment.
- Bounded redacted diagnostics and deterministic JSON, Markdown, and GitHub
  reports, with documented fail-closed exit codes.
- Reusable GitHub Action with read-only permission requirements.
- Cross-platform CI and self-dogfood Action workflow.
- Verified public downstream CI consumption of
  `justdoths-dev/crypto-memory-automation-oss` in
  `justdoths-dev/github_ai_catchbot`: PR #2 uses Action pin
  `0230354268a921a46437b94fa80a3c781ff6f682`, workflow run `29162265530`, and
  merge commit `969657abd2287be60b67480c156ef8467c80f60c`. This is a separate public downstream repository under the same maintainer, not evidence of use by an unaffiliated maintainer.

### Changed

- Split the original single-module implementation into focused components while
  preserving the legacy v0.1 CLI commands and imports through `core.py`.
- Reframed the project as a model-neutral maintainer automation product.
