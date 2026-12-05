/**
 * A small, dependency-free cache with time-to-live (TTL) support.
 *
 * Two backends: MemoryCache (process-local) and FileCache (persisted JSON).
 * Entries carry the value, creation time, TTL, and an optional ETag for
 * conditional requests.
 */

import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';

export class CacheEntry {
  constructor({ value, createdAt, ttl, etag, source }) {
    this.value = value;
    this.createdAt = createdAt;
    this.ttl = ttl ?? null;
    this.etag = etag ?? null;
    this.source = source ?? null;
  }

  get expiresAt() {
    return this.ttl === null ? null : this.createdAt + this.ttl;
  }

  isFresh(now = Date.now() / 1000) {
    if (this.ttl === null) return true;
    return now < this.expiresAt;
  }
}

export class MemoryCache {
  constructor() {
    this._store = new Map();
  }

  get(key) {
    const entry = this._store.get(key);
    if (!entry) return null;
    if (!entry.isFresh()) {
      this._store.delete(key);
      return null;
    }
    return entry;
  }

  set(key, entry) {
    this._store.set(key, entry);
  }

  clear() {
    this._store.clear();
  }
}

export class FileCache {
  constructor(directory) {
    this._dir = directory;
    fs.mkdirSync(this._dir, { recursive: true });
  }

  _path(key) {
    const safe = key.replace(/[^A-Za-z0-9\-_.:]/g, '_').slice(0, 80);
    const digest = crypto.createHash('sha1').update(key).digest('hex').slice(0, 12);
    return path.join(this._dir, `${safe}_${digest}.json`);
  }

  get(key) {
    const file = this._path(key);
    if (!fs.existsSync(file)) return null;
    try {
      const raw = JSON.parse(fs.readFileSync(file, 'utf8'));
      const entry = new CacheEntry(raw);
      if (!entry.isFresh()) {
        try { fs.unlinkSync(file); } catch { /* ignore */ }
        return null;
      }
      return entry;
    } catch {
      return null;
    }
  }

  set(key, entry) {
    const file = this._path(key);
    const payload = JSON.stringify({
      value: entry.value,
      createdAt: entry.createdAt,
      ttl: entry.ttl,
      etag: entry.etag,
      source: entry.source,
    });
    // Atomic write: temp file + rename.
    const tmp = `${file}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, payload);
    fs.renameSync(tmp, file);
  }

  clear() {
    for (const name of fs.readdirSync(this._dir)) {
      if (name.endsWith('.json')) {
        try { fs.unlinkSync(path.join(this._dir, name)); } catch { /* ignore */ }
      }
    }
  }
}

export function defaultCacheDir() {
  const base = process.env.XDG_CACHE_HOME || path.join(os.homedir(), '.cache');
  return path.join(base, 'dcp');
}
