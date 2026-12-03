"""锈仔 P-UR7 白模（clay）流程。

用法：
  blender.exe --background --python scripts/render_clay.py -- --build
      → 打开 character.blend，全部材质换成中灰哑光 clay，另存 character_clay.blend
  blender.exe --background --python scripts/render_clay.py -- --shot front
      → 打开 character_clay.blend，渲染单张 1080p 到 D:\\blender_work\\renders\\clay_*.png
  shot 可选：front / side / 3q / back / action / head
  快迭代可选参数：--samples 8 --scale 60（采样数与分辨率百分比）
"""
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

WORKROOT = r"D:\blender_work"
CHAR = os.path.join(WORKROOT, "assets", "character.blend")
CLAY = os.path.join(WORKROOT, "assets", "character_clay.blend")
RENDERS = os.path.join(WORKROOT, "renders")
CACHEDIR = os.path.join(WORKROOT, "cache")
D = math.radians

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BUILD = "--build" in argv
SHOT = ""
FACE = ""
SAMPLES = 32
SCALE = 100
for i, a in enumerate(argv):
    if a == "--shot" and i + 1 < len(argv):
        SHOT = argv[i + 1]
    elif a == "--face" and i + 1 < len(argv):
        FACE = argv[i + 1]
    elif a == "--samples" and i + 1 < len(argv):
        SAMPLES = int(argv[i + 1])
    elif a == "--scale" and i + 1 < len(argv):
        SCALE = int(argv[i + 1])

os.makedirs(RENDERS, exist_ok=True)
os.makedirs(CACHEDIR, exist_ok=True)
bpy.context.preferences.filepaths.temporary_directory = CACHEDIR


def lin(h):
    h = h.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


# ---------------------------------------------------------------- clay 材质
if BUILD:
    bpy.ops.wm.open_mainfile(filepath=CHAR)
    clay = bpy.data.materials.new("MAT_CLAY")
    clay.use_nodes = True
    nt = clay.node_tree
    nt.nodes.clear()
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*lin("#B4B3AF"), 1.0)
    b.inputs["Roughness"].default_value = 0.62
    b.inputs["Metallic"].default_value = 0.0
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = 0.30
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])

    led = bpy.data.materials.new("MAT_CLAY_LED")
    led.use_nodes = True
    nt2 = led.node_tree
    nt2.nodes.clear()
    b2 = nt2.nodes.new("ShaderNodeBsdfPrincipled")
    b2.inputs["Base Color"].default_value = (*lin("#9E9E9A"), 1.0)
    b2.inputs["Roughness"].default_value = 0.55
    b2.inputs["Emission Color"].default_value = (*lin("#C9C9C4"), 1.0)
    b2.inputs["Emission Strength"].default_value = 1.6
    out2 = nt2.nodes.new("ShaderNodeOutputMaterial")
    nt2.links.new(b2.outputs["BSDF"], out2.inputs["Surface"])

    # 面板玻璃：白模里保持深色，脸才读得出来
    glass = bpy.data.materials.new("MAT_CLAY_GLASS")
    glass.use_nodes = True
    nt3 = glass.node_tree
    nt3.nodes.clear()
    b3 = nt3.nodes.new("ShaderNodeBsdfPrincipled")
    b3.inputs["Base Color"].default_value = (*lin("#141416"), 1.0)
    b3.inputs["Roughness"].default_value = 0.22
    b3.inputs["Metallic"].default_value = 0.0
    out3 = nt3.nodes.new("ShaderNodeOutputMaterial")
    nt3.links.new(b3.outputs["BSDF"], out3.inputs["Surface"])

    for ob in bpy.data.objects:
        if ob.type not in ("MESH", "CURVE", "FONT"):
            continue
        # 新脸：黑玻璃面板 + 独立发光眼条/嘴线（形态键）；旧名 LED_Screen 继续兼容
        use_led = (ob.name.startswith("PUR7_LED_Screen")
                   or ob.name.startswith("PUR7_Face_Eyes")
                   or ob.name.startswith("PUR7_Face_Mouth")
                   or ob.name.startswith("PUR7_LED_CrackGlow"))
        use_glass = ob.name.endswith("FacePanel") or ob.name.startswith("PUR7_GaugeFace")
        mt = led if use_led else (glass if use_glass else clay)
        if not ob.data.materials:
            if ob.type == "MESH":
                ob.data.materials.append(mt)
            continue
        for i in range(len(ob.data.materials)):
            ob.data.materials[i] = mt

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.0
    bpy.ops.wm.save_as_mainfile(filepath=CLAY)
    print("CLAY_SAVED", CLAY, os.path.getsize(CLAY))
    raise SystemExit(0)

# ---------------------------------------------------------------- 渲染单张
bpy.ops.wm.open_mainfile(filepath=CLAY)
scene = bpy.context.scene

if FACE:
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    import set_face  # noqa: E402
    print("CLAY_FACE", set_face.set_face(FACE))

# 中性灰世界
world = scene.world or bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
# 中深灰环境：白模是浅灰，背景必须压到 0.25 左右亮度，轮廓才跳得出来
bg.inputs["Color"].default_value = (0.055, 0.060, 0.068, 1.0)
bg.inputs["Strength"].default_value = 1.0

# 背景棚：一片地面 + 半圆背板，深灰哑光
bgm = bpy.data.materials.new("MAT_CLAY_BG")
bgm.use_nodes = True
bb = bgm.node_tree.nodes["Principled BSDF"]
bb.inputs["Base Color"].default_value = (*lin("#4E5054"), 1.0)
bb.inputs["Roughness"].default_value = 0.95
bb.inputs["Metallic"].default_value = 0.0

