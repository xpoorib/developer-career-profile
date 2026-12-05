# Developer Career Profile (DCP)

**An open, platform-independent, machine-readable resume standard for software developers.**

DCP is **not** a resume builder, job board, or SaaS product. It is a **technical
standard**: a JSON file format (`*.dcp.json`) that defines how a developer's
professional information is represented, stored, shared, validated, and updated.
The goal is portable, interoperable, extensible resumes that are readable by
both humans and software — with no vendor lock-in and no mandatory central
server.

- **Format:** JSON, validated with **JSON Schema Draft 2020-12**.
- **Self-contained:** a document is a single file; external synchronization is
  optional and explicit.
- **Extensible:** unknown fields are preserved, never rejected.
- **Privacy-first:** no secrets in profiles; external data is untrusted input.
- **Independent:** the standard is independent of its SDKs and tools.

## Repository layout

```
developer-career-profile/
├── specification/            # The standard (human-readable)
│   ├── overview.md
│   ├── data-model.md
│   ├── github-integration.md
│   ├── website-integration.md
│   ├── security.md
│   ├── validation.md
│   └── versioning.md
├── schema/
│   └── dcp.schema.json       # Normative JSON Schema (Draft 2020-12)
├── examples/                 # Valid example profiles
│   ├── minimal.dcp.json
│   ├── developer.dcp.json
│   └── fullstack.dcp.json
├── test/
│   ├── valid/                # Valid corpus fixtures
│   ├── invalid/              # Invalid corpus fixtures
│   └── manifest.json         # Expected outcomes for both SDK test suites
├── sdk/
│   ├── python/               # Reference SDK (zero dependencies)
│   └── javascript/           # Reference SDK (zero dependencies)
├── README.md
├── CONTRIBUTING.md
├── LICENSE                   # MIT — code/SDK
├── LICENSE-CC-BY-4.0         # CC BY 4.0 — specification
└── CHANGELOG.md
```

## A DCP document

Every DCP document is a JSON object with these required root fields: `format`,
`version`, `profile`, `skills`, `projects`, `experience`, `education`,
`connections`. The arrays may be empty, so a minimal profile is tiny:

```json
{
  "format": "dcp",
  "version": "1.0.0",
  "profile": { "name": "Ada Lovelace" },
  "skills": [],
  "projects": [],
  "experience": [],
  "education": [],
  "connections": []
}
```

See [`specification/data-model.md`](specification/data-model.md) for the complete
data model and [`examples/`](examples) for richer examples.

## What's included

| Deliverable | Location |
| ----------- | -------- |
| Specification | [`specification/`](specification) |
| JSON Schema (Draft 2020-12) | [`schema/dcp.schema.json`](schema/dcp.schema.json) |
| Valid example profiles | [`examples/`](examples) |
| Invalid example profiles | [`test/invalid/`](test/invalid) |
| Validator (Python + JS) | [`sdk/python/dcp/validator.py`](sdk/python/dcp/validator.py), [`sdk/javascript/src/validator.js`](sdk/javascript/src/validator.js) |
| Automated tests | [`sdk/python/tests/`](sdk/python/tests), [`sdk/javascript/test/`](sdk/javascript/test) |
| GitHub integration | [`sdk/python/dcp/github.py`](sdk/python/dcp/github.py), [`sdk/javascript/src/github.js`](sdk/javascript/src/github.js) |
| Website discovery | [`sdk/python/dcp/discovery.py`](sdk/python/dcp/discovery.py), [`sdk/javascript/src/discovery.js`](sdk/javascript/src/discovery.js) |
| Contribution guidelines | [`CONTRIBUTING.md`](CONTRIBUTING.md) |
| Versioning & compatibility policy | [`specification/versioning.md`](specification/versioning.md) |

## Running the tests

Both SDKs are **zero-dependency** and use only their language's standard
tooling.

### Python

```bash
cd sdk/python
python3 -m unittest discover -s tests -v
```

