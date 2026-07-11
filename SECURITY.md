# Security Policy

## Reporting

Do not publish sensitive values in an issue, pull request, workflow log, or
example. Report a suspected vulnerability privately through GitHub's security
advisory flow when available.

Never include API keys, tokens, passwords, private keys, seed phrases,
credential-store contents, private paths, private notes, chat identifiers, or
production request/response bodies.

## Guard boundaries

The Maintainer Contract Guard:

- executes only contract-declared argv with `shell=False`;
- applies a timeout and process-tree cleanup to every validation;
- uses a minimal allowlisted environment when configured;
- publishes bounded sanitized excerpts rather than full raw stderr;
- does not commit, push, comment, call provider APIs, or mutate repository
  settings.

Use synthetic placeholders such as `<redacted-token>` in reports and tests.
