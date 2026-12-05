/**
 * Low-level HTTP retrieval used by the GitHub and discovery integrations.
 *
 * Wraps the global `fetch` (Node 18+) with explicit timeouts, response size
 * limits, and predictable error types. SSRF protection lives in discovery.js,
 * which wraps these calls with DNS/IP validation. Trusted fixed hosts (such as
 * api.github.com) use this directly.
 */

import { DcpFetchError } from './errors.js';

export const DEFAULT_MAX_BYTES = 5 * 1024 * 1024;

export async function httpGet(url, { headers = {}, timeout = 15000, maxBytes = DEFAULT_MAX_BYTES, allowRedirects = true } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(url, {
      method: 'GET',
      headers,
      redirect: allowRedirects ? 'follow' : 'manual',
      signal: controller.signal,
    });

    if (response.redirected && !allowRedirects) {
      // fetch with 'manual' surfaces the 3xx; treat as a normal response.
    }

    const body = Buffer.from(await response.arrayBuffer());
    if (body.length > maxBytes) {
      throw new DcpFetchError(`response from ${url} exceeds ${maxBytes} bytes and was truncated`);
    }

    const respHeaders = {};
    for (const [k, v] of response.headers.entries()) {
      respHeaders[k.toLowerCase()] = v;
    }
    return {
      status: response.status,
      headers: respHeaders,
      body,
      url: response.url || url,
      text: body.toString('utf8'),
      json: () => JSON.parse(body.toString('utf8')),
      header: (name, def = undefined) => respHeaders[name.toLowerCase()] ?? def,
    };
  } catch (err) {
    if (err instanceof DcpFetchError) throw err;
    if (err.name === 'AbortError') {
      throw new DcpFetchError(`request to ${url} timed out after ${timeout}ms`);
    }
    throw new DcpFetchError(`request to ${url} failed: ${err.message || err}`);
  } finally {
    clearTimeout(timer);
  }
}
