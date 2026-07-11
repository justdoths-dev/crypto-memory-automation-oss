# Changelog

All notable changes to this project are documented here.

## [Unreleased]

## [0.2.0] - 2026-07-11

### Added

- Versioned TOML Maintainer Contract Guard.
- Git base/head change snapshots with rename, delete, and untracked-file handling.
- Allowed-path and maximum-change-set enforcement.
- Explicit argv validation execution with `shell=False`, timeouts, process-tree
  cleanup, and a minimal environment.
- Bounded redacted diagnostics and deterministic JSON, Markdown, and GitHub
  reports.
- Reusable GitHub Action with read-only permission requirements.
- Cross-platform CI and self-dogfood Action workflow.

### Changed

- Split the original single-module implementation into focused components while
  preserving the three v0.1 CLI commands and imports through `core.py`.
- Reframed the project as a model-neutral maintainer automation product.
