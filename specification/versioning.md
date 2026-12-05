# DCP — Versioning and Compatibility Policy

DCP uses **Semantic Versioning** (`MAJOR.MINOR.PATCH`, with optional
pre-release and build metadata) for both the standard/schema and for individual
documents. This document defines how versions change and how applications
**must** behave when they encounter a document whose version differs from what
they support.

## 1. Version numbering

A DCP version is `MAJOR.MINOR.PATCH`, e.g. `1.0.0`, `1.1.0`, `2.0.0`.

- **MAJOR** — incompatible changes. Removing a field, renaming a field,
  changing a field's type, adding a new *required* field, or changing the
  semantics of an existing field.
- **MINOR** — backward-compatible additions. Adding new *optional* fields or
  objects, adding new optional properties to existing objects, or adding new
  values to open-ended vocabularies.
- **PATCH** — backward-compatible fixes. Documentation clarifications,
  validation bug fixes, or corrections that do not change the data shape.

Pre-release (`-alpha.1`) and build (`+build.7`) metadata follow SemVer 2.0.0
and do not affect compatibility.

## 2. The supported version

Each validator/SDK declares a **supported version** — the version of the
standard it fully implements (for the reference implementation, `1.0.0`,
`SUPPORTED_DCP_VERSION`). A document is classified relative to this supported
version.

## 3. Compatibility classification

For a document version `D` and a supported version `S`:

| Relationship | Status | Required behavior |
| ------------ | ------ | ----------------- |
| `D.major == S.major` and `D` not newer than `S` | `ok` | Process normally. |
| `D.major == S.major` and `D.minor > S.minor` | `newer-minor` | **Accept** with a warning. Unknown optional fields/structures are preserved as extensions. Process best-effort. |
| `D.major < S.major` | `deprecated-major` | **Accept** with a warning. Older majors are a subset; process best-effort with reduced validation. |
| `D.major > S.major` | `unsupported-major` | **Reject** (error). The document uses an incompatible major version and cannot be fully validated. |
| `D` is not a valid semantic version | `invalid` | **Reject** (schema/semantic error). |

Patch differences within the same major/minor have no compatibility impact.

## 4. Rules for applications

1. **Preserve unknown data.** When accepting a document with a newer minor
   version (or any extension fields), applications **must preserve** unknown
   fields on read and write. Dropping them breaks forward compatibility. See the
   [extension mechanism](data-model.md#8-extension-mechanism).
2. **Do not silently corrupt.** When a document cannot be fully understood
   (newer major, or features the application does not implement), the
   application must **not** silently discard or mutate the unrecognized parts.
   It should process what it can, preserve the rest, and warn the user.
3. **Surface warnings, not just errors.** Newer-minor and deprecated-major
   documents are valid but warrant a warning so the user is aware of reduced
   fidelity.
4. **Validate before use.** Even when accepting a newer-minor document, validate
   it against the supported schema; extension fields are ignored by validation
   but preserved by the application.
5. **Version the schema independently of SDKs.** The schema and specification
   version together; SDKs implement a particular schema version. An SDK may
   support multiple document versions within its supported major.

## 5. Adding new fields (the common case)

The intended evolution path is **additive, minor-version changes**:

- A new optional field is added to an object in a minor version.
- Applications that don't know the field ignore it for logic but **preserve** it
  on round-trip.
- Applications that do know the field may use it.
- No major version bump is needed.

This is why the schema uses `additionalProperties: true` everywhere and why
open-ended vocabularies are strings with recommended values rather than closed
enums.

## 6. When a major version is required

A major version bump is reserved for genuinely breaking changes, such as:

- Removing or renaming a standard field.
- Changing a field's type or semantics.
- Adding a new **required** field (this forces all existing documents to
  change).
- Tightening validation in a way that rejects previously-valid documents.

Major changes are expected to be rare. When they occur, the specification,
schema, examples, and SDKs are updated together, and a migration path is
documented in the `CHANGELOG`.

## 7. Relationship between document version and schema version

- A document's `version` describes the version of the standard its data
  conforms to.
- A validator's supported version describes the version of the standard it
  implements.
- A document is fully validated when `document.version` is `<=` the validator's
  supported version within the same major. Newer-minor documents are accepted
  with warnings (extensions preserved); newer-major documents are rejected.

The reference implementations expose `parse_version`, `compare_versions`, and
`version_compatibility` so applications can implement this policy consistently
in any language.
