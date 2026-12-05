# Contributing to DCP

Thanks for helping improve the Developer Career Profile standard. This document
describes how to contribute, the expectations for changes, and the workflow.

## Types of contributions

- **Specification improvements** — clarifications, new field proposals, better
  rationale, or corrections to `specification/`.
- **Schema changes** — additions or fixes to `schema/dcp.schema.json`.
- **SDK improvements** — bug fixes, new helpers, or performance in `sdk/python`
  or `sdk/javascript`.
- **Tests** — additional valid/invalid corpus fixtures or unit tests.
- **Examples** — new example profiles in `examples/`.
- **Documentation** — README, specs, or inline docs.

## Core principles for changes

Before proposing a change, check that it aligns with the project's principles:

1. **Interoperability over features.** A change should make DCP more
   interoperable, correct, or maintainable — not add vendor-specific
   conveniences.
2. **Backward compatibility.** Adding optional fields or open-ended values is
   preferred. Removing/renaming fields or adding required fields requires a
   **major version** and strong justification. See
   [`specification/versioning.md`](specification/versioning.md).
3. **Simplicity and predictability.** Prefer boring, well-documented behavior.
4. **Security and privacy.** Never weaken the security model (see
   [`specification/security.md`](specification/security.md)). Never add secrets
   to examples or documents.
5. **No fake integrations.** Implement real integrations; do not simulate API
   responses as if they were real. Tests may use injected transports/fixtures,
   but production code paths must perform real work.
6. **No TODO placeholders for critical functionality.** Implement it or scope it
   out explicitly.

## Development workflow

1. **Branch.** Create a branch off the current branch for your work.
2. **Keep the schema and spec in sync.** If you change the data model, update
   `schema/dcp.schema.json`, the relevant `specification/*.md`, the examples,
   and the test corpus together. The schema is the normative contract.
3. **Run the tests.** Both suites must pass:
   ```bash
   cd sdk/python && python3 -m unittest discover -s tests
   cd sdk/javascript && node --test test/*.test.js
   ```
4. **Add tests.** Any behavioral change needs a test. For schema/data-model
   changes, add fixtures to `test/valid` or `test/invalid` and register them in
   `test/manifest.json` so both SDK suites exercise them.
5. **Update the CHANGELOG.** Note your change under an "Unreleased" or next
   version heading in [`CHANGELOG.md`](CHANGELOG.md).
6. **Open a pull request.** Describe the motivation, the change, and the
   compatibility implications (especially whether a minor or major version
   bump is needed).

## Adding a new field (the common case)

When adding a new optional field:

1. Add it to `schema/dcp.schema.json` as an optional property.
2. Document it in the relevant `specification/data-model.md` table.
3. Add an example (or extend one) demonstrating it.
4. Add a valid test fixture if it needs coverage.
5. Bump the **minor** version in `CHANGELOG.md` and note the addition.

Adding a required field, changing a type, or removing a field is a **breaking**
change: it requires a **major** version bump, a migration note, and reviewer
approval.

## Adding a new vocabulary value

- For **open-ended** fields (`category`, `platform`, `provider`), prefer
  documenting a recommended value rather than constraining the schema.
- For **closed enums** (`level`, `status`, `type`), adding a value is a minor
  change but should be justified as stable and broadly useful.

## Testing conventions

- **Python** uses the standard library `unittest` (no extra dependencies).
- **JavaScript** uses the built-in `node:test` runner (no extra dependencies).
- The shared corpus in `test/manifest.json` is the source of truth for
  valid/invalid behavior; both SDKs consume it. Keep it consistent.
- GitHub and discovery tests use **injected transports** (mocked HTTP), not
  live network calls, so tests are deterministic and offline.

## Reporting issues

When filing an issue, include:

- The DCP version and schema version involved.
- A minimal DCP document (or relevant snippet) that demonstrates the problem.
- The expected vs. actual behavior.
- For validation bugs, the specific error code/path if known.

## Licensing of contributions

By contributing, you agree that your contributions are licensed under the same
terms as the project: the specification/schema under
[CC BY 4.0](LICENSE-CC-BY-4.0) and the code under [MIT](LICENSE).
