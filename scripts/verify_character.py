"""character.blend 交付校验（无头打开，打印规模与完整性）。

运行：
  D:\\blender_work\\tools\\blender\\blender.exe --background --python scripts/verify_character.py
"""
import os

import bpy
from mathutils import Vector

ROOT = r"D:\blender_work"
BLEND = os.path.join(ROOT, "assets", "character.blend")

bpy.ops.wm.open_mainfile(filepath=BLEND)
scene = bpy.context.scene

print("FILE", bpy.data.filepath)
print("OBJECTS", len(bpy.data.objects))
print("MESHES", len([o for o in bpy.data.objects if o.type == "MESH"]))
print("CURVES", len([o for o in bpy.data.objects if o.type == "CURVE"]))
print("ARMATURES", len(bpy.data.armatures))
print("MATERIALS", len(bpy.data.materials))
print("IMAGES", [(i.name, tuple(i.size), bool(i.packed_file)) for i in bpy.data.images])
print("TEX_DIR", bpy.context.preferences.filepaths.temporary_directory)

arm = bpy.data.objects.get("PUR7_Rig")
print("BONES", len(arm.data.bones))
print("BONE_NAMES", sorted(b.name for b in arm.data.bones))

for cname in ("COL_RIG", "COL_BODY", "COL_LED", "COL_WEAPONS", "COL_PROPS"):
    c = bpy.data.collections.get(cname)
    print("COLL", cname, len(c.objects) if c else "MISSING")

# 每个几何体都必须刚性挂到骨骼上
loose = []
for o in bpy.data.objects:
    if o.type in {"MESH", "CURVE"}:
        if o.parent != arm or o.parent_type != "BONE":
            loose.append((o.name, o.parent_type))
print("LOOSE_GEOMETRY", loose[:10], "COUNT", len(loose))

# 原点与尺度
zs = []
for o in bpy.data.objects:
    if o.type == "MESH" and o.name.startswith("PUR7_"):
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            zs.append(w.z)
print("BODY_HEIGHT", round(min(zs), 4), round(max(zs), 4))

# rest pose 必须干净
dirty = []
for pbn in arm.pose.bones:
    if tuple(round(v, 6) for v in pbn.rotation_euler) != (0, 0, 0) or \
       tuple(round(v, 6) for v in pbn.location) != (0, 0, 0):
        dirty.append(pbn.name)
print("REST_POSE_DIRTY", dirty)

# 表情系统：v5 形态键（物理眼/嘴）；旧图集屏只做兼容检查
for obname in ("PUR7_Face_Eyes", "PUR7_Face_Mouth"):
    ob = bpy.data.objects.get(obname)
    if ob and ob.data.shape_keys:
        keys = [k.name for k in ob.data.shape_keys.key_blocks]
        vals = {k.name: round(k.value, 2) for k in
                ob.data.shape_keys.key_blocks[1:] if k.value > 0.001}
        print("FACE_PART", obname, "KEYS", keys, "ACTIVE", vals)
    else:
        print("FACE_PART", obname, "MISSING")
rig = bpy.data.objects.get("PUR7_Rig")
print("FACE_EXPR", rig.get("face_expr", "unset") if rig else "no rig")

screen = bpy.data.objects.get("PUR7_LED_Screen")
if screen:
    print("LED_PROPS", screen["led_face"], screen["led_row"], screen["led_col"])
    mat = screen.active_material
    print("LED_MAT", mat.name)
    if mat.node_tree.animation_data:
        for fc in mat.node_tree.animation_data.drivers:
            print("DRIVER", fc.data_path, fc.array_index, fc.driver.expression,
                  "valid=", fc.driver.is_valid)
else:
    print("LED_SCREEN", "NONE (v5 shape-key face)")

# 武器
for w in ("PUR7_GunBarrel", "PUR7_GunGrip", "PUR7_GunCylinder", "PUR7_RifleReceiver"):
    o = bpy.data.objects.get(w)
    print("WEAPON", w, bool(o), o.parent_bone if o else None)

print("VERIFY_DONE")
