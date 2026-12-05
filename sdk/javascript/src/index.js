/**
 * Developer Career Profile (DCP) — JavaScript SDK.
 *
 * A dependency-free reference implementation of the DCP open standard. Public
 * API mirrors the Python SDK: load/serialize, validate, GitHub integration,
 * website discovery, and sanitization helpers.
 */

export {
  DcpError, DcpValidationError, DcpSyntaxError, DcpSchemaError, DcpVersionError,
  DcpDiscoveryError, DcpNotFoundError, DcpFetchError, DcpRateLimitError,
  DcpSecurityError, DcpConfigError, DcpGithubError, DcpGithubNotFoundError,
  DcpGithubRateLimitError,
} from './errors.js';

export {
  SUPPORTED_DCP_VERSION, SemVer, parseVersion, compareVersions, versionCompatibility,
  OK, NEWER_MINOR, OLDER_MAJOR, NEWER_MAJOR, INVALID,
} from './versioning.js';

export {
  DcpValidator, ValidationResult, validate, isValid, loads, load, dumps, dump,
  loadSchema,
} from './validator.js';

export {
  GitHubClient, SyncReport, applySync, syncDocument,
  API_BASE, API_VERSION, USER_TTL, REPO_TTL,
} from './github.js';

export { DiscoveryResult, discover, fetchProfile, isSafeUrl, safeHttpGet } from './discovery.js';

export { MemoryCache, FileCache, CacheEntry, defaultCacheDir } from './cache.js';

export { sanitizeText, sanitizeHtml, escapeHtml, DEFAULT_MAX_LENGTH } from './sanitize.js';

export const __version__ = '1.0.0';
