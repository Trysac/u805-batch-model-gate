"""Runs the real Blender measurement. Skipped unless BLENDER_EXE is configured."""

from __future__ import annotations

import csv
import json
import os
import subprocess
from pathlib import Path

import pytest

from batch_model_gate.cli import main
from batch_model_gate.report import validate_report

MAKER = Path(__file__).parent / "blender_make_models.py"
RULES = {
    "max-triangles",
    "scale-reference",
    "pivot-outside-base",
    "orientation-axis",
    "empty-material-slot",
    "missing-texture",
    "normals-inverted",
    "zero-area-faces",
    "open-edges",
    "loose-vertices",
    "parts-joined",
    "weight-missing",
    "bone-unused",
}


@pytest.mark.conformance
def test_real_blender_passes_sound_models_and_finds_each_defect(tmp_path: Path) -> None:
    exe = os.environ.get("BLENDER_EXE")
    if not exe:
        pytest.skip("BLENDER_EXE is not configured: the real Blender measurement was NOT run")
    good, bad = tmp_path / "good", tmp_path / "bad"
    command = [exe, "--background", "--factory-startup", "--python-exit-code", "9"]
    made = subprocess.run(
        [*command, "--python", str(MAKER), "--", str(good), str(bad)], capture_output=True
    )
    assert made.returncode == 0, made.stderr.decode(errors="replace")[-2000:]
    limits = tmp_path / "limites.json"
    limits.write_text(json.dumps({"max_triangles": {"default": 2000}}))

    def run(folder: Path, *extra: str) -> tuple[int, list[dict[str, str]]]:
        out = tmp_path / f"out-{folder.name}"
        args = ["check", str(folder), "--limits", str(limits), "--out", str(out)]
        code = main([*args, "--blender", exe, *extra])
        validate_report(json.loads((out / "report.json").read_text()))
        with (out / "results.csv").open(newline="") as handle:
            return code, list(csv.DictReader(handle))

    code, rows = run(good, "--renders")
    assert [r for r in rows if r["result"] != "pass"] == []
    assert code == 0
    assert len({r["file"] for r in rows}) == 8
    assert all(r["blender_version"] != "unknown" for r in rows)
    shots = list((tmp_path / "out-good" / "renders").rglob("*.png"))
    assert len(shots) == 8 * 6

    code, rows = run(bad)
    assert code == 1
    found: dict[str, set[str]] = {Path(r["file"]).stem: set() for r in rows}
    for row in rows:
        if row["result"] != "pass":
            found[Path(row["file"]).stem].add(row["check"])
    assert found == {rule: {rule} for rule in RULES}
