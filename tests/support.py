"""Dict fixtures shared by the tests (no binaries, no Blender)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

LIMITS: dict[str, Any] = {
    "timeout_s": 60,
    "max_triangles": {"default": 5000, "LOD0": 2000, "LOD1": 1000},
    "scale_reference": {"min_m": 0.05, "max_m": 50.0, "scale_tolerance": 0.001},
    "up_axis": "Z",
    "pivot_tolerance_m": 0.01,
    "weld_distance": 0.0001,
    "max_islands": 1,
    "open_edges_allowed": ["vegetation"],
    "models": {
        "tree.glb": {"class": "vegetation", "static": False, "movable": []},
        "rock.obj": {"class": "default", "static": True, "movable": []},
        "door.glb": {"class": "default", "static": False, "movable": ["door"]},
    },
}

LIMITS_FILE: dict[str, Any] = {
    "timeout_s": 60,
    "max_triangles": {"default": 5000, "LOD0": 2000, "LOD1": 1000},
    "scale_reference": {"min_m": 0.05, "max_m": 50.0, "scale_tolerance": 0.001},
    "up_axis": "Z",
    "open_edges_allowed": ["vegetation"],
    "models": {"tree.glb": {"class": "vegetation"}, "rock.obj": {"static": True}},
}


def part(name: str, lod0: int, lod1: int) -> dict[str, Any]:
    return {
        "name": name,
        "triangles": {"LOD0": lod0, "LOD1": lod1},
        "bbox": {"min": [-0.5, -0.5, 0.0], "max": [0.5, 0.5, 1.0]},
        "pivot": [0.0, 0.0, 0.0],
        "empty_slots": 0,
        "missing_textures": [],
        "inverted_normals": 0,
        "zero_area_faces": 0,
        "open_edges": 0,
        "loose_vertices": 0,
        "islands": 1,
        "unweighted_vertices": 0,
    }


def good() -> dict[str, Any]:
    collision = part("UCX_body", 10, 10)
    collision["open_edges"] = 9
    collision["islands"] = 3
    return {
        "blender_version": "4.2.0",
        "triangles": {"LOD0": 1000, "LOD1": 400},
        "size_m": [1.0, 1.0, 1.0],
        "scale": [1.0, 1.0, 1.0],
        "orientation": {"up": "Z"},
        "armature": None,
        "parts": [part("body", 600, 250), part("lid", 390, 140), collision],
    }


def _weight(m: dict[str, Any]) -> None:
    m["armature"] = {"bones": [{"name": "root", "vertices_moved": 10}]}
    m["parts"][0]["unweighted_vertices"] = 5


def _body(key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def apply(m: dict[str, Any]) -> None:
        m["parts"][0][key] = value

    return apply


DEFECTS: dict[str, Callable[[dict[str, Any]], None]] = {
    "max-triangles": lambda m: m["triangles"].update(LOD0=3000),
    "scale-reference": lambda m: m.update(size_m=[100.0, 1.0, 1.0]),
    "pivot-outside-base": _body("pivot", [0.0, 0.0, 0.5]),
    "orientation-axis": lambda m: m.update(orientation={"up": "Y"}),
    "empty-material-slot": _body("empty_slots", 1),
    "missing-texture": _body("missing_textures", ["wood.png"]),
    "normals-inverted": _body("inverted_normals", 3),
    "zero-area-faces": _body("zero_area_faces", 2),
    "open-edges": _body("open_edges", 4),
    "loose-vertices": _body("loose_vertices", 6),
    "parts-joined": _body("islands", 2),
    "weight-missing": _weight,
}


def make(rule: str) -> dict[str, Any]:
    model = copy.deepcopy(good())
    DEFECTS[rule](model)
    return model
