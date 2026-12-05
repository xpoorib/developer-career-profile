"""DCP document validation.

Combines three layers of checking, in order:

1. **JSON syntax** — the document must be parseable JSON.
2. **Schema compliance** — the document is validated against the normative DCP
   JSON Schema using :mod:`dcp.jsonschema_min`.
3. **Semantic rules** — DCP-specific invariants the schema cannot express:
   version compatibility, unique identifiers, valid date ranges, verification
   consistency, and repository/provider consistency.

Unknown/extension fields are *not* errors. They are collected and reported as
informational ``extensions`` so applications can implement the extension policy
(preserve-and-forward) while still making authors aware of non-standard content.

The result of a validation is a :class:`ValidationResult` carrying separate
lists for errors, warnings, and extensions. ``valid`` is true when there are no
errors.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import jsonschema_min
from .errors import DcpSyntaxError
from .schema import get_schema
from .versioning import (
    NEWER_MAJOR,
    NEWER_MINOR,
    OLDER_MAJOR,
    SUPPORTED_DCP_VERSION,
    version_compatibility,
)

# Severities
ERROR = "error"
WARNING = "warning"
INFO = "info"

# Error/warning codes
CODE_SYNTAX = "SYNTAX"
CODE_SCHEMA = "SCHEMA"
CODE_VERSION = "VERSION"
CODE_DUPLICATE_ID = "DUPLICATE_ID"
CODE_DATE_RANGE = "DATE_RANGE"
CODE_CURRENT_WITH_END_DATE = "CURRENT_WITH_END_DATE"
CODE_VERIFICATION = "VERIFICATION"
CODE_REPOSITORY_PROVIDER = "REPOSITORY_PROVIDER_MISMATCH"
CODE_EXTENSION = "EXTENSION"

_ID_COLLECTIONS = ("skills", "projects", "experience", "education", "connections")
_DATE_RANGE_COLLECTIONS = ("projects", "experience", "education")


@dataclass
class ValidationIssue:
    """A single validation finding."""

    path: str
    code: str
    message: str
    severity: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "path": self.path,
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
        }


@dataclass
class ValidationResult:
    """The outcome of validating a DCP document."""

    errors: List[ValidationIssue] = field(default_factory=list)
    warnings: List[ValidationIssue] = field(default_factory=list)
    extensions: List[ValidationIssue] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors

    def add_error(self, path: str, code: str, message: str) -> None:
        self.errors.append(ValidationIssue(path, code, message, ERROR))

    def add_warning(self, path: str, code: str, message: str) -> None:
        self.warnings.append(ValidationIssue(path, code, message, WARNING))

    def add_extension(self, path: str, code: str, message: str) -> None:
        self.extensions.append(ValidationIssue(path, code, message, INFO))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": [i.to_dict() for i in self.errors],
            "warnings": [i.to_dict() for i in self.warnings],
            "extensions": [i.to_dict() for i in self.extensions],
        }

    def __str__(self) -> str:  # pragma: no cover - debugging helper
        status = "VALID" if self.valid else "INVALID"
        return f"<ValidationResult {status}: {len(self.errors)} errors, {len(self.warnings)} warnings, {len(self.extensions)} extensions>"


def _effective(schema: Dict, root: Dict) -> Dict:
    """Resolve a single ``$ref`` (and merge siblings) into an effective schema."""
    if not isinstance(schema, dict):
        return {}
    if "$ref" in schema:
        resolved = jsonschema_min._resolve_ref(schema["$ref"], root)
        merged = dict(resolved)
        for key, value in schema.items():
            if key != "$ref":
                merged[key] = value
        return merged
    return schema


def _parse_iso_date(value: str) -> Optional[date]:
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


class DcpValidator:
    """Validates DCP documents against the schema and semantic rules."""

    def __init__(
        self,
        schema: Optional[Dict] = None,
        supported_version: str = SUPPORTED_DCP_VERSION,
    ) -> None:
        self.schema = schema if schema is not None else get_schema()
        self.supported_version = supported_version

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def validate(self, data: Any) -> ValidationResult:
        """Validate a parsed DCP document (a Python object)."""
        result = ValidationResult()

        if not isinstance(data, dict):
            result.add_error("$", CODE_SCHEMA, "document root must be a JSON object")
            return result

        # Layer 2: schema compliance.
        for issue in jsonschema_min.iter_errors(data, self.schema, self.schema):
            result.add_error(issue.path, CODE_SCHEMA, issue.message)

        # Layer 3: semantic rules (only meaningful once the shape is sound).
        if not result.errors:
            self._check_version(data, result)
            self._check_unique_ids(data, result)
            self._check_date_ranges(data, result)
            self._check_verification(data, result)
            self._check_repository_providers(data, result)

        # Extension discovery is informational and runs regardless.
        self._collect_extensions(data, self.schema, self.schema, "$", result)

        return result

    def is_valid(self, data: Any) -> bool:
        return self.validate(data).valid

    def validate_file(self, path) -> ValidationResult:
        return self.validate(load(path))

    # ------------------------------------------------------------------ #
    # Semantic checks
    # ------------------------------------------------------------------ #
    def _check_version(self, data: Dict, result: ValidationResult) -> None:
        status, message = version_compatibility(data.get("version"), self.supported_version)
        if status == NEWER_MAJOR:
            result.add_error("$.version", CODE_VERSION, message)
        elif status == OLDER_MAJOR:
            result.add_warning("$.version", CODE_VERSION, message)
        elif status == NEWER_MINOR:
            result.add_warning("$.version", CODE_VERSION, message)

    def _check_unique_ids(self, data: Dict, result: ValidationResult) -> None:
        for collection in _ID_COLLECTIONS:
            items = data.get(collection)
            if not isinstance(items, list):
                continue
            seen: Dict[str, int] = {}
            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                identifier = item.get("id")
                if not isinstance(identifier, str) or not identifier:
                    continue
                if identifier in seen:
                    result.add_error(
                        f"$.{collection}[{index}].id",
                        CODE_DUPLICATE_ID,
                        f"duplicate id {identifier!r}; first seen at ${'.%s[%d]' % (collection, seen[identifier])}",
                    )
                else:
                    seen[identifier] = index

    def _check_date_ranges(self, data: Dict, result: ValidationResult) -> None:
        for collection in _DATE_RANGE_COLLECTIONS:
            items = data.get(collection)
            if not isinstance(items, list):
                continue
            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                path = f"$.{collection}[{index}]"
                start = _parse_iso_date(item.get("startDate"))
                end = _parse_iso_date(item.get("endDate"))
                if start and end and end < start:
                    result.add_error(
                        f"{path}.endDate",
                        CODE_DATE_RANGE,
                        "endDate %s is before startDate %s" % (item.get("endDate"), item.get("startDate")),
                    )
                if item.get("current") is True and item.get("endDate"):
                    result.add_warning(
                        f"{path}.endDate",
                        CODE_CURRENT_WITH_END_DATE,
                        "'current' is true but an endDate is also present",
                    )

    def _check_verification(self, data: Dict, result: ValidationResult) -> None:
        for index, skill in enumerate(data.get("skills") or []):
            if not isinstance(skill, dict):
                continue
            path = f"$.skills[{index}]"
            has_verification = isinstance(skill.get("verification"), dict)
            verified = skill.get("verified")
            if has_verification and verified is False:
                result.add_warning(
                    f"{path}.verified",
                    CODE_VERIFICATION,
                    "a verification block is present but verified is false",
                )
            if verified is True and not has_verification:
                result.add_warning(
                    f"{path}.verification",
                    CODE_VERIFICATION,
                    "verified is true but no verification details are provided",
                )

    def _check_repository_providers(self, data: Dict, result: ValidationResult) -> None:
        for index, project in enumerate(data.get("projects") or []):
            if not isinstance(project, dict):
                continue
            repository = project.get("repository")
            if not isinstance(repository, dict):
                continue
            provider = repository.get("provider")
            url = repository.get("url")
            if provider == "github" and isinstance(url, str) and "github.com" not in url:
                result.add_warning(
                    f"$.projects[{index}].repository.url",
                    CODE_REPOSITORY_PROVIDER,
                    "repository provider is 'github' but the URL does not reference github.com",
                )

    # ------------------------------------------------------------------ #
    # Extension discovery
    # ------------------------------------------------------------------ #
    def _collect_extensions(
        self, instance: Any, schema: Dict, root: Dict, path: str, result: ValidationResult
    ) -> None:
        if not isinstance(schema, dict):
            return

        eff = _effective(schema, root)

        if isinstance(instance, dict):
            properties = eff.get("properties", {})
            additional = eff.get("additionalProperties", True)
            if additional is not False:
                for key in instance:
                    if key not in properties and key != "$defs":
                        result.add_extension(
                            f"{path}.{key}",
                            CODE_EXTENSION,
                            "non-standard extension field; preserved by DCP extension policy",
                        )
            for key, sub_schema in properties.items():
                if key in instance:
                    self._collect_extensions(instance[key], sub_schema, root, f"{path}.{key}", result)
            # additionalProperties schema (dict) defines extra keys; not extensions.
            if isinstance(additional, dict):
                for key, value in instance.items():
                    if key not in properties:
                        self._collect_extensions(value, additional, root, f"{path}.{key}", result)
        elif isinstance(instance, list):
            items_schema = eff.get("items")
            if isinstance(items_schema, dict):
                for index, item in enumerate(instance):
                    self._collect_extensions(item, items_schema, root, f"{path}[{index}]", result)


# --------------------------------------------------------------------------- #
# Module-level convenience API
# --------------------------------------------------------------------------- #

def validate(data: Any, schema: Optional[Dict] = None, supported_version: str = SUPPORTED_DCP_VERSION) -> ValidationResult:
    """Validate a parsed DCP document and return a :class:`ValidationResult`."""
    return DcpValidator(schema=schema, supported_version=supported_version).validate(data)


def is_valid(data: Any, schema: Optional[Dict] = None) -> bool:
    """Return True if the parsed document is a valid DCP document."""
    return DcpValidator(schema=schema).is_valid(data)


def loads(text: str) -> Any:
    """Parse a JSON string, raising :class:`DcpSyntaxError` on malformed JSON."""
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise DcpSyntaxError(f"invalid JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})") from exc


def load(path) -> Any:
    """Read and parse a DCP JSON file."""
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except OSError as exc:
        raise DcpSyntaxError(f"could not read file {p}: {exc}") from exc
    return loads(text)


def dumps(data: Any, *, indent: int = 2) -> str:
    """Serialize a DCP document to a JSON string."""
    return json.dumps(data, ensure_ascii=False, indent=indent) + "\n"


def dump(data: Any, path) -> None:
    """Serialize a DCP document to a file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dumps(data), encoding="utf-8")
