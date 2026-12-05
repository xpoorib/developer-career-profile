"""Tests for DCP validation: corpus conformance, semantic rules, extensions."""

from __future__ import annotations

import unittest

from dcp import DcpSyntaxError, DcpValidator, loads, validate
from helpers import load_manifest, read_doc


class CorpusTests(unittest.TestCase):
    """The shared valid/invalid corpus in test/manifest.json."""

    def setUp(self):
        self.manifest = load_manifest()
        self.validator = DcpValidator()

    def test_valid_documents_pass(self):
        for rel in self.manifest["valid"]:
            with self.subTest(document=rel):
                result = self.validator.validate(read_doc(rel))
                self.assertTrue(result.valid, f"{rel} should be valid: {result.errors}")

    def test_invalid_documents_fail(self):
        for entry in self.manifest["invalid"]:
            with self.subTest(document=entry["file"]):
                with open(__import__("pathlib").Path(__file__).resolve().parents[3] / entry["file"], "r", encoding="utf-8") as fh:
                    text = fh.read()
                if entry.get("syntax"):
                    with self.assertRaises(DcpSyntaxError):
                        loads(text)
                    continue
                doc = loads(text)
                result = self.validator.validate(doc)
                self.assertFalse(result.valid, f"{entry['file']} should be invalid")
                if "code" in entry:
                    codes = {e.code for e in result.errors}
                    self.assertIn(entry["code"], codes, f"{entry['file']} expected {entry['code']}, got {codes}")


class SemanticRuleTests(unittest.TestCase):
    def _doc(self, **overrides):
        doc = {
            "format": "dcp",
            "version": "1.0.0",
            "profile": {"name": "A"},
            "skills": [],
            "projects": [],
            "experience": [],
            "education": [],
            "connections": [],
        }
        doc.update(overrides)
        return doc

    def test_duplicate_skill_id(self):
        doc = self._doc(skills=[
            {"id": "s1", "name": "Go", "category": "language", "level": "advanced"},
            {"id": "s1", "name": "Rust", "category": "language", "level": "beginner"},
        ])
        result = validate(doc)
        self.assertFalse(result.valid)
        self.assertTrue(any(e.code == "DUPLICATE_ID" for e in result.errors))

    def test_duplicate_connection_id(self):
        doc = self._doc(connections=[{"id": "c1", "name": "X"}, {"id": "c1", "name": "Y"}])
        result = validate(doc)
        self.assertFalse(result.valid)
        self.assertTrue(any(e.code == "DUPLICATE_ID" for e in result.errors))

    def test_date_range_across_collections(self):
        doc = self._doc(experience=[
            {"id": "e1", "role": "E", "organization": "O", "startDate": "2024-01-01", "endDate": "2023-01-01"}
        ])
        result = validate(doc)
        self.assertFalse(result.valid)
        self.assertTrue(any(e.code == "DATE_RANGE" for e in result.errors))

    def test_current_with_end_date_is_warning_not_error(self):
        doc = self._doc(experience=[
            {"id": "e1", "role": "E", "organization": "O", "startDate": "2023-01-01", "current": True, "endDate": "2024-01-01"}
        ])
        result = validate(doc)
        self.assertTrue(result.valid)
        self.assertTrue(any(w.code == "CURRENT_WITH_END_DATE" for w in result.warnings))

    def test_verification_consistency(self):
        doc = self._doc(skills=[
            {"id": "s1", "name": "Go", "category": "language", "level": "advanced", "verified": True}
        ])
        result = validate(doc)
        self.assertTrue(result.valid)
        self.assertTrue(any(w.code == "VERIFICATION" for w in result.warnings))

    def test_repository_provider_mismatch_warning(self):
        doc = self._doc(projects=[{
            "id": "p1", "name": "X",
            "repository": {"url": "https://gitlab.com/x/y", "provider": "github"},
        }])
        result = validate(doc)
        self.assertTrue(result.valid)
        self.assertTrue(any(w.code == "REPOSITORY_PROVIDER_MISMATCH" for w in result.warnings))

    def test_root_not_object(self):
        result = validate([{"format": "dcp"}])
        self.assertFalse(result.valid)
        self.assertTrue(any(e.code == "SCHEMA" for e in result.errors))


class ExtensionPolicyTests(unittest.TestCase):
    def test_unknown_fields_are_extensions_not_errors(self):
        doc = {
            "format": "dcp",
            "version": "1.0.0",
            "availability": "open-to-work",
            "profile": {"name": "A", "x-role": "engineer"},
            "skills": [],
            "projects": [{"id": "p1", "name": "X", "metrics": {"stars": 1}}],
            "experience": [],
            "education": [],
            "connections": [],
        }
        result = validate(doc)
        self.assertTrue(result.valid)
        paths = {e.path for e in result.extensions}
        self.assertIn("$.availability", paths)
        self.assertIn("$.profile.x-role", paths)
        self.assertIn("$.projects[0].metrics", paths)

    def test_schema_is_loadable_and_valid_json(self):
        from dcp.schema import get_schema
        schema = get_schema()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertIn("$defs", schema)


if __name__ == "__main__":
    unittest.main()
