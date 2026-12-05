# DCP — Data Model

This document defines the DCP data model: every field, its type, whether it is
required or optional, its validation rules, and the extension mechanism. The
machine-readable contract is [`schema/dcp.schema.json`](../schema/dcp.schema.json)
(JSON Schema Draft 2020-12). Where this document and the schema disagree, the
schema is normative for structure; this document is normative for semantics and
rationale.

## 1. Root object

```jsonc
{
  "format": "dcp",            // required, const "dcp"
  "version": "1.0.0",         // required, semantic version
  "updatedAt": "2026-12-01T18:45:00Z",  // optional
  "profile": { ... },         // required
  "skills": [ ... ],          // required (may be empty)
  "projects": [ ... ],        // required (may be empty)
  "experience": [ ... ],      // required (may be empty)
  "education": [ ... ],       // required (may be empty)
  "connections": [ ... ]      // required (may be empty)
}
```

### `format` (required, string, const)

Always the string `"dcp"`. This field lets a parser identify a file as a DCP
document before inspecting anything else (e.g., by file extension or content
sniffing). A value other than `"dcp"` is a schema error.

### `version` (required, string, semantic version)

The DCP version of the document, in `MAJOR.MINOR.PATCH` form with optional
pre-release and build metadata (Semantic Versioning 2.0.0 grammar). See
[`versioning.md`](versioning.md) for the compatibility policy.

### `updatedAt` (optional, string, ISO 8601 date-time)

The last time the **author** modified the document. This is a freshness hint for
the document as a whole and is **not** a synchronization timestamp.
Synchronization timestamps live in `linkedData.retrievedAt`.

### Required sections

`profile`, `skills`, `projects`, `experience`, `education`, and `connections`
are all **required** at the root, but their arrays may be empty. Requiring the
keys (even when empty) keeps the document shape consistent and predictable across
all DCP files, which simplifies tooling. A minimal profile is therefore:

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

## 2. Profile

`profile` is an object. Only `name` is required.

| Field         | Type     | Required | Description |
| ------------- | -------- | -------- | ----------- |
| `name`        | string   | **yes**  | Full name. Must be non-empty. |
| `headline`    | string   | no       | Short professional headline or tagline. |
| `image`       | string   | no       | URL to a profile image. |
| `biography`   | string   | no       | Free-form biography/summary. |
| `location`    | object   | no       | Structured location (see below). |
| `domains`     | string[] | no       | Preferred professional/programming domains. Unique. |
| `languages`   | string[] | no       | **Human (spoken)** languages. Unique. |
| `contact`     | object   | no       | Contact information (see below). |
| `links`       | object[] | no       | Professional links (see below). |
| `linkedData`  | object   | no       | Provenance for profile data retrieved externally. |

### `location`

An object; all fields optional. Provide at least the level of detail the author
wishes to share.

| Field       | Type    | Description |
| ----------- | ------ | ----------- |
| `city`      | string | City. |
| `region`    | string | State, province, or region. |
| `country`   | string | ISO 3166-1 alpha-2 country code (e.g. `"GB"`). |
| `timezone`  | string | IANA time zone name (e.g. `"Europe/London"`). |
| `latitude`  | number | -90..90. |
| `longitude` | number | -180..180. |

### `contact`

All fields optional. Omit the object entirely if the author prefers not to
publish contact details.

| Field    | Type     | Description |
| -------- | -------- | ----------- |
| `email`  | string   | Email address. |
| `phone`  | string   | Phone number, preferably E.164 (e.g. `"+447700900000"`). |
| `links`  | object[] | Contact links (same shape as `profile.links`). |

### `links` (and `contact.links`)

Each link is an object:

| Field      | Type   | Required | Description |
| ---------- | ------ | -------- | ----------- |
| `platform` | string | **yes**  | Platform identifier, e.g. `"github"`, `"linkedin"`, `"mastodon"`, `"bluesky"`, `"x"`, `"website"`. |
| `url`      | string | **yes**  | Absolute URL. |
| `label`    | string | no       | Human-readable label. |

`platform` is an open string (no closed enum) so new platforms can be added
without a schema change.

### A note on `languages`

`languages` denotes **human (spoken) languages**, following the common resume
convention. **Programming languages belong in `skills`.** This avoids ambiguity
and keeps the two concerns distinct. Proficiency in a spoken language is not part
of the core model and may be expressed via extensions.

## 3. Skills

`skills` is an array of objects. Self-reported levels describe the author's own
assessment and **must not be treated as independently verified facts** unless a
verification block is present.

