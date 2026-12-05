/**
 * Website discovery and remote DCP profile retrieval (JavaScript).
 *
 * Implements the standard discovery endpoint and the rules in
 * specification/website-integration.md: resolution order (well-known, /dcp.json,
 * HTML pointer), SSRF protection, bounded retrieval, caching with ETag
 * revalidation, and source attribution.
 *
 * SSRF protection: every host is resolved and only globally routable addresses
 * are allowed. Private, loopback, link-local (incl. cloud metadata), multicast,
 * and reserved ranges are rejected. Redirects are re-validated at each hop.
 * A DNS-rebinding caveat applies (validation resolves, then the request
 * re-resolves); deployments needing a hard guarantee should also enforce egress
 * filtering.
 */

import http from 'node:http';
import https from 'node:https';
import dns from 'node:dns';
import { URL } from 'node:url';
import { DcpFetchError, DcpNotFoundError, DcpSecurityError, DcpValidationError, DcpSyntaxError } from './errors.js';
import { MemoryCache, CacheEntry } from './cache.js';
import { DcpValidator, loads } from './validator.js';

const DEFAULT_TIMEOUT = 10000;
const DEFAULT_MAX_BYTES = 2 * 1024 * 1024;
const DEFAULT_CACHE_TTL = 86400;
const MAX_REDIRECTS = 5;

