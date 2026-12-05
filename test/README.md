# DCP test corpus

This directory holds the shared validation corpus consumed by both the Python
and JavaScript SDK test suites.

## `manifest.json`

The source of truth for expected outcomes:

- **`valid`** — documents that must validate with no errors.
- **`invalid`** — documents that must fail validation. Each entry may specify:
  - `syntax: true` — the file is intentionally malformed JSON (a syntax error).
  - `code` — the expected error code (e.g. `SCHEMA`, `DUPLICATE_ID`,
    `DATE_RANGE`, `VERSION`). The validator must report at least one error with
    this code.

Paths in the manifest are relative to the repository root.

## `valid/`

Additional valid documents that exercise edge cases beyond the `examples/`
profiles: extension fields, newer-minor versions, empty sections, current
positions, and GitHub-synced projects.

## `invalid/`

Documents that each violate a specific rule, used to verify that the validator
catches: missing/invalid required fields, bad types, invalid enum values, invalid
URLs/emails/dates, duplicate IDs, invalid date ranges, missing `linkedData`
fields, an unsupported major version, a non-object root, and malformed JSON.

Both SDK suites load this manifest and assert the expected outcomes, so the
Python and JavaScript implementations are verified against the same corpus.
