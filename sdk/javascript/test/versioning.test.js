import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseVersion, compareVersions, versionCompatibility, SUPPORTED_DCP_VERSION, NEWER_MAJOR, NEWER_MINOR, OLDER_MAJOR, OK } from '../src/index.js';

test('parse basic and prerelease', () => {
  const v = parseVersion('1.2.3-alpha.1+build.7');
  assert.deepEqual([v.major, v.minor, v.patch], [1, 2, 3]);
  assert.equal(v.pre, 'alpha.1');
  assert.equal(v.build, 'build.7');
});

test('parse rejects invalid', () => {
  for (const bad of ['1.2', '1.2.3.4', 'x.y.z', '', '01.2.3', '1.2.3-']) {
    assert.throws(() => parseVersion(bad), /invalid semantic version/);
  }
  assert.throws(() => parseVersion(123), /version must be a string/);
});

test('compare versions', () => {
  assert.equal(compareVersions(parseVersion('1.0.0'), parseVersion('1.0.0')), 0);
  assert.equal(compareVersions(parseVersion('1.0.5'), parseVersion('1.0.0')), 1);
  assert.equal(compareVersions(parseVersion('1.0.0-alpha'), parseVersion('1.0.0')), -1);
});

test('compatibility classifications', () => {
  assert.equal(versionCompatibility('1.0.0', '1.0.0')[0], OK);
  assert.equal(versionCompatibility('1.0.5', '1.0.0')[0], OK);
  assert.equal(versionCompatibility('1.1.0', '1.0.0')[0], NEWER_MINOR);
  assert.equal(versionCompatibility('2.0.0', '1.0.0')[0], NEWER_MAJOR);
  assert.equal(versionCompatibility('0.9.0', '1.0.0')[0], OLDER_MAJOR);
  assert.equal(versionCompatibility('nope', '1.0.0')[0], 'invalid');
});

test('supported version is semver', () => {
  assert.doesNotThrow(() => parseVersion(SUPPORTED_DCP_VERSION));
});
