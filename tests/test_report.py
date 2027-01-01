from __future__ import annotations

import copy
import csv
import hashlib
import io
from typing import Any

import pytest
from support import LIMITS, good, make

from batch_model_gate.core.rules import Check, evaluate
from batch_model_gate.errors import ReportError
from batch_model_gate.report import (
    CSV_HEADER,
    SCHEMA_PATH,
    ModelResult,
    build_report,
    csv_text,
    load_schema,
    to_json,
    validate,
    validate_report,
)

DATE = "2025-01-02T03:04:05Z"
SHA = "a" * 64


def result(name: str, model: dict[str, Any]) -> ModelResult:
    return ModelResult(name, SHA, "4.2.0", tuple(evaluate(model, LIMITS, name)))


def not_measured(name: str = "c.glb") -> ModelResult:
    return ModelResult(name, SHA, "unknown", (), "timeout after 60s")


def test_schema_title_and_pass_report() -> None:
    assert load_schema()["title"] == "tool-report.v1"
    report = build_report([result("a.glb", good())], SHA, DATE)
    validate_report(report)
    assert report["verdict"] == "pass"
    assert [f for f in report["findings"] if f["severity"] == "error"] == []
    assert report["inputs"] == [{"path": "a.glb", "sha256": SHA}]


def test_fail_report_has_error_findings() -> None:
    report = build_report([result("a.glb", make("open-edges"))], SHA, DATE)
    validate_report(report)
    assert report["verdict"] == "fail"
    assert [(f["rule"], f["severity"]) for f in report["findings"]] == [("open-edges", "error")]
    assert report["findings"][0]["subject"] == "a.glb:body"


def test_not_measured_is_never_pass_and_fail_wins() -> None:
    report = build_report([result("a.glb", good()), not_measured()], SHA, DATE)
    validate_report(report)
    assert report["verdict"] == "not_measured"
    assert report["findings"][0]["rule"] == "not-measured"
    both = build_report([result("a.glb", make("open-edges")), not_measured()], SHA, DATE)
    assert both["verdict"] == "fail"
    assert both["summary"] == "2 models checked: 0 pass, 1 fail, 1 not measured"


def test_report_is_order_independent() -> None:
    a, b = result("a.glb", good()), result("b.glb", make("max-triangles"))
    assert to_json(build_report([a, b], SHA, DATE)) == to_json(build_report([b, a], SHA, DATE))
    text = to_json(build_report([a], SHA, DATE))
    assert text.endswith("\n")


def test_validation_rejects_bad_reports() -> None:
    base = build_report([result("a.glb", good())], SHA, DATE)
    mutations = [
        lambda r: r.update(extra=1),
        lambda r: r.update(verdict="maybe"),
        lambda r: r.update(summary="x" * 201),
        lambda r: r.update(config_sha256="zz"),
        lambda r: r.pop("tool"),
        lambda r: r.update(date="yesterday"),
        lambda r: r.update(date="2025-01-02T03:04:05"),
        lambda r: r.update(tool=""),
        lambda r: r.update(inputs="x"),
        lambda r: r["inputs"][0].update(sha256="1"),
        lambda r: r.update(
            findings=[
                {
                    "rule": "x",
                    "severity": "error",
                    "subject": "s",
                    "value": [1],
                    "limit": 1,
                    "message": "m",
                }
            ]
        ),
    ]
    for mutate in mutations:
        bad = copy.deepcopy(base)
        mutate(bad)
        with pytest.raises(ReportError):
            validate_report(bad)


def test_validator_type_branches_and_depth() -> None:
    assert validate(True, {"type": "number"}) == ["$: wrong type"]
    assert validate(1.5, {"type": "number"}) == []
    assert validate(False, {"type": "boolean"}) == []
    assert validate(None, {"type": ["null", "string"]}) == []
    assert validate([1], {"type": "array", "items": {"type": "string"}}) == ["$[0]: wrong type"]
    assert validate(1, {"type": "weird"}) == ["$: wrong type"]
    deep: Any = {"type": "array", "items": {}}
    node = deep
    value: Any = []
    cursor = value
    for _ in range(30):
        node["items"] = {"type": "array", "items": {}}
        node = node["items"]
        new: list[Any] = []
        cursor.append(new)
        cursor = new
    assert any("nested too deeply" in e for e in validate(value, deep))


def rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def test_csv_header_is_exact() -> None:
    text = csv_text([result("a.glb", good())], DATE)
    assert (
        text.splitlines()[0] == "file,sha256,part,check,value,limit,result,blender_version,run_at"
    )
    assert tuple(text.splitlines()[0].split(",")) == CSV_HEADER


def test_csv_rows() -> None:
    text = csv_text([not_measured(), result("a.glb", make("open-edges"))], DATE)
    data = rows(text)
    assert {r["file"] for r in data} == {"a.glb", "c.glb"}
    nm = [r for r in data if r["file"] == "c.glb"]
    assert [r["result"] for r in nm] == ["not_measured"]
    assert nm[0]["blender_version"] == "unknown"
    fails = [r for r in data if r["result"] == "fail"]
    assert [r["check"] for r in fails] == ["open-edges"]
    assert {r["result"] for r in data if r["file"] == "a.glb"} == {"pass", "fail"}
    assert all(r["run_at"] == DATE for r in data)


def test_csv_neutralises_formula_injection() -> None:
    check = Check("open-edges", "=cmd", "+1", 0, False, "m")
    res = ModelResult("-x.glb", SHA, "4.2.0", (check,))
    row = rows(csv_text([res], DATE))[0]
    assert row["file"] == "'-x.glb"
    assert row["part"] == "'=cmd"
    assert row["value"] == "'+1"
    assert row["limit"] == "0"


def test_contract_schema_is_the_original_file() -> None:
    digest = hashlib.sha256(SCHEMA_PATH.read_bytes()).hexdigest()
    assert digest == "f02112787ac614e62a795cd60e159a6399c6a4866e74eb1d4458455fc00cd3a2"
