import { test } from 'node:test';
import assert from 'node:assert/strict';
import { DcpValidator, loads } from '../src/index.js';
import { MANIFEST, readDoc, readText } from './helpers.js';

const validator = new DcpValidator();

test('valid corpus documents pass', () => {
  for (const rel of MANIFEST.valid) {
    const result = validator.validate(readDoc(rel));
    assert.equal(result.valid, true, `${rel} should be valid: ${JSON.stringify(result.errors)}`);
  }
});

test('invalid corpus documents fail with expected codes', () => {
  for (const entry of MANIFEST.invalid) {
    const text = readText(entry.file);
    if (entry.syntax) {
      assert.throws(() => loads(text), /invalid JSON/, `${entry.file} should be malformed`);
      continue;
    }
    const doc = loads(text);
    const result = validator.validate(doc);
    assert.equal(result.valid, false, `${entry.file} should be invalid`);
    if (entry.code) {
      const codes = result.errors.map((e) => e.code);
      assert.ok(codes.includes(entry.code), `${entry.file} expected ${entry.code}, got ${codes}`);
    }
  }
});
