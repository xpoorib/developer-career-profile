/**
 * A small, dependency-free JSON Schema validator (Draft 2020-12).
 *
 * Implements the same bounded keyword subset as the Python implementation. It
 * is not a general-purpose JSON Schema engine; the trade-off (small, auditable,
 * dependency-free, offline-testable) is deliberate and documented. The DCP
 * schema itself is a fully valid Draft 2020-12 document that any conformant
 * engine can also validate.
 *
 * Implemented keywords: $ref, $defs, type, enum, const, properties, required,
 * additionalProperties, items, prefixItems, minItems, maxItems, uniqueItems,
 * minLength, maxLength, pattern, format, minimum, maximum, exclusiveMinimum,
 * exclusiveMaximum, multipleOf, minProperties, maxProperties, allOf, anyOf,
 * oneOf, not, if/then/else, dependentRequired, dependentSchemas.
 *
 * Formats asserted: uri, email, date-time, date, hostname. Unknown formats are
 * annotations and assert nothing (Draft 2020-12 default).
 */

const TYPE_CHECKS = {
  object: (v) => v && typeof v === 'object' && !Array.isArray(v),
  array: (v) => Array.isArray(v),
  string: (v) => typeof v === 'string',
  number: (v) => typeof v === 'number' && Number.isFinite(v),
  integer: (v) => typeof v === 'number' && Number.isFinite(v) && Number.isInteger(v),
  boolean: (v) => typeof v === 'boolean',
  null: (v) => v === null,
};

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const URI_RE = /^[A-Za-z][A-Za-z0-9+.\-]*:[^\s]*$/;
const HOSTNAME_RE = /^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)*$/;
const DATE_RE = /^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;

function isDateTime(value) {
  if (typeof value !== 'string' || !value.toUpperCase().includes('T')) return false;
  const normalized = value.endsWith('Z') ? value.replace('Z', '+00:00') : value;
  const ms = Date.parse(normalized);
  return !Number.isNaN(ms);
}

function checkFormat(value, fmt) {
  if (fmt === 'email') return EMAIL_RE.test(value);
  if (fmt === 'uri') return URI_RE.test(value) && !value.includes(' ');
  if (fmt === 'hostname') return HOSTNAME_RE.test(value);
  if (fmt === 'date') {
    if (!DATE_RE.test(value)) return false;
    const ms = Date.parse(`${value}T00:00:00Z`);
    return !Number.isNaN(ms);
  }
  if (fmt === 'date-time') return isDateTime(value);
  return null; // unknown format: annotation only
}

function parsePointer(pointer) {
  if (pointer === '' || pointer === '/') return [];
  return pointer.split('/').slice(1).map((p) => p.replace(/~1/g, '/').replace(/~0/g, '~'));
}

export function resolveRef(ref, root) {
  if (!ref.startsWith('#')) {
    throw new Error(`only local '#/...' refs are supported, got: ${JSON.stringify(ref)}`);
  }
  let target = root;
  for (const part of parsePointer(ref.slice(1))) {
    if (target && typeof target === 'object' && !Array.isArray(target)) {
      if (!(part in target)) throw new Error(`reference target not found in schema: ${JSON.stringify(ref)}`);
      target = target[part];
    } else if (Array.isArray(target)) {
      target = target[Number(part)];
    } else {
      throw new Error(`reference target not found in schema: ${JSON.stringify(ref)}`);
    }
  }
  if (!target || typeof target !== 'object') {
    throw new Error(`reference target is not a schema object: ${JSON.stringify(ref)}`);
  }
  return target;
}

function deepEqual(a, b) {
  if (typeof a === 'number' && typeof b === 'number') return a === b;
  if (a === null || b === null) return a === b;
  if (typeof a !== typeof b) return false;
  if (Array.isArray(a)) {
    if (!Array.isArray(b) || a.length !== b.length) return false;
    return a.every((x, i) => deepEqual(x, b[i]));
  }
  if (typeof a === 'object') {
    const ak = Object.keys(a);
    const bk = Object.keys(b);
    if (ak.length !== bk.length) return false;
    return ak.every((k) => deepEqual(a[k], b[k]));
  }
  return a === b;
}

