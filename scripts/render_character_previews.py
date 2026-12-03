"""锈仔 P-UR7 v3（7 头身）预览渲染：三点光 + 体积尘 + Glare + 6 机位（Cycles CPU）。

运行（完整，1080p / 96 samples）：
  D:\\blender_work\\tools\\blender\\blender.exe --background --python scripts/render_character_previews.py
快迭代（540p / 24 samples，无体积）：
  ... --python scripts/render_character_previews.py -- --quick
只渲染部分镜头：
  ... --python scripts/render_character_previews.py -- --quick action legs

所有输出写 D:\\blender_work\\renders（F 盘只留最终成片）。
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import set_face  # noqa: E402

WORKROOT = r"D:\blender_work"
CHAR_BLEND = os.path.join(WORKROOT, "assets", "character.blend")
RENDERS = os.path.join(WORKROOT, "renders")
CACHEDIR = os.path.join(WORKROOT, "cache")
D = math.radians

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
QUICK = "--quick" in argv
SHOT_FILTER = {a for a in argv if not a.startswith("-")}
print("MODE", "QUICK" if QUICK else "FINAL", "SHOT_FILTER", SHOT_FILTER or "ALL")

os.makedirs(RENDERS, exist_ok=True)
os.makedirs(CACHEDIR, exist_ok=True)
bpy.context.preferences.filepaths.temporary_directory = CACHEDIR

bpy.ops.wm.open_mainfile(filepath=CHAR_BLEND)
scene = bpy.context.scene


def lin(hex_str):
    h = hex_str.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


def look_at(obj, target):
    d = Vector(target) - Vector(obj.location)
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


# ---------------------------------------------------------------- 临时背景（不写回 .blend）

for c in list(bpy.data.collections):
    if c.name == "COL_RENDER_TMP":
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(c)

TMP = bpy.data.collections.new("COL_RENDER_TMP")
scene.collection.children.link(TMP)

bg_mat = bpy.data.materials.get("TMP_BackdropMAT")
if bg_mat is None:
    bg_mat = bpy.data.materials.new("TMP_BackdropMAT")
bg_mat.use_nodes = True
_b = bg_mat.node_tree.nodes["Principled BSDF"]
_b.inputs["Base Color"].default_value = (*lin("#43434A"), 1.0)
_b.inputs["Roughness"].default_value = 0.95
_b.inputs["Metallic"].default_value = 0.0

bpy.ops.mesh.primitive_plane_add(size=16, location=(0, 0.5, 0))
floor = bpy.context.object
floor.name = "TMP_Floor"
floor.data.materials.append(bg_mat)
for c in list(floor.users_collection):
    c.objects.unlink(floor)
TMP.objects.link(floor)

import bmesh  # noqa: E402

bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=64,
                      radius1=5.6, radius2=5.6, depth=9.0)
shell_me = bpy.data.meshes.new("TMP_Shell")
bm.to_mesh(shell_me)
bm.free()
shell_me.update()
shell = bpy.data.objects.new("TMP_BackdropShell", shell_me)
shell.location = (0, 0, 3.5)
shell.data.materials.append(bg_mat)
TMP.objects.link(shell)

# ---------------------------------------------------------------- 体积尘（非 quick）

if not QUICK:
    dust_mat = bpy.data.materials.new("TMP_DustVol")
    dust_mat.use_nodes = True
    nt = dust_mat.node_tree
    nt.nodes.clear()
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.72, 0.70, 0.66, 1.0)
    vol.inputs["Density"].default_value = 0.0026
    vol.inputs["Anisotropy"].default_value = 0.45
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 1.30))
    dust = bpy.context.object
    dust.name = "TMP_DustBox"
    dust.scale = (3.6, 3.6, 2.8)
    dust.data.materials.append(dust_mat)
    for c in list(dust.users_collection):
        c.objects.unlink(dust)
    TMP.objects.link(dust)
    print("VOLUME_DUST", "ON")
else:
    print("VOLUME_DUST", "OFF")

# ---------------------------------------------------------------- 渲染设置

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 24 if QUICK else 96
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.05 if QUICK else 0.012
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
scene.cycles.diffuse_bounces = 4
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 6
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = -0.40
scene.render.film_transparent = False

world = scene.world
if world and world.node_tree:
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.030, 0.032, 0.038, 1.0)
        bg.inputs["Strength"].default_value = 0.40

# compositor：轻微 Glare
comp_ng = bpy.data.node_groups.get("CHAR_COMP")
if comp_ng is None:
    comp_ng = bpy.data.node_groups.new("CHAR_COMP", "CompositorNodeTree")
    comp_ng.interface.new_socket(name="Image", in_out="OUTPUT",
                                 socket_type="NodeSocketColor")
scene.compositing_node_group = comp_ng
cnt = comp_ng
cnt.nodes.clear()
rl = cnt.nodes.new("CompositorNodeRLayers")
gl = cnt.nodes.new("CompositorNodeGlare")
gl.inputs["Type"].default_value = "Fog Glow"
gl.inputs["Quality"].default_value = "High"
gl.inputs["Threshold"].default_value = 1.10
gl.inputs["Smoothness"].default_value = 0.15
gl.inputs["Strength"].default_value = 0.32
gl.inputs["Size"].default_value = 0.72
comp = cnt.nodes.new("NodeGroupOutput")
cnt.links.new(rl.outputs["Image"], gl.inputs["Image"])
cnt.links.new(gl.outputs["Image"], comp.inputs["Image"])
print("GLARE", gl.inputs["Type"].default_value, gl.inputs["Threshold"].default_value)

# ---------------------------------------------------------------- 灯光

light_coll = bpy.data.collections.get("COL_LIGHT_TEMP")
if light_coll is None:
    light_coll = bpy.data.collections.new("COL_LIGHT_TEMP")
    scene.collection.children.link(light_coll)


def ensure_area(name, loc, target, energy, color, size):
    o = bpy.data.objects.get(name)
    if o is None:
        data = bpy.data.lights.new(name, type="AREA")
        o = bpy.data.objects.new(name, data)
        light_coll.objects.link(o)
    o.data.type = "AREA"
    o.data.energy = energy
    o.data.color = color
    o.data.size = size
    o.location = loc
    look_at(o, target)
    return o


ensure_area("LGT_TMP_Key", (-2.4, -3.1, 2.75), (0, 0, 1.10), 460, (1.0, 0.93, 0.82), 2.2)
ensure_area("LGT_TMP_Fill", (3.1, -2.7, 1.65), (0, 0, 1.05), 130, (0.66, 0.78, 1.0), 3.4)
ensure_area("LGT_TMP_Rim", (1.3, 3.2, 3.10), (0, 0, 1.25), 420, (1.0, 0.62, 0.34), 1.8)

sun = bpy.data.objects.get("LGT_TMP_Sun")
if sun is None:
    sd = bpy.data.lights.new("LGT_TMP_Sun", type="SUN")
    sun = bpy.data.objects.new("LGT_TMP_Sun", sd)
    light_coll.objects.link(sun)
sun.data.energy = 1.1
sun.data.color = (1.0, 0.86, 0.70)
sun.rotation_euler = (D(-40), 0, D(56))

# ---------------------------------------------------------------- 机位（v3 比例：头顶 1.722 / 帽 1.885）

CAM_DEF = {
    "front": ((0.0, -5.30, 1.05), (0, 0, 1.00), 50, (1920, 1080)),
    "3q": ((-2.60, -3.60, 1.48), (0.0, -0.02, 1.00), 42, (1920, 1080)),
    "back": ((0.70, 4.35, 1.16), (0.0, 0.02, 1.02), 42, (1920, 1080)),
    # LED 特写：竖幅，屏 + 帽檐完整入画
    "led": ((0.0, -1.12, 1.66), (0.0, -0.10, 1.66), 85, (1080, 1350)),
    # 持枪动作：3/4 前侧
    "action": ((-2.70, -3.45, 1.50), (0.0, -0.22, 1.05), 40, (1920, 1080)),
    # 腿部与关节近景（髂到靴）
    "legs": ((-1.18, -2.20, 0.80), (0.0, -0.02, 0.50), 48, (1920, 1080)),
}

cams = {}
for key, (loc, target, lens, res) in CAM_DEF.items():
    name = "CAM_TMP_" + key
    o = bpy.data.objects.get(name)
    if o is None:
        data = bpy.data.cameras.new(name)
        o = bpy.data.objects.new(name, data)
        light_coll.objects.link(o)
    o.data.lens = lens
    o.data.sensor_width = 36
    o.data.sensor_fit = "HORIZONTAL"
    o.location = loc
    look_at(o, target)
    cams[key] = o

# LED 取景占比（屏宽 0.176m）
led_cam = cams["led"]
depth = (Vector(led_cam.location) - Vector((0, -0.119, 1.604))).length
fw = depth * led_cam.data.sensor_width / led_cam.data.lens
print("LED_FRAME width=%.3fm screen_ratio=%.1f%%" % (fw, 100.0 * 0.176 / fw))


def render(key, filename):
    if SHOT_FILTER and key not in SHOT_FILTER:
        print("SKIP", key)
        return None
    cam = cams[key]
    rx, ry = CAM_DEF[key][3]
    scene.camera = cam
    scene.render.resolution_x = rx if not QUICK else int(rx * 0.45)
    scene.render.resolution_y = ry if not QUICK else int(ry * 0.45)
    path = os.path.join(RENDERS, filename)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDERED", path, os.path.getsize(path), "%dx%d" % (
        scene.render.resolution_x, scene.render.resolution_y))
    return path


# ---------------------------------------------------------------- 表情与姿态

def face(name):
    mode, key = set_face.set_face(name)
    print("FACE", name, "->", key, "mode=", mode)


rig = bpy.data.objects["PUR7_Rig"]
pb = rig.pose.bones


def reset_pose():
    for b in pb:
        b.rotation_mode = "XYZ"   # 默认是 QUATERNION，写 rotation_euler 会失效
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def aim_bone(name, direction):
    """骨骼 Y 轴对准世界方向（位置不变）。"""
    bpy.context.view_layer.update()
    pbn = pb[name]
    quat = Vector((0, 1, 0)).rotation_difference(Vector(direction).normalized())
    pbn.matrix = Matrix.Translation(pbn.matrix.translation) @ quat.to_matrix().to_4x4()
    bpy.context.view_layer.update()


# ---------------------------------------------------------------- 1-3：站姿三视图

reset_pose()
face("happy")
bpy.context.view_layer.update()
render("front", "preview_v3_front.png")
render("3q", "preview_v3_3q.png")
render("back", "preview_v3_back.png")

# ---------------------------------------------------------------- 4：LED 特写（含帽子）

render("led", "preview_v3_led_hat.png")

# ---------------------------------------------------------------- 5：持枪动作

BODY_TURN = D(-18)
pose = {
    "root": (0, 0, BODY_TURN),
    "chest": (D(-2), 0, D(-3)),
    "head": (D(-3), 0, D(-8)),
    "hat": (D(2), 0, 0),
    "thigh_R": (D(5), 0, 0),
    "shin_R": (D(-8), 0, 0),
    "thigh_L": (D(-6), 0, 0),
    "shin_L": (D(6), 0, 0),
    "upperarm_L": (D(8), 0, D(-6)),
    "forearm_L": (D(-14), 0, 0),
    # 右臂抬起、手腕回压，让枪口朝前
    "upperarm_R": (D(-58), 0, 0),
    "forearm_R": (D(-22), 0, 0),
    "hand_R": (D(78), 0, 0),
}
for bone, rot in pose.items():
    if bone in pb:
        pb[bone].rotation_mode = "XYZ"
        pb[bone].rotation_euler = rot
bpy.context.view_layer.update()

barrel = bpy.data.objects["PUR7_GunBarrel"]
mz = (barrel.matrix_world.to_3x3() @ Vector((0, 0, 1))).normalized()
print("MUZZLE_DIR", tuple(round(v, 3) for v in mz),
      "HAND_R", tuple(round(v, 2) for v in pb["hand_R"].matrix.translation))

face("cool")
bpy.context.view_layer.update()
render("action", "preview_v3_action.png")

# ---------------------------------------------------------------- 6：腿部与关节近景

reset_pose()
face("happy")
bpy.context.view_layer.update()
render("legs", "preview_v3_legs.png")

print("PREVIEW_DONE")
