from __future__ import annotations

import copy
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from support import DEFECTS, LIMITS, good, make, part

from batch_model_gate.blender import measure
from batch_model_gate.core.rules import COLLISION_PREFIXES, Check, evaluate
from batch_model_gate.errors import MeasurementError

SRC = Path(__file__).resolve().parents[1] / "src"


def failed(checks: list[Check]) -> list[str]:
    return [c.rule for c in checks if not c.passed]


def test_good_model_passes() -> None:
    checks = evaluate(good(), LIMITS, "model.glb")
    assert checks
    assert failed(checks) == []


@pytest.mark.parametrize("rule", sorted(DEFECTS))
def test_each_seeded_defect_gives_exactly_one_error(rule: str) -> None:
    assert failed(evaluate(make(rule), LIMITS, "model.glb")) == [rule]


def test_twelve_rules() -> None:
    assert len(DEFECTS) == 12


def test_bone_unused_is_error_for_that_bone() -> None:
    m = good()
    m["armature"] = {
        "bones": [
            {"name": "root", "vertices_moved": 4},
            {"name": "arm", "vertices_moved": 0},
        ]
    }
    checks = evaluate(m, LIMITS, "model.glb")
    bad = [c for c in checks if not c.passed]
    assert [(c.rule, c.subject) for c in bad] == [("bone-unused", "bone/arm")]


def test_static_model_skips_skeleton_rules() -> None:
    m = make("weight-missing")
    m["armature"]["bones"].append({"name": "dead", "vertices_moved": 0})
    checks = evaluate(m, LIMITS, "rock.obj")
    rules = {c.rule for c in checks}
    assert "weight-missing" not in rules
    assert "bone-unused" not in rules
    assert failed(checks) == []
    assert "weight-missing" in {c.rule for c in evaluate(m, LIMITS, "model.glb")}


def test_open_edges_allowed_for_vegetation() -> None:
    m = make("open-edges")
    assert failed(evaluate(m, LIMITS, "tree.glb")) == []
    assert "open-edges" not in {c.rule for c in evaluate(m, LIMITS, "tree.glb")}
    assert failed(evaluate(m, LIMITS, "model.glb")) == ["open-edges"]


def test_triangles_per_level_exclude_ucx() -> None:
    checks = evaluate(good(), LIMITS, "model.glb")
    values = {c.subject: c.value for c in checks if c.rule == "max-triangles"}
    assert values == {"model/LOD0": 990, "model/LOD1": 390}
    assert not any(c.subject.startswith("UCX_") for c in checks)


def test_ucx_larger_than_total_is_rejected() -> None:
    m = good()
    m["parts"][2]["triangles"]["LOD0"] = 5000
    with pytest.raises(MeasurementError):
        evaluate(m, LIMITS, "model.glb")


def test_missing_triangles_raises_and_bpy_not_imported() -> None:
    m = good()
    del m["triangles"]
    with pytest.raises(MeasurementError, match="triangles"):
        evaluate(m, LIMITS, "model.glb")
    assert "bpy" not in sys.modules
    code = (
        "import sys\n"
        "from batch_model_gate.core import evaluate\n"
        "from batch_model_gate.errors import MeasurementError\n"
        "try:\n"
        "    evaluate({'parts': []}, {}, 'x')\n"
        "except MeasurementError:\n"
        "    pass\n"
        "import batch_model_gate\n"
        "assert 'bpy' not in sys.modules\n"
    )
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    subprocess.run([sys.executable, "-c", code], check=True, env=env)


BROKEN: dict[str, Callable[[dict[str, Any]], object]] = {
    "no-parts": lambda m: m.pop("parts"),
    "parts-not-list": lambda m: m.update(parts={}),
    "empty-triangles": lambda m: m.update(triangles={}),
    "string-triangles": lambda m: m.update(triangles={"LOD0": "9"}),
    "bad-size": lambda m: m.update(size_m=[1, 2]),
    "nan-size": lambda m: m.update(size_m=[float("nan"), 1, 1]),
    "bool-scale": lambda m: m.update(scale=[True, 1, 1]),
    "no-up": lambda m: m.update(orientation={}),
    "bad-up": lambda m: m.update(orientation={"up": "Q"}),
    "no-name": lambda m: m["parts"][0].pop("name"),
    "empty-name": lambda m: m["parts"][0].update(name=""),
    "no-bbox": lambda m: m["parts"][0].pop("bbox"),
    "negative": lambda m: m["parts"][0].update(open_edges=-1),
    "bool-count": lambda m: m["parts"][0].update(open_edges=True),
    "textures-not-list": lambda m: m["parts"][0].update(missing_textures="a"),
    "no-islands": lambda m: m["parts"][0].pop("islands"),
    "bones-not-list": lambda m: m.update(armature={"bones": 1}),
    "no-bones": lambda m: m.update(armature={}),
    "bone-no-name": lambda m: m.update(armature={"bones": [{"vertices_moved": 1}]}),
    "bone-empty-name": lambda m: m.update(armature={"bones": [{"name": "", "vertices_moved": 1}]}),
    "no-weights": lambda m: (
        m.update(armature={"bones": []}),
        m["parts"][0].pop("unweighted_vertices"),
    ),
}


@pytest.mark.parametrize("case", sorted(BROKEN))
def test_malformed_measurements_raise(case: str) -> None:
    m = good()
    BROKEN[case](m)
    with pytest.raises(MeasurementError):
        evaluate(m, LIMITS, "model.glb")


