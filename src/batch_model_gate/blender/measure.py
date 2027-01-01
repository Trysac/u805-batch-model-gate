"""Blender-side measurement. The only module that imports bpy.

Run as ``blender --background --factory-startup --python measure.py -- MODEL``. It only
measures and prints one ``MODEL_GATE_JSON:`` line; it never judges and never writes next to
the input. Duplicate vertices are welded in a bmesh copy only.
"""

import sys  # pragma: no cover
from pathlib import Path  # pragma: no cover
from typing import Any  # pragma: no cover

MARKER = "MODEL_GATE_JSON:"  # pragma: no cover


def _argv() -> list[str]:  # pragma: no cover
    argv = sys.argv
    return argv[argv.index("--") + 1 :] if "--" in argv else []


def _import_model(bpy: Any, path: str) -> None:  # pragma: no cover
    suffix = Path(path).suffix.lower()
    if suffix == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path, global_scale=1.0, axis_forward="-Z", axis_up="Y")
    elif suffix in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path, import_shading="NORMALS")
    elif hasattr(bpy.ops.wm, "obj_import"):
        bpy.ops.wm.obj_import(filepath=path, forward_axis="NEGATIVE_Z", up_axis="Y")
    else:
        bpy.ops.import_scene.obj(filepath=path, axis_forward="-Z", axis_up="Y")


def _level(name: str) -> str:  # pragma: no cover
    import re

    found = re.search("LOD([0-9]+)", name)
    return f"LOD{found.group(1)}" if found else "LOD0"


def _bbox(obj: Any, vector: Any) -> tuple[list[float], list[float]]:  # pragma: no cover
    corners = [obj.matrix_world @ vector(c) for c in obj.bound_box]
    lo = [min(c[i] for c in corners) for i in range(3)]
    hi = [max(c[i] for c in corners) for i in range(3)]
    return lo, hi


def _mesh_stats(bpy: Any, obj: Any, weld: float) -> dict[str, int]:  # pragma: no cover
    import importlib

    bmesh = importlib.import_module("bmesh")
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    temp = evaluated.to_mesh()
    triangles = sum(len(p.vertices) - 2 for p in temp.polygons)
    evaluated.to_mesh_clear()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=weld)
    bm.verts.index_update()
    open_edges = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    loose = sum(1 for v in bm.verts if not v.link_edges)
    zero = sum(1 for f in bm.faces if f.calc_area() < 1e-12)
    inverted = 0
    if bm.verts:
        centre = sum((v.co for v in bm.verts), bm.verts[0].co * 0) / len(bm.verts)
        inverted = sum(1 for f in bm.faces if f.normal.dot(f.calc_center_median() - centre) < 0)
    seen: set[int] = set()
    islands = 0
    for start in bm.verts:
        if start.index in seen or not start.link_faces:
            continue
        islands += 1
        seen.add(start.index)
        stack = [start]
        while stack:
            current = stack.pop()
            for edge in current.link_edges:
                other = edge.other_vert(current)
                if other.index not in seen:
                    seen.add(other.index)
                    stack.append(other)
    bm.free()
    return {
        "triangles": triangles,
        "open_edges": open_edges,
        "loose_vertices": loose,
        "zero_area_faces": zero,
        "inverted_normals": inverted,
        "islands": islands,
    }


def _materials(bpy: Any, obj: Any) -> tuple[int, list[str]]:  # pragma: no cover
    empty = sum(1 for s in obj.material_slots if s.material is None)
    missing: set[str] = set()
    for slot in obj.material_slots:
        mat = slot.material
        if mat is None or not mat.use_nodes or mat.node_tree is None:
            continue
        for node in mat.node_tree.nodes:
            image = getattr(node, "image", None)
            if image is None or image.source != "FILE" or image.packed_file is not None:
                continue
            if not Path(bpy.path.abspath(image.filepath)).exists():
                missing.add(image.name)
    return empty, sorted(missing)


def _weights(obj: Any) -> tuple[int, dict[str, int]]:  # pragma: no cover
    names = {g.index: g.name for g in obj.vertex_groups}
    moved: dict[str, int] = {}
    unweighted = 0
    for vertex in obj.data.vertices:
        hit = False
        for group in vertex.groups:
            if group.weight > 0:
                hit = True
                key = names.get(group.group, "")
                moved[key] = moved.get(key, 0) + 1
        if not hit:
            unweighted += 1
    return unweighted, moved


