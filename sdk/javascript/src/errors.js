/**
 * Error classes for the DCP JavaScript SDK.
 *
 * Every error thrown by the SDK extends DcpError so callers can catch all
 * DCP-related failures with a single `catch`, or target specific subclasses.
 */

export class DcpError extends Error {
  constructor(message) {
    super(message);
    this.name = new.target.name;
  }
}

// --- Validation ---------------------------------------------------------------

export class DcpValidationError extends DcpError {
  constructor(message, result = null) {
    super(message);
    this.result = result;
  }
}

export class DcpSyntaxError extends DcpValidationError {}
export class DcpSchemaError extends DcpValidationError {}
export class DcpVersionError extends DcpValidationError {}

// --- Discovery / network ------------------------------------------------------

export class DcpDiscoveryError extends DcpError {}
export class DcpNotFoundError extends DcpDiscoveryError {}
export class DcpFetchError extends DcpDiscoveryError {}
export class DcpRateLimitError extends DcpFetchError {}
export class DcpSecurityError extends DcpError {}
export class DcpConfigError extends DcpError {}

// --- GitHub -------------------------------------------------------------------

export class DcpGithubError extends DcpError {}
export class DcpGithubNotFoundError extends DcpGithubError {}
export class DcpGithubRateLimitError extends DcpGithubError {}
