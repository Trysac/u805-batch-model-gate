"""Blender-side measurement. The only module that imports bpy.

Run as ``blender --background --factory-startup --python measure.py -- MODEL``. It only
measures and prints one ``MODEL_GATE_JSON:`` line; it never judges and never writes next to
the input. Duplicate vertices are welded in a bmesh copy only.
"""

import sys  # pragma: no cover
from pathlib import Path  # pragma: no cover
from typing import Any  # pragma: no cover

MARKER = "MODEL_GATE_JSON:"  # pragma: no cover
# Blender's glTF exporter parks the vertices that had no weight on a bone with this name.
NEUTRAL_BONE = "neutral_bone"  # pragma: no cover
# Same list as core/rules.py, which this script cannot import; a test compares them.
COLLISION_PREFIXES = ("UCX_", "UBX_", "USP_", "UCP_", "COL_")  # pragma: no cover


def _argv() -> list[str]:  # pragma: no cover
    argv = sys.argv
    return argv[argv.index("--") + 1 :] if "--" in argv else []


def _import_model(bpy: Any, path: str) -> None:  # pragma: no cover
    suffix = Path(path).suffix.lower()
    if suffix == ".fbx":
        bpy.ops.import_scene.fbx(
            filepath=path,
            global_scale=1.0,
            axis_forward="-Z",
            axis_up="Y",
            ignore_leaf_bones=True,
        )
    elif suffix in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path, import_shading="NORMALS", disable_bone_shape=True)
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


def _inverted_faces(bm: Any) -> int:  # pragma: no cover
    """Count faces that point the wrong way, one connected surface at a time.

    Neighbours that share an edge in the same direction disagree. Inside a closed surface the
    signed volume says which side is out; on an open one the smaller group is the wrong one.
    """
    side: dict[int, int] = {}
    total = 0
    for start in bm.faces:
        if start.index in side:
            continue
        side[start.index] = 1
        stack, surface, closed = [start], [start], True
        while stack:
            face = stack.pop()
            for edge in face.edges:
                if len(edge.link_faces) != 2:
                    closed = False
                    continue
                other = next((f for f in edge.link_faces if f is not face), None)
                if other is None or other.index in side:
                    continue
                side[other.index] = side[face.index] * (1 if edge.is_contiguous else -1)
                stack.append(other)
                surface.append(other)
        flipped = sum(1 for f in surface if side[f.index] < 0)
        if closed:
            origin = surface[0].verts[0].co.copy()
            volume = 0.0
            for face in surface:
                ring = [v.co - origin for v in face.verts]
                for i in range(1, len(ring) - 1):
                    volume += side[face.index] * ring[0].dot(ring[i].cross(ring[i + 1]))
            total += flipped if volume >= 0 else len(surface) - flipped
        else:
            total += min(flipped, len(surface) - flipped)
    return total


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
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    bm.faces.index_update()
    open_edges = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    loose = sum(1 for v in bm.verts if not v.link_edges)
    zero = sum(1 for f in bm.faces if f.calc_area() < 1e-12)
    inverted = _inverted_faces(bm)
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
    if obj.parent is not None and obj.parent_type == "BONE":
        return 0, {obj.parent_bone: len(obj.data.vertices)}
    names = {g.index: g.name for g in obj.vertex_groups}
    moved: dict[str, int] = {}
    unweighted = 0
    for vertex in obj.data.vertices:
        hit = False
        for group in vertex.groups:
            if group.weight > 0:
                key = names.get(group.group, "")
                if key == NEUTRAL_BONE:
                    continue
                hit = True
                moved[key] = moved.get(key, 0) + 1
        if not hit:
            unweighted += 1
    return unweighted, moved


def _bones(armatures: list[Any], moves: dict[str, int]) -> list[dict[str, Any]]:  # pragma: no cover
    """A bone also moves what its descendants move, so a control root is not unused."""
    return [
        {
            "name": bone.name,
            "vertices_moved": moves.get(bone.name, 0)
            + sum(moves.get(child.name, 0) for child in bone.children_recursive),
        }
        for arm in armatures
        for bone in arm.data.bones
        if bone.name != NEUTRAL_BONE
    ]