### JavaScript

```bash
cd sdk/javascript
npm test          # runs: node --test test/*.test.js
# or directly:
node --test test/*.test.js
```

Both suites consume the shared corpus in [`test/`](test) via
[`test/manifest.json`](test/manifest.json), so the Python and JavaScript
implementations are verified against the same valid and invalid documents.

## Using the Python SDK

```python
from dcp import load, validate, discover

doc = load("profile.dcp.json")
result = validate(doc)
print(result.valid, result.errors, result.warnings, result.extensions)

# Discover a profile from a website (with SSRF protection and caching).
profile = discover("https://example.com")
print(profile.document, profile.source, profile.retrieved_at)
```

### Validating a file or string

```python
from dcp import validate, loads, DcpSyntaxError

try:
    data = loads(open("profile.dcp.json").read())
except DcpSyntaxError as e:
    ...  # malformed JSON

result = validate(data)
for err in result.errors:
    print(err.path, err.code, err.message)
```

### GitHub synchronization

```python
from dcp import GitHubClient, sync_document

client = GitHubClient()                       # public data, no token needed
updated, report = sync_document(
    doc, "octocat", ["octocat/Hello-World"]   # only selected repos
)
# Manually authored fields are preserved; linkedData + metrics are updated.
```

## Using the JavaScript SDK

```javascript
import { load, validate, discover, GitHubClient, syncDocument } from 'dcp-sdk';

const doc = load('profile.dcp.json');
const result = validate(doc);
console.log(result.valid, result.errors);

const profile = await discover('https://example.com');
console.log(profile.document, profile.source);

const client = new GitHubClient();
const [updated, report] = await syncDocument(doc, 'octocat', ['octocat/Hello-World'], { client });
```

## Key design decisions

These are documented in depth in the specification; the rationale is summarized
here.

1. **Zero-dependency validators.** The bundled validators implement the bounded
   JSON Schema keyword subset the DCP schema uses, rather than depending on a
   general JSON Schema engine. This keeps the standard lightweight, auditable,
   and independently implementable, and testable offline. The schema itself is
   a fully valid Draft 2020-12 document, so any conformant engine also validates
   it. See [`specification/validation.md`](specification/validation.md#6-the-bundled-validator-and-json-schema-conformance).
2. **`additionalProperties: true` everywhere.** Unknown fields are allowed and
   preserved (extension policy), not rejected. This is the foundation of
   forward compatibility. See
   [`specification/data-model.md`](specification/data-model.md#8-extension-mechanism).
3. **Open strings, closed enums.** Closed enums are used only for small, stable
   vocabularies (`level`, `status`, `type`). Open-ended vocabularies
   (`category`, `platform`, `provider`) are strings with recommended values so
   they can grow without a schema change.
4. **Core vs. linked data.** Manually authored data and externally synchronized
   data are strictly distinguished. External data never silently overwrites
   core data. See [`specification/github-integration.md`](specification/github-integration.md).
5. **Security-first retrieval.** Remote profiles are fetched with SSRF
   protection, timeouts, size limits, redirect re-validation, and output
   sanitization. See [`specification/security.md`](specification/security.md).
6. **Self-contained documents.** A DCP file is always usable on its own; external
   services are supplementary and the profile degrades gracefully when they are
   unavailable.

## Scope

The initial phase establishes the **standard**: specification, schema, examples,
validator, tests, GitHub integration, and website discovery. A reference
**viewer** (HTML/PDF rendering) is planned as a later phase and is intentionally
out of scope here, to keep the initial work focused on a sound, independently
implementable standard rather than a web application.

## Licensing

Licenses are separated because a standard and its implementation are different
kinds of work:

- **Specification and schema:** [CC BY 4.0](LICENSE-CC-BY-4.0) (proposed).
- **SDK and implementation code:** [MIT](LICENSE) (proposed).

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for contribution guidelines.
