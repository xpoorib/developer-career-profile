/**
 * GitHub integration for DCP (JavaScript).
 *
 * Integrates with the official GitHub REST API for public repository data.
 * Same design constraints as the Python implementation: no auth required for
 * public data, manual repository selection, no skill inference from stars/forks,
 * core data never overwritten by sync, and rate-limit/caching handled via
 * conditional GETs and X-RateLimit headers. Tokens are held in memory only and
 * never written to a DCP document.
 */

import { httpGet } from './http.js';
import { MemoryCache, CacheEntry } from './cache.js';
import { sanitizeText } from './sanitize.js';
import { DcpGithubError, DcpGithubNotFoundError, DcpGithubRateLimitError } from './errors.js';

export const API_BASE = 'https://api.github.com';
export const API_VERSION = '2022-11-28';
export const USER_AGENT = 'dcp-sdk/javascript';
export const USER_TTL = 3600;
export const REPO_TTL = 21600;
export const MAX_REPO_PAGES = 10;

function nowIso() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

export class SyncReport {
  constructor() {
    this.synced = [];
    this.missing = [];
    this.errors = {};
  }
  toDict() {
    return { synced: [...this.synced], missing: [...this.missing], errors: { ...this.errors } };
  }
}

export class GitHubClient {
  constructor({ baseUrl = API_BASE, token = null, timeout = 15000, cache = null } = {}) {
    this.baseUrl = baseUrl.replace(/\/$/, '');
    this.token = token !== null ? token : (process.env.DCP_GITHUB_TOKEN || process.env.GITHUB_TOKEN || null);
    this.timeout = timeout;
    this.cache = cache || new MemoryCache();
  }

  _headers(etag) {
    const headers = {
      Accept: 'application/vnd.github+json',
      'User-Agent': USER_AGENT,
      'X-GitHub-Api-Version': API_VERSION,
    };
    if (this.token) headers.Authorization = `Bearer ${this.token}`;
    if (etag) headers['If-None-Match'] = etag;
    return headers;
  }

  _cacheKey(path, query) {
    return `github:${path}?${query}`;
  }

  _checkRateLimit(response, path) {
    const remaining = response.header('x-ratelimit-remaining');
    const reset = response.header('x-ratelimit-reset');
    if (response.status === 403 || response.status === 429 || remaining === '0') {
      const retryAfter = response.header('retry-after');
      const resetAt = reset ? new Date(Number(reset) * 1000).toISOString() : null;
      throw new DcpGithubRateLimitError(
        `GitHub API rate limit exhausted for ${path}` +
          (resetAt ? `; resets at ${resetAt}` : '') +
          (retryAfter ? `; retry after ${retryAfter}s` : ''),
      );
    }
  }

  _handleError(response, path) {
    if (response.status === 404) throw new DcpGithubNotFoundError(`GitHub resource not found: ${path}`);
    if (response.status === 401) throw new DcpGithubError('GitHub authentication failed; the token is invalid or expired');
    if (response.status === 403) throw new DcpGithubError(`GitHub API forbidden (403) for ${path}`);
    if (response.status >= 400) {
      const message = sanitizeText(response.text, 300);
      throw new DcpGithubError(`GitHub API error ${response.status} for ${path}: ${message}`);
    }
  }

  async _get(path, params = null, ttl = REPO_TTL) {
    const query = params ? new URLSearchParams(params).toString() : '';
    const url = `${this.baseUrl}${path}${query ? `?${query}` : ''}`;
    const key = this._cacheKey(path, query);

    const entry = this.cache.get(key);
    const response = await httpGet(url, { headers: this._headers(entry?.etag), timeout: this.timeout });

    if (response.status === 304 && entry) {
      return [entry.value, true];
    }
    this._checkRateLimit(response, path);
    this._handleError(response, path);

    const value = response.json();
    this.cache.set(key, new CacheEntry({ value, createdAt: Date.now() / 1000, ttl, etag: response.header('etag'), source: url }));
    return [value, false];
  }

  async getUser(username) {
    if (!username) throw new DcpGithubError('username must be a non-empty string');
    const [data] = await this._get(`/users/${username}`, null, USER_TTL);
    return data;
  }

  async listPublicRepos(username, { sort = 'updated', perPage = 100, type = 'owner' } = {}) {
    if (!username) throw new DcpGithubError('username must be a non-empty string');
    const [data] = await this._get(`/users/${username}/repos`, { sort, per_page: perPage, type }, REPO_TTL);
    return Array.isArray(data) ? data : [];
  }