function canonical(value) {
  return JSON.stringify(value, Object.keys(value || {}).sort());
}

function hasErrors(instance, schema, root) {
  const issues = [];
  validate(instance, schema, root, '$', issues);
  return issues.length > 0;
}

function validate(instance, schema, root, path, issues) {
  if (!schema || typeof schema !== 'object') return;

  if (schema.$ref) {
    const resolved = resolveRef(schema.$ref, root);
    validate(instance, resolved, root, path, issues);
    const siblings = { ...schema };
    delete siblings.$ref;
    if (Object.keys(siblings).length) validate(instance, siblings, root, path, issues);
    return;
  }

  for (const sub of schema.allOf || []) validate(instance, sub, root, path, issues);

  if (schema.anyOf) {
    if (!schema.anyOf.some((sub) => !hasErrors(instance, sub, root))) {
      issues.push({ path, message: 'value does not match any of the anyOf schemas', keyword: 'anyOf' });
    }
  }
  if (schema.oneOf) {
    const matches = schema.oneOf.filter((sub) => !hasErrors(instance, sub, root)).length;
    if (matches !== 1) {
      issues.push({ path, message: `value matches ${matches} oneOf schemas, expected exactly 1`, keyword: 'oneOf' });
    }
  }
  if (schema.not) {
    if (!hasErrors(instance, schema.not, root)) {
      issues.push({ path, message: "value must not match the 'not' schema", keyword: 'not' });
    }
  }
  if (schema.if) {
    if (!hasErrors(instance, schema.if, root)) {
      if (schema.then) validate(instance, schema.then, root, path, issues);
    } else if (schema.else) {
      validate(instance, schema.else, root, path, issues);
    }
  }

  if (schema.type) {
    const types = Array.isArray(schema.type) ? schema.type : [schema.type];
    if (!types.some((t) => TYPE_CHECKS[t] && TYPE_CHECKS[t](instance))) {
      issues.push({ path, message: `expected type ${types.join('/')}, got ${Array.isArray(instance) ? 'array' : typeof instance}`, keyword: 'type' });
    }
  }

  if (schema.enum && !schema.enum.some((opt) => deepEqual(instance, opt))) {
    issues.push({ path, message: 'value is not one of the allowed enum values', keyword: 'enum' });
  }
  if (schema.const && !deepEqual(instance, schema.const)) {
    issues.push({ path, message: `value must be the constant ${JSON.stringify(schema.const)}`, keyword: 'const' });
  }

  if (typeof instance === 'string') {
    if (schema.minLength !== undefined && instance.length < schema.minLength) {
      issues.push({ path, message: `string shorter than minLength ${schema.minLength}`, keyword: 'minLength' });
    }
    if (schema.maxLength !== undefined && instance.length > schema.maxLength) {
      issues.push({ path, message: `string longer than maxLength ${schema.maxLength}`, keyword: 'maxLength' });
    }
    if (schema.pattern && !new RegExp(schema.pattern).test(instance)) {
      issues.push({ path, message: 'string does not match pattern', keyword: 'pattern' });
    }
    if (schema.format) {
      const result = checkFormat(instance, schema.format);
      if (result === false) {
        issues.push({ path, message: `string is not a valid ${schema.format}`, keyword: 'format' });
      }
    }
  }

  if (typeof instance === 'number' && Number.isFinite(instance)) {
    if (schema.minimum !== undefined && instance < schema.minimum) {
      issues.push({ path, message: `value below minimum ${schema.minimum}`, keyword: 'minimum' });
    }
    if (schema.maximum !== undefined && instance > schema.maximum) {
      issues.push({ path, message: `value above maximum ${schema.maximum}`, keyword: 'maximum' });
    }
    if (schema.exclusiveMinimum !== undefined && instance <= schema.exclusiveMinimum) {
      issues.push({ path, message: 'value not greater than exclusiveMinimum', keyword: 'exclusiveMinimum' });
    }
    if (schema.exclusiveMaximum !== undefined && instance >= schema.exclusiveMaximum) {
      issues.push({ path, message: 'value not less than exclusiveMaximum', keyword: 'exclusiveMaximum' });
    }
    if (schema.multipleOf !== undefined) {
      const q = instance / schema.multipleOf;
      if (Math.abs(q - Math.round(q)) > 1e-9) {
        issues.push({ path, message: `value is not a multiple of ${schema.multipleOf}`, keyword: 'multipleOf' });
      }
    }
  }

  if (instance && typeof instance === 'object' && !Array.isArray(instance)) {
    const properties = schema.properties || {};
    const required = schema.required || [];
    for (const key of required) {
      if (!(key in instance)) {
        issues.push({ path, message: `missing required property ${JSON.stringify(key)}`, keyword: 'required' });
      }
    }
    const patternProperties = schema.patternProperties || {};
    const additional = schema.additionalProperties === undefined ? true : schema.additionalProperties;
    for (const [key, value] of Object.entries(instance)) {
      const propSchema = properties[key];
      if (propSchema) {
        validate(value, propSchema, root, `${path}.${key}`, issues);
      } else if (additional === false) {
        const matched = Object.keys(patternProperties).some((p) => new RegExp(p).test(key));
        if (!matched) {
          issues.push({ path, message: `additional property ${JSON.stringify(key)} is not allowed`, keyword: 'additionalProperties' });
        }
      } else if (additional && typeof additional === 'object') {
        const matched = Object.keys(patternProperties).some((p) => new RegExp(p).test(key));
        if (!matched) validate(value, additional, root, `${path}.${key}`, issues);
      }
    }
    if (schema.minProperties !== undefined && Object.keys(instance).length < schema.minProperties) {
      issues.push({ path, message: 'object has fewer properties than minProperties', keyword: 'minProperties' });
    }
    if (schema.maxProperties !== undefined && Object.keys(instance).length > schema.maxProperties) {
      issues.push({ path, message: 'object has more properties than maxProperties', keyword: 'maxProperties' });
    }
    const dependentRequired = schema.dependentRequired || {};
    for (const [key, deps] of Object.entries(dependentRequired)) {
      if (key in instance) {
        for (const dep of deps) {
          if (!(dep in instance)) {
            issues.push({ path, message: `property ${JSON.stringify(key)} requires dependent property ${JSON.stringify(dep)}`, keyword: 'dependentRequired' });
          }
        }
      }
    }
    for (const [key, subSchema] of Object.entries(schema.dependentSchemas || {})) {
      if (key in instance) validate(instance, subSchema, root, path, issues);
    }
  }

  if (Array.isArray(instance)) {
    if (schema.minItems !== undefined && instance.length < schema.minItems) {
      issues.push({ path, message: 'array has fewer items than minItems', keyword: 'minItems' });
    }
    if (schema.maxItems !== undefined && instance.length > schema.maxItems) {
      issues.push({ path, message: 'array has more items than maxItems', keyword: 'maxItems' });
    }
    if (schema.uniqueItems) {
      const seen = new Set();
      for (const item of instance) {
        const marker = canonical(item);
        if (seen.has(marker)) {
          issues.push({ path, message: 'array items are not unique', keyword: 'uniqueItems' });
          break;
        }
        seen.add(marker);
      }
    }
    const prefixItems = schema.prefixItems;
    const itemsSchema = schema.items;
    for (let i = 0; i < instance.length; i++) {
      const itemPath = `${path}[${i}]`;
      if (prefixItems && i < prefixItems.length) {
        validate(instance[i], prefixItems[i], root, itemPath, issues);
      } else if (itemsSchema) {
        validate(instance[i], itemsSchema, root, itemPath, issues);
      }
    }
  }
}

export function iterErrors(instance, schema, root = null) {
  const effectiveRoot = root || schema;
  const issues = [];
  validate(instance, schema, effectiveRoot, '$', issues);
  return issues;
}

export function validateSchema(instance, schema) {
  return iterErrors(instance, schema).length === 0;
}
