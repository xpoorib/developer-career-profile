import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { MemoryCache, FileCache, CacheEntry } from '../src/index.js';

test('memory cache set/get and expiry', () => {
  const cache = new MemoryCache();
  cache.set('k', new CacheEntry({ value: 1, createdAt: Date.now() / 1000, ttl: 60 }));
  assert.equal(cache.get('k').value, 1);
  cache.set('k', new CacheEntry({ value: 1, createdAt: Date.now() / 1000 - 100, ttl: 60 }));
  assert.equal(cache.get('k'), null);
  cache.set('k', new CacheEntry({ value: 1, createdAt: Date.now() / 1000 - 100000, ttl: null }));
  assert.notEqual(cache.get('k'), null);
});

test('memory cache clear', () => {
  const cache = new MemoryCache();
  cache.set('k', new CacheEntry({ value: 1, createdAt: Date.now() / 1000, ttl: 60 }));
  cache.clear();
  assert.equal(cache.get('k'), null);
});

test('file cache round-trip', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dcp-cache-'));
  try {
    const cache = new FileCache(dir);
    cache.set('user:octocat', new CacheEntry({ value: { login: 'octocat' }, createdAt: Date.now() / 1000, ttl: 60, etag: 'W/x' }));
    const entry = cache.get('user:octocat');
    assert.deepEqual(entry.value, { login: 'octocat' });
    assert.equal(entry.etag, 'W/x');
    cache.clear();
    assert.equal(cache.get('user:octocat'), null);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('file cache expired entry removed', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dcp-cache-'));
  try {
    const cache = new FileCache(dir);
    cache.set('k', new CacheEntry({ value: 1, createdAt: Date.now() / 1000 - 100, ttl: 60 }));
    assert.equal(cache.get('k'), null);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('file cache handles unsafe key characters', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dcp-cache-'));
  try {
    const cache = new FileCache(dir);
    const key = 'weird/../key:with spaces';
    cache.set(key, new CacheEntry({ value: 1, createdAt: Date.now() / 1000, ttl: 60 }));
    assert.notEqual(cache.get(key), null);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
