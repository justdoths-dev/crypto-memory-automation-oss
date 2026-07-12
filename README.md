# crypto-memory-automation

Human-reviewed automation for AI-assisted repository maintenance. Enforce
declared file scope, explicit validations, timeouts, redaction, and fail-closed
reports before accepting repository changes.

The core is model-neutral and credential-free. It does not require an OpenAI
API key, a GitHub token, a database, a background worker, or network access.

## Maintainer Contract Guard

A versioned TOML contract declares the paths an AI-assisted change may touch,
the maximum change-set size, the untracked-file policy, and the exact validation
argv that may run.

```toml
version = 1

[scope]
allowed_paths = [
  "src/crypto_memory_automation/**",
  "tests/**",
  "README.md",
]
max_changed_files = 12
fail_on_untracked_files = true

[execution]
default_mode = "plan"
minimal_environment = true

[[validation]]
name = "compile"
argv = ["python", "-m", "compileall", "src", "tests"]
timeout_seconds = 120

[[validation]]
name = "unit-tests"
argv = ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]
timeout_seconds = 300
```

The default command inspects the git diff and scope without running validation
processes:

```bash
crypto-memory-automation maintainer-check \
  --contract .cma/maintainer.toml \
  --base-ref origin/main \
  --head-ref HEAD
```

Validation execution requires an explicit flag:

```bash
crypto-memory-automation maintainer-check \
  --contract .cma/maintainer.toml \
  --base-ref origin/main \
  --head-ref HEAD \
  --execute-validations \
  --format github
```

Exit codes:

| Code | Meaning |
| ---: | --- |
| `0` | contract, git scope, and requested validations passed |
| `2` | malformed input, invalid git state, or scope violation |
| `3` | an explicit validation failed or timed out |

Reports are available as deterministic JSON, Markdown, or GitHub Step Summary
output. Validation diagnostics are bounded and sanitized; full raw stderr is
not published.

## Reusable GitHub Action

Checkout history must contain both refs used for comparison. Use
`fetch-depth: 0`, grant only `contents: read`, and pin external consumption to
an exact commit SHA.

```yaml
permissions:
  contents: read

steps:
  - uses: actions/checkout@v4
    with:
      fetch-depth: 0

  - uses: justdoths-dev/crypto-memory-automation-oss@<full-commit-sha>
    with:
      contract: .cma/maintainer.toml
      base-ref: ${{ github.event.pull_request.base.sha }}
      head-ref: ${{ github.event.pull_request.head.sha }}
      execute-validations: "true"
```

The Action runs directly from its downloaded source without installing dependencies,
writes a sanitized GitHub Step Summary, and exposes `outcome` and `exit-code` outputs. It
does not request PR write or comment permission.

## Verified public downstream CI consumption

[`justdoths-dev/github_ai_catchbot`](https://github.com/justdoths-dev/github_ai_catchbot)
is a separate public downstream repository under the same maintainer. Its
[PR #2](https://github.com/justdoths-dev/github_ai_catchbot/pull/2) pins
[`justdoths-dev/crypto-memory-automation-oss`](https://github.com/justdoths-dev/crypto-memory-automation-oss)
at Action pin `0230354268a921a46437b94fa80a3c781ff6f682`; the
[Maintainer Contract workflow run 29162265530](https://github.com/justdoths-dev/github_ai_catchbot/actions/runs/29162265530)
passed, and merge commit
[`969657abd2287be60b67480c156ef8467c80f60c`](https://github.com/justdoths-dev/github_ai_catchbot/commit/969657abd2287be60b67480c156ef8467c80f60c)
is on its default branch. This is real public downstream CI consumption only;
use by an unaffiliated maintainer remains unverified. It does not indicate that
`v0.2.0` has been tagged, released, or published.

## Existing maintainer utilities

The v0.1 commands remain compatible.

Check a synthetic review bundle:

```bash
crypto-memory-automation check-review-bundle \
  examples/synthetic-review-bundle.md
```

Report lifecycle workload:

```bash
mkdir -p /tmp/review-bundles/{01_new,02_reviewed_pass,03_captured_finish,04_quarantine}
crypto-memory-automation workload --root /tmp/review-bundles
```

Generate a bounded task prompt:

```bash
crypto-memory-automation task-prompt \
  --project example-project \
  --task add-focused-validation \
  --target-repo owner/repo \
  --allowed-file src/example.py \
  --validation "python -m unittest tests.test_example -v"
```

## Safety boundaries

- Validation commands are argv arrays and always use `shell=False`.
- Every validation has an explicit timeout and process-tree cleanup.
- Minimal execution environments omit credential-shaped variables.
- Malformed contracts, invalid refs, ambiguous paths, and oversized change sets
  fail closed.
- Rename checks cover both the old and new path; deletes remain in scope checks.
- API keys, authorization values, token literals, private-key blocks, and user
  home paths are redacted from bounded diagnostics.
- The tool never commits, pushes, comments, changes repository settings, or
  opens runtime authority.
- Examples and tests contain synthetic values only.

This project is not a trading system, private-vault ingestion tool, hosted
service, credential manager, deployment platform, or autonomous repository
writer.

## Development

```bash
python -m compileall src tests
python -m unittest discover -s tests -v
git diff --check
```

CI covers Python 3.11, 3.12, and 3.13 on Ubuntu, Windows, and macOS. The
repository also runs its local Action against its own pull-request diff.

## License

MIT. See [LICENSE](LICENSE).