import bmesh  # noqa: E402

bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=64,
                      radius1=7.0, radius2=7.0, depth=12.0)
me = bpy.data.meshes.new("CLAY_BG")
bm.to_mesh(me)
bm.free()
shell = bpy.data.objects.new("CLAY_BG_Shell", me)
shell.location = (0, 0, 4.0)
shell.data.materials.append(bgm)
scene.collection.objects.link(shell)

bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1.0)
me2 = bpy.data.meshes.new("CLAY_FLOOR")
bm.to_mesh(me2)
bm.free()
floor = bpy.data.objects.new("CLAY_FLOOR", me2)
floor.scale = (9.0, 9.0, 1.0)
floor.data.materials.append(bgm)
scene.collection.objects.link(floor)


def look_at(obj, target):
    dv = Vector(target) - Vector(obj.location)
    obj.rotation_euler = dv.to_track_quat("-Z", "Y").to_euler()


def area(name, loc, target, energy, size, color=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    o.location = loc
    look_at(o, target)
    scene.collection.objects.link(o)
    return o


# 三点柔光（全部大面积，弱对比）
area("CLAY_KEY", (-2.8, -3.6, 3.0), (0, 0, 1.0), 620, 3.4)
area("CLAY_FILL", (3.4, -2.6, 1.8), (0, 0, 0.9), 260, 4.2, (0.94, 0.96, 1.0))
area("CLAY_RIM", (1.2, 3.8, 3.2), (0, 0, 1.2), 420, 3.0)

sun = bpy.data.lights.new("CLAY_SUN", "SUN")
sun.energy = 0.6
sun.color = (1.0, 0.97, 0.92)
so = bpy.data.objects.new("CLAY_SUN", sun)
so.rotation_euler = (D(-38), 0, D(52))
scene.collection.objects.link(so)

CAM = {
    "front": ((0.0, -5.60, 1.02), (0, 0, 0.94), 50, (1920, 1080)),
    "side": ((5.40, 0.02, 1.02), (0, 0.02, 0.94), 50, (1920, 1080)),
    "3q": ((-3.40, -4.00, 1.32), (0, 0, 0.96), 45, (1280, 720)),
    "back": ((0.40, 5.40, 1.04), (0, 0.02, 0.94), 50, (1920, 1080)),
    "action": ((-3.60, -4.10, 1.46), (0, -0.10, 1.00), 40, (1920, 1080)),
    "head": ((0.0, -1.55, 1.64), (0, -0.02, 1.64), 85, (1080, 1350)),
}

if SHOT not in CAM:
    raise SystemExit("SHOT must be one of %s" % sorted(CAM))

loc, target, lens, res = CAM[SHOT]
cd = bpy.data.cameras.new("CLAY_CAM")
cd.lens = lens
cd.sensor_width = 36
cd.sensor_fit = "HORIZONTAL"
cam = bpy.data.objects.new("CLAY_CAM", cd)
cam.location = loc
look_at(cam, target)
scene.collection.objects.link(cam)
scene.camera = cam
scene.render.resolution_x, scene.render.resolution_y = res
scene.render.resolution_percentage = SCALE
# 3GB 机器必须用 PNG：OPEN_EXR 的 tile buffer 在 1920x1080 下会爆内存
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.compression = 9
scene.render.image_settings.color_mode = "RGB"
scene.render.film_transparent = False
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = False
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.use_auto_tile = True
scene.cycles.tile_size = 8
scene.render.use_persistent_data = False
scene.render.threads_mode = "FIXED"
scene.render.threads = 2

# 动作镜头：抬手举枪 + 手指握拢
if SHOT == "action":
    rig = bpy.data.objects["PUR7_Rig"]
    pb = rig.pose.bones
    for b in pb:
        b.rotation_mode = "XYZ"
        b.matrix_basis = Matrix.Identity(4)
    pose = {
        "root": (0, 0, D(-16)),
        "chest": (D(-2), 0, D(-4)),
        "head": (D(-4), 0, D(-10)),
        "hat": (D(3), 0, 0),
        "thigh_R": (D(6), 0, 0),
        "shin_R": (D(-10), 0, 0),
        "thigh_L": (D(-7), 0, D(4)),
        "shin_L": (D(8), 0, 0),
        "upperarm_L": (D(10), 0, D(-8)),
        "forearm_L": (D(-24), 0, 0),
        "upperarm_R": (D(-58), 0, 0),
        "forearm_R": (D(-22), 0, 0),
        "hand_R": (D(78), 0, 0),
    }
    for bone, rot in pose.items():
        if bone in pb:
            pb[bone].rotation_euler = rot
    for fn in ("index", "mid", "ring", "pinky"):
        pb["finger_%s_R" % fn].rotation_euler = (D(-52), 0, 0)
        pb["finger_%s_02_R" % fn].rotation_euler = (D(-58), 0, 0)
    pb["finger_thumb_R"].rotation_euler = (0, 0, D(-28))
    pb["thumb_02_R"].rotation_euler = (D(-40), 0, 0)
    bpy.context.view_layer.update()

path = os.path.join(RENDERS, "clay_%s.png" % SHOT)
scene.render.filepath = path
bpy.ops.render.render(write_still=True)
print("CLAY_RENDERED", path, os.path.getsize(path), "%dx%d" % (res[0], res[1]))
