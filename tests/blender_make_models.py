"""Run inside Blender: ``blender -b --python blender_make_models.py -- GOOD DEFECTS``.

Writes sound models and one model per rule, named after the only rule it must break.
"""

import sys
from pathlib import Path

import bpy
from mathutils import Matrix

good, bad = (Path(p) for p in sys.argv[sys.argv.index("--") + 1 :])


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def part(name, verts, faces, location=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    bpy.context.scene.collection.objects.link(obj)
    return obj


def box(size=1.0, offset=0.0):
    h = size / 2
    verts = [(x + offset, y, z) for z in (0, size) for x, y in ((-h, -h), (h, -h), (h, h), (-h, h))]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return verts, faces


def skeleton(bones=("Root", "Arm"), weighted=8):
    """Root moves nothing itself: it only carries Arm."""
    body = part("Body", *box())
    arm = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    for i, name in enumerate(bones):
        bone = arm.data.edit_bones.new(name)
        bone.head, bone.tail = (i, 0, 0), (i, 0, 1)
        if name == "Arm":
            bone.parent = arm.data.edit_bones["Root"]
    bpy.ops.object.mode_set(mode="OBJECT")
    body.vertex_groups.new(name="Arm").add(list(range(weighted)), 1.0, "REPLACE")
    body.parent = arm
    body.modifiers.new("Rig", "ARMATURE").object = arm
    return body


def glb(folder, name, **options):
    bpy.ops.export_scene.gltf(filepath=str(folder / f"{name}.glb"), export_format="GLB", **options)


def fbx(folder, name):
    bpy.ops.export_scene.fbx(filepath=str(folder / f"{name}.fbx"))


def torus():
    """Concave: many faces look towards the centre without being inverted."""
    bpy.ops.mesh.primitive_torus_add()
    obj = bpy.context.object
    obj.data.transform(Matrix.Translation((0, 0, -min(v.co.z for v in obj.data.vertices))))


for folder in (good, bad):
    folder.mkdir(parents=True, exist_ok=True)

for name, build in {"box": lambda: part("Box", *box()), "torus": torus, "rig": skeleton}.items():
    reset()
    build()
    glb(good, name)
    fbx(good, name)
reset()
part("Box", *box())
bpy.ops.wm.obj_export(filepath=str(good / "box.obj"))
reset()
part("Crate_LOD0", *box())
part("Crate_LOD1", *box())
part("UCX_Crate", *box(3.0, 1.0))
glb(good, "levels")

reset()
bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32)
sphere = bpy.context.object.data
sphere.transform(Matrix.Translation((0, 0, 1)))
glb(bad, "max-triangles")
reset()
part("Box", *box()).scale = (2, 2, 2)
glb(bad, "scale-reference")
reset()
part("Box", *box(offset=3.0))
glb(bad, "pivot-outside-base")
reset()
# A box centred on its own side keeps the pivot right when it lies down.
verts, faces = box()
lying = part("Box", [(x, y - 0.5, z - 0.5) for x, y, z in verts], faces)
lying.rotation_euler = (-1.5707963267948966, 0, 0)
glb(bad, "orientation-axis")
reset()
slot = part("Box", *box())
slot.data.materials.append(None)
slot.data.materials.append(bpy.data.materials.new("Paint"))
for polygon in slot.data.polygons[3:]:
    polygon.material_index = 1
glb(bad, "empty-material-slot")
reset()
verts, faces = box()
faces[1] = tuple(reversed(faces[1]))
part("Box", verts, faces)
glb(bad, "normals-inverted")
reset()
verts, faces = box()
# A sliver between two sides, so the surface stays closed and in one piece.
faces[2] = (0, 8, 1, 5, 4)
part("Box", [*verts, (0, -0.5, 0)], [*faces, (0, 1, 8)])
fbx(bad, "zero-area-faces")
reset()
verts, faces = box()
part("Box", verts, faces[:1] + faces[2:])
glb(bad, "open-edges")
reset()
verts, faces = box()
part("Box", [*verts, (0, 0, 0.5)], faces)
fbx(bad, "loose-vertices")
reset()
left, faces = box(0.4, -0.5)
right, _ = box(0.4, 0.5)
part("Box", left + right, faces + [tuple(i + 8 for i in f) for f in faces])
glb(bad, "parts-joined")
reset()
skeleton(weighted=7)
glb(bad, "weight-missing")
reset()
skeleton(bones=("Root", "Arm", "Idle"))
glb(bad, "bone-unused")
reset()
bpy.ops.wm.obj_import(filepath=str(good / "box.obj"))
bpy.ops.wm.obj_export(filepath=str(bad / "missing-texture.obj"))
(bad / "missing-texture.mtl").write_text("newmtl Paint\nmap_Kd gone.png\n")
text = (bad / "missing-texture.obj").read_text()
(bad / "missing-texture.obj").write_text(
    "mtllib missing-texture.mtl\n" + text.replace("\nf ", "\nusemtl Paint\nf ", 1)
)
