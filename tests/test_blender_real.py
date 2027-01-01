"""Runs the real Blender measurement. Skipped unless BLENDER_EXE is configured."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import pytest

from batch_model_gate.cli import main
from batch_model_gate.report import validate_report

CUBE = """o Cube
v -0.5 -0.5 0
v 0.5 -0.5 0
v 0.5 0.5 0
v -0.5 0.5 0
v -0.5 -0.5 1
v 0.5 -0.5 1
v 0.5 0.5 1
v -0.5 0.5 1
f 1 4 3 2
f 5 6 7 8
f 1 2 6 5
f 2 3 7 6
f 3 4 8 7
f 4 1 5 8
"""


@pytest.mark.conformance
def test_real_blender_good_and_defect_fixtures(tmp_path: Path) -> None:
    import sys

    sys.path.insert(0, str(Path(__file__).parent))
    from make_fixtures import make_defects, make_good

    exe = os.environ.get("BLENDER_EXE")
    if not exe:
        pytest.skip("BLENDER_EXE is not configured: the real Blender measurement was NOT run")
    limits = tmp_path / "limites.json"
    limits.write_text(json.dumps({"max_triangles": {"default": 100}}))
    make_good(tmp_path / "good")
    make_defects(tmp_path / "defects")
    good_out = tmp_path / "o1"
    args = ["check", str(tmp_path / "good"), "--limits", str(limits), "--out", str(good_out)]
    assert main([*args, "--blender", exe]) == 0
    bad_out = tmp_path / "o2"
    args = ["check", str(tmp_path / "defects"), "--limits", str(limits), "--out", str(bad_out)]
    assert main([*args, "--blender", exe]) == 1
    rules = {f["rule"] for f in json.loads((bad_out / "report.json").read_text())["findings"]}
    assert {"open-edges", "normals-inverted"} <= rules


@pytest.mark.conformance
def test_real_blender_measures_a_cube(tmp_path: Path) -> None:
    exe = os.environ.get("BLENDER_EXE")
    if not exe:
        pytest.skip("BLENDER_EXE is not configured: the real Blender measurement was NOT run")
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "cube.obj").write_text(CUBE)
    limits = tmp_path / "limites.json"
    limits.write_text(json.dumps({"max_triangles": {"default": 100}}))
    out = tmp_path / "salida"
    args = ["check", str(folder), "--limits", str(limits), "--out", str(out), "--blender", exe]
    code = main(args)
    report = json.loads((out / "report.json").read_text())
    validate_report(report)
    assert code in (0, 1)
    rows = list(csv.DictReader((out / "results.csv").open(newline="")))
    assert rows and rows[0]["blender_version"] != "unknown"