| Field          | Type     | Required | Description |
| -------------- | -------- | -------- | ----------- |
| `id`           | string   | no       | Stable unique identifier for cross-referencing. Unique within `skills`. |
| `name`         | string   | **yes**  | Skill name. Non-empty. |
| `category`     | string   | **yes**  | Category. Recommended values listed below; open-ended. |
| `level`        | string   | **yes**  | One of `aware`, `beginner`, `intermediate`, `advanced`, `expert`. |
| `years`        | number   | no       | Approximate years of experience. `>= 0`. Self-reported. |
| `technologies` | string[] | no       | Related technologies/tools. Unique. |
| `verified`     | boolean  | no       | Whether the level has been independently verified. Defaults to `false`. |
| `verification` | object   | no       | Verification details. Presence implies `verified: true`. |
| `updatedAt`    | string   | no       | ISO 8601 date-time of last update. |
| `linkedData`   | object   | no       | Provenance for externally sourced skill data. |

`category` recommended values: `language`, `framework`, `library`, `tool`,
`platform`, `domain`, `methodology`, `database`, `devops`, `testing`,
`security`. These are recommendations, not a closed set — the field is an open
string to preserve extensibility (see [Extension mechanism](#8-extension-mechanism)).

### `verification`

| Field       | Type   | Description |
| ----------- | ------ | ----------- |
| `method`    | string | e.g. `"certification"`, `"peer-review"`, `"assessment"`. |
| `verifiedAt`| string | ISO 8601 date-time. |
| `verifiedBy`| string | Optional identifier of the verifying entity (not a secret). |

**Validation:** a `verification` block with `verified: false` is a warning.
`verified: true` with no `verification` block is a warning (the validator asks
for details but does not fail the document).

## 4. Projects

`projects` is an array of objects. Each project supports both manually authored
fields and GitHub-linked/synchronized data.

| Field          | Type     | Required | Description |
| -------------- | -------- | -------- | ----------- |
| `id`           | string   | **yes**  | Unique project identifier within the document. |
| `name`         | string   | **yes**  | Project name. Non-empty. |
| `description`  | string   | no       | Description/summary. |
| `technologies` | string[] | no       | Technologies used. Unique. |
| `category`     | string   | no       | Category (open string; recommended values below). |
| `repository`   | object   | no       | Source repository reference. |
| `demo`         | string   | no       | URL to a live demo. |
| `documentation`| string   | no       | URL to documentation. |
| `role`         | string   | no       | Role on the project (e.g. `"owner"`, `"maintainer"`, `"contributor"`). |
| `startDate`    | string   | no       | ISO 8601 date (`YYYY-MM-DD`). |
| `endDate`      | string   | no       | Completion/end date. Omit while ongoing. |
| `status`       | string   | no       | `active`, `completed`, `archived`, `on-hold`. Defaults to `active`. |
| `featured`     | boolean  | no       | Whether the author features this project. |
| `linkedData`   | object   | no       | Provenance/sync metadata (see below). |

`category` recommended values: `web`, `mobile`, `desktop`, `library`, `cli`,
`data`, `game`, `tooling`, `embedded`, `blockchain`, `other`.

### `repository`

| Field      | Type   | Description |
| ---------- | ------ | ----------- |
| `url`      | string | Repository URL. |
| `provider` | string | e.g. `"github"`, `"gitlab"`, `"bitbucket"`. |
| `id`       | string | Provider-specific identifier (e.g. a GitHub `full_name` or node ID). |

**Validation:** if `provider` is `"github"` but `url` does not reference
`github.com`, a warning is emitted (the document remains valid).

### Date ranges

If both `startDate` and `endDate` are present, `endDate` must not be earlier than
`startDate` (a schema/semantic error). A project with `status: "completed"` but
no `endDate` is allowed (the date is simply unknown), though including it is
recommended.

## 5. Experience

`experience` is an array of professional experience entries.

| Field         | Type     | Required | Description |
| ------------- | -------- | -------- | ----------- |
| `id`          | string   | no       | Stable unique identifier. |
| `role`        | string   | **yes**  | Job title/role. Non-empty. |
| `organization`| string   | **yes**  | Employer/organization. Non-empty. |
| `location`    | object   | no       | Same shape as `profile.location`. |
| `description` | string   | no       | Description. |
| `highlights`  | string[] | no       | Notable achievements/responsibilities. |
| `technologies`| string[] | no       | Stack used. Unique. |
| `type`        | string   | no       | `full-time`, `part-time`, `contract`, `freelance`, `internship`, `apprenticeship`, `volunteer`. |
| `startDate`   | string   | no       | ISO 8601 date. |
| `endDate`     | string   | no       | End date. Omit for a current position. |
| `current`     | boolean  | no       | `true` if this is the developer's current position. |
| `linkedData`  | object   | no       | Provenance for externally sourced data. |

**Validation:** `current: true` combined with an `endDate` is a warning (not an
error). The same date-range rule as projects applies.

## 6. Education

`education` is an array of education/training entries.

| Field         | Type   | Required | Description |
| ------------- | ------ | -------- | ----------- |
| `id`          | string | no       | Stable unique identifier. |
| `institution` | string | **yes**  | School/university/provider. Non-empty. |
| `credential`  | string | no       | Credential earned (e.g. `"B.Sc. Computer Science"`). |
| `field`       | string | no       | Field of study. |
| `location`    | object | no       | Same shape as `profile.location`. |
| `description` | string | no       | Description. |
| `startDate`   | string | no       | ISO 8601 date. |
| `endDate`     | string | no       | End date. |
| `current`     | boolean| no       | `true` if currently enrolled/in progress. |
| `linkedData`  | object | no       | Provenance. |

## 7. Connections

`connections` is an array of people the developer **explicitly chooses** to
list. Connections are privacy-sensitive and strictly opt-in; they are never
inferred automatically from other data.

| Field         | Type   | Required | Description |
| ------------- | ------ | -------- | ----------- |
| `id`          | string | no       | Stable unique identifier. |
| `name`        | string | **yes**  | Person's name. Non-empty. |
| `type`        | string | no       | `professional`, `colleague`, `mentor`, `reference`, `collaborator`, `client`, `other`. |
| `organization`| string | no       | Organization the person is associated with. |
| `role`        | string | no       | The person's role/title. |
| `email`       | string | no       | Email address. |
| `platform`    | string | no       | Platform for the handle (e.g. `"github"`). |
| `handle`      | string | no       | Handle/username on that platform. |
| `url`         | string | no       | Direct URL to the person's public profile. |
| `description` | string | no       | Description. |
| `linkedData`  | object | no       | Provenance. |

## 8. Extension mechanism

DCP is designed to be extensible without breaking forward or backward
compatibility. The rules are:

1. **Unknown fields are allowed everywhere.** Every object in the schema sets
   `additionalProperties: true`. Applications **must preserve** unknown fields
   on read and write (round-trip fidelity). Dropping unknown fields breaks the
   extension contract.
2. **Unknown fields are not errors.** A validator reports unknown fields as
   *informational extensions*, never as validation errors. A document with
   extension fields is valid.
3. **Namespace extension fields with `x-`.** To reduce the chance of colliding
   with a future standard field, custom fields **should** use an `x-` prefix
   (e.g. `x-internal-code`, `x-badge`). This is a convention, not a
   requirement — unprefixed custom fields are still valid.
4. **New standard fields are added additively.** When the standard grows, new
   fields are added as *optional* properties in a minor version. Adding a new
   optional field is backward compatible. Adding a new *required* field,
   renaming, or changing a type is a major version change.
5. **New enum values are added carefully.** Closed enums are used only for
   small, stable vocabularies (`level`, `status`, `type`). Open-ended
   vocabularies (`category`, `platform`, `provider`) are strings with
   *recommended* values, so they can grow without a schema change.
6. **The `linkedData` object** is the standard place for provenance of
   externally sourced data, and is itself extensible.

### `linkedData` (shared sub-schema)

`linkedData` attaches to any object whose data may have been retrieved from an
external provider. It distinguishes **core data** (authored by the person) from
**linked data** (retrieved from GitHub or a website) and tracks freshness.

| Field         | Type   | Required | Description |
| ------------- | ------ | -------- | ----------- |
| `provider`    | string | **yes**  | Data provider, e.g. `"github"`, `"website"`. |
| `source`      | string | no       | URL of the API resource/page retrieved. |
| `retrievedAt` | string | **yes**  | ISO 8601 date-time of retrieval. |
| `status`      | string | **yes**  | `synced`, `stale`, `manual`, `error`, `pending`. |
| `etag`        | string | no       | Entity tag for conditional requests/cache invalidation. |
| `cache`       | object | no       | `{ ttlSeconds, lastChecked }`. |

`status` meanings: `synced` (freshly retrieved), `stale` (older than the
freshness window), `manual` (authored, not retrieved), `error` (last sync
failed), `pending` (scheduled, not yet retrieved).

## 9. Core data vs. linked data

DCP distinguishes two classes of data:

- **Core data** — information explicitly stored in the DCP document by the
  author (profile text, manually written skills, hand-authored projects, etc.).
- **Linked data** — information retrieved from an external provider (GitHub
  repositories, a website's DCP endpoint), marked with `linkedData`.

**External data must never silently overwrite manually maintained core
information.** Synchronization tools write linked data to `linkedData` (and,
for GitHub, an informational `metrics` extension) and **preserve** manually
authored fields. See [`github-integration.md`](github-integration.md).

The profile must remain usable when external services are unavailable: linked
data is supplementary, and the core document is always self-contained.

## 10. Data types and formats

| Type     | Notes |
| -------- | ----- |
| string   | UTF-8 text. |
| number   | JSON number. Integers and floats. |
| boolean  | JSON boolean. |
| object   | JSON object. |
| array    | JSON array. |
| date     | ISO 8601 calendar date, `YYYY-MM-DD` (validated by pattern). |
| date-time| ISO 8601 date-time; offsets recommended, `Z` for UTC. |
| url      | Absolute URI. For resources that must be fetched, HTTP(S) is required by the security rules (see [`security.md`](security.md)). |
| email    | Email address. |

`format` assertions in the schema are applied for `uri`, `email`, `date-time`,
`date`, and `hostname`. These are pragmatic, regex/parser-based checks; unknown
formats are treated as annotations (Draft 2020-12 default).
