import { test } from 'node:test';
import assert from 'node:assert/strict';
import dns from 'node:dns';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { discover, fetchProfile, isSafeUrl, DcpSecurityError, DcpNotFoundError, DcpValidationError, MemoryCache, FileCache } from '../src/index.js';

const VALID_DOC = {
  format: 'dcp', version: '1.0.0', profile: { name: 'Discovered' },
  skills: [], projects: [], experience: [], education: [], connections: [],
};

function withDns(addresses, fn) {
  const original = dns.promises.lookup;
  dns.promises.lookup = async () =>
    addresses.map((address) => ({ address, family: address.includes(':') ? 6 : 4 }));
  return (async () => {
    try {
      return await fn();
    } finally {
      dns.promises.lookup = original;
    }
  })();
}

function fakeTransport(routes) {
  const calls = [];
  const fn = async (url, opts) => {
    calls.push(url);
    for (const [predicate, resp] of routes) {
      if (predicate(url)) return resp;
    }
    return { status: 404, headers: {}, body: Buffer.from('{}'), url };
  };
  fn.calls = calls;
  return fn;
}

const resp = (status, body, headers = {}) => ({
  status,
  headers: Object.fromEntries(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v])),
  body: Buffer.from(typeof body === 'string' ? body : JSON.stringify(body)),
  url: '',
});

// --- SSRF ---------------------------------------------------------------------

test('blocks private and special addresses', async () => {
  for (const host of ['127.0.0.1', '10.0.0.1', '192.168.1.1', '172.16.0.1', '169.254.169.254', '::1', 'fc00::1']) {
    const [safe, reason] = await isSafeUrl(`http://${host}/x`);
    assert.equal(safe, false, `${host}: ${reason}`);
  }
});

test('blocks non-http schemes', async () => {
  for (const scheme of ['ftp', 'file', 'gopher']) {
    const [safe] = await isSafeUrl(`${scheme}://example.com/x`);
    assert.equal(safe, false);
  }
});

test('blocks credentials', async () => {
  const [safe] = await isSafeUrl('https://user:pass@example.com/x');
  assert.equal(safe, false);
});

test('allows public IPv4 literal', async () => {
  const [safe, reason] = await isSafeUrl('https://93.184.216.34/x');
  assert.equal(safe, true, reason);
});

test('allows public hostname via DNS', async () => {
  await withDns(['93.184.216.34'], async () => {
    const [safe, reason] = await isSafeUrl('https://example.com/x');
    assert.equal(safe, true, reason);
  });
});

test('blocks hostname resolving to private', async () => {
  await withDns(['10.0.0.5'], async () => {
    const [safe] = await isSafeUrl('https://internal.example.com/x');
    assert.equal(safe, false);
  });
});

test('discover blocks private host before transport', async () => {
  const transport = fakeTransport([]);
  await assert.rejects(() => discover('http://127.0.0.1/.well-known/dcp.json', { transport }), DcpSecurityError);
  assert.equal(transport.calls.length, 0);
});

// --- Resolution ---------------------------------------------------------------

test('well-known found', async () => {
  const transport = fakeTransport([
    [(u) => u.endsWith('/.well-known/dcp.json'), resp(200, VALID_DOC, { etag: 'W/1' })],
  ]);
  await withDns(['93.184.216.34'], async () => {
    const result = await discover('https://example.com', { transport });
    assert.equal(result.source, 'https://example.com/.well-known/dcp.json');
    assert.equal(result.cached, false);
    assert.equal(result.document.profile.name, 'Discovered');
  });
});

test('falls back to /dcp.json', async () => {
  const transport = fakeTransport([
    [(u) => u.endsWith('/dcp.json') && !u.includes('.well-known'), resp(200, VALID_DOC)],
  ]);
  await withDns(['93.184.216.34'], async () => {
    const result = await discover('https://example.com', { transport });
    assert.equal(result.source, 'https://example.com/dcp.json');
  });
});

test('falls back to HTML pointer', async () => {
  const html = '<html><head><link rel="dcp" href="/profile.dcp.json"></head></html>';
  const transport = fakeTransport([
    [(u) => u === 'https://example.com' || u.endsWith('example.com'), resp(200, html, { 'content-type': 'text/html' })],
    [(u) => u.endsWith('profile.dcp.json'), resp(200, VALID_DOC)],
  ]);
  await withDns(['93.184.216.34'], async () => {
    const result = await discover('https://example.com', { transport });
    assert.equal(result.source, 'https://example.com/profile.dcp.json');
  });
});

test('not found raises', async () => {
  const transport = fakeTransport([]);
  await withDns(['93.184.216.34'], async () => {
    await assert.rejects(() => discover('https://example.com', { transport }), DcpNotFoundError);
  });
});

test('direct dcp url fetched', async () => {
  const transport = fakeTransport([
    [(u) => u.endsWith('.dcp.json'), resp(200, VALID_DOC)],
  ]);
  await withDns(['93.184.216.34'], async () => {
    const result = await discover('https://example.com/me.dcp.json', { transport });
    assert.equal(result.source, 'https://example.com/me.dcp.json');
  });
});

test('invalid document raises validation error', async () => {
  const bad = { version: '1.0.0', profile: { name: 'X' } };
  const transport = fakeTransport([
    [(u) => u.endsWith('/.well-known/dcp.json'), resp(200, bad)],
  ]);
  await withDns(['93.184.216.34'], async () => {
    await assert.rejects(() => discover('https://example.com', { transport }), DcpValidationError);
  });
});

// --- Caching ------------------------------------------------------------------

test('second fetch uses cache', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'dcp-disc-'));
  try {
    const cache = new FileCache(dir);
    const transport = fakeTransport([
      [(u) => u.endsWith('/.well-known/dcp.json'), resp(200, VALID_DOC, { etag: 'W/1' })],
    ]);
    await withDns(['93.184.216.34'], async () => {
      const first = await fetchProfile('https://example.com/.well-known/dcp.json', { cache, transport });
      assert.equal(first.cached, false);
      const callsAfterFirst = transport.calls.length;
      const second = await fetchProfile('https://example.com/.well-known/dcp.json', { cache, transport });
      assert.equal(second.cached, true);
      assert.equal(transport.calls.length, callsAfterFirst, 'second fetch should not hit the network');
    });
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