const LINK_RE = /<link\b[^>]*\brel=["']dcp["'][^>]*>/gi;
const LINK_HREF_RE = /\bhref=["']([^"']+)["']/i;
const META_RE = /<meta\b[^>]*\bname=["']dcp["'][^>]*>/gi;
const META_CONTENT_RE = /\bcontent=["']([^"']+)["']/i;
const CACHE_CONTROL_MAX_AGE_RE = /max-age=(\d+)/i;

export class DiscoveryResult {
  constructor({ document, source, retrievedAt, cached = false, etag = null, cacheTtl = null, validation = null }) {
    this.document = document;
    this.source = source;
    this.retrievedAt = retrievedAt;
    this.cached = cached;
    this.etag = etag;
    this.cacheTtl = cacheTtl;
    this.validation = validation;
  }
  toDict() {
    return {
      source: this.source,
      retrievedAt: this.retrievedAt,
      cached: this.cached,
      etag: this.etag,
      cacheTtlSeconds: this.cacheTtl,
      valid: this.validation ? this.validation.valid : null,
      document: this.document,
    };
  }
}

// --------------------------------------------------------------------------- #
// SSRF / URL safety
// --------------------------------------------------------------------------- #

function ipv4IsGlobal(octets) {
  const [a, b, c] = octets;
  if (a === 0) return false; // 0.0.0.0/8
  if (a === 10) return false; // private
  if (a === 100 && b >= 64 && b <= 127) return false; // CGNAT 100.64/10
  if (a === 127) return false; // loopback
  if (a === 169 && b === 254) return false; // link-local (incl. cloud metadata)
  if (a === 172 && b >= 16 && b <= 31) return false; // private
  if (a === 192 && b === 0 && c === 0) return false; // IETF protocol
  if (a === 192 && b === 0 && c === 2) return false; // TEST-NET-1
  if (a === 192 && b === 168) return false; // private
  if (a === 198 && (b === 18 || b === 19)) return false; // benchmarking
  if (a === 198 && b === 51 && c === 100) return false; // TEST-NET-2
  if (a === 203 && b === 0 && c === 113) return false; // TEST-NET-3
  if (a >= 224) return false; // multicast (224/4) and reserved (240/4)
  return true;
}

function parseIpv6(ip) {
  // Expand an IPv6 address to 16 bytes, handling :: and IPv4-mapped tails.
  const parts = ip.split('::');
  if (parts.length > 2) return null;
  const head = parts[0] ? parts[0].split(':') : [];
  const tail = parts.length === 2 && parts[1] ? parts[1].split(':') : [];
  // A trailing dotted-quad is an IPv4 tail in the last group.
  const groups = [...head, ...(parts.length === 2 ? Array(8 - head.length - tail.length).fill('0') : []), ...tail];
  if (groups.length > 8) return null;
  const bytes = [];
  for (const g of groups) {
    if (g.includes('.')) {
      // IPv4-mapped: convert dotted quad to two hextets.
      const m = g.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
      if (!m) return null;
      const [a, b] = [Number(m[1]), Number(m[2])];
      const [c, d] = [Number(m[3]), Number(m[4])];
      bytes.push(a, b, c, d);
    } else {
      const val = parseInt(g, 16);
      if (Number.isNaN(val) || val < 0 || val > 0xffff) return null;
      bytes.push((val >> 8) & 0xff, val & 0xff);
    }
  }
  if (bytes.length !== 16) return null;
  return bytes;
}

function ipv6IsGlobal(bytes) {
  if (bytes.every((b) => b === 0)) return false; // ::
  if (bytes.slice(0, 15).every((b) => b === 0) && bytes[15] === 1) return false; // ::1
  if (bytes[0] === 0xff) return false; // ff00::/8 multicast
  if (bytes[0] === 0xfe && (bytes[1] & 0xc0) === 0x80) return false; // fe80::/10 link-local
  if ((bytes[0] & 0xfe) === 0xfc) return false; // fc00::/7 ULA
  if (bytes[0] === 0x20 && bytes[1] === 0x01 && bytes[2] === 0x0d && bytes[3] === 0xb8) return false; // 2001:db8::/32 documentation
  return true;
}

function ipIsGlobal(ip) {
  if (ip.includes(':')) {
    const bytes = parseIpv6(ip);
    return bytes ? ipv6IsGlobal(bytes) : false;
  }
  const m = ip.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (!m) return false;
  const octets = [Number(m[1]), Number(m[2]), Number(m[3]), Number(m[4])];
  if (octets.some((o) => o < 0 || o > 255)) return false;
  return ipv4IsGlobal(octets);
}

export async function isSafeUrl(url) {
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return [false, 'invalid URL'];
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return [false, `scheme ${JSON.stringify(parsed.protocol.replace(':', ''))} is not allowed (only http/https)`];
  }
  if (parsed.username || parsed.password) {
    return [false, 'URLs containing credentials are not allowed'];
  }
  const host = parsed.hostname;
  if (!host) return [false, 'URL has no host'];

  if (host.includes(':')) {
    // IPv6 literal (URL.hostname keeps brackets stripped; may include port).
    const ip = host;
    return ipIsGlobal(ip) ? [true, 'ok'] : [false, `address ${ip} is not globally routable`];
  }
  try {
    if (/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) {
      return ipIsGlobal(host) ? [true, 'ok'] : [false, `address ${host} is not globally routable`];
    }
  } catch {
    return [false, `could not parse host ${host}`];
  }

  // Resolve the hostname; require every address to be globally routable.
  let records;
  try {
    records = await dns.promises.lookup(host, { all: true });
  } catch (err) {
    return [false, `could not resolve host ${JSON.stringify(host)}: ${err.message}`];
  }
  if (!records || records.length === 0) {
    return [false, `host ${JSON.stringify(host)} resolved to no addresses`];
  }
  for (const record of records) {
    if (!ipIsGlobal(record.address)) {
      return [false, `host ${JSON.stringify(host)} resolves to non-global address ${record.address}`];
    }
  }
  return [true, 'ok'];
}

function rawGet(url, { headers = {}, timeout = DEFAULT_TIMEOUT, maxBytes = DEFAULT_MAX_BYTES } = {}) {
  return new Promise((resolve, reject) => {
    let parsed;
    try {
      parsed = new URL(url);
    } catch (err) {
      reject(new DcpFetchError(`invalid URL: ${url}`));
      return;
    }
    const lib = parsed.protocol === 'https:' ? https : http;
    const req = lib.request(
      url,
      { method: 'GET', headers, timeout },
      (res) => {
        const chunks = [];
        let total = 0;
        res.on('data', (chunk) => {
          total += chunk.length;
          if (total > maxBytes) {
            req.destroy();
            reject(new DcpFetchError(`response from ${url} exceeds ${maxBytes} bytes and was truncated`));
            return;
          }
          chunks.push(chunk);
        });
        res.on('end', () => {
          const respHeaders = {};
          for (const [k, v] of Object.entries(res.headers)) {
            respHeaders[k.toLowerCase()] = Array.isArray(v) ? v.join(', ') : v;
          }
          resolve({ status: res.statusCode, headers: respHeaders, body: Buffer.concat(chunks), url: res.responseUrl || url });
        });
        res.on('error', (err) => reject(new DcpFetchError(`response error from ${url}: ${err.message}`)));
      },
    );
    req.on('timeout', () => req.destroy(new Error('request timed out')));
    req.on('error', (err) => reject(new DcpFetchError(`request to ${url} failed: ${err.message}`)));
    req.end();
  });
}

export async function safeHttpGet(url, { headers = {}, timeout = DEFAULT_TIMEOUT, maxBytes = DEFAULT_MAX_BYTES, maxRedirects = MAX_REDIRECTS, transport = rawGet } = {}) {
  let current = url;
  let totalBytes = 0;
  for (let i = 0; i <= maxRedirects; i++) {
    const [safe, reason] = await isSafeUrl(current);
    if (!safe) throw new DcpSecurityError(`blocked unsafe URL ${JSON.stringify(current)}: ${reason}`);

    const response = await transport(current, { headers, timeout, maxBytes });
    totalBytes += response.body.length;
    if (totalBytes > maxBytes) {
      throw new DcpFetchError(`response exceeded ${maxBytes} bytes across redirects`);
    }

    const status = response.status;
    if ([301, 302, 303, 307, 308].includes(status)) {
      const location = response.headers.location;
      if (!location) throw new DcpFetchError(`redirect from ${current} missing Location header`);
      current = new URL(location, current).toString();
      headers = {};
      continue;
    }
    return { ...response, text: response.body.toString('utf8'), json: () => JSON.parse(response.body.toString('utf8')), header: (name, def = undefined) => response.headers[name.toLowerCase()] ?? def };
  }
  throw new DcpFetchError(`too many redirects (>${maxRedirects}) while fetching ${url}`);
}

// --------------------------------------------------------------------------- #
// Discovery
// --------------------------------------------------------------------------- #

function looksLikeDcpUrl(url) {
  const path = new URL(url).pathname.toLowerCase();
  return path.includes('.well-known/dcp.json') || path.endsWith('.dcp.json') || path.endsWith('/dcp.json');
}

function candidateUrls(siteUrl) {
  const parsed = new URL(siteUrl);
  const origin = `${parsed.protocol}//${parsed.host}`;
  return [`${origin}/.well-known/dcp.json`, `${origin}/dcp.json`];
}

function parseHtmlPointer(htmlText, baseUrl) {
  for (const linkTag of htmlText.match(LINK_RE) || []) {
    const href = LINK_HREF_RE.exec(linkTag);
    if (href) return new URL(href[1], baseUrl).toString();
  }
  for (const metaTag of htmlText.match(META_RE) || []) {
    const content = META_CONTENT_RE.exec(metaTag);
    if (content) {
      const value = content[1];
      if (value.startsWith('http://') || value.startsWith('https://')) return value;
      return new URL(value, baseUrl).toString();
    }
  }
  return null;
}

function ttlFromHeaders(headers, defaultTtl) {
  const cacheControl = headers.cache_control || '';
  const match = CACHE_CONTROL_MAX_AGE_RE.exec(cacheControl);
  return match ? Number(match[1]) : defaultTtl;
}

function nowIso() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function validateDocument(document, validator, requireValid) {
  const v = validator || new DcpValidator();
  const result = v.validate(document);
  if (requireValid && !result.valid) {
    throw new DcpValidationError('discovered document is not a valid DCP document', result);
  }
  return result.toDict();
}

export async function fetchProfile(url, { cache = null, timeout = DEFAULT_TIMEOUT, maxBytes = DEFAULT_MAX_BYTES, requireValid = true, defaultTtl = DEFAULT_CACHE_TTL, validator = null, transport = rawGet } = {}) {
  const store = cache || new MemoryCache();
  const key = `discovery:${url}`;
  const retrievedAt = nowIso();

  const entry = store.get(key);
  if (entry && entry.value !== null && entry.value !== undefined) {
    return new DiscoveryResult({
      document: entry.value, source: url, retrievedAt, cached: true, etag: entry.etag, cacheTtl: entry.ttl,
      validation: validateDocument(entry.value, validator, requireValid),
    });
  }

  const headers = { Accept: 'application/dcp+json, application/json' };
  if (entry && entry.etag) headers['If-None-Match'] = entry.etag;

  const response = await safeHttpGet(url, { headers, timeout, maxBytes, transport });

  if (response.status === 304 && entry) {
    return new DiscoveryResult({
      document: entry.value, source: url, retrievedAt, cached: true, etag: entry.etag, cacheTtl: entry.ttl,
      validation: validateDocument(entry.value, validator, requireValid),
    });
  }
  if (response.status === 404 || response.status === 410) {
    throw new DcpNotFoundError(`no DCP document at ${url} (HTTP ${response.status})`);
  }
  if (response.status >= 400) {
    throw new DcpFetchError(`failed to fetch DCP document from ${url} (HTTP ${response.status})`);
  }

  const contentType = response.header('content-type', '');
  if (contentType && !contentType.toLowerCase().includes('json') && !contentType.toLowerCase().includes('dcp')) {
    throw new DcpFetchError(`unexpected content-type ${JSON.stringify(contentType)} for DCP document at ${url}`);
  }

  const document = loads(response.text);
  const validation = validateDocument(document, validator, requireValid);

  const ttl = ttlFromHeaders(response.headers, defaultTtl);
  store.set(key, new CacheEntry({ value: document, createdAt: Date.now() / 1000, ttl, etag: response.header('etag'), source: url }));

  return new DiscoveryResult({ document, source: url, retrievedAt, cached: false, etag: response.header('etag'), cacheTtl: ttl, validation });
}

export async function discover(url, { cache = null, timeout = DEFAULT_TIMEOUT, maxBytes = DEFAULT_MAX_BYTES, requireValid = true, defaultTtl = DEFAULT_CACHE_TTL, validator = null, transport = rawGet } = {}) {
  if (looksLikeDcpUrl(url)) {
    return fetchProfile(url, { cache, timeout, maxBytes, requireValid, defaultTtl, validator, transport });
  }

  let lastError = null;
  for (const candidate of candidateUrls(url)) {
    try {
      return await fetchProfile(candidate, { cache, timeout, maxBytes, requireValid, defaultTtl, validator, transport });
    } catch (err) {
      if (err instanceof DcpNotFoundError) continue;
      if (err instanceof DcpSecurityError) throw err;
      if (err instanceof DcpValidationError) throw err;
      if (err instanceof DcpFetchError) {
        lastError = err;
        continue;
      }
      throw err;
    }
  }

  // Fallback: look for an HTML pointer on the site root.
  try {
    const rootResponse = await safeHttpGet(url, { timeout, maxBytes, transport });
    if (rootResponse.status < 400) {
      const pointer = parseHtmlPointer(rootResponse.text, url);
      if (pointer) {
        return await fetchProfile(pointer, { cache, timeout, maxBytes, requireValid, defaultTtl, validator, transport });
      }
    }
  } catch (err) {
    if (err instanceof DcpSecurityError) throw err;
    if (err instanceof DcpFetchError) lastError = err;
  }

  if (lastError) throw new DcpNotFoundError(`no DCP document discovered at ${url}: ${lastError.message}`);
  throw new DcpNotFoundError(`no DCP document discovered at ${url}`);
}
