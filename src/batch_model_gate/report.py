"""Report (contract C5 tool-report.v1), schema validation and CSV output."""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from batch_model_gate.core.rules import Check
from batch_model_gate.errors import ReportError
from batch_model_gate.version import __version__

TOOL_NAME = "batch-model-gate"
CSV_HEADER = (
    "file",
    "sha256",
    "part",
    "check",
    "value",
    "limit",
    "result",
    "blender_version",
    "run_at",
)
SCHEMA_PATH = Path(__file__).parent / "schemas" / "c5-tool-report.v1.schema.json"
_MAX_DEPTH = 20
_FORMULA_START = ("=", "+", "-", "@", chr(9), chr(13))


@dataclass(frozen=True)
class ModelResult:
    """Outcome for one model: its checks, or the reason it was not measured."""

    path: str
    sha256: str
    blender_version: str
    checks: tuple[Check, ...]
    not_measured_reason: str | None = None


def build_report(results: Sequence[ModelResult], config_sha256: str, date: str) -> dict[str, Any]:
    """Build the tool-report.v1 object. Results are sorted by path."""
    ordered = sorted(results, key=lambda r: r.path)
    findings: list[dict[str, Any]] = []
    failed = not_measured = 0
    for res in ordered:
        if res.not_measured_reason is not None:
            not_measured += 1
            findings.append(
                {
                    "rule": "not-measured",
                    "severity": "warning",
                    "subject": res.path,
                    "value": "not_measured",
                    "limit": "measured",
                    "message": res.not_measured_reason[:200],
                }
            )
            continue
        bad = [c for c in res.checks if not c.passed]
        failed += 1 if bad else 0
        for c in bad:
            findings.append(
                {
                    "rule": c.rule,
                    "severity": "error",
                    "subject": f"{res.path}:{c.subject}",
                    "value": c.value,
                    "limit": c.limit,
                    "message": c.message,
                }
            )
    verdict = "fail" if failed_any(ordered) else "not_measured" if not_measured else "pass"
    passed = len(ordered) - failed - not_measured
    summary = (
        f"{len(ordered)} models checked: {passed} pass, {failed} fail, {not_measured} not measured"
    )
    return {
        "tool": TOOL_NAME,
        "tool_version": __version__,
        "date": date,
        "inputs": [{"path": r.path, "sha256": r.sha256} for r in ordered],
        "config_sha256": config_sha256,
        "verdict": verdict,
        "findings": findings,
        "summary": summary[:200],
    }


def failed_any(results: Sequence[ModelResult]) -> bool:
    """Return True when any check of any result did not pass."""
    return any(not c.passed for r in results for c in r.checks)


def to_json(report: dict[str, Any]) -> str:
    """Serialise a report deterministically (sorted keys, trailing newline)."""
    return json.dumps(report, sort_keys=True, indent=2) + "\n"


def _cell(value: object) -> str:
    text = str(value)
    if isinstance(value, str) and text.startswith(_FORMULA_START):
        return "'" + text
    return text


def csv_text(results: Sequence[ModelResult], run_at: str) -> str:
    """Render the CSV with the exact header of the contract."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(CSV_HEADER)
    for res in sorted(results, key=lambda r: r.path):
        version = res.blender_version
        if res.not_measured_reason is not None:
            row: list[Any] = [
                res.path,
                res.sha256,
                "model",
                "measure",
                res.not_measured_reason[:200],
                "",
            ]
            writer.writerow([_cell(x) for x in row] + ["not_measured", version, run_at])
            continue
        for c in res.checks:
            row = [res.path, res.sha256, c.subject, c.rule, c.value, c.limit]
            result = "pass" if c.passed else "fail"
            writer.writerow([_cell(x) for x in row] + [result, version, run_at])
    return buf.getvalue()


def _is_type(value: Any, kind: str) -> bool:
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    if kind == "string":
        return isinstance(value, str)
    if kind == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    if kind == "boolean":
        return isinstance(value, bool)
    return kind == "null" and value is None


def _check_string(value: str, schema: dict[str, Any], path: str) -> list[str]:
    errors: list[str] = []
    if len(value) > schema.get("maxLength", len(value)):
        errors.append(f"{path}: longer than {schema['maxLength']}")
    if len(value) < schema.get("minLength", 0):
        errors.append(f"{path}: shorter than {schema['minLength']}")
    if "pattern" in schema and re.search(schema["pattern"], value) is None:
        errors.append(f"{path}: does not match the pattern")
    if schema.get("format") == "date-time":
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
        if parsed is None or parsed.tzinfo is None:
            errors.append(f"{path}: not an ISO date-time")
    return errors


def validate(instance: Any, schema: dict[str, Any], path: str = "$", depth: int = 0) -> list[str]:
    """Validate ``instance`` against the JSON Schema subset used by the contract."""
    if depth > _MAX_DEPTH:
        return [f"{path}: nested too deeply"]
    kinds = schema.get("type")
    if kinds is not None:
        names = kinds if isinstance(kinds, list) else [kinds]
        if not any(_is_type(instance, k) for k in names):
            return [f"{path}: wrong type"]
    errors: list[str] = []
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: not one of the allowed values")
    if isinstance(instance, str):
        errors += _check_string(instance, schema, path)
    if isinstance(instance, dict):
        props = schema.get("properties", {})
        errors += [
            f"{path}: missing '{k}'" for k in schema.get("required", []) if k not in instance
        ]
        for key, val in instance.items():
            if key in props:
                errors += validate(val, props[key], f"{path}.{key}", depth + 1)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected key '{str(key)[:40]}'")
    if isinstance(instance, list) and "items" in schema:
        for i, item in enumerate(instance):
            errors += validate(item, schema["items"], f"{path}[{i}]", depth + 1)
    return errors


def load_schema() -> dict[str, Any]:
    """Load the shipped c5-tool-report.v1 schema."""
    schema: dict[str, Any] = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return schema


def validate_report(report: dict[str, Any]) -> None:
    """Validate a report against the shipped schema.

    Raises:
        ReportError: listing the first violations.
    """
    errors = validate(report, load_schema())
    if errors:
        raise ReportError("invalid report: " + "; ".join(errors[:3]))
