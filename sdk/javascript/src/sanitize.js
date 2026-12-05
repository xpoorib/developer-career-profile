/**
 * Sanitization helpers for untrusted, externally-sourced content.
 *
 * External data (GitHub, websites, remote profiles) is untrusted input. These
 * helpers normalize and bound free text and HTML-escape it for safe rendering.
 */

const CONTROL_RE = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g;
const WS_RE = /[ \t\r\f\v]+/g;
const MULTI_NEWLINE_RE = /\n{3,}/g;

export const DEFAULT_MAX_LENGTH = 5000;

export function sanitizeText(value, maxLength = DEFAULT_MAX_LENGTH) {
  if (value === null || value === undefined) return '';
  let text = typeof value === 'string' ? value : String(value);
  text = text.replace(CONTROL_RE, '');
  text = text.replace(WS_RE, ' ');
  text = text.replace(MULTI_NEWLINE_RE, '\n\n');
  text = text.trim();
  if (maxLength !== null && text.length > maxLength) {
    text = text.slice(0, Math.max(0, maxLength - 1)).replace(/\s+$/, '') + '…';
  }
  return text;
}

export function escapeHtml(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function sanitizeHtml(value, maxLength = DEFAULT_MAX_LENGTH) {
  return escapeHtml(sanitizeText(value, maxLength));
}
