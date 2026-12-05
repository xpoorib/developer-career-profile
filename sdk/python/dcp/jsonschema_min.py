"""A small, dependency-free JSON Schema validator (Draft 2020-12).

This module implements the *bounded keyword subset* used by the DCP schema. It
is not a general-purpose JSON Schema engine and does not claim full Draft
2020-12 conformance. The trade-off is deliberate and documented in
``specification/data-model.md`` and ``README.md``: keeping the bundled validator
small, auditable, and dependency-free makes the standard independently
implementable in any language and testable offline, while the schema itself is
a fully valid Draft 2020-12 document that any conformant engine can also
validate.

Implemented keywords
--------------------
``$ref``, ``$defs``, ``type``, ``enum``, ``const``, ``properties``,
``required``, ``additionalProperties``, ``items``, ``prefixItems``,
``minItems``, ``maxItems``, ``uniqueItems``, ``minLength``, ``maxLength``,
``pattern``, ``format``, ``minimum``, ``maximum``, ``exclusiveMinimum``,
``exclusiveMaximum``, ``multipleOf``, ``minProperties``, ``maxProperties``,
``allOf``, ``anyOf``, ``oneOf``, ``not``, ``if``/``then``/``else``,
``dependentRequired``, ``dependentSchemas``.

Formats are asserted for ``uri``, ``email``, ``date-time``, ``date``, and
``hostname``. Unknown formats are treated as annotations and assert nothing,
matching the Draft 2020-12 default (formats are annotations unless a format
validator is explicitly enabled).

Validation is non-mutating and collects all issues rather than failing fast,
so callers receive a complete report.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class SchemaIssue:
    """A single schema validation problem."""

    path: str
    message: str
    keyword: str

    def to_dict(self) -> Dict[str, str]:
        return {"path": self.path, "message": self.message, "keyword": self.keyword}


# --------------------------------------------------------------------------- #
# Type checking
# --------------------------------------------------------------------------- #

def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_integer(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return value.is_integer()
    return False


_TYPE_CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "number": _is_number,
    "integer": _is_integer,
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


# --------------------------------------------------------------------------- #
# Format checking (pragmatic, regex/parser based)
# --------------------------------------------------------------------------- #

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_URI_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:[^\s]*$")
_HOSTNAME_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)*$")
_DATE_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


def _check_format(value: str, fmt: str) -> Optional[bool]:
    """Return True/False for known formats, or None for unknown (annotation)."""
    if fmt == "email":
        return bool(_EMAIL_RE.match(value))
    if fmt == "uri":
        return bool(_URI_RE.match(value)) and " " not in value
    if fmt == "hostname":
        return bool(_HOSTNAME_RE.match(value))
    if fmt == "date":
        if not _DATE_RE.match(value):
            return False
        try:
            datetime.strptime(value, "%Y-%m-%d")
            return True
        except ValueError:
            return False
    if fmt == "date-time":
        return _is_date_time(value)
    return None


def _is_date_time(value: str) -> bool:
    if not isinstance(value, str) or "T" not in value.upper():
        return False
    normalized = value.replace("Z", "+00:00") if value.endswith("Z") else value
    try:
        datetime.fromisoformat(normalized)
        return True
    except ValueError:
        return False


# --------------------------------------------------------------------------- #
# $ref / JSON Pointer resolution
# --------------------------------------------------------------------------- #

def _parse_pointer(pointer: str) -> List[str]:
    if pointer in ("", "/"):
        return []
    return [p.replace("~1", "/").replace("~0", "~") for p in pointer.split("/")[1:]]


def _resolve_ref(ref: str, root: Dict) -> Dict:
    if not ref.startswith("#"):
        raise ValueError(f"only local '#/...' refs are supported, got: {ref!r}")
    target: Any = root
    for part in _parse_pointer(ref[1:]):
        if isinstance(target, dict):
            if part not in target:
                raise KeyError(f"reference target not found in schema: {ref!r}")
            target = target[part]
        elif isinstance(target, list):
            target = target[int(part)]
        else:
            raise KeyError(f"reference target not found in schema: {ref!r}")
    if not isinstance(target, dict):
        raise KeyError(f"reference target is not a schema object: {ref!r}")
    return target


# --------------------------------------------------------------------------- #
# Core validation
# --------------------------------------------------------------------------- #

def _type_matches(instance: Any, type_name: str) -> bool:
    check = _TYPE_CHECKS.get(type_name)
    if check is None:
        return True
    return check(instance)


def _deep_equal(a: Any, b: Any) -> bool:
    if type(a) is not type(b):
        # Allow int/float equality for numbers.
        if _is_number(a) and _is_number(b):
            return a == b
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_deep_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_deep_equal(x, y) for x, y in zip(a, b))
    return a == b


def _canonical(value: Any) -> str:
    import json

    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _has_errors(instance: Any, schema: Dict, root: Dict) -> bool:
    """Return True if ``instance`` fails ``schema`` (used for anyOf/oneOf/not)."""
    issues: List[SchemaIssue] = []
    _validate(instance, schema, root, "$", issues)
    return bool(issues)


def _validate(instance: Any, schema: Dict, root: Dict, path: str, issues: List[SchemaIssue]) -> None:
    if not isinstance(schema, dict):
        return

    # $ref: resolve and validate the target; siblings also apply (2020-12).
    if "$ref" in schema:
        resolved = _resolve_ref(schema["$ref"], root)
        _validate(instance, resolved, root, path, issues)
        siblings = {k: v for k, v in schema.items() if k != "$ref"}
        if siblings:
            _validate(instance, siblings, root, path, issues)
        return

    # --- combinators ------------------------------------------------------ #
    for sub in schema.get("allOf", []):
        _validate(instance, sub, root, path, issues)

    if "anyOf" in schema:
        if not any(not _has_errors(instance, sub, root) for sub in schema["anyOf"]):
            issues.append(SchemaIssue(path, "value does not match any of the anyOf schemas", "anyOf"))

    if "oneOf" in schema:
        matches = sum(1 for sub in schema["oneOf"] if not _has_errors(instance, sub, root))
        if matches != 1:
            issues.append(SchemaIssue(path, "value matches %d oneOf schemas, expected exactly 1" % matches, "oneOf"))

    if "not" in schema:
        if not _has_errors(instance, schema["not"], root):
            issues.append(SchemaIssue(path, "value must not match the 'not' schema", "not"))

    if "if" in schema:
        if not _has_errors(instance, schema["if"], root):
            if "then" in schema:
                _validate(instance, schema["then"], root, path, issues)
        elif "else" in schema:
            _validate(instance, schema["else"], root, path, issues)

    # --- type ------------------------------------------------------------ #
    if "type" in schema:
        types = schema["type"]
        types = types if isinstance(types, list) else [types]
        if not any(_type_matches(instance, t) for t in types):
            issues.append(
                SchemaIssue(path, "expected type %s, got %s" % ("/".join(types), type(instance).__name__), "type")
            )

    # --- enum / const ---------------------------------------------------- #
    if "enum" in schema:
        if not any(_deep_equal(instance, option) for option in schema["enum"]):
            issues.append(SchemaIssue(path, "value is not one of the allowed enum values", "enum"))

    if "const" in schema:
        if not _deep_equal(instance, schema["const"]):
            issues.append(SchemaIssue(path, "value must be the constant %r" % (schema["const"],), "const"))

    # --- strings --------------------------------------------------------- #
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            issues.append(SchemaIssue(path, "string shorter than minLength %d" % schema["minLength"], "minLength"))
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            issues.append(SchemaIssue(path, "string longer than maxLength %d" % schema["maxLength"], "maxLength"))
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            issues.append(SchemaIssue(path, "string does not match pattern", "pattern"))
        if "format" in schema:
            result = _check_format(instance, schema["format"])
            if result is False:
                issues.append(SchemaIssue(path, "string is not a valid %s" % schema["format"], "format"))

    # --- numbers --------------------------------------------------------- #
    if _is_number(instance):
        if "minimum" in schema and instance < schema["minimum"]:
            issues.append(SchemaIssue(path, "value below minimum %s" % schema["minimum"], "minimum"))
        if "maximum" in schema and instance > schema["maximum"]:
            issues.append(SchemaIssue(path, "value above maximum %s" % schema["maximum"], "maximum"))
        if "exclusiveMinimum" in schema and instance <= schema["exclusiveMinimum"]:
            issues.append(SchemaIssue(path, "value not greater than exclusiveMinimum", "exclusiveMinimum"))
        if "exclusiveMaximum" in schema and instance >= schema["exclusiveMaximum"]:
            issues.append(SchemaIssue(path, "value not less than exclusiveMaximum", "exclusiveMaximum"))
        if "multipleOf" in schema:
            quotient = instance / schema["multipleOf"]
            if abs(quotient - round(quotient)) > 1e-9:
                issues.append(SchemaIssue(path, "value is not a multiple of %s" % schema["multipleOf"], "multipleOf"))

    # --- objects --------------------------------------------------------- #
    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        for key in required:
            if key not in instance:
                issues.append(SchemaIssue(path, "missing required property %r" % key, "required"))

        for key, value in instance.items():
            prop_schema = properties.get(key)
            if prop_schema is not None:
                _validate(value, prop_schema, root, f"{path}.{key}", issues)

        pattern_properties = schema.get("patternProperties", {})
        additional = schema.get("additionalProperties", True)
        if additional is False:
            for key in instance:
                if key not in properties and not any(re.search(p, key) for p in pattern_properties):
                    issues.append(
                        SchemaIssue(path, "additional property %r is not allowed" % key, "additionalProperties")
                    )
        elif isinstance(additional, dict):
            for key, value in instance.items():
                if key not in properties and not any(re.search(p, key) for p in pattern_properties):
                    _validate(value, additional, root, f"{path}.{key}", issues)

        if "minProperties" in schema and len(instance) < schema["minProperties"]:
            issues.append(SchemaIssue(path, "object has fewer properties than minProperties", "minProperties"))
        if "maxProperties" in schema and len(instance) > schema["maxProperties"]:
            issues.append(SchemaIssue(path, "object has more properties than maxProperties", "maxProperties"))

        dependent_required = schema.get("dependentRequired", {})
        for key, deps in dependent_required.items():
            if key in instance:
                for dep in deps:
                    if dep not in instance:
                        issues.append(
                            SchemaIssue(path, "property %r requires dependent property %r" % (key, dep), "dependentRequired")
                        )
        for key, sub_schema in schema.get("dependentSchemas", {}).items():
            if key in instance:
                _validate(instance, sub_schema, root, path, issues)

    # --- arrays ---------------------------------------------------------- #
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            issues.append(SchemaIssue(path, "array has fewer items than minItems", "minItems"))
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            issues.append(SchemaIssue(path, "array has more items than maxItems", "maxItems"))

        if "uniqueItems" in schema and schema["uniqueItems"]:
            seen = set()
            for item in instance:
                marker = _canonical(item)
                if marker in seen:
                    issues.append(SchemaIssue(path, "array items are not unique", "uniqueItems"))
                    break
                seen.add(marker)

        prefix_items = schema.get("prefixItems")
        items_schema = schema.get("items")
        for index, item in enumerate(instance):
            item_path = f"{path}[{index}]"
            if prefix_items is not None and index < len(prefix_items):
                _validate(item, prefix_items[index], root, item_path, issues)
            elif items_schema is not None:
                _validate(item, items_schema, root, item_path, issues)


def iter_errors(instance: Any, schema: Dict, root: Optional[Dict] = None) -> List[SchemaIssue]:
    """Validate ``instance`` against ``schema`` and return all issues found."""
    root = root if root is not None else schema
    issues: List[SchemaIssue] = []
    _validate(instance, schema, root, "$", issues)
    return issues


def validate(instance: Any, schema: Dict) -> bool:
    """Return True if ``instance`` validates against ``schema``."""
    return not iter_errors(instance, schema)
