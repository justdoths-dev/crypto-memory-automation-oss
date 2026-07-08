Project: example-project
Target repo: owner/example-repo
Task: add-focused-validation

# Synthetic Review Bundle

This is a synthetic review artifact for testing public-safe maintainer tooling.

## Summary

- Adds one focused validation.
- Touches only synthetic example files.
- Reads no credentials or private data.

## Validation

- python3 -m unittest tests.test_example -v

## Safety

- No private notes.
- No chat identifiers.
- No production request or response bodies.
