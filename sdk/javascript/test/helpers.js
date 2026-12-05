import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(here, '../../../');
export const MANIFEST = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, 'test/manifest.json'), 'utf8'));

export function readDoc(rel) {
  return JSON.parse(fs.readFileSync(path.join(REPO_ROOT, rel), 'utf8'));
}

export function readText(rel) {
  return fs.readFileSync(path.join(REPO_ROOT, rel), 'utf8');
}

export function makeResponse(status, body, headers = {}, url = '') {
  const text = typeof body === 'string' ? body : JSON.stringify(body);
  return new Response(text, { status, headers: { ...headers, 'content-type': 'application/json' }, url });
}