def _render(
    bpy: Any, vector: Any, target: str, lo: list[float], hi: list[float]
) -> None:  # pragma: no cover
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.image_settings.file_format = "PNG"
    centre = (vector(lo) + vector(hi)) / 2.0
    radius = max(max(h - low for h, low in zip(hi, lo, strict=True)) * 2.5, 1.0)
    cam = bpy.data.objects.new("gate_cam", bpy.data.cameras.new("gate_cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    sun = bpy.data.objects.new("gate_sun", bpy.data.lights.new("gate_sun", "SUN"))
    scene.collection.objects.link(sun)
    sun.rotation_euler = (0.8, 0.2, 0.5)
    views = {
        "front": (0, -1, 0),
        "back": (0, 1, 0),
        "left": (-1, 0, 0),
        "right": (1, 0, 0),
        "top": (0, 0, 1),
        "iso": (1, -1, 0.8),
    }
    out = Path(target)
    out.mkdir(parents=True, exist_ok=True)
    for name, direction in views.items():
        unit = vector(direction).normalized()
        cam.location = centre + unit * radius
        cam.rotation_euler = (-unit).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)


def main() -> None:  # pragma: no cover
    import argparse
    import importlib
    import json

    bpy = importlib.import_module("bpy")
    vector = importlib.import_module("mathutils").Vector
    parser = argparse.ArgumentParser()
    parser.add_argument("model")
    parser.add_argument("--weld", type=float, default=0.0001)
    parser.add_argument("--renders", default=None)
    args = parser.parse_args(_argv())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _import_model(bpy, args.model)
    scene_objects = list(bpy.context.scene.objects)
    meshes = [o for o in scene_objects if o.type == "MESH"]
    if not meshes:
        sys.exit(3)
    parts: list[dict[str, Any]] = []
    totals: dict[str, int] = {}
    moves: dict[str, int] = {}
    lows: list[list[float]] = []
    highs: list[list[float]] = []
    for obj in meshes:
        stats = _mesh_stats(bpy, obj, args.weld)
        empty, missing = _materials(bpy, obj)
        unweighted, moved = _weights(obj)
        for key, count in moved.items():
            moves[key] = moves.get(key, 0) + count
        lo, hi = _bbox(obj, vector)
        lows.append(lo)
        highs.append(hi)
        level = _level(obj.name)
        totals[level] = totals.get(level, 0) + stats["triangles"]
        parts.append(
            {
                "name": obj.name,
                "triangles": {level: stats["triangles"]},
                "bbox": {"min": lo, "max": hi},
                "pivot": list(obj.matrix_world.translation),
                "empty_slots": empty,
                "missing_textures": missing,
                "inverted_normals": stats["inverted_normals"],
                "zero_area_faces": stats["zero_area_faces"],
                "open_edges": stats["open_edges"],
                "loose_vertices": stats["loose_vertices"],
                "islands": stats["islands"],
                "unweighted_vertices": unweighted,
            }
        )
    lo_all = [min(v[i] for v in lows) for i in range(3)]
    hi_all = [max(v[i] for v in highs) for i in range(3)]
    rotation = meshes[0].matrix_world.to_3x3().col[2]
    up = "XYZ"[max(range(3), key=lambda i: abs(rotation[i]))]
    armatures = [o for o in scene_objects if o.type == "ARMATURE"]
    bones = [
        {"name": b.name, "vertices_moved": moves.get(b.name, 0)}
        for arm in armatures
        for b in arm.data.bones
    ]
    result = {
        "blender_version": ".".join(str(n) for n in bpy.app.version),
        "triangles": totals,
        "size_m": [h - low for h, low in zip(hi_all, lo_all, strict=True)],
        "scale": list(meshes[0].matrix_world.to_scale()),
        "orientation": {"up": up},
        "armature": {"bones": bones} if armatures else None,
        "parts": parts,
    }
    print(MARKER + json.dumps(result))
    if args.renders:
        _render(bpy, vector, args.renders, lo_all, hi_all)


if __name__ == "__main__":  # pragma: no cover
    main()
