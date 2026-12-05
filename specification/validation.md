# DCP — Validation and Compatibility

This document defines how DCP documents are validated and how applications
**must** behave when validation succeeds, fails, or encounters newer versions or
unknown structures. The reference validators are
[`sdk/python/dcp/validator.py`](../sdk/python/dcp/validator.py) and
[`sdk/javascript/src/validator.js`](../sdk/javascript/src/validator.js).

## 1. Validation layers

Validation is performed in three layers, in order. A document is **valid** only
if it passes all applicable layers with no errors.

### Layer 1 — JSON syntax

The document must be parseable JSON. Malformed JSON is a **syntax error**. This
is checked first; if it fails, no further checks are meaningful.

### Layer 2 — Schema compliance

The document is validated against the normative DCP JSON Schema
([`schema/dcp.schema.json`](../schema/dcp.schema.json), JSON Schema Draft
2020-12). This checks:

- Required fields are present.
- Data types are correct (string, number, boolean, object, array).
- Enum/const constraints (e.g. `format` must be `"dcp"`; `level` must be a
  known value).
- Pattern constraints (e.g. `version` must be a semantic version; dates must
  be `YYYY-MM-DD`).
- Format constraints for `uri`, `email`, `date-time`, `date`, `hostname`.
- Structural constraints (arrays, object property shapes, `uniqueItems`).

Schema violations are **schema errors**.

### Layer 3 — Semantic rules

DCP-specific invariants that JSON Schema cannot express are checked here:

| Rule | Code | Severity |
| ---- | ---- | -------- |
| Document version is a newer major than supported | `VERSION` | error |
| Document version is an older major / newer minor than supported | `VERSION` | warning |
| Duplicate `id` within `skills`, `projects`, `experience`, `education`, or `connections` | `DUPLICATE_ID` | error |
| `endDate` before `startDate` (projects, experience, education) | `DATE_RANGE` | error |
| `current: true` with an `endDate` present | `CURRENT_WITH_END_DATE` | warning |
| `verified: true` without a `verification` block, or a `verification` block with `verified: false` | `VERIFICATION` | warning |
| GitHub `repository.provider` but URL not on `github.com` | `REPOSITORY_PROVIDER_MISMATCH` | warning |

Semantic rules that indicate a real data problem (duplicate IDs, invalid date
ranges) are **errors**. Rules that indicate inconsistency or a quality issue
(verification, provider mismatch, current-with-end-date) are **warnings** and do
not make the document invalid.

## 2. The validation result

A validation produces a structured result with three collections:

- **`errors`** — problems that make the document invalid. Presence of any error
  means `valid: false`.
- **`warnings`** — quality/consistency issues that do not invalidate the
  document.
- **`extensions`** — unknown/non-standard fields, reported for information only.

Each issue has a `path` (a JSON-pointer-like location, e.g.
`$.projects[0].endDate`), a `code`, a `message`, and a `severity`.

```jsonc
{
  "valid": false,
  "errors": [
    { "path": "$.projects[1].id", "code": "DUPLICATE_ID", "message": "duplicate id 'proj-1'", "severity": "error" }
  ],
  "warnings": [],
  "extensions": [
    { "path": "$.availability", "code": "EXTENSION", "message": "non-standard extension field; preserved by DCP extension policy", "severity": "info" }
  ]
}
```

## 3. Extension handling (unknown fields)

Unknown optional fields are **not** errors. The extension policy (see
[`data-model.md`](data-model.md#8-extension-mechanism)) requires:

- **Allow** unknown fields everywhere (`additionalProperties: true`).
- **Preserve** them on read/write (round-trip fidelity).
- **Report** them as informational `extensions` so authors are aware of
  non-standard content, without failing validation.

Applications **must** preserve unknown fields. Dropping them violates the
extension contract and breaks forward compatibility.

## 4. Version compatibility behavior

Validation applies the version compatibility policy (see
[`versioning.md`](versioning.md)):

- **Same major, not newer** — valid, no version issue.
- **Newer minor, same major** — accepted; a `VERSION` **warning** is emitted;
  unknown fields preserved as extensions.
- **Older major** — accepted best-effort; a `VERSION` **warning** is emitted.
- **Newer major** — **error**; the document is rejected as incompatible.
- **Invalid version string** — a schema error (the version pattern) plus a
  semantic `VERSION` classification.

A newer-major document is an **error**: applications must not attempt to fully
process it, because the data model may have changed incompatibly. They may still
preserve the raw document for the user.

## 5. Error handling in applications

Applications consuming DCP documents **must**:

1. **Parse** the JSON; handle syntax errors explicitly (do not crash).
2. **Validate** against the schema and semantic rules before processing or
   rendering.
3. **Distinguish** errors (do not process the invalid document as a valid
   profile) from warnings (process, but inform the user) from extensions
   (process and preserve).
4. **Preserve** unknown fields in any document they read or write.
5. **Not** silently coerce or drop data to force validity.

For discovered remote documents, an invalid document should be surfaced as a
validation error rather than silently ignored (see
[`website-integration.md`](website-integration.md#6-error-handling)).

## 6. The bundled validator and JSON Schema conformance

The reference SDKs ship a **dependency-free** validator that implements the
**bounded keyword subset** used by the DCP schema (`$ref`, `$defs`, `type`,
`enum`, `const`, `properties`, `required`, `additionalProperties`, `items`,
`prefixItems`, `minItems`/`maxItems`, `uniqueItems`, `minLength`/`maxLength`,
`pattern`, `format`, `minimum`/`maximum`/`exclusive*`, `multipleOf`,
`minProperties`/`maxProperties`, `allOf`/`anyOf`/`oneOf`/`not`, `if`/`then`/
`else`, `dependentRequired`, `dependentSchemas`).

**Trade-off:** this keeps the standard lightweight, auditable, and
independently implementable in any language, and testable offline, rather than
depending on a general JSON Schema engine. The DCP schema itself is a **fully
valid Draft 2020-12 document**, so any conformant JSON Schema engine will also
validate it. The bundled validator is scoped to the keywords the schema uses;
applications needing broader JSON Schema features can use a full engine against
the same schema.

`format` assertions are applied for `uri`, `email`, `date-time`, `date`, and
`hostname`. Unknown formats are treated as annotations (Draft 2020-12 default).

## 7. Testing validity

The repository ships a corpus of example documents in
[`test/valid`](../test/valid) and [`test/invalid`](../test/invalid), plus a
[`test/manifest.json`](../test/manifest.json) describing expected outcomes.
Both SDK test suites consume this corpus, so the Python and JavaScript
implementations are verified against the same valid and invalid documents.
