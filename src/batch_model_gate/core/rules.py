"""Pure rules over raw Blender measurements. This module never imports bpy."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from batch_model_gate.errors import MeasurementError

AXES = {"X": 0, "Y": 1, "Z": 2}
# Names that Unreal gives to collision shapes, then the common short form.
COLLISION_PREFIXES = ("UCX_", "UBX_", "USP_", "UCP_", "COL_")
MAX_PARTS = 10_000
_COUNT_RULES = (
    ("empty-material-slot", "empty_slots", "empty material slots"),
    ("normals-inverted", "inverted_normals", "inverted faces"),
    ("zero-area-faces", "zero_area_faces", "zero-area faces"),
    ("open-edges", "open_edges", "open edges"),
    ("loose-vertices", "loose_vertices", "loose vertices"),
)


@dataclass(frozen=True)
class Check:
    """One evaluated rule. A check that did not pass is an error finding."""

    rule: str
    subject: str
    value: str | int | float
    limit: str | int | float
    passed: bool
    message: str


def _check(
    rule: str,
    subject: str,
    value: str | int | float,
    limit: str | int | float,
    passed: bool,
    message: str,
) -> Check:
    return Check(rule, subject[:80], value, limit, passed, message[:200])


def _get(obj: Any, key: str, where: str) -> Any:
    if not isinstance(obj, Mapping) or key not in obj:
        raise MeasurementError(f"missing key '{key}' in {where}")
    return obj[key]


def _count(obj: Any, key: str, where: str) -> int:
    value = _get(obj, key, where)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise MeasurementError(f"'{key}' in {where} must be a non-negative integer")
    return value


def _vec(obj: Any, key: str, where: str) -> list[float]:
    value = _get(obj, key, where)
    ok = isinstance(value, Sequence) and not isinstance(value, str) and len(value) == 3
    if not ok or not all(
        isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x) for x in value
    ):
        raise MeasurementError(f"'{key}' in {where} must be three finite numbers")
    return [float(x) for x in value]


def _levels(value: Any, where: str) -> dict[str, int]:
    if not isinstance(value, Mapping) or not value:
        raise MeasurementError(f"triangles in {where} must be a non-empty object")
    return {str(k): _count(value, k, where) for k in value}


def _name(part: Any) -> str:
    name = _get(part, "name", "part")
    if not isinstance(name, str) or not name:
        raise MeasurementError("part name must be a non-empty string")
    return name


def evaluate(
    measurement: Mapping[str, Any], limits: Mapping[str, Any], file_name: str
) -> list[Check]:
    """Evaluate every rule for one model and return all checks, passed or not.

    ``limits`` is the normalised dict of :func:`batch_model_gate.limits.load_limits`.
    Collision parts (see ``COLLISION_PREFIXES``) are excluded from every count and check.

    Raises:
        MeasurementError: when the measurement lacks a key or has a wrong type.
    """
    tri = _get(measurement, "triangles", "measurement")
    parts = _get(measurement, "parts", "measurement")
    if not isinstance(parts, list) or len(parts) > MAX_PARTS:
        raise MeasurementError("parts must be a list of at most 10000 items")
    decl = limits.get("models", {}).get(file_name, {})
    static = bool(decl.get("static", False))
    movable = set(decl.get("movable", ()))
    collision = [p for p in parts if _name(p).startswith(COLLISION_PREFIXES)]
    real = [p for p in parts if not _name(p).startswith(COLLISION_PREFIXES)]
    checks = _triangle_checks(tri, collision, limits)
    checks += _model_checks(measurement, limits)
    for part in real:
        checks += _part_checks(part, limits, decl, _name(part) in movable)
    if not static:
        checks += _skeleton_checks(measurement, real)
    return checks


def _triangle_checks(tri: Any, collision: list[Any], limits: Mapping[str, Any]) -> list[Check]:
    totals = _levels(tri, "measurement")
    caps = limits["max_triangles"]
    out: list[Check] = []
    for level in sorted(totals):
        count = totals[level]
        for part in collision:
            where = f"part {_name(part)[:60]}"
            count -= _levels(_get(part, "triangles", where), where).get(level, 0)
        if count < 0:
            raise MeasurementError("collision triangles exceed the level total")
        cap = int(caps.get(level, caps["default"]))
        msg = f"{level} has {count} triangles, limit {cap}"
        out.append(_check("max-triangles", f"model/{level[:40]}", count, cap, count <= cap, msg))
    return out


def _model_checks(measurement: Mapping[str, Any], limits: Mapping[str, Any]) -> list[Check]:
    size = _vec(measurement, "size_m", "measurement")
    scale = _vec(measurement, "scale", "measurement")
    ref = limits["scale_reference"]
    biggest = max(size)
    scale_dev = max(abs(s - 1.0) for s in scale)
    in_range = ref["min_m"] <= biggest <= ref["max_m"]
    ok = in_range and scale_dev <= ref["scale_tolerance"]
    value = f"size_m={biggest:.4f} scale_dev={scale_dev:.4f}"
    limit = f"{ref['min_m']}..{ref['max_m']} m, scale_dev<={ref['scale_tolerance']}"
    out = [_check("scale-reference", "model", value, limit, ok, f"size/scale: {value}")]
    orientation = _get(measurement, "orientation", "measurement")
    up = _get(orientation, "up", "orientation")
    if not isinstance(up, str) or up.removeprefix("-") not in AXES:
        raise MeasurementError("orientation.up must be X, Y or Z, with an optional minus sign")
    declared = limits["up_axis"]
    msg = f"up axis is {up}, declared {declared}"
    out.append(_check("orientation-axis", "model", up, declared, up == declared, msg))
    return out


def _pivot_deviation(
    lo: list[float], hi: list[float], pivot: list[float], up: int, where: str
) -> float:
    if where == "hinge":
        outside = max(max(a - p, p - b, 0.0) for a, b, p in zip(lo, hi, pivot, strict=True))
        if outside > 0:
            return outside
        return min(min(p - a, b - p) for a, b, p in zip(lo, hi, pivot, strict=True))
    dev = abs(pivot[up] - lo[up])
    for i in range(3):
        if i == up:
            continue
        if where == "base corner":
            dev = max(dev, min(abs(pivot[i] - lo[i]), abs(pivot[i] - hi[i])))
        else:
            dev = max(dev, abs(pivot[i] - (lo[i] + hi[i]) / 2.0))
    return dev


def _part_checks(
    part: Any, limits: Mapping[str, Any], decl: Mapping[str, Any], movable: bool
) -> list[Check]:
    name = _name(part)
    where = f"part {name[:60]}"
    bbox = _get(part, "bbox", where)
    lo = _vec(bbox, "min", where)
    hi = _vec(bbox, "max", where)
    pivot = _vec(part, "pivot", where)
    tol = decl.get("pivot_tolerance_m", limits["pivot_tolerance_m"])
    what = "base corner" if decl.get("pivot") == "base-corner" else "base centre"
    if movable:
        what = "hinge"
    dev = round(_pivot_deviation(lo, hi, pivot, AXES[limits["up_axis"]], what), 6)
    out = [
        _check(
            "pivot-outside-base",
            name,
            dev,
            tol,
            dev <= tol,
            f"pivot of {name[:60]} is {dev} m from the {what}",
        )
    ]
    textures = _get(part, "missing_textures", where)
    if not isinstance(textures, list):
        raise MeasurementError(f"'missing_textures' in {where} must be a list")
    listed = ", ".join(str(t)[:30] for t in textures[:3])
    msg = f"{name[:60]} misses textures: {listed}"
    out.append(_check("missing-texture", name, len(textures), 0, not textures, msg))
    for rule, key, label in _COUNT_RULES:
        if rule == "open-edges" and decl.get("class", "default") in limits["open_edges_allowed"]:
            continue
        n = _count(part, key, where)
        out.append(_check(rule, name, n, 0, n == 0, f"{name[:60]} has {n} {label}"))
    islands = _count(part, "islands", where)
    cap = decl.get("max_islands", limits["max_islands"])
    msg = f"{name[:60]} has {islands} separate pieces joined in one part"
    out.append(_check("parts-joined", name, islands, cap, islands <= cap, msg))
    return out


def _skeleton_checks(measurement: Mapping[str, Any], real: list[Any]) -> list[Check]:
    armature = measurement.get("armature")
    if armature is None:
        return []
    bones = _get(armature, "bones", "armature")
    if not isinstance(bones, list):
        raise MeasurementError("armature.bones must be a list")
    out: list[Check] = []
    for part in real:
        name = _name(part)
        n = _count(part, "unweighted_vertices", f"part {name[:60]}")
        msg = f"{name[:60]} has {n} vertices without weight"
        out.append(_check("weight-missing", name, n, 0, n == 0, msg))
    for bone in bones:
        bone_name = _get(bone, "name", "bone")
        if not isinstance(bone_name, str) or not bone_name:
            raise MeasurementError("bone name must be a non-empty string")
        moved = _count(bone, "vertices_moved", f"bone {bone_name[:60]}")
        msg = f"bone {bone_name[:60]} moves {moved} vertices"
        out.append(_check("bone-unused", f"bone/{bone_name[:60]}", moved, 1, moved >= 1, msg))
    return out
