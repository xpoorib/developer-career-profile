import { test } from 'node:test';
import assert from 'node:assert/strict';
import { GitHubClient, applySync, syncDocument, DcpGithubNotFoundError, DcpGithubRateLimitError } from '../src/index.js';
import { makeResponse } from './helpers.js';

const USER = { login: 'octocat', name: 'The Octocat', html_url: 'https://github.com/octocat' };

const REPOS = [
  {
    full_name: 'octocat/alpha', name: 'alpha', description: 'Alpha project',
    html_url: 'https://github.com/octocat/alpha', homepage: 'https://alpha.example.com',
    language: 'Go', topics: ['cli', 'go'], stargazers_count: 42, forks_count: 5,
    open_issues_count: 1, updated_at: '2026-11-20T00:00:00Z', url: 'https://api.github.com/repos/octocat/alpha',
  },
  {
    full_name: 'octocat/beta', name: 'beta', description: null,
    html_url: 'https://github.com/octocat/beta', homepage: null, language: 'Python',
    topics: [], stargazers_count: 7, forks_count: 0, open_issues_count: 0,
    updated_at: '2026-11-19T00:00:00Z', url: 'https://api.github.com/repos/octocat/beta',
  },
];

function fakeFetch({ rateLimited = false } = {}) {
  return async (url) => {
    if (rateLimited) {
      return makeResponse(403, { message: 'API rate limit exceeded' }, {
        'x-ratelimit-remaining': '0', 'x-ratelimit-reset': '9999999999',
      }, url);
    }
    const path = new URL(url).pathname;
    if (path.startsWith('/users/') && path.endsWith('/repos')) {
      const username = path.split('/')[2];
      const filtered = REPOS.filter((r) => r.full_name.startsWith(username + '/'));
      return makeResponse(200, filtered, { etag: 'W/repos' }, url);
    }
    if (path.startsWith('/users/')) {
      const username = path.split('/')[2];
      return makeResponse(200, { login: username, ...USER }, { etag: 'W/user' }, url);
    }
    if (path.startsWith('/repos/')) {
      const full = path.slice('/repos/'.length);
      const repo = REPOS.find((r) => r.full_name === full);
      if (repo) return makeResponse(200, repo, { etag: 'W/repo' }, url);
      return makeResponse(404, { message: 'Not Found' }, {}, url);
    }
    return makeResponse(404, { message: 'Not Found' }, {}, url);
  };
}

function withFetch(fn) {
  const original = globalThis.fetch;
  globalThis.fetch = fn;
  return () => { globalThis.fetch = original; };
}

test('getUser', async () => {
  const restore = withFetch(fakeFetch());
  try {
    const data = await new GitHubClient().getUser('octocat');
    assert.equal(data.login, 'octocat');
  } finally { restore(); }
});

test('listPublicRepos', async () => {
  const restore = withFetch(fakeFetch());
  try {
    const repos = await new GitHubClient().listPublicRepos('octocat');
    assert.equal(repos.length, 2);
  } finally { restore(); }
});

test('getRepo not found', async () => {
  const restore = withFetch(fakeFetch());
  try {
    await assert.rejects(() => new GitHubClient().getRepo('octocat/ghost'), DcpGithubNotFoundError);
  } finally { restore(); }
});

test('rate limit raises', async () => {
  const restore = withFetch(fakeFetch({ rateLimited: true }));
  try {
    await assert.rejects(() => new GitHubClient().getUser('octocat'), DcpGithubRateLimitError);
  } finally { restore(); }
});

test('syncProjects maps selected repos', async () => {
  const restore = withFetch(fakeFetch());
  try {
    const [projects, report] = await new GitHubClient().syncProjects('octocat', ['octocat/alpha']);
    assert.deepEqual(report.synced, ['octocat/alpha']);
    assert.equal(projects.length, 1);
    const p = projects[0];
    assert.equal(p.id, 'octocat/alpha');
    assert.equal(p.repository.provider, 'github');
    assert.equal(p.linkedData.status, 'synced');
    assert.equal(p.metrics.stars, 42);
    assert.equal(p.demo, 'https://alpha.example.com');
    assert.ok(p.technologies.includes('Go'));
  } finally { restore(); }
});

test('syncProjects records missing repos', async () => {
  const restore = withFetch(fakeFetch());
  try {
    const [projects, report] = await new GitHubClient().syncProjects('octocat', ['octocat/ghost']);
    assert.deepEqual(report.missing, ['octocat/ghost']);
    assert.equal(projects.length, 0);
  } finally { restore(); }
});

test('syncProjects only includes selected', async () => {
  const restore = withFetch(fakeFetch());
  try {
    const [projects] = await new GitHubClient().syncProjects('octocat', ['octocat/beta']);
    assert.deepEqual(projects.map((p) => p.id), ['octocat/beta']);
  } finally { restore(); }
});

test('applySync preserves manual fields', () => {
  const doc = {
    format: 'dcp', version: '1.0.0', profile: { name: 'A' }, skills: [],
    projects: [{ id: 'octocat/alpha', name: 'My Custom Alpha Name', description: 'Manual', role: 'owner', featured: true, repository: { url: 'https://github.com/octocat/alpha', provider: 'github' } }],
    experience: [], education: [], connections: [],
  };
  const synced = {
    id: 'octocat/alpha', name: 'alpha', description: 'GitHub description',
    repository: { url: 'https://github.com/octocat/alpha', provider: 'github', id: 'octocat/alpha' },
    metrics: { stars: 42 },
    linkedData: { provider: 'github', retrievedAt: '2026-12-01T00:00:00Z', status: 'synced' },
  };
  const updated = applySync(doc, [synced]);
  const project = updated.projects[0];
  assert.equal(project.name, 'My Custom Alpha Name');
  assert.equal(project.description, 'Manual');
  assert.equal(project.role, 'owner');
  assert.equal(project.linkedData.status, 'synced');
  assert.equal(project.metrics.stars, 42);
});

test('applySync adds new project', () => {
  const doc = { format: 'dcp', version: '1.0.0', profile: { name: 'A' }, skills: [], projects: [], experience: [], education: [], connections: [] };
  const updated = applySync(doc, [{ id: 'octocat/beta', name: 'beta', linkedData: { provider: 'github', retrievedAt: 'x', status: 'synced' } }]);
  assert.equal(updated.projects.length, 1);
  assert.equal(updated.projects[0].id, 'octocat/beta');
});

test('syncDocument does not store token', async () => {
  const restore = withFetch(fakeFetch());
  try {
    const doc = { format: 'dcp', version: '1.0.0', profile: { name: 'A' }, skills: [], projects: [], experience: [], education: [], connections: [] };
    const [updated, report] = await syncDocument(doc, 'octocat', ['octocat/alpha'], { client: new GitHubClient({ token: 'ghp_SECRET' }) });
    assert.ok(!JSON.stringify(updated).includes('ghp_SECRET'));
    assert.deepEqual(report.synced, ['octocat/alpha']);
  } finally { restore(); }
});
