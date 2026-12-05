import { test } from 'node:test';
import assert from 'node:assert/strict';
import { sanitizeText, escapeHtml, sanitizeHtml } from '../src/index.js';

test('sanitizeText strips control characters and collapses whitespace', () => {
  assert.equal(sanitizeText('hello\x00\x07world'), 'helloworld');
  assert.equal(sanitizeText('a   b\tc'), 'a b c');
});

test('sanitizeText truncates with ellipsis', () => {
  const out = sanitizeText('abcdefghij', 5);
  assert.equal(out, 'abcd…');
  assert.equal(out.length, 5);
});

test('sanitizeText handles null/non-string', () => {
  assert.equal(sanitizeText(null), '');
  assert.equal(sanitizeText(42), '42');
});

test('escapeHtml escapes markup and quotes', () => {
  assert.equal(escapeHtml('<script>alert(1)</script>'), '&lt;script&gt;alert(1)&lt;/script&gt;');
  assert.equal(escapeHtml('"x"'), '&quot;x&quot;');
});

test('sanitizeHtml escapes external markup', () => {
  const out = sanitizeHtml('<b>bold</b> & <script>x</script>');
  assert.ok(!out.includes('<b>'));
  assert.ok(out.includes('&lt;b&gt;'));
  assert.ok(out.includes('&lt;script&gt;'));
});
