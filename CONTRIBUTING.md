# Contributing

Contributions must remain public-safe, deterministic, and reviewable.

## Development checks

```bash
python -m compileall src tests
python -m unittest discover -s tests -v
git diff --check
```

Changes to the guard should include regression tests for the relevant contract,
git, scope, timeout, redaction, or report behavior. Keep validations as argv
arrays; never introduce `shell=True`.

Do not add background workers, live provider calls, credential handling,
private-note ingestion, broad repository mutation, production deployment
authority, DB/Redis integrations, or private repository content.

Do not include tokens, private paths, chat identifiers, private notes, or
production request/response bodies in issues, examples, tests, or fixtures.
