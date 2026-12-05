# DCP — Overview

**Developer Career Profile (DCP)** is an open, platform-independent,
machine-readable resume standard for software developers and engineers.

DCP is **not** a resume builder, job board, recruitment platform, or centralized
SaaS application. It is a **technical standard**: a definition of how a
developer's professional information is represented, stored, shared, validated,
and updated using a standardized JSON file named `*.dcp.json`.

The goal is to make developer resumes **portable, interoperable, extensible,
and readable by both humans and software**, without requiring any particular
vendor, service, or central authority.

## Why DCP exists

Developer career information is currently scattered across hand-written resumes,
LinkedIn profiles, GitHub repositories, personal websites, and ATS systems that
cannot exchange data reliably. This causes:

- Duplicated effort maintaining the same facts in many places.
- Loss of context when switching tools or platforms.
- Inability for tools (viewers, validators, aggregators, portfolio sites) to
  reliably read and process a developer's profile.
- Vendor lock-in: resume data trapped in a single service.

DCP addresses this by defining a single, open data format. Any tool can read a
DCP document; any person can author one with a text editor. The standard is
deliberately small, boring, and predictable.

## Core principles

1. **Open and platform-independent.** No central server, no account, no vendor.
   The specification and schema are freely usable by anyone.
2. **JSON-based.** A `*.dcp.json` file is plain JSON — human-readable and
   machine-parseable with any language's standard library.
3. **Human-readable and machine-readable.** The format favors clarity and a
   consistent shape over compactness.
4. **No mandatory central server.** A DCP document is a self-contained file.
   Synchronization with external services is optional and explicit.
5. **No vendor lock-in.** The standard is independent of any SDK, viewer, or
   service. Implementations are interchangeable.
6. **Backward compatibility.** New versions add capability without breaking
   existing documents, following the versioning policy.
7. **Extensible architecture.** Unknown fields are preserved, so tools can add
   their own data without breaking other tools.
8. **Privacy-first design.** Contact details and connections are opt-in; no
   secrets are ever stored in a profile; external data is treated as untrusted.
9. **Clear documentation and predictable behavior.** Validation rules, discovery
   behavior, and error handling are specified explicitly.

## The DCP document

Every DCP document is a JSON object. The root **must** contain these fields:

| Field          | Type    | Description                                   |
| -------------- | ------- | --------------------------------------------- |
| `format`       | string  | Always `"dcp"`. Identifies the file as DCP.   |
| `version`      | string  | Semantic version of the document (`MAJOR.MINOR.PATCH`). |
| `profile`      | object  | Professional profile (name, headline, etc.).  |
| `skills`       | array   | Structured skills.                            |
| `projects`     | array   | Projects (manual and/or GitHub-linked).       |
| `experience`   | array   | Professional experience entries.              |
| `education`    | array   | Education and training entries.               |
| `connections`  | array   | Explicitly listed professional connections.   |

The arrays may be empty. A "minimal" profile only needs `format`, `version`,
`profile.name`, and the empty arrays — keeping minimal profiles simple.

The authoritative, machine-readable definition of the data model is the JSON
Schema at [`schema/dcp.schema.json`](../schema/dcp.schema.json), written for
**JSON Schema Draft 2020-12**. This specification document set explains the
semantics, rules, and rationale that the schema encodes.

## Document set

- [`data-model.md`](data-model.md) — the complete data model, field semantics,
  validation rules, and the extension mechanism.
- [`github-integration.md`](github-integration.md) — integrating public GitHub
  data, repository selection, synchronization, and rate-limit/caching rules.
- [`website-integration.md`](website-integration.md) — the `.well-known/dcp.json`
  discovery endpoint and remote retrieval rules.
- [`security.md`](security.md) — security and privacy model.
- [`validation.md`](validation.md) — validation rules, error handling, and
  compatibility behavior.
- [`versioning.md`](versioning.md) — versioning and compatibility policy.

## Relationship to SDKs and tools

The standard is **independent** of its SDKs and tools. The schema and
specification are the contract; the Python and JavaScript SDKs in
[`sdk/`](../sdk) are *reference implementations* that conform to it. A third
party can implement a fully compatible validator, viewer, or synchronization
tool in any language without depending on these SDKs.

## Licensing

- **Specification and schema:** CC BY 4.0 (proposed). See
  [`LICENSE-CC-BY-4.0`](../LICENSE-CC-BY-4.0).
- **SDK and implementation code:** MIT (proposed). See [`LICENSE`](../LICENSE).

These licensing decisions are separate because a standard (a specification) and
an implementation of it are different kinds of work with different norms.
