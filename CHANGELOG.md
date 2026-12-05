# Changelog

All notable changes to the Developer Career Profile (DCP) standard and its
reference implementations are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project adheres to [Semantic Versioning](specification/versioning.md).

## [1.0.0] — 2026-12-05

The initial release of the DCP standard. This establishes the open,
platform-independent, machine-readable resume standard for software developers,
with a normative JSON Schema, reference SDKs, a validator, and integrations.

### Added — Specification

- `specification/overview.md` — project vision, core principles, and the
  document set.
- `specification/data-model.md` — the complete data model: all fields, types,
  required/optional status, validation rules, the `linkedData` sub-schema, and
  the extension mechanism.
- `specification/github-integration.md` — GitHub REST API integration,
  repository selection, mapping, sync merge rules, caching, and rate limits.
- `specification/website-integration.md` — the `.well-known/dcp.json`
  discovery endpoint, resolution order, retrieval, caching, and error handling.
- `specification/security.md` — the security and privacy model (no secrets,
  SSRF protection, timeouts, size limits, output sanitization, consent).
- `specification/validation.md` — validation layers, error/warning/extension
  handling, and version compatibility behavior.
- `specification/versioning.md` — semantic versioning and the compatibility
  policy.

### Added — Schema

- `schema/dcp.schema.json` — the normative JSON Schema, **Draft 2020-12**,
  defining `format`, `version`, `profile`, `skills`, `projects`, `experience`,
  `education`, and `connections`, plus shared `$defs` (`link`, `location`,
  `linkedData`, `semver`, etc.). Verified as a valid Draft 2020-12 document and
  cross-checked against a conformant engine.

### Added — Examples

- `examples/minimal.dcp.json` — the smallest valid profile.
- `examples/developer.dcp.json` — a mid-level developer profile.
- `examples/fullstack.dcp.json` — a full-featured profile demonstrating
  GitHub-linked projects, verified skills, and extension fields.

### Added — Validator

- A dependency-free validator implementing the bounded JSON Schema keyword
  subset used by the DCP schema, plus DCP semantic rules (version compatibility,
  unique IDs, date ranges, verification consistency, repository/provider
  consistency) and extension discovery.
- Validation results with separate `errors`, `warnings`, and `extensions`
  collections.

### Added — SDKs

- `sdk/python/` — Python reference SDK (zero dependencies): `load`/`loads`/
  `dump`/`dumps`, `validate`, GitHub client and synchronization, website
  discovery with SSRF protection, TTL caching, and sanitization helpers.
- `sdk/javascript/` — JavaScript reference SDK (zero dependencies): the same
  capabilities, using the built-in `fetch` and `node:test`.

### Added — Tests

- Shared corpus in `test/valid` and `test/invalid` with a `test/manifest.json`
  describing expected outcomes.
- Python test suite (`sdk/python/tests`, `unittest`).
- JavaScript test suite (`sdk/javascript/test`, `node:test`).
- GitHub and discovery integration tests use injected transports (deterministic,
  offline); the GitHub integration was also verified against the live API.

### Added — Documentation and licensing

- `README.md` — overview, layout, usage examples, design decisions, and scope.
- `CONTRIBUTING.md` — contribution guidelines and workflow.
- `LICENSE` — MIT for implementation code (proposed).
- `LICENSE-CC-BY-4.0` — CC BY 4.0 for the specification and schema (proposed).

### Notes

- The reference **viewer** (HTML/PDF rendering) is planned for a later phase and
  is intentionally out of scope for this initial release, to keep the focus on a
  sound, independently implementable standard.