def _fbx_unit(path: str) -> float:  # pragma: no cover
    """Scale that Blender gives to an untouched FBX node: the file unit in metres."""
    import importlib

    if Path(path).suffix.lower() != ".fbx":
        return 1.0
    root, _version = importlib.import_module("io_scene_fbx.parse_fbx").parse(path)
    for section in root.elems:
        if section.id != b"GlobalSettings":
            continue
        for group in section.elems:
            for prop in group.elems:
                if prop.props and prop.props[0] == b"UnitScaleFactor":
                    return float(prop.props[-1]) / 100.0
    return 0.01


def _scale(meshes: list[Any], unit: float) -> list[float]:  # pragma: no cover
    """Scale of the part furthest from 1, without the one that only converts the file unit."""
    worst = [1.0, 1.0, 1.0]
    for obj in meshes:
        scale = [float(v) for v in obj.matrix_world.to_scale()]
        if all(abs(v / unit - 1.0) < 1e-4 for v in scale):
            continue
        if max(abs(v - 1.0) for v in scale) > max(abs(v - 1.0) for v in worst):
            worst = scale
    return worst


def _up_axis(obj: Any, suffix: str) -> str:  # pragma: no cover
    """World axis that the authored up direction ends on.

    glTF data arrives already converted, so up is local +Z. OBJ keeps the file axes, so it is
    local +Y. An FBX may do either, depending on the program that wrote it.
    """
    matrix = obj.matrix_world.to_3x3().normalized()
    found = []
    for column in {".obj": (1,), ".fbx": (2, 1)}.get(suffix, (2,)):
        axis = matrix.col[column]
        i = max(range(3), key=lambda k: abs(axis[k]))
        found.append(("" if axis[i] > 0 else "-") + "XYZ"[i])
    return "Z" if "Z" in found else found[0]


def _render(
    bpy: Any, vector: Any, target: str, lo: list[float], hi: list[float]
) -> None:  # pragma: no cover
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.image_settings.file_format = "PNG"
    centre = (vector(lo) + vector(hi)) / 2.0
    radius = max(max(h - low for h, low in zip(hi, lo, strict=True)) * 2.5, 0.001)
    cam = bpy.data.objects.new("gate_cam", bpy.data.cameras.new("gate_cam"))
    cam.data.clip_start = radius / 100.0
    cam.data.clip_end = radius * 10.0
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
    solid = [o for o in meshes if not o.name.startswith(COLLISION_PREFIXES)] or meshes
    lows: list[list[float]] = []
    highs: list[list[float]] = []
    for obj in meshes:
        stats = _mesh_stats(bpy, obj, args.weld)
        empty, missing = _materials(bpy, obj)
        unweighted, moved = _weights(obj)
        for key, count in moved.items():
            moves[key] = moves.get(key, 0) + count
        lo, hi = _bbox(obj, vector)
        if obj in solid:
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
    largest = max(solid, key=lambda o: len(o.data.polygons))
    armatures = [o for o in scene_objects if o.type == "ARMATURE"]
    result = {
        "blender_version": ".".join(str(n) for n in bpy.app.version),
        "triangles": totals,
        "size_m": [h - low for h, low in zip(hi_all, lo_all, strict=True)],
        "scale": _scale(solid, _fbx_unit(args.model)),
        "orientation": {"up": _up_axis(largest, Path(args.model).suffix.lower())},
        "armature": {"bones": _bones(armatures, moves)} if armatures else None,
        "parts": parts,
    }
    print(MARKER + json.dumps(result))
    if args.renders:
        for obj in meshes:
            obj.hide_render = obj not in solid or _level(obj.name) != "LOD0"
        _render(bpy, vector, args.renders, lo_all, hi_all)


if __name__ == "__main__":  # pragma: no cover
    main()
