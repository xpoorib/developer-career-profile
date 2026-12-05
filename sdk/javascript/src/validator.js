/**
 * DCP document validation.
 *
 * Combines JSON syntax, schema compliance (via jsonschema.js), and DCP-specific
 * semantic rules (version compatibility, unique IDs, date ranges, verification
 * and repository/provider consistency). Unknown fields are reported as
 * informational extensions, never as errors, per the extension policy.
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { iterErrors, resolveRef } from './jsonschema.js';
import { DcpSyntaxError } from './errors.js';
import { SUPPORTED_DCP_VERSION, versionCompatibility, NEWER_MAJOR, NEWER_MINOR, OLDER_MAJOR } from './versioning.js';

export const ERROR = 'error';
export const WARNING = 'warning';
export const INFO = 'info';

export const CODE_SYNTAX = 'SYNTAX';
export const CODE_SCHEMA = 'SCHEMA';
export const CODE_VERSION = 'VERSION';
export const CODE_DUPLICATE_ID = 'DUPLICATE_ID';
export const CODE_DATE_RANGE = 'DATE_RANGE';
export const CODE_CURRENT_WITH_END_DATE = 'CURRENT_WITH_END_DATE';
export const CODE_VERIFICATION = 'VERIFICATION';
export const CODE_REPOSITORY_PROVIDER = 'REPOSITORY_PROVIDER_MISMATCH';
export const CODE_EXTENSION = 'EXTENSION';

const ID_COLLECTIONS = ['skills', 'projects', 'experience', 'education', 'connections'];
const DATE_RANGE_COLLECTIONS = ['projects', 'experience', 'education'];

function schemaCandidates() {
  const here = path.dirname(fileURLToPath(import.meta.url));
  const candidates = [
    path.resolve(here, '../../../schema/dcp.schema.json'), // repo layout
    path.resolve(here, 'dcp.schema.json'),
    path.resolve(here, 'schema/dcp.schema.json'),
  ];
  if (process.env.DCP_SCHEMA_PATH) candidates.unshift(process.env.DCP_SCHEMA_PATH);
  return candidates;
}

export function loadSchema(explicitPath) {
  if (explicitPath) return JSON.parse(fs.readFileSync(explicitPath, 'utf8'));
  for (const candidate of schemaCandidates()) {
    if (fs.existsSync(candidate)) {
      return JSON.parse(fs.readFileSync(candidate, 'utf8'));
    }
  }
  throw new Error('could not locate dcp.schema.json; set DCP_SCHEMA_PATH or pass an explicit schema');
}

function effective(schema, root) {
  if (!schema || typeof schema !== 'object') return {};
  if (schema.$ref) {
    const resolved = resolveRef(schema.$ref, root);
    return { ...resolved, ...Object.fromEntries(Object.entries(schema).filter(([k]) => k !== '$ref')) };
  }
  return schema;
}

function parseIsoDate(value) {
  if (typeof value !== 'string') return null;
  const ms = Date.parse(`${value}T00:00:00Z`);
  if (Number.isNaN(ms)) return null;
  // Validate it is exactly YYYY-MM-DD.
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  return ms;
}

export class ValidationResult {
  constructor() {
    this.errors = [];
    this.warnings = [];
    this.extensions = [];
  }

  get valid() {
    return this.errors.length === 0;
  }

  _add(list, path, code, message, severity) {
    list.push({ path, code, message, severity });
  }
  addError(path, code, message) { this._add(this.errors, path, code, message, ERROR); }
  addWarning(path, code, message) { this._add(this.warnings, path, code, message, WARNING); }
  addExtension(path, code, message) { this._add(this.extensions, path, code, message, INFO); }

  toDict() {
    return {
      valid: this.valid,
      errors: this.errors.map((i) => ({ ...i })),
      warnings: this.warnings.map((i) => ({ ...i })),
      extensions: this.extensions.map((i) => ({ ...i })),
    };
  }
}

export class DcpValidator {
  constructor(schema = null, supportedVersion = SUPPORTED_DCP_VERSION) {
    this.schema = schema || loadSchema();
    this.supportedVersion = supportedVersion;
  }

  validate(data) {
    const result = new ValidationResult();
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      result.addError('$', CODE_SCHEMA, 'document root must be a JSON object');
      return result;
    }

    for (const issue of iterErrors(data, this.schema, this.schema)) {
      result.addError(issue.path, CODE_SCHEMA, issue.message);
    }

    if (result.valid) {
      this._checkVersion(data, result);
      this._checkUniqueIds(data, result);
      this._checkDateRanges(data, result);
      this._checkVerification(data, result);
      this._checkRepositoryProviders(data, result);
    }

    this._collectExtensions(data, this.schema, this.schema, '$', result);
    return result;
  }

  isValid(data) {
    return this.validate(data).valid;
  }

  _checkVersion(data, result) {
    const [status, message] = versionCompatibility(data.version, this.supportedVersion);
    if (status === NEWER_MAJOR) result.addError('$.version', CODE_VERSION, message);
    else if (status === OLDER_MAJOR || status === NEWER_MINOR) result.addWarning('$.version', CODE_VERSION, message);
  }

  _checkUniqueIds(data, result) {
    for (const collection of ID_COLLECTIONS) {
      const items = data[collection];
      if (!Array.isArray(items)) continue;
      const seen = new Map();
      items.forEach((item, index) => {
        if (!item || typeof item !== 'object') return;
        const id = item.id;
        if (typeof id !== 'string' || !id) return;
        if (seen.has(id)) {
          result.addError(`$.${collection}[${index}].id`, CODE_DUPLICATE_ID, `duplicate id ${JSON.stringify(id)}; first seen at $.${collection}[${seen.get(id)}]`);
        } else {
          seen.set(id, index);
        }
      });
    }
  }

  _checkDateRanges(data, result) {
    for (const collection of DATE_RANGE_COLLECTIONS) {
      const items = data[collection];
      if (!Array.isArray(items)) continue;
      items.forEach((item, index) => {
        if (!item || typeof item !== 'object') return;
        const base = `$.${collection}[${index}]`;
        const start = parseIsoDate(item.startDate);
        const end = parseIsoDate(item.endDate);
        if (start !== null && end !== null && end < start) {
          result.addError(`${base}.endDate`, CODE_DATE_RANGE, `endDate ${item.endDate} is before startDate ${item.startDate}`);
        }
        if (item.current === true && item.endDate) {
          result.addWarning(`${base}.endDate`, CODE_CURRENT_WITH_END_DATE, "'current' is true but an endDate is also present");
        }
      });
    }
  }

  _checkVerification(data, result) {
    const skills = data.skills || [];
    skills.forEach((skill, index) => {
      if (!skill || typeof skill !== 'object') return;
      const path = `$.skills[${index}]`;
      const hasVerification = skill.verification && typeof skill.verification === 'object';
      if (hasVerification && skill.verified === false) {
        result.addWarning(`${path}.verified`, CODE_VERIFICATION, 'a verification block is present but verified is false');
      }
      if (skill.verified === true && !hasVerification) {
        result.addWarning(`${path}.verification`, CODE_VERIFICATION, 'verified is true but no verification details are provided');
      }
    });
  }

  _checkRepositoryProviders(data, result) {
    const projects = data.projects || [];
    projects.forEach((project, index) => {
      if (!project || typeof project !== 'object') return;
      const repository = project.repository;
      if (!repository || typeof repository !== 'object') return;
      if (repository.provider === 'github' && typeof repository.url === 'string' && !repository.url.includes('github.com')) {
        result.addWarning(`$.projects[${index}].repository.url`, CODE_REPOSITORY_PROVIDER, "repository provider is 'github' but the URL does not reference github.com");
      }
    });
  }

  _collectExtensions(instance, schema, root, path, result) {
    if (!schema || typeof schema !== 'object') return;
    const eff = effective(schema, root);
    if (instance && typeof instance === 'object' && !Array.isArray(instance)) {
      const properties = eff.properties || {};
      const additional = eff.additionalProperties === undefined ? true : eff.additionalProperties;
      if (additional !== false) {
        for (const key of Object.keys(instance)) {
          if (!(key in properties) && key !== '$defs') {
            result.addExtension(`${path}.${key}`, CODE_EXTENSION, 'non-standard extension field; preserved by DCP extension policy');
          }
        }
      }
      for (const [key, subSchema] of Object.entries(properties)) {
        if (key in instance) this._collectExtensions(instance[key], subSchema, root, `${path}.${key}`, result);
      }
      if (additional && typeof additional === 'object') {
        for (const [key, value] of Object.entries(instance)) {
          if (!(key in properties)) this._collectExtensions(value, additional, root, `${path}.${key}`, result);
        }
      }
    } else if (Array.isArray(instance)) {
      const itemsSchema = eff.items;
      if (itemsSchema && typeof itemsSchema === 'object') {
        instance.forEach((item, index) => this._collectExtensions(item, itemsSchema, root, `${path}[${index}]`, result));
      }
    }
  }
}

export function validate(data, schema = null, supportedVersion = SUPPORTED_DCP_VERSION) {
  return new DcpValidator(schema, supportedVersion).validate(data);
}

export function isValid(data, schema = null) {
  return new DcpValidator(schema).isValid(data);
}

export function loads(text) {
  try {
    return JSON.parse(text);
  } catch (err) {
    throw new DcpSyntaxError(`invalid JSON: ${err.message}`);
  }
}

export function load(filePath) {
  return loads(fs.readFileSync(filePath, 'utf8'));
}

export function dumps(data, indent = 2) {
  return `${JSON.stringify(data, null, indent)}\n`;
}

export function dump(data, filePath) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, dumps(data));
}
