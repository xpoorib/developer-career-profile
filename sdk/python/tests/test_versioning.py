"""Tests for version parsing and compatibility policy."""

from __future__ import annotations

import unittest

from dcp import SUPPORTED_DCP_VERSION, parse_version, version_compatibility
from dcp.versioning import NEWER_MAJOR, NEWER_MINOR, OLDER_MAJOR, OK


class SemVerTests(unittest.TestCase):
    def test_parse_basic(self):
        v = parse_version("1.2.3")
        self.assertEqual((v.major, v.minor, v.patch), (1, 2, 3))

    def test_parse_with_prerelease_and_build(self):
        v = parse_version("1.2.3-alpha.1+build.7")
        self.assertEqual(v.pre, "alpha.1")
        self.assertEqual(v.build, "build.7")

    def test_parse_rejects_invalid(self):
        for bad in ["1.2", "1.2.3.4", "x.y.z", "", "01.2.3", "1.2.3-", 123]:
            with self.assertRaises(ValueError):
                parse_version(bad)

    def test_leading_zero_rejected(self):
        with self.assertRaises(ValueError):
            parse_version("1.02.3")


class CompatibilityTests(unittest.TestCase):
    def test_same_version_ok(self):
        status, _ = version_compatibility("1.0.0", "1.0.0")
        self.assertEqual(status, OK)

    def test_patch_difference_ok(self):
        status, _ = version_compatibility("1.0.5", "1.0.0")
        self.assertEqual(status, OK)

    def test_newer_minor_warns(self):
        status, _ = version_compatibility("1.1.0", "1.0.0")
        self.assertEqual(status, NEWER_MINOR)

    def test_newer_major_unsupported(self):
        status, _ = version_compatibility("2.0.0", "1.0.0")
        self.assertEqual(status, NEWER_MAJOR)

    def test_older_major_deprecated(self):
        status, _ = version_compatibility("0.9.0", "1.0.0")
        self.assertEqual(status, OLDER_MAJOR)

    def test_invalid_version(self):
        status, _ = version_compatibility("nope", "1.0.0")
        self.assertEqual(status, "invalid")

    def test_supported_version_is_semver(self):
        parse_version(SUPPORTED_DCP_VERSION)


if __name__ == "__main__":
    unittest.main()
