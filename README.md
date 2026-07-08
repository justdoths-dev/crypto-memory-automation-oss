# crypto-memory-automation

Public-safe Codex maintainer automation toolkit for review-bundle checks,
workload reporting, and bounded task-prompt generation.

This repository is an early-stage OSS split intended for maintainers who want
Codex-assisted repository work without granting broad runtime, credential, or
repository mutation authority by default.

## What it does

- Checks a review bundle for required metadata and obvious sensitive markers.
- Reports review workload across lifecycle folders.
- Generates bounded Codex task prompts with explicit files and validations.
- Uses synthetic examples only.

## What it is not

This project is not a trading system, hosted service, private vault ingestion
tool, background worker, credential manager, surveillance system, or production
deployment platform.

## Safety model

- Dry-run/read-only workflows are the default.
- Review bundles are human-review artifacts.
- A filename or folder alone is never treated as approval.
- Examples must not include private paths, real credentials, private notes,
  chat identifiers, or production request/response bodies.
- GitHub visibility, tags, releases, pushes, and deployments remain manual
  maintainer actions.

## Install

    python3 -m pip install -e .

## Usage

Check a synthetic review bundle:

    ./bin/crypto-memory-automation check-review-bundle examples/synthetic-review-bundle.md

Report workload:

    mkdir -p /tmp/review-bundles/{01_new,02_reviewed_pass,03_captured_finish,04_quarantine}
    ./bin/crypto-memory-automation workload --root /tmp/review-bundles

Generate a bounded task prompt:

    ./bin/crypto-memory-automation task-prompt \
      --project example-project \
      --task add-focused-validation \
      --target-repo owner/repo \
      --allowed-file src/example.py \
      --validation "python3 -m unittest tests.test_example -v"

## Codex for OSS use case

API credits would be used only for OSS maintainer workflows: pull request review
preparation, issue triage, release checklist generation, review-bundle
summarization, bounded task-prompt generation, and regression-focused code
review.

Credits should not be used for trading, private-vault ingestion, surveillance,
sensitive-data processing, or unrelated production automation.

## License

MIT. See LICENSE.
