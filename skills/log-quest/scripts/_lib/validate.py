"""
Validate a report-data.json against the schema.

A lightweight structural validator: checks ``required``, ``enum``, ``type`` and
``pattern`` - the four keywords the schema actually uses. Does not validate
``format``, ``oneOf``, ``allOf`` or cross-field constraints.

The goal is not to replace a full validator but to catch the failures the skill
can actually produce: a missing ``root_cause`` block, an unknown
``status`` value, an ``evidence_id`` that does not match the pattern. A full
jsonschema implementation would be overkill and would pull in a dependency.

Returns a list of problem dicts; empty means the document is valid.
"""

import json
import re
from pathlib import Path
from typing import Any

from . import contract


class ValidationError:
    def __init__(self, path: str, message: str):
        self.path = path
        self.message = message

    def to_dict(self):
        return {"path": self.path, "message": self.message}


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "string":
        return isinstance(value, str)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return False


def validate_node(node: Any, schema: dict, path: str) -> list[dict]:
    """Recursively validate ``node`` against ``schema``. Returns a list of problems."""
    problems: list[dict] = []

    # Type check
    expected_type = schema.get("type")
    if expected_type and not _matches_type(node, expected_type):
        problems.append(ValidationError(
            path, f"expected type {expected_type!r}, got {_type_name(node)!r}"
        ).to_dict())
        return problems  # no point drilling deeper into the wrong type

    # Required fields (objects only)
    if expected_type == "object" and isinstance(node, dict):
        for field in schema.get("required", []):
            if field not in node:
                problems.append(ValidationError(
                    f"{path}.{field}" if path else field,
                    f"required field {field!r} is missing"
                ).to_dict())

    # Enum
    if "enum" in schema and node not in schema["enum"]:
        problems.append(ValidationError(
            path, f"value {node!r} is not in enum {schema['enum']!r}"
        ).to_dict())

    # Pattern (strings only)
    if "pattern" in schema and isinstance(node, str):
        if not re.match(schema["pattern"], node):
            problems.append(ValidationError(
                path, f"value {node!r} does not match pattern {schema['pattern']!r}"
            ).to_dict())

    # Recurse into object properties
    if expected_type == "object" and isinstance(node, dict):
        props = schema.get("properties", {})
        for key, value in node.items():
            if key in props:
                child_path = f"{path}.{key}" if path else key
                problems.extend(validate_node(value, props[key], child_path))

    # Recurse into array items
    if expected_type == "array" and isinstance(node, list):
        items_schema = schema.get("items", {})
        for index, item in enumerate(node):
            child_path = f"{path}[{index}]"
            problems.extend(validate_node(item, items_schema, child_path))

    return problems


def load_schema(templates_dir: Path | None = None) -> dict:
    """Load report-data.schema.json."""
    if templates_dir is None:
        templates_dir = contract.TEMPLATES_DIR
    path = templates_dir / "report-data.schema.json"
    return json.loads(path.read_text(encoding="utf-8"))


def validate_report(data: Any, templates_dir: Path | None = None) -> list[dict]:
    """Validate report-data against the schema. Returns a list of problems."""
    schema = load_schema(templates_dir)
    return validate_node(data, schema, "")


def main():
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Validate report-data.json")
    parser.add_argument("input", help="Path to report-data.json")
    parser.add_argument("--templates-dir", default=None,
                        help="Override the templates directory")
    args = parser.parse_args()

    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"failed to load {args.input}: {exc}", file=sys.stderr)
        return 1

    templates = Path(args.templates_dir) if args.templates_dir else None
    problems = validate_report(data, templates)

    if not problems:
        print("valid")
        return 0

    print(f"invalid ({len(problems)} problem(s))", file=sys.stderr)
    for problem in problems:
        print(f"  {problem['path']}: {problem['message']}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