  async listAllPublicRepos(username, maxPages = MAX_REPO_PAGES) {
    const repos = [];
    let page = 1;
    while (page <= maxPages) {
      const pageRepos = await this.listPublicRepos(username, { perPage: 100 });
      repos.push(...pageRepos);
      if (pageRepos.length < 100) break;
      page += 1;
    }
    return repos;
  }

  async getRepo(fullName) {
    if (!fullName || !fullName.includes('/')) throw new DcpGithubError("repository full_name must be in 'owner/name' form");
    const [data] = await this._get(`/repos/${fullName}`, null, REPO_TTL);
    return data;
  }

  async syncProjects(username, selectedRepos, { source = null } = {}) {
    const selected = [...selectedRepos];
    const report = new SyncReport();
    const projects = [];
    const retrievedAt = nowIso();

    const byName = new Map();
    try {
      const repos = await this.listAllPublicRepos(username);
      for (const repo of repos) {
        if (repo.full_name) byName.set(repo.full_name, repo);
      }
    } catch (err) {
      if (err instanceof DcpGithubNotFoundError) {
        report.errors[username] = 'GitHub user not found or not accessible';
        return [projects, report];
      }
      if (err instanceof DcpGithubRateLimitError) {
        report.errors[username] = `rate limited: ${err.message}`;
        return [projects, report];
      }
      throw err;
    }

    for (const fullName of selected) {
      let repo = byName.get(fullName);
      if (!repo) {
        try {
          repo = await this.getRepo(fullName);
        } catch (err) {
          if (err instanceof DcpGithubNotFoundError) {
            report.missing.push(fullName);
            continue;
          }
          if (err instanceof DcpGithubRateLimitError) {
            report.errors[fullName] = `rate limited: ${err.message}`;
            continue;
          }
          if (err instanceof DcpGithubError) {
            report.errors[fullName] = err.message;
            continue;
          }
          throw err;
        }
      }
      projects.push(this._mapRepoToProject(repo, retrievedAt, source));
      report.synced.push(fullName);
    }
    return [projects, report];
  }

  _mapRepoToProject(repo, retrievedAt, source) {
    const fullName = repo.full_name || repo.name || '';
    const htmlUrl = repo.html_url || repo.url || '';
    const languages = repo.language ? [repo.language] : [];
    for (const topic of repo.topics || []) {
      if (!languages.includes(topic)) languages.push(topic);
    }
    const project = {
      id: fullName,
      name: repo.name || fullName,
      description: sanitizeText(repo.description, 2000),
      repository: { url: htmlUrl, provider: 'github', id: fullName },
      metrics: {
        stars: repo.stargazers_count ?? 0,
        forks: repo.forks_count ?? 0,
        openIssues: repo.open_issues_count ?? 0,
        language: repo.language ?? null,
        updatedAt: repo.updated_at ?? null,
      },
      linkedData: {
        provider: 'github',
        source: source || htmlUrl,
        retrievedAt,
        status: 'synced',
      },
    };
    if (repo.homepage) project.demo = repo.homepage;
    if (languages.length) project.technologies = languages;
    return project;
  }
}

export function applySync(document, syncedProjects, { overwriteMetrics = true } = {}) {
  const result = structuredClone(document);
  if (!Array.isArray(result.projects)) result.projects = [];
  const projects = result.projects;

  const indexById = new Map();
  projects.forEach((project, i) => {
    if (!project || typeof project !== 'object') return;
    if (typeof project.id === 'string') indexById.set(project.id, i);
    const rid = project.repository && typeof project.repository.id === 'string' ? project.repository.id : null;
    if (rid && !indexById.has(rid)) indexById.set(rid, i);
  });

  for (const synced of syncedProjects) {
    if (!synced || typeof synced !== 'object') continue;
    const sid = synced.id;
    let target = typeof sid === 'string' ? indexById.get(sid) : undefined;
    if (target === undefined) {
      const rid = synced.repository && synced.repository.id;
      if (typeof rid === 'string') target = indexById.get(rid);
    }
    if (target !== undefined) {
      const existing = projects[target];
      if (synced.linkedData) existing.linkedData = synced.linkedData;
      if (synced.repository) {
        const mergedRepo = { ...synced.repository };
        if (existing.repository && existing.repository.url) mergedRepo.url = existing.repository.url;
        existing.repository = mergedRepo;
      }
      if (overwriteMetrics && synced.metrics) existing.metrics = synced.metrics;
    } else {
      projects.push(synced);
      indexById.set(sid, projects.length - 1);
    }
  }
  return result;
}

export async function syncDocument(document, username, selectedRepos, { client = null, source = null, overwriteMetrics = true } = {}) {
  const gh = client || new GitHubClient();
  const [projects, report] = await gh.syncProjects(username, selectedRepos, { source });
  const updated = applySync(document, projects, { overwriteMetrics });
  return [updated, report];
}
