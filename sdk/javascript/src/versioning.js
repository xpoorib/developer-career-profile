/**
 * DCP version parsing, comparison, and compatibility rules.
 *
 * Mirrors the Python implementation and the policy in specification/versioning.md.
 * Semantic versioning (MAJOR.MINOR.PATCH) with optional pre-release/build.
 */

export const SUPPORTED_DCP_VERSION = '1.0.0';

export const OK = 'ok';
export const NEWER_MINOR = 'newer-minor';
export const OLDER_MAJOR = 'deprecated-major';
export const NEWER_MAJOR = 'unsupported-major';
export const INVALID = 'invalid';

const SEMVER_RE =
  /^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$/;

export class SemVer {
  constructor(major, minor, patch, pre = '', build = '', original = '') {
    this.major = major;
    this.minor = minor;
    this.patch = patch;
    this.pre = pre;
    this.build = build;
    this.original = original;
  }

  toString() {
    return this.original || `${this.major}.${this.minor}.${this.patch}`;
  }
}

export function parseVersion(value) {
  if (typeof value !== 'string') {
    throw new Error(`version must be a string, got ${typeof value}`);
  }
  const match = SEMVER_RE.exec(value);
  if (!match) {
    throw new Error(`invalid semantic version: ${JSON.stringify(value)}`);
  }
  return new SemVer(
    Number(match[1]),
    Number(match[2]),
    Number(match[3]),
    match[4] || '',
    match[5] || '',
    value,
  );
}

export function compareVersions(a, b) {
  const core = (v) => [v.major, v.minor, v.patch];
  const ca = core(a);
  const cb = core(b);
  for (let i = 0; i < 3; i++) {
    if (ca[i] !== cb[i]) return ca[i] < cb[i] ? -1 : 1;
  }
  if (a.pre === b.pre) return 0;
  if (!a.pre) return 1;
  if (!b.pre) return -1;
  return a.pre < b.pre ? -1 : 1;
}

export function versionCompatibility(documentVersion, supportedVersion = SUPPORTED_DCP_VERSION) {
  let doc;
  try {
    doc = parseVersion(documentVersion);
  } catch {
    return [INVALID, `invalid semantic version: ${JSON.stringify(documentVersion)}`];
  }
  let sup;
  try {
    sup = parseVersion(supportedVersion);
  } catch (err) {
    return [INVALID, `invalid supported version: ${err.message}`];
  }

  if (doc.major > sup.major) {
    return [
      NEWER_MAJOR,
      `document version ${doc} uses major version ${doc.major}, which is newer than supported major ${sup.major}; the document cannot be fully validated and should be handled best-effort only`,
    ];
  }
  if (doc.major < sup.major) {
    return [
      OLDER_MAJOR,
      `document version ${doc} uses an older major version than supported (${sup}); accepted best-effort with reduced validation`,
    ];
  }
  if (doc.minor > sup.minor) {
    return [
      NEWER_MINOR,
      `document version ${doc} is newer than supported ${sup} within the same major version; accepted, unknown fields are preserved as extensions`,
    ];
  }
  return [OK, `document version ${doc} is compatible with supported ${sup}`];
}
