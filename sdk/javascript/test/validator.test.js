import { test } from 'node:test';
import assert from 'node:assert/strict';
import { validate, loadSchema } from '../src/index.js';

function baseDoc(overrides = {}) {
  return {
    format: 'dcp',
    version: '1.0.0',
    profile: { name: 'A' },
    skills: [],
    projects: [],
    experience: [],
    education: [],
    connections: [],
    ...overrides,
  };
}

test('schema is a valid Draft 2020-12 document', () => {
  const schema = loadSchema();
  assert.equal(schema.$schema, 'https://json-schema.org/draft/2020-12/schema');
  assert.ok(schema.$defs);
});

test('duplicate skill id', () => {
  const doc = baseDoc({
    skills: [
      { id: 's1', name: 'Go', category: 'language', level: 'advanced' },
      { id: 's1', name: 'Rust', category: 'language', level: 'beginner' },
    ],
  });
  const result = validate(doc);
  assert.equal(result.valid, false);
  assert.ok(result.errors.some((e) => e.code === 'DUPLICATE_ID'));
});

test('date range across collections', () => {
  const doc = baseDoc({
    experience: [{ id: 'e1', role: 'E', organization: 'O', startDate: '2024-01-01', endDate: '2023-01-01' }],
  });
  const result = validate(doc);
  assert.equal(result.valid, false);
  assert.ok(result.errors.some((e) => e.code === 'DATE_RANGE'));
});

test('current with endDate is a warning, not an error', () => {
  const doc = baseDoc({
    experience: [{ id: 'e1', role: 'E', organization: 'O', startDate: '2023-01-01', current: true, endDate: '2024-01-01' }],
  });
  const result = validate(doc);
  assert.equal(result.valid, true);
  assert.ok(result.warnings.some((w) => w.code === 'CURRENT_WITH_END_DATE'));
});

test('verification consistency warning', () => {
  const doc = baseDoc({ skills: [{ id: 's1', name: 'Go', category: 'language', level: 'advanced', verified: true }] });
  const result = validate(doc);
  assert.equal(result.valid, true);
  assert.ok(result.warnings.some((w) => w.code === 'VERIFICATION'));
});

test('repository provider mismatch warning', () => {
  const doc = baseDoc({ projects: [{ id: 'p1', name: 'X', repository: { url: 'https://gitlab.com/x/y', provider: 'github' } }] });
  const result = validate(doc);
  assert.equal(result.valid, true);
  assert.ok(result.warnings.some((w) => w.code === 'REPOSITORY_PROVIDER_MISMATCH'));
});

test('unknown fields are extensions, not errors', () => {
  const doc = baseDoc({
    availability: 'open-to-work',
    profile: { name: 'A', 'x-role': 'engineer' },
    projects: [{ id: 'p1', name: 'X', metrics: { stars: 1 } }],
  });
  const result = validate(doc);
  assert.equal(result.valid, true);
  const paths = result.extensions.map((e) => e.path);
  assert.ok(paths.includes('$.availability'));
  assert.ok(paths.includes('$.profile.x-role'));
  assert.ok(paths.includes('$.projects[0].metrics'));
});

test('root not an object', () => {
  const result = validate([{ format: 'dcp' }]);
  assert.equal(result.valid, false);
  assert.ok(result.errors.some((e) => e.code === 'SCHEMA'));
});