def test_non_mapping_measurement_raises() -> None:
    with pytest.raises(MeasurementError):
        evaluate([], LIMITS, "model.glb")  # type: ignore[arg-type]


def test_scale_applied_is_checked() -> None:
    m = good()
    m["scale"] = [100.0, 100.0, 100.0]
    assert failed(evaluate(m, LIMITS, "model.glb")) == ["scale-reference"]


def _door(pivot: list[float]) -> dict[str, Any]:
    m = good()
    door = part("door", 100, 50)
    door["bbox"] = {"min": [0.0, 0.0, 0.0], "max": [1.0, 0.1, 2.0]}
    door["pivot"] = pivot
    m["parts"] = [door]
    m["triangles"] = {"LOD0": 100, "LOD1": 50}
    return m


def test_movable_part_pivot_is_the_hinge() -> None:
    assert failed(evaluate(_door([0.0, 0.05, 1.0]), LIMITS, "door.glb")) == []
    assert failed(evaluate(_door([0.5, 0.05, 1.0]), LIMITS, "door.glb")) == ["pivot-outside-base"]
    assert failed(evaluate(_door([-1.0, 0.05, 1.0]), LIMITS, "door.glb")) == ["pivot-outside-base"]
    assert failed(evaluate(_door([0.0, 0.05, 0.0]), LIMITS, "other.glb")) == ["pivot-outside-base"]


def _declare(**decl: Any) -> dict[str, Any]:
    return {**LIMITS, "models": {"wall.glb": {"static": True, **decl}}}


def test_declared_corner_pivot_is_measured_from_the_nearest_base_corner() -> None:
    corner = _declare(pivot="base-corner")
    for pivot in ([0.0, 0.0, 0.0], [1.0, 0.1, 0.0]):
        assert failed(evaluate(_door(pivot), corner, "wall.glb")) == []
        assert failed(evaluate(_door(pivot), LIMITS, "wall.glb")) == ["pivot-outside-base"]
    for pivot in ([0.5, 0.05, 0.0], [0.0, 0.0, 2.0], [-0.5, 0.0, 0.0]):
        assert failed(evaluate(_door(pivot), corner, "wall.glb")) == ["pivot-outside-base"]


def test_model_overrides_tolerance_and_pieces_only_for_itself() -> None:
    m = _door([0.52, 0.05, 0.0])
    m["parts"][0]["islands"] = 4
    both = ["parts-joined", "pivot-outside-base"]
    limits = _declare(pivot_tolerance_m=0.03, max_islands=4)
    assert failed(evaluate(m, limits, "wall.glb")) == []
    assert sorted(failed(evaluate(m, limits, "other.glb"))) == both
    limits = _declare(pivot_tolerance_m=0.01, max_islands=3)
    assert sorted(failed(evaluate(m, limits, "wall.glb"))) == both


def _translate(m: dict[str, Any], delta: list[float]) -> dict[str, Any]:
    moved = copy.deepcopy(m)
    for p in moved["parts"]:
        p["bbox"]["min"] = [a + d for a, d in zip(p["bbox"]["min"], delta, strict=True)]
        p["bbox"]["max"] = [a + d for a, d in zip(p["bbox"]["max"], delta, strict=True)]
        p["pivot"] = [a + d for a, d in zip(p["pivot"], delta, strict=True)]
    return moved


def _signature(m: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [(c.rule, c.subject, c.value, c.passed) for c in evaluate(m, LIMITS, "model.glb")]


def test_translation_keeps_triangles_and_results() -> None:
    base = _signature(good())
    assert _signature(_translate(good(), [0.0, 0.0, 10.0])) == base
    for i in range(25):
        delta = [((i * 7 + k * 13) % 80 - 40) / 2.0 for k in range(3)]
        moved = _translate(good(), delta)
        assert moved["triangles"] == good()["triangles"]
        assert _signature(moved) == base


def test_fbx_and_glb_with_same_geometry_agree() -> None:
    m = good()
    fbx = [(c.rule, c.subject, c.value, c.passed) for c in evaluate(m, LIMITS, "a.fbx")]
    glb = [(c.rule, c.subject, c.value, c.passed) for c in evaluate(m, LIMITS, "a.glb")]
    assert fbx == glb
    size = [c.value for c in evaluate(m, LIMITS, "a.fbx") if c.rule == "scale-reference"]
    assert "size_m=1.0000 scale_dev=0.0000" in size


@pytest.mark.parametrize("up", ["-X", "-Y", "-Z"])
def test_upside_down_model_fails_orientation(up: str) -> None:
    m = good()
    m["orientation"]["up"] = up
    assert failed(evaluate(m, LIMITS, "model.glb")) == ["orientation-axis"]


@pytest.mark.parametrize("up", ["--Z", "-", "", "W", None])
def test_unknown_axis_is_a_measurement_error(up: object) -> None:
    m = good()
    m["orientation"]["up"] = up
    with pytest.raises(MeasurementError, match="orientation"):
        evaluate(m, LIMITS, "model.glb")


@pytest.mark.parametrize("prefix", COLLISION_PREFIXES)
def test_collision_parts_are_excluded(prefix: str) -> None:
    m = good()
    for item in m["parts"]:
        item["name"] = item["name"].replace("UCX_", prefix)
    assert failed(evaluate(m, LIMITS, "model.glb")) == []


def test_blender_script_uses_the_same_collision_prefixes() -> None:
    assert measure.COLLISION_PREFIXES == COLLISION_PREFIXES
