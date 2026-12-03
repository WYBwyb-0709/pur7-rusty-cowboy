# -*- coding: utf-8 -*-
"""锈仔 P-UR7 v3 —— 标准人形（7.0 头身）旧型号机器人。

设计要点（v3，相对 v2 全面重做）：
- 比例：贴地到头顶 1.722 m，头高 0.244 m ≈ 7.06 头身；肩宽 0.46 m；
  腿长正常（胯 0.925 / 膝 0.487 / 踝 0.098）；双臂自然下垂，指尖到大腿中段。
- 取消所有怪拼件（拖把杆小腿、旱冰轮、软管手臂、扳手食指、缺指）。
  两腿两手都是标准机械肢体：钣金护套 + 伺服关节 + 液压杆 + 卡箍。
- 气质：服役很久的老款人形机。紫漆褪色发白、清漆发黄、边角磨出底漆与金属、
  螺丝孔锈流痕、关节积油污、几处同色钣金修补（体面修补 + 铆钉）。
- 保留身份符号：LED 脸裂纹/死像素、牛仔帽（真弹孔）、腰带枪套、靴刺、
  背部电池包 + 拖地电线；胶带只留一两处零星补丁。
- 贴图：assets/textures 下的 CC0 2K PBR（Poly Haven / ambientCG），
  albedo + normal + roughness 全接；分层面板用 Pointiness/噪波驱动磨损。
- 绑定：机械刚性（BONE parent），45 骨，pose 可动、rest 为干净站姿。

运行：
  blender.exe --background --factory-startup --python scripts/build_character.py
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector, noise

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import led_atlas  # noqa: E402

WORKROOT = r"D:\blender_work"
TEXDIR = os.path.join(WORKROOT, "textures")
OUT_BLEND = os.path.join(WORKROOT, "assets", "character.blend")
ATLAS_PNG = os.path.join(TEXDIR, "led_atlas.png")
CACHEDIR = os.path.join(WORKROOT, "cache")
D = math.radians

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 24
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 1.0
# 临时/缓存一律写 D 盘
os.makedirs(CACHEDIR, exist_ok=True)
bpy.context.preferences.filepaths.temporary_directory = CACHEDIR
bpy.context.preferences.filepaths.save_version = 1


def new_coll(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


COL_RIG = new_coll("COL_RIG")
COL_BODY = new_coll("COL_BODY")
COL_LED = new_coll("COL_LED")
COL_WEAPONS = new_coll("COL_WEAPONS")
COL_PROPS = new_coll("COL_PROPS")
COL_LIGHT = new_coll("COL_LIGHT_TEMP")
COL_CUT = new_coll("COL_CUTTER_TMP")

BINDS = []  # (object, bone_name)


def bind(obj, bone):
    if bone:
        BINDS.append((obj, bone))
    return obj


def move_to(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


def lin(hex_str):
    h = hex_str.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


# ---------------------------------------------------------------- 贴图（全部 CC0 2K PBR）

SETS = {
    "paint": ("painted_metal_shutter", "diff", "nor_gl", "rough", "ao"),
    "metal": ("metal_plate", "diff", "nor", "rough", "ao"),
    "rust": ("rusty_metal_04", "diff", "nor_gl", "rough", "ao"),
    "rust2": ("rusty_corrugated_iron", "diff", "nor_gl", "rough", "ao"),
    "dirt": ("dirt", "diff", "nor", "rough", "ao"),
    "sand": ("sand_01", "diff", "nor_gl", "rough", "ao"),
    "leather": ("brown_leather", "albedo", "nor_gl", "rough", "ao"),
    "felt": ("terry_cloth", "diff", "nor_gl", "rough", "ao"),
    "denim": ("denim_fabric_05", "diff", "nor_gl", "rough", "ao"),
}

TEX = {}
MISSING_TEX = []
for key, (folder, *names) in SETS.items():
    for slot, suf in zip(("color", "normal", "rough", "ao"), names):
        path = os.path.join(TEXDIR, folder, "%s_%s_2k.jpg" % (folder, suf))
        if not os.path.exists(path):
            MISSING_TEX.append(path)
            continue
        img = bpy.data.images.load(path, check_existing=True)
        img.colorspace_settings.name = "Non-Color" if slot in ("normal", "rough", "ao") else "sRGB"
        TEX["%s_%s" % (key, slot)] = img
print("TEX_LOADED", len(TEX), "MISSING", MISSING_TEX)

# metal_plate 额外带 metalness 图（别的贴图没有）
_p = os.path.join(TEXDIR, "metal_plate", "metal_plate_metal_2k.jpg")
if os.path.exists(_p):
    _im = bpy.data.images.load(_p, check_existing=True)
    _im.colorspace_settings.name = "Non-Color"
    TEX["metal_metal"] = _im


# ---------------------------------------------------------------- 节点工具

def _ramp(nt, p0, p1, lo=(0, 0, 0, 1), hi=(1, 1, 1, 1), x=0, y=0):
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.location = (x, y)
    r.color_ramp.elements[0].position = p0
    r.color_ramp.elements[0].color = lo
    r.color_ramp.elements[1].position = p1
    r.color_ramp.elements[1].color = hi
    return r


def _mix(nt, blend, fac, c1, c2, x=0, y=0):
    m = nt.nodes.new("ShaderNodeMixRGB")
    m.location = (x, y)
    m.blend_type = blend
    m.inputs["Fac"].default_value = fac
    if c1 is not None:
        if isinstance(c1, tuple):
            m.inputs["Color1"].default_value = c1
    if c2 is not None and isinstance(c2, tuple):
        m.inputs["Color2"].default_value = c2
    return m


def _img(nt, key, x=-700, y=0, non_color=False):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.location = (x, y)
    n.image = TEX[key]
    n.interpolation = "Linear"
    if non_color:
        n.image.colorspace_settings.name = "Non-Color"
    return n


def _mapping(nt, scale=1.0, x=-880, y=0, rot_z=0.0):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (x - 200, y)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (x, y)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    mp.inputs["Rotation"].default_value = (0, 0, rot_z)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    return mp


def _noise(nt, vec, scale, detail=8.0, rough=0.55, x=-500, y=0, distortion=0.0):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.location = (x, y)
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    if "Distortion" in n.inputs:
        n.inputs["Distortion"].default_value = distortion
    nt.links.new(vec, n.inputs["Vector"])
    return n


def _normal(nt, key, strength, vec, x=-420, y=-300):
    img = _img(nt, key, x - 200, y, non_color=True)
    nt.links.new(vec, img.inputs["Vector"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (x, y)
    nm.inputs["Strength"].default_value = strength
    nt.links.new(img.outputs["Color"], nm.inputs["Color"])
    return nm


def _bump(nt, height, bsdf, strength=0.25, distance=0.02, x=-160, y=-260):
    b = nt.nodes.new("ShaderNodeBump")
    b.location = (x, y)
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = distance
    nt.links.new(height, b.inputs["Height"])
    nt.links.new(b.outputs["Normal"], bsdf.inputs["Normal"])
    return b


def _bsdf(nt, x=200, y=0):
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.location = (x, y)
    return b


def _out(nt, shader, x=520, y=0):
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    o.location = (x, y)
    nt.links.new(shader, o.inputs["Surface"])
    return o


# ---------------------------------------------------------------- 分层旧化材质

def mat_aged_paint(name, paint_hex, dark_hex="#4C2F72", fade_hex="#A796B6",
                   primer_hex="#9B9488", rough=0.34, chip=0.55, rust_amt=0.85,
                   dust_amt=0.40, scale=2.2, tiling_rot=0.0):
    """五层旧化：紫漆（褪色/发黄清漆）→ 底漆 → 裸露金属 → 锈蚀 → 灰尘。

    颜色层用真实 painted_metal_shutter albedo 做明度细节；磨损由 Pointiness
    + 多尺度噪波共同驱动；金属/粗糙度逐层不同，最后由灰尘覆盖朝上的表面。
    """
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links
    mp = _mapping(nt, scale, rot_z=tiling_rot)
    vec = mp.outputs["Vector"]
    detail = _img(nt, "paint_color", -700, 320)
    L.new(vec, detail.inputs["Vector"])

    # --- 紫色主漆（细节明度压入色相）
    col_paint = _mix(nt, "MULTIPLY", 0.35, (*lin(paint_hex), 1.0), None, -460, 420)
    L.new(detail.outputs["Color"], col_paint.inputs["Color2"])
    fade_n = _noise(nt, vec, 1.6, detail=8.0, rough=0.62, x=-700, y=520)
    fade_m = _ramp(nt, 0.54, 0.78, x=-500, y=520)
    L.new(fade_n.outputs["Fac"], fade_m.inputs["Fac"])
    col_fade = _mix(nt, "MIX", 0.0, None, (*lin(fade_hex), 1.0), -300, 460)
    L.new(fade_m.outputs["Color"], col_fade.inputs["Fac"])
    L.new(col_paint.outputs["Color"], col_fade.inputs["Color1"])

    # --- 磨损/掉漆遮罩：边缘点状 + 大块噪声
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    geo.location = (-900, -120)
    edge = _ramp(nt, 0.53, 0.70, x=-700, y=-80)
    L.new(geo.outputs["Pointiness"], edge.inputs["Fac"])
    chip_n = _noise(nt, vec, 5.5, detail=10.0, rough=0.68, x=-700, y=-220)
    chip_m = _ramp(nt, 0.61, 0.73, x=-500, y=-220)
    L.new(chip_n.outputs["Fac"], chip_m.inputs["Fac"])
    chip_edge = nt.nodes.new("ShaderNodeMath")
    chip_edge.location = (-300, -80)
    chip_edge.operation = "MULTIPLY"
    chip_edge.inputs[1].default_value = 0.85
    L.new(edge.outputs["Color"], chip_edge.inputs[0])
    chip_max = nt.nodes.new("ShaderNodeMath")
    chip_max.location = (-120, -140)
    chip_max.operation = "MAXIMUM"
    L.new(chip_m.outputs["Color"], chip_max.inputs[0])
    L.new(chip_edge.outputs["Value"], chip_max.inputs[1])

    # --- 锈蚀遮罩（沿 Z 拉长的锈流 + 大块噪声）
    mp_streak = _mapping(nt, 1.0, x=-880, y=-420)
    mp_streak.inputs["Scale"].default_value = (scale * 3.0, scale * 3.0, scale * 0.35)
    streak_n = _noise(nt, mp_streak.outputs["Vector"], 3.2, detail=8.0, x=-700, y=-420)
    streak_m = _ramp(nt, 0.56, 0.72, x=-500, y=-420)
    L.new(streak_n.outputs["Fac"], streak_m.inputs["Fac"])
    rust_n = _noise(nt, vec, 2.1, detail=9.0, rough=0.66, x=-700, y=-560)
    rust_m = _ramp(nt, 0.60, 0.76, x=-500, y=-560)
    L.new(rust_n.outputs["Fac"], rust_m.inputs["Fac"])
    rust_mul = nt.nodes.new("ShaderNodeMath")
    rust_mul.location = (-300, -460)
    rust_mul.operation = "MULTIPLY"
    rust_mul.inputs[1].default_value = rust_amt
    L.new(rust_m.outputs["Color"], rust_mul.inputs[0])
    rust_add = nt.nodes.new("ShaderNodeMath")
    rust_add.location = (-120, -480)
    rust_add.operation = "ADD"
    L.new(rust_mul.outputs["Value"], rust_add.inputs[0])
    r_streak = nt.nodes.new("ShaderNodeMath")
    r_streak.location = (-300, -400)
    r_streak.operation = "MULTIPLY"
    r_streak.inputs[1].default_value = 0.45
    L.new(streak_m.outputs["Color"], r_streak.inputs[0])
    L.new(r_streak.outputs["Value"], rust_add.inputs[1])
    rust_clamp = nt.nodes.new("ShaderNodeMath")
    rust_clamp.location = (0, -480)
    rust_clamp.operation = "MINIMUM"
    rust_clamp.inputs[1].default_value = 0.95
    L.new(rust_add.outputs["Value"], rust_clamp.inputs[0])

    # --- 灰尘：朝上的面 + dirt 噪波
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-700, -700)
    L.new(geo.outputs["Normal"], sep.inputs["Vector"])
    up = _ramp(nt, 0.35, 0.95, x=-500, y=-700)
    L.new(sep.outputs["Z"], up.inputs["Fac"])
    dirt_n = _noise(nt, vec, 1.3, detail=7.0, rough=0.6, x=-700, y=-820)
    dirt_m = _ramp(nt, 0.48, 0.66, x=-500, y=-820)
    L.new(dirt_n.outputs["Fac"], dirt_m.inputs["Fac"])
    dust = nt.nodes.new("ShaderNodeMath")
    dust.location = (-200, -760)
    dust.operation = "MULTIPLY"
    dust.inputs[1].default_value = dust_amt
    L.new(dirt_m.outputs["Color"], dust.inputs[0])
    dust2 = nt.nodes.new("ShaderNodeMath")
    dust2.location = (0, -760)
    dust2.operation = "MULTIPLY"
    L.new(dust.outputs["Value"], dust2.inputs[0])
    L.new(up.outputs["Color"], dust2.inputs[1])

    # --- 五个 BSDF 分层
    pnt = _bsdf(nt, 60, 520)
    L.new(col_fade.outputs["Color"], pnt.inputs["Base Color"])
    # 粗糙度：漆面 rough + 细节 0.22，清漆层发黄
    rough_paint = nt.nodes.new("ShaderNodeMath")
    rough_paint.location = (60, 380)
    rough_paint.operation = "ADD"
    rough_paint.inputs[0].default_value = rough
    rough_det = nt.nodes.new("ShaderNodeMath")
    rough_det.location = (-60, 420)
    rough_det.operation = "MULTIPLY"
    rough_det.inputs[1].default_value = 0.22
    L.new(detail.outputs["Color"], rough_det.inputs[0])
    L.new(rough_det.outputs["Value"], rough_paint.inputs[1])
    L.new(rough_paint.outputs["Value"], pnt.inputs["Roughness"])
    pnt.inputs["Metallic"].default_value = 0.0
    if "Coat Weight" in pnt.inputs:
        pnt.inputs["Coat Weight"].default_value = 0.35
        pnt.inputs["Coat Roughness"].default_value = 0.22
    if "Coat Tint" in pnt.inputs:
        pnt.inputs["Coat Tint"].default_value = (*lin("#C9AE6E"), 1.0)
    L.new(_normal(nt, "paint_normal", 0.45, vec, x=-420, y=180).outputs["Normal"],
          pnt.inputs["Normal"])

    primer = _bsdf(nt, 60, 240)
    pc = _mix(nt, "MULTIPLY", 0.5, (*lin(primer_hex), 1.0), None, -300, 240)
    L.new(detail.outputs["Color"], pc.inputs["Color2"])
    L.new(pc.outputs["Color"], primer.inputs["Base Color"])
    primer.inputs["Roughness"].default_value = 0.64
    primer.inputs["Metallic"].default_value = 0.1

    metal = _bsdf(nt, 60, 40)
    metc = _img(nt, "metal_color", -700, 40)
    metr = _img(nt, "metal_rough", -700, -80, non_color=True)
    L.new(vec, metc.inputs["Vector"])
    L.new(vec, metr.inputs["Vector"])
    tint = _mix(nt, "MULTIPLY", 1.0, None, (0.62, 0.64, 0.67, 1.0), -420, 40)
    L.new(metc.outputs["Color"], tint.inputs["Color1"])
    L.new(tint.outputs["Color"], metal.inputs["Base Color"])
    L.new(metr.outputs["Color"], metal.inputs["Roughness"])
    metal.inputs["Metallic"].default_value = 1.0
    L.new(_normal(nt, "metal_normal", 0.75, vec, x=-420, y=-60).outputs["Normal"],
          metal.inputs["Normal"])

    rustb = _bsdf(nt, 60, -200)
    rustc = _img(nt, "rust_color", -700, -200)
    rustr = _img(nt, "rust_rough", -700, -320, non_color=True)
    L.new(vec, rustc.inputs["Vector"])
    L.new(vec, rustr.inputs["Vector"])
    L.new(rustc.outputs["Color"], rustb.inputs["Base Color"])
    L.new(rustr.outputs["Color"], rustb.inputs["Roughness"])
    rustb.inputs["Metallic"].default_value = 0.12
    L.new(_normal(nt, "rust_normal", 0.9, vec, x=-420, y=-240).outputs["Normal"],
          rustb.inputs["Normal"])

    dustb = _bsdf(nt, 60, -420)
    dc = _img(nt, "dirt_color", -700, -420)
    L.new(vec, dc.inputs["Vector"])
    dcol = _mix(nt, "MULTIPLY", 1.0, None, (0.72, 0.66, 0.55, 1.0), -420, -420)
    L.new(dc.outputs["Color"], dcol.inputs["Color1"])
    L.new(dcol.outputs["Color"], dustb.inputs["Base Color"])
    dustb.inputs["Roughness"].default_value = 0.96
    dustb.inputs["Metallic"].default_value = 0.0
    L.new(_normal(nt, "dirt_normal", 0.5, vec, x=-420, y=-520).outputs["Normal"],
          dustb.inputs["Normal"])

    # 底漆 ↔ 金属 的碎边再分：用细节噪声一半一半
    chip_split = _noise(nt, vec, 14.0, detail=6.0, x=-300, y=120)
    mix_pr = nt.nodes.new("ShaderNodeMixShader")
    mix_pr.location = (260, 240)
    L.new(chip_split.outputs["Fac"], mix_pr.inputs["Fac"])
    L.new(primer.outputs["BSDF"], mix_pr.inputs[1])
    L.new(metal.outputs["BSDF"], mix_pr.inputs[2])

    mix1 = nt.nodes.new("ShaderNodeMixShader")
    mix1.location = (380, 420)
    L.new(chip_max.outputs["Value"], mix1.inputs["Fac"])
    L.new(pnt.outputs["BSDF"], mix1.inputs[1])
    L.new(mix_pr.outputs["Shader"], mix1.inputs[2])

    mix2 = nt.nodes.new("ShaderNodeMixShader")
    mix2.location = (420, 180)
    L.new(rust_clamp.outputs["Value"], mix2.inputs["Fac"])
    L.new(mix1.outputs["Shader"], mix2.inputs[1])
    L.new(rustb.outputs["BSDF"], mix2.inputs[2])

    mix3 = nt.nodes.new("ShaderNodeMixShader")
    mix3.location = (460, -60)
    L.new(dust2.outputs["Value"], mix3.inputs["Fac"])
    L.new(mix2.outputs["Shader"], mix3.inputs[1])
    L.new(dustb.outputs["BSDF"], mix3.inputs[2])
    _out(nt, mix3.outputs["Shader"], 620, 0)
    return m


def mat_aged_metal(name, tint=(0.55, 0.57, 0.60), rough=0.38, rust_amt=0.55,
                   dust_amt=0.35, scale=6.0):
    """金属件：metal_plate PBR + 锈蚀 + 灰尘，粗糙度随金属图变化。"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links
    vec = _mapping(nt, scale).outputs["Vector"]

    metal = _bsdf(nt, 120, 160)
    mc = _img(nt, "metal_color", -700, 160)
    mr = _img(nt, "metal_rough", -700, 40, non_color=True)
    mm = _img(nt, "metal_metal", -700, -80, non_color=True)
    L.new(vec, mc.inputs["Vector"])
    L.new(vec, mr.inputs["Vector"])
    L.new(vec, mm.inputs["Vector"])
    tcol = _mix(nt, "MULTIPLY", 1.0, None, (*tint, 1.0), -420, 160)
    L.new(mc.outputs["Color"], tcol.inputs["Color1"])
    L.new(tcol.outputs["Color"], metal.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMath")
    rr.location = (-200, 40)
    rr.operation = "MULTIPLY"
    rr.inputs[1].default_value = rough
    L.new(mr.outputs["Color"], rr.inputs[0])
    L.new(rr.outputs["Value"], metal.inputs["Roughness"])
    L.new(mm.outputs["Color"], metal.inputs["Metallic"])
    L.new(_normal(nt, "metal_normal", 0.9, vec, x=-420, y=-20).outputs["Normal"],
          metal.inputs["Normal"])

    rustb = _bsdf(nt, 120, -160)
    rc = _img(nt, "rust_color", -700, -160)
    rro = _img(nt, "rust_rough", -700, -280, non_color=True)
    L.new(vec, rc.inputs["Vector"])
    L.new(vec, rro.inputs["Vector"])
    L.new(rc.outputs["Color"], rustb.inputs["Base Color"])
    L.new(rro.outputs["Color"], rustb.inputs["Roughness"])
    rustb.inputs["Metallic"].default_value = 0.1
    L.new(_normal(nt, "rust_normal", 1.0, vec, x=-420, y=-200).outputs["Normal"],
          rustb.inputs["Normal"])

    dustb = _bsdf(nt, 120, -420)
    dc = _img(nt, "dirt_color", -700, -420)
    L.new(vec, dc.inputs["Vector"])
    L.new(dc.outputs["Color"], dustb.inputs["Base Color"])
    dustb.inputs["Roughness"].default_value = 0.95

    rn = _noise(nt, vec, 2.4, detail=8.0, x=-700, y=-560)
    rm = _ramp(nt, 0.60, 0.78, x=-500, y=-560)
    L.new(rn.outputs["Fac"], rm.inputs["Fac"])
    rm2 = nt.nodes.new("ShaderNodeMath")
    rm2.location = (-260, -560)
    rm2.operation = "MULTIPLY"
    rm2.inputs[1].default_value = rust_amt
    L.new(rm.outputs["Color"], rm2.inputs[0])

    dn = _noise(nt, vec, 1.2, detail=7.0, x=-700, y=-680)
    dm = _ramp(nt, 0.50, 0.68, x=-500, y=-680)
    L.new(dn.outputs["Fac"], dm.inputs["Fac"])
    dm2 = nt.nodes.new("ShaderNodeMath")
    dm2.location = (-260, -680)
    dm2.operation = "MULTIPLY"
    dm2.inputs[1].default_value = dust_amt
    L.new(dm.outputs["Color"], dm2.inputs[0])

    m1 = nt.nodes.new("ShaderNodeMixShader")
    m1.location = (300, 60)
    L.new(rm2.outputs["Value"], m1.inputs["Fac"])
    L.new(metal.outputs["BSDF"], m1.inputs[1])
    L.new(rustb.outputs["BSDF"], m1.inputs[2])
    m2 = nt.nodes.new("ShaderNodeMixShader")
    m2.location = (340, -160)
    L.new(dm2.outputs["Value"], m2.inputs["Fac"])
    L.new(m1.outputs["Shader"], m2.inputs[1])
    L.new(dustb.outputs["BSDF"], m2.inputs[2])
    _out(nt, m2.outputs["Shader"], 520, 0)
    return m


def mat_tinted_tex(name, key, tint_hex, rough=0.8, metal=0.0, bump=0.4,
                   dust_amt=0.3, scale=4.0, tint_mix=0.75):
    """单层带贴图的材质（皮革/毛毡/布/胶带）。"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links
    vec = _mapping(nt, scale).outputs["Vector"]
    b = _bsdf(nt, 120, 0)
    tc = _img(nt, key + "_color", -700, 160)
    tr = _img(nt, key + "_rough", -700, 40, non_color=True)
    L.new(vec, tc.inputs["Vector"])
    L.new(vec, tr.inputs["Vector"])
    # 只取贴图的明度细节，色相/明度由 tint 控制。
    # 旧写法用 COLOR 混合会把明度取自深 tint，再叠深色贴图 → 近乎纯黑。
    bw = nt.nodes.new("ShaderNodeRGBToBW")
    bw.location = (-520, 200)
    L.new(tc.outputs["Color"], bw.inputs["Color"])
    lum_mul = nt.nodes.new("ShaderNodeMath")
    lum_mul.location = (-360, 200)
    lum_mul.operation = "MULTIPLY"
    lum_mul.inputs[1].default_value = 0.55 + 1.15 * tint_mix
    L.new(bw.outputs["Val"], lum_mul.inputs[0])
    lum_add = nt.nodes.new("ShaderNodeMath")
    lum_add.location = (-220, 200)
    lum_add.operation = "ADD"
    lum_add.inputs[1].default_value = 0.34 - 0.26 * tint_mix
    L.new(lum_mul.outputs["Value"], lum_add.inputs[0])
    c = _mix(nt, "MULTIPLY", 1.0, (*lin(tint_hex), 1.0), None, -60, 200)
    L.new(lum_add.outputs["Value"], c.inputs["Color2"])
    L.new(c.outputs["Color"], b.inputs["Base Color"])
    rr = nt.nodes.new("ShaderNodeMath")
    rr.location = (-200, 40)
    rr.operation = "MULTIPLY"
    rr.inputs[1].default_value = rough
    L.new(tr.outputs["Color"], rr.inputs[0])
    L.new(rr.outputs["Value"], b.inputs["Roughness"])
    b.inputs["Metallic"].default_value = metal
    L.new(_normal(nt, key + "_normal", bump, vec, x=-420, y=-20).outputs["Normal"],
          b.inputs["Normal"])
    if dust_amt > 0:
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        geo.location = (-700, -240)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-520, -240)
        L.new(geo.outputs["Normal"], sep.inputs["Vector"])
        up = _ramp(nt, 0.45, 0.95, x=-360, y=-240)
        L.new(sep.outputs["Z"], up.inputs["Fac"])
        dn = _noise(nt, vec, 1.4, detail=7.0, x=-700, y=-380)
        dm = _ramp(nt, 0.48, 0.66, x=-500, y=-380)
        L.new(dn.outputs["Fac"], dm.inputs["Fac"])
        m2 = nt.nodes.new("ShaderNodeMath")
        m2.location = (-260, -300)
        m2.operation = "MULTIPLY"
        m2.inputs[1].default_value = dust_amt
        L.new(up.outputs["Color"], m2.inputs[0])
        m3 = nt.nodes.new("ShaderNodeMath")
        m3.location = (-80, -340)
        m3.operation = "MULTIPLY"
        L.new(m2.outputs["Value"], m3.inputs[0])
        L.new(dm.outputs["Color"], m3.inputs[1])
        dustc = _mix(nt, "MULTIPLY", 0.0, None, (0.56, 0.50, 0.42, 1.0), 70, -280)
        L.new(m3.outputs["Value"], dustc.inputs["Fac"])
        L.new(c.outputs["Color"], dustc.inputs["Color1"])
        L.new(dustc.outputs["Color"], b.inputs["Base Color"])
    _out(nt, b.outputs["BSDF"], 520, 0)
    return m


def mat_solid(name, color_hex, rough=0.5, metal=0.0, spec=0.4, coat=0.0,
              emission=None, emit=0.0, noise_amt=0.0, noise_scale=30.0, bump=0.0,
              transmission=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    base = lin(color_hex)
    b.inputs["Base Color"].default_value = (*base, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = spec
    if "Coat Weight" in b.inputs:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.08
    if transmission:
        b.inputs["Transmission Weight"].default_value = transmission
        b.inputs["IOR"].default_value = 1.45
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = "DITHERED"
    if emission:
        b.inputs["Emission Color"].default_value = (*lin(emission), 1.0)
        b.inputs["Emission Strength"].default_value = emit
    if noise_amt > 0 or bump > 0:
        L = nt.links
        tc = nt.nodes.new("ShaderNodeTexCoord")
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.inputs["Scale"].default_value = noise_scale
        ns.inputs["Detail"].default_value = 6.0
        L.new(tc.outputs["Object"], ns.inputs["Vector"])
        if noise_amt > 0:
            col = _mix(nt, "MIX", noise_amt, (*base, 1), (*[c * 0.55 for c in base], 1))
            L.new(ns.outputs["Fac"], col.inputs["Fac"])
            L.new(col.outputs["Color"], b.inputs["Base Color"])
        if bump > 0:
            _bump(nt, ns.outputs["Fac"], b, strength=bump, distance=0.01)
    return m


# MAT_LED_Screen 在 LED 段单独建
M = {
    "paint": mat_aged_paint("MAT_PaintPurpleOld", "#7B4FA8", "#4C2F72",
                            fade_hex="#A895B8", rough=0.34, chip=0.55,
                            rust_amt=0.8, dust_amt=0.35, scale=2.2),
    "paint_dark": mat_aged_paint("MAT_PaintPurpleDark", "#4E3176", "#33204F",
                                 fade_hex="#8D7FA0", rough=0.42, chip=0.6,
                                 rust_amt=0.9, dust_amt=0.45, scale=2.6),
    "paint_patch": mat_aged_paint("MAT_PaintPatchPurple", "#8C5CB0", "#553A7A",
                                  fade_hex="#B9ADBE", rough=0.46, chip=0.25,
                                  rust_amt=0.55, dust_amt=0.3, scale=3.0),
    "steel": mat_aged_metal("MAT_SteelJoint", (0.50, 0.52, 0.55), rough=0.42,
                            rust_amt=0.5, dust_amt=0.3, scale=5.0),
    "steel_dark": mat_aged_metal("MAT_SteelDark", (0.26, 0.27, 0.29), rough=0.52,
                                 rust_amt=0.7, dust_amt=0.4, scale=7.0),
    "chrome": mat_aged_metal("MAT_Chrome", (0.80, 0.82, 0.84), rough=0.16,
                             rust_amt=0.3, dust_amt=0.15, scale=9.0),
    "brass": mat_aged_metal("MAT_Brass", (0.86, 0.62, 0.28), rough=0.32,
                            rust_amt=0.45, dust_amt=0.35, scale=8.0),
    "rust": mat_aged_metal("MAT_RustSkin", (0.72, 0.34, 0.13), rough=0.9,
                           rust_amt=1.0, dust_amt=0.5, scale=3.0),
    "oil": mat_solid("MAT_OilGrime", "#1B1410", rough=0.16, metal=0.25, spec=0.8,
                     coat=0.7, noise_amt=0.35, noise_scale=18.0, bump=0.35),
    "leather": mat_tinted_tex("MAT_LeatherOld", "leather", "#6B4B32", rough=0.72,
                              bump=0.55, dust_amt=0.45, scale=3.5, tint_mix=0.72),
    "leather_dark": mat_tinted_tex("MAT_LeatherDark", "leather", "#4A3426", rough=0.66,
                                   bump=0.5, dust_amt=0.3, scale=4.5, tint_mix=0.8),
    "boot": mat_tinted_tex("MAT_BootLeather", "leather", "#6E4A30", rough=0.62,
                           bump=0.6, dust_amt=0.55, scale=3.0, tint_mix=0.7),
    "felt": mat_tinted_tex("MAT_HatFelt", "felt", "#6B4C34", rough=0.9,
                           bump=0.7, dust_amt=0.5, scale=6.0, tint_mix=0.82),
    "bandana": mat_tinted_tex("MAT_Bandana", "felt", "#8E3430", rough=0.92,
                              bump=0.65, dust_amt=0.4, scale=7.0, tint_mix=0.72),
    "glove": mat_tinted_tex("MAT_WorkGlove", "leather", "#8A6A47", rough=0.85,
                            bump=0.55, dust_amt=0.6, scale=4.0, tint_mix=0.68),
    "rubber": mat_solid("MAT_Rubber", "#151517", rough=0.66, noise_amt=0.3,
                        noise_scale=40, bump=0.35),
    "bag": mat_solid("MAT_PlasticBag", "#CFCCC2", rough=0.22, spec=0.75,
                     transmission=0.25, noise_amt=0.25, noise_scale=22, bump=0.2),
    "tape": mat_solid("MAT_TapePink", "#D2799C", rough=0.42, spec=0.6,
                      noise_amt=0.3, noise_scale=90, bump=0.18),
    "dark": mat_solid("MAT_ChassisBlack", "#141416", rough=0.5, metal=0.15,
                      noise_amt=0.25, noise_scale=12, bump=0.12),
    "wire_red": mat_solid("MAT_WireRed", "#8E1E1B", rough=0.45, noise_amt=0.15,
                          noise_scale=60),
    "wire_blue": mat_solid("MAT_WireBlue", "#243352", rough=0.5, noise_amt=0.15,
                           noise_scale=60),
    "sticker": mat_solid("MAT_StickerPaper", "#E7DFCB", rough=0.78, noise_amt=0.18,
                         noise_scale=60),
    "sticker_red": mat_solid("MAT_StickerRed", "#A62922", rough=0.62),
    "label": mat_solid("MAT_CanLabel", "#C99A38", rough=0.55, metal=0.1,
                       noise_amt=0.35, noise_scale=40),
    "flag": mat_tinted_tex("MAT_FlagCloth", "felt", "#E2D6BC", rough=0.95,
                           bump=0.5, dust_amt=0.2, scale=8.0, tint_mix=0.85),
    "decal": mat_solid("MAT_DecalPaint", "#241A2E", rough=0.55, noise_amt=0.2,
                       noise_scale=80),
    "glass": mat_solid("MAT_LEDGlass", "#09090C", rough=0.045, metal=0.12,
                       spec=0.9, coat=1.0),
    "led_dead": mat_solid("MAT_LED_DeadPixel", "#000000", rough=0.05),
    "led_white": mat_solid("MAT_LED_WhiteLine", "#F4FFFB", rough=0.05,
                           emission="#D8FFF0", emit=8.0),
    "eye_blue": mat_solid("MAT_LED_EyeBlue", "#081018", rough=0.05,
                          emission="#3FB4FF", emit=4.0),
    "flame": mat_solid("MAT_Flame", "#FFB14A", rough=0.4, emission="#FF9A2E", emit=6.0),
}

print("MATERIALS_BUILT", len(M))

# ---------------------------------------------------------------- LED 图集 / 材质

atlas_img = led_atlas.save_png(bpy, ATLAS_PNG)
atlas_img.pack()

led_mat = bpy.data.materials.new("MAT_LED_Screen")
led_mat.use_nodes = True
_nt = led_mat.node_tree
_nt.nodes.clear()
_tc = _nt.nodes.new("ShaderNodeTexCoord")
_map = _nt.nodes.new("ShaderNodeMapping")
_map.name = "LEDMap"
_img = _nt.nodes.new("ShaderNodeTexImage")
_img.image = atlas_img
_img.interpolation = "Closest"
_img.extension = "CLIP"
_emi = _nt.nodes.new("ShaderNodeEmission")
_emi.inputs["Strength"].default_value = 5.0
_outm = _nt.nodes.new("ShaderNodeOutputMaterial")
_nt.links.new(_tc.outputs["UV"], _map.inputs["Vector"])
_nt.links.new(_map.outputs["Vector"], _img.inputs["Vector"])
_nt.links.new(_img.outputs["Color"], _emi.inputs["Color"])
_nt.links.new(_emi.outputs["Emission"], _outm.inputs["Surface"])


def setup_led_driver(mat, obj):
    mp = mat.node_tree.nodes["LEDMap"]
    for axis, prop, factor in ((0, "led_col", "0.25"), (1, "led_row", "-0.25")):
        fc = mp.inputs["Location"].driver_add("default_value", axis)
        drv = fc.driver
        drv.type = "SCRIPTED"
        drv.expression = "%s * %s" % (prop, factor)
        var = drv.variables.new()
        var.name = prop
        var.type = "SINGLE_PROP"
        tgt = var.targets[0]
        tgt.id_type = "OBJECT"
        tgt.id = obj
        tgt.data_path = '["%s"]' % prop


# ---------------------------------------------------------------- 几何工具

def apply_mods(o):
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    for m in list(o.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)
    o.select_set(False)


def _uv_project(me, scale=1.0):
    """箱式投影 UV：每个面按主法线轴取二维坐标，供法线贴图使用。"""
    layer = me.uv_layers.new(name="UVMap")
    data = layer.data
    for poly in me.polygons:
        n = poly.normal
        ax = 0 if abs(n.x) >= abs(n.y) and abs(n.x) >= abs(n.z) else (
            1 if abs(n.y) >= abs(n.z) else 2)
        u, v = ((1, 2), (0, 2), (0, 1))[ax]
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            data[li].uv = (co[u] * scale, co[v] * scale)


def _finish(bm, name, mat, coll, loc, rot, scale, smooth, bone, bevel, seg,
            uv=True, uv_scale=1.0):
    if bevel and bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, offset_type="OFFSET",
                        segments=seg, affect="EDGES", profile=0.5, clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.update()
    me.validate()
    if uv:
        _uv_project(me, uv_scale)
    o = bpy.data.objects.new(name, me)
    o.location = loc
    o.rotation_euler = rot
    o.scale = scale
    if mat:
        me.materials.append(mat)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    coll.objects.link(o)
    return bind(o, bone)


def box(name, size, loc, mat, coll, rot=(0, 0, 0), scale=(1, 1, 1), smooth=False,
        bone=None, bevel=0.004, seg=2, taper=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
        if taper != 1.0 and v.co.z > 0:
            v.co.x *= taper
            v.co.y *= taper
    return _finish(bm, name, mat, coll, loc, rot, scale, smooth, bone, bevel, seg)


def panel(name, size, loc, mat, coll, rot=(0, 0, 0), solid=0.012, bevel=0.004,
          seg=3, bone=None, taper=1.0):
    """钣金件：薄盒 + Solidify 厚度 + 多段 Bevel。"""
    o = box(name, size, loc, mat, coll, rot=rot, bone=bone, bevel=0.0, taper=taper)
    md = o.modifiers.new("Solid", "SOLIDIFY")
    md.thickness = solid
    md.offset = -1
    mb = o.modifiers.new("Bev", "BEVEL")
    mb.width = bevel
    mb.segments = seg
    mb.limit_method = "ANGLE"
    mb.angle_limit = D(40)
    mb.harden_normals = True
    apply_mods(o)
    return o


def _add_quad(name, w, h, uv, mat, coll, loc, bone=None):
    """创建法线朝 -Y 的平面四边形（屏面 / 表盘贴面元素）。uv=(u0, v0, u1, v1)。"""
    bm = bmesh.new()
    v = [bm.verts.new((-w / 2, 0.0, -h / 2)), bm.verts.new((w / 2, 0.0, -h / 2)),
         bm.verts.new((w / 2, 0.0, h / 2)), bm.verts.new((-w / 2, 0.0, h / 2))]
    f = bm.faces.new((v[3], v[2], v[1], v[0]))
    uvl = bm.loops.layers.uv.new("UVMap")
    for loop in f.loops:
        co = loop.vert.co
        loop[uvl].uv = (uv[0] + (co.x / w + 0.5) * uv[2],
                        uv[1] + (co.z / h + 0.5) * uv[3])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.location = loc
    if mat:
        me.materials.append(mat)
    if coll:
        coll.objects.link(o)
    return bind(o, bone)


def cyl(name, r, depth, loc, mat, coll, rot=(0, 0, 0), verts=24, r2=None,
        scale=(1, 1, 1), smooth=True, bone=None, bevel=0.0, seg=2):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts,
                          radius1=r, radius2=r if r2 is None else r2, depth=depth)
    if smooth:
        for f in bm.faces:
            if len(f.verts) == 4:
                f.smooth = True
    return _finish(bm, name, mat, coll, loc, rot, scale, smooth, bone, bevel, seg)


def cyl_between(name, p0, p1, r, mat, coll, verts=24, r2=None, smooth=True, bone=None):
    a, b = Vector(p0), Vector(p1)
    d = b - a
    rot = d.to_track_quat("Z", "Y").to_euler()
    return cyl(name, r, d.length, (a + b) / 2, mat, coll, rot=rot,
               verts=verts, r2=r2, smooth=smooth, bone=bone)


def sphere(name, r, loc, mat, coll, scale=(1, 1, 1), seg=24, bone=None, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(10, seg // 2), radius=r)
    return _finish(bm, name, mat, coll, loc, (0, 0, 0), scale, smooth, bone, 0.0, 1)


def torus(name, major, minor, loc, mat, coll, rot=(0, 0, 0), scale=(1, 1, 1),
          major_seg=28, minor_seg=10, bone=None):
    bpy.ops.mesh.primitive_torus_add(major_radius=major, minor_radius=minor,
                                     location=loc, rotation=rot,
                                     major_segments=major_seg, minor_segments=minor_seg)
    o = bpy.context.object
    o.name = name
    o.scale = scale
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.use_smooth = True
    _uv_project(o.data, 1.0)
    move_to(o, coll)
    return bind(o, bone)


def revolve(name, profile, segs, loc, mat, coll, rot=(0, 0, 0), scale=(1, 1, 1),
            smooth=True, bone=None, closed=False):
    """绕 Z 轴旋转 profile [(r,z)...]；closed=True 时首尾相接（帽檐环）。"""
    bm = bmesh.new()
    rings = []
    for (r, z) in profile:
        row = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            row.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
        rings.append(row)
    n = len(rings) if closed else len(rings) - 1
    for k in range(n):
        a_row = rings[k]
        b_row = rings[(k + 1) % len(rings)]
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((a_row[i], a_row[j], b_row[j], b_row[i]))
    return _finish(bm, name, mat, coll, loc, rot, scale, smooth, bone, 0.0, 1)


def arc_panel(name, rx, ry, z0, z1, a0, a1, thick, loc, mat, coll, bone=None,
              rot=(0, 0, 0), nu=14, nv=4, bevel=0.004):
    """圆柱/椭圆柱面壳板（肢体护套、胸甲），带厚度和倒角。"""
    bm = bmesh.new()
    rows = []
    for k in range(nv + 1):
        t = k / nv
        z = z0 + (z1 - z0) * t
        # 两端略收（软壳更自然）
        bulge = 1.0 - 0.015 * abs(2 * t - 1.0)
        row = []
        for i in range(nu + 1):
            u = i / nu
            a = math.radians(a0 + (a1 - a0) * u)
            row.append(bm.verts.new((rx * bulge * math.cos(a), ry * bulge * math.sin(a), z)))
        rows.append(row)
    for k in range(nv):
        for i in range(nu):
            bm.faces.new((rows[k][i], rows[k][i + 1], rows[k + 1][i + 1], rows[k + 1][i]))
    o = _finish(bm, name, mat, coll, loc, rot, (1, 1, 1), True, bone, 0.0, 1)
    md = o.modifiers.new("Solid", "SOLIDIFY")
    md.thickness = thick
    md.offset = -1
    mb = o.modifiers.new("Bev", "BEVEL")
    mb.width = bevel
    mb.segments = 2
    mb.limit_method = "ANGLE"
    mb.harden_normals = True
    apply_mods(o)
    return o


def arc_shell(name, r0, r1, z0, z1, a0, a1, thick, loc, mat, coll, bone=None,
              rot=(0, 0, 0), nu=18, nv=7, bevel=0.004, bulge=0.02):
    """锥形椭圆柱面壳：r0=(rx, ry) 在 z0 端，r1 在 z1 端，中段轻微鼓起。"""
    bm = bmesh.new()
    rows = []
    for k in range(nv + 1):
        t = k / nv
        rx = r0[0] + (r1[0] - r0[0]) * t
        ry = r0[1] + (r1[1] - r0[1]) * t
        b = 1.0 + bulge * math.sin(math.pi * t)
        row = []
        for i in range(nu + 1):
            u = i / nu
            a = math.radians(a0 + (a1 - a0) * u)
            row.append(bm.verts.new((rx * b * math.cos(a), ry * b * math.sin(a),
                                     z0 + (z1 - z0) * t)))
        rows.append(row)
    for k in range(nv):
        for i in range(nu):
            bm.faces.new((rows[k][i], rows[k][i + 1], rows[k + 1][i + 1], rows[k + 1][i]))
    o = _finish(bm, name, mat, coll, loc, rot, (1, 1, 1), True, bone, 0.0, 1)
    md = o.modifiers.new("Solid", "SOLIDIFY")
    md.thickness = thick
    md.offset = -1
    mb = o.modifiers.new("Bev", "BEVEL")
    mb.width = bevel
    mb.segments = 2
    mb.limit_method = "ANGLE"
    mb.harden_normals = True
    apply_mods(o)
    return o


def limb_pt(rot, mid, a_deg, rx, ry, z):
    """肢体局部柱坐标 → 世界坐标（a_deg=90 为身体正前方）。"""
    v = Vector((rx * math.cos(D(a_deg)), ry * math.sin(D(a_deg)), z))
    m = rot.to_matrix() if hasattr(rot, "to_matrix") else rot
    return Vector(mid) + m @ v


def hose(name, pts, radius, mat, coll, res=14, bevel_res=4, bone=None):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (*p, 1.0)
    sp.use_endpoint_u = True
    sp.order_u = 3
    sp.resolution_u = res
    cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    cu.use_fill_caps = True
    o = bpy.data.objects.new(name, cu)
    cu.materials.append(mat)
    coll.objects.link(o)
    return bind(o, bone)


def text(name, body, loc, size, mat, coll, rot=(D(90), 0, 0), extrude=0.0012,
         bone=None, align="CENTER"):
    bpy.ops.object.text_add(location=loc, rotation=rot)
    o = bpy.context.object
    o.name = name
    o.data.body = body
    o.data.size = size
    o.data.align_x = align
    o.data.align_y = "CENTER"
    o.data.extrude = extrude
    o.data.materials.append(mat)
    move_to(o, coll)
    bpy.context.view_layer.objects.active = o
    for other in bpy.context.selected_objects:
        other.select_set(False)
    o.select_set(True)
    bpy.ops.object.convert(target="MESH")
    o = bpy.context.object
    o.name = name
    return bind(o, bone)


def bolt(name, loc, mat, coll, rot=(0, 0, 0), r=0.0055, bone=None):
    """垫圈 + 六角头螺栓，总高约 2.2r。"""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=r * 1.9,
                          radius2=r * 1.9, depth=r * 0.45,
                          matrix=Matrix.Translation((0, 0, -r * 0.22)))
    bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r,
                          radius2=r * 0.90, depth=r * 0.9,
                          matrix=Matrix.Translation((0, 0, r * 0.32)))
    return _finish(bm, name, mat, coll, loc, rot, (1, 1, 1), False, bone, 0.0006, 1,
                   uv=False)


def screw(name, loc, mat, coll, rot=(0, 0, 0), r=0.005, bone=None, slot_rot=0.0):
    """十字/一字槽螺钉：垫圈 + 圆头 + 深色槽。"""
    o = bolt(name, loc, mat, coll, rot=rot, r=r, bone=bone)
    slot = box(name + "_Slot", (r * 1.5, r * 0.34, 0.0012),
               (loc[0], loc[1] - r * 0.30 * math.cos(rot[0] if rot else 0),
                loc[2] + r * 0.30), M["dark"], coll, rot=rot, bevel=0.0, bone=bone)
    return o, slot


def rivet(name, loc, mat, coll, rot=(0, 0, 0), r=0.0045, bone=None):
    o = sphere(name, r, loc, mat, coll, scale=(1, 1, 0.5), seg=12, bone=bone)
    o.rotation_euler = rot
    return o


def displace(o, amp=0.002, scale=6.0, seed=0.0):
    me = o.data
    me.update()
    nrm = me.vertex_normals
    off = Vector((seed * 1.7, seed * 2.3, seed * 3.1))
    for i, v in enumerate(me.vertices):
        f = noise.noise(v.co * scale + off)
        v.co += nrm[i].vector * (f * amp)
    me.update()


def dent(o, center_world, radius, depth):
    """在世界坐标 center 处向内压出球形凹痕（真实几何变形）。"""
    c = o.matrix_world.inverted() @ Vector(center_world)
    me = o.data
    me.update()
    nrm = me.vertex_normals
    for i, v in enumerate(me.vertices):
        d = (v.co - c).length
        if d < radius:
            f = (1.0 - d / radius) ** 2
            v.co -= nrm[i].vector * depth * f
    me.update()


def cut_holes(target, cutters):
    for c in cutters:
        md = target.modifiers.new("Cut", "BOOLEAN")
        md.operation = "DIFFERENCE"
        md.solver = "EXACT"
        md.object = c
        apply_mods(target)
    for c in cutters:
        bpy.data.objects.remove(c, do_unlink=True)


def bevel_edges(o, width=0.003, seg=2):
    md = o.modifiers.new("Bev", "BEVEL")
    md.width = width
    md.segments = seg
    md.limit_method = "ANGLE"
    apply_mods(o)
    return o


# ---------------------------------------------------------------- 比例常量

# 瘦长体型：肩窄、腰细、腿长
HEAD_TOP = 1.722
HEAD_BOT = 1.478
HEAD_Z = 1.600
SHO_Z = 1.415
SHO_X = 0.175  # 肩窄（原 0.205）
ELB_Z = 1.108
WRI_Z = 0.800
HIP_Z = 0.925
KNEE_Z = 0.487
ANK_Z = 0.098
CHEST_Z = 1.255

# ---------------------------------------------------------------- 头部

box("PUR7_HeadCore", (0.232, 0.232, 0.236), (0, -0.004, HEAD_Z), M["dark"], COL_BODY,
    bevel=0.030, seg=3, bone="head")

# 前脸整块黑玻璃面板（参考图造型）：圆角矩形，略内凹，窄边框
FACE_W, FACE_H = 0.210, 0.180
_FACE_CZ = 1.604
panel("PUR7_FacePanel", (FACE_W, 0.006, FACE_H), (0, -0.125, _FACE_CZ),
      M["glass"], COL_BODY, solid=0.004, bevel=0.003, bone="head")
# 窄边框（上/下/左/右四段）
for tag, size, loc in (
        ("Top", (FACE_W + 0.008, 0.008, 0.004), (0, -0.128, _FACE_CZ + FACE_H / 2 + 0.002)),
        ("Bot", (FACE_W + 0.008, 0.008, 0.004), (0, -0.128, _FACE_CZ - FACE_H / 2 - 0.002)),
        ("L", (0.004, 0.008, FACE_H), (-FACE_W / 2 - 0.002, -0.128, _FACE_CZ)),
        ("R", (0.004, 0.008, FACE_H), (FACE_W / 2 + 0.002, -0.128, _FACE_CZ))):
    box("PUR7_FaceFrame_%s" % tag, size, loc, M["paint_dark"], COL_BODY,
        bevel=0.002, bone="head")
# 表情系统（v5）：独立低模发光眼条/嘴线 + 形态键。
# 前提已确认：眼/嘴是独立发光几何体（MAT_LED_EyeBlue），不是材质遮罩，
# 因此形态键形变有效。眼睛与嘴各一套形态键，可组合出表情与口型。
FACE_EYE_Z = _FACE_CZ + 0.040
FACE_MOUTH_Z = _FACE_CZ - 0.038
FACE_Y = -0.130


def _face_strip(name, islands, cols=12, rows=2):
    """按岛生成细分发光条网格：islands=[(cx, cz, w, h), ...]。"""
    bm = bmesh.new()
    for cx, cz, w, h in islands:
        grid = []
        for r in range(rows + 1):
            z = cz - h * 0.5 + h * r / rows
            row = []
            for i in range(cols + 1):
                x = cx - w * 0.5 + w * i / cols
                row.append(bm.verts.new((x, FACE_Y, z)))
            grid.append(row)
        for r in range(rows):
            for i in range(cols):
                bm.faces.new((grid[r][i], grid[r][i + 1],
                              grid[r + 1][i + 1], grid[r + 1][i]))
    o = _finish(bm, name, M["eye_blue"], COL_BODY, (0, 0, 0), (0, 0, 0),
                (1, 1, 1), False, "head", 0.0, 1)
    return o


eyes = _face_strip("PUR7_Face_Eyes",
                   [(-0.055, FACE_EYE_Z, 0.060, 0.018),
                    (0.055, FACE_EYE_Z, 0.060, 0.018)], cols=12, rows=2)
mouth = _face_strip("PUR7_Face_Mouth",
                    [(0.0, FACE_MOUTH_Z, 0.080, 0.006)], cols=16, rows=2)
# 显式 Basis：否则第一个形态键会被当成基础形（默认脸会变成眨眼/微笑）
eyes.shape_key_add(name="Basis", from_mix=False)
mouth.shape_key_add(name="Basis", from_mix=False)


def _eye_delta(band, sign):
    def f(co):
        half = 0.030
        xr = (co.x - (0.055 if co.x > 0 else -0.055)) / half
        if band == "blink":
            co.z = FACE_EYE_Z + (co.z - FACE_EYE_Z) * 0.22
        elif band == "happy":
            co.z += -0.010 * (xr * xr)
        elif band == "angry":
            co.z += -0.007 * xr * sign
        elif band == "sad":
            co.z += 0.007 * xr * sign
        elif band == "surprise":
            co.z = FACE_EYE_Z + (co.z - FACE_EYE_Z) * 1.7
        return co
    return f


# 眼睛形态键：注意每只眼的 x 方向不同，按岛分别生成
for key in ("blink", "happy", "angry", "sad", "surprise"):
    kb = eyes.shape_key_add(name=key, from_mix=False)
    for i, v in enumerate(eyes.data.vertices):
        left = v.co.x < 0.0
        d = _eye_delta(key, 1.0 if left else -1.0)(v.co.copy())
        kb.data[i].co = d
    kb.slider_min, kb.slider_max = 0.0, 1.0
    kb.value = 0.0


def _mouth_shape(ob, key, fn):
    kb = ob.shape_key_add(name=key, from_mix=False)
    for i, v in enumerate(ob.data.vertices):
        kb.data[i].co = fn(v.co.copy())
    kb.slider_min, kb.slider_max = 0.0, 1.0
    kb.value = 0.0
    return kb


_MW = 0.040


def _mouth_smile(co):
    xr = co.x / _MW
    co.z += 0.012 * xr * xr
    return co


def _mouth_frown(co):
    xr = co.x / _MW
    co.z += -0.012 * xr * xr
    return co


def _mouth_open(co):
    xr = co.x / _MW
    taper = max(0.0, 1.0 - xr * xr)
    co.z = FACE_MOUTH_Z + (co.z - FACE_MOUTH_Z) * 3.2 * taper
    return co


def _mouth_wide(co):
    co.x *= 1.25
    return co


def _mouth_tight(co):
    co.x *= 0.72
    return co


def _mouth_smirk(co):
    co.z += 0.009 * (co.x / _MW)
    return co


_mouth_shape(mouth, "smile", _mouth_smile)
_mouth_shape(mouth, "frown", _mouth_frown)
_mouth_shape(mouth, "open", _mouth_open)
_mouth_shape(mouth, "wide", _mouth_wide)
_mouth_shape(mouth, "tight", _mouth_tight)
_mouth_shape(mouth, "smirk", _mouth_smirk)

FACE_EXPRS = ("neutral", "blink", "happy", "angry", "sad", "surprise")
FACE_PRESET = {
    "neutral": {},
    "blink": {"blink": 1.0},
    "happy": {"happy": 1.0, "smile": 1.0},
    "angry": {"angry": 1.0, "frown": 1.0, "tight": 0.6},
    "sad": {"sad": 1.0, "frown": 1.0},
    "surprise": {"surprise": 1.0, "open": 1.0, "wide": 0.5},
    "smirk": {"happy": 0.25, "smirk": 1.0},
}
# 表情由 set_face.py 组合形态键；rig["face_expr"] 记录当前预设名
print("FACE_SHAPE_KEYS", [k.name for k in eyes.data.shape_keys.key_blocks],
      [k.name for k in mouth.data.shape_keys.key_blocks])

# 眉头 / 下巴通风槽
box("PUR7_BrowLip", (0.196, 0.016, 0.014), (0, -0.127, 1.690), M["steel"], COL_BODY,
    bevel=0.003, bone="head")
for i in range(3):
    box("PUR7_ChinVent_%d" % (i + 1), (0.044, 0.010, 0.008),
        (0, -0.1205, 1.504 - i * 0.013), M["dark"], COL_BODY, bevel=0.001,
        bone="head")

# LED 屏裂纹（细几何，贴在黑玻璃面板表面；避开眼睛和嘴）
CRACK = [(-0.080, 1.664), (-0.094, 1.636), (-0.084, 1.610), (-0.098, 1.584),
         (-0.086, 1.558), (-0.092, 1.534)]
for i in range(len(CRACK) - 1):
    x0, z0 = CRACK[i]
    x1, z1 = CRACK[i + 1]
    cyl_between("PUR7_LED_Crack_%d" % (i + 1), (x0, -0.1312, z0), (x1, -0.1312, z1),
                0.0012, M["dark"], COL_LED, verts=4, smooth=False, bone="led_screen")
cyl_between("PUR7_LED_CrackGlow", (0.072, -0.1313, 1.612), (0.090, -0.1313, 1.572),
            0.0006, M["eye_blue"], COL_LED, verts=4, smooth=False, bone="led_screen")

# 耳部机械件
cyl("PUR7_EarPod_L", 0.042, 0.018, (0.112, 0.002, 1.600), M["steel"], COL_BODY,
    rot=(0, D(90), 0), verts=20, bone="head")
cyl("PUR7_EarPod_L_Ring", 0.046, 0.006, (0.119, 0.002, 1.600), M["rust"], COL_BODY,
    rot=(0, D(90), 0), verts=20, bone="head")
bolt("PUR7_EarPod_L_Bolt", (0.124, 0.002, 1.600), M["brass"], COL_BODY,
     rot=(0, D(90), 0), r=0.007, bone="head")
cyl("PUR7_EarPod_R", 0.038, 0.016, (-0.112, 0.002, 1.600), M["steel_dark"], COL_BODY,
    rot=(0, D(90), 0), verts=20, bone="head")
for i in range(3):
    box("PUR7_EarVent_R_%d" % (i + 1), (0.020, 0.004, 0.005),
        (-0.120, -0.024 + i * 0.014, 1.600), M["dark"], COL_BODY, bevel=0.001,
        bone="head")

# 头部螺栓 + 生锈流痕
for i, (x, z) in enumerate(((0.094, 1.700), (-0.094, 1.700), (0.094, 1.512),
                            (-0.094, 1.512))):
    bolt("PUR7_HeadBolt_%d" % (i + 1), (x, -0.124, z), M["steel"], COL_BODY,
         rot=(D(90), 0, 0), r=0.006, bone="head")
for i, (x, z) in enumerate(((0.094, 1.694), (-0.094, 1.694))):
    cyl_between("PUR7_HeadRustDrip_%d" % (i + 1), (x - 0.002, -0.124, z - 0.004),
                (x + 0.002, -0.124, z - 0.052), 0.0016, M["rust"], COL_BODY,
                verts=6, r2=0.0004, smooth=False, bone="head")

# 天线（从电池包右后侧伸出，末端压到帽檐后缘之下，彻底避开帽子轮廓）
cyl("PUR7_Antenna_Base", 0.016, 0.034, (0.098, 0.200, 1.336), M["steel"], COL_BODY,
    bone="battery")
cyl_between("PUR7_Antenna_SegA", (0.098, 0.208, 1.352), (0.104, 0.330, 1.520),
            0.0048, M["steel"], COL_BODY, verts=8, bone="antenna")
sphere("PUR7_Antenna_Joint", 0.008, (0.104, 0.330, 1.520), M["steel"], COL_BODY,
       seg=10, bone="antenna")
cyl_between("PUR7_Antenna_SegB", (0.104, 0.330, 1.520), (0.150, 0.500, 1.640),
            0.0042, M["steel"], COL_BODY, verts=8, r2=0.0028, bone="antenna")
bmf = bmesh.new()
bmesh.ops.create_grid(bmf, x_segments=8, y_segments=4, size=0.5)
for v in bmf.verts:
    v.co.x *= 0.062
    v.co.y *= 0.048
    v.co.z += math.sin(v.co.x * 42.0) * 0.003
flag = _finish(bmf, "PUR7_Flag", M["flag"], COL_BODY, (0.170, 0.500, 1.626),
               (D(90), 0, D(90)), (1, 1, 1), True, "flag", 0.002, 2)
md = flag.modifiers.new("Solid", "SOLIDIFY")
md.thickness = 0.0012
apply_mods(flag)
cyl("PUR7_FlagPole", 0.0022, 0.070, (0.150, 0.500, 1.640), M["steel"], COL_BODY,
    rot=(0, D(90), 0), verts=8, bone="antenna")
text("PUR7_FlagText", "HELLO!", (0.168, 0.500, 1.624), 0.007, M["decal"], COL_BODY,
     rot=(D(90), 0, D(90)), extrude=0.0006, bone="flag")

# ---------------------------------------------------------------- 躯干

box("PUR7_TorsoCore", (0.322, 0.190, 0.400), (0, 0.004, CHEST_Z), M["steel_dark"], COL_BODY,
    bevel=0.024, seg=3, bone="chest")
# 胸甲（弧面）+ 开格栅孔
chest = arc_panel("PUR7_TorsoPanel_Front", 0.182, 0.118, 1.196, 1.424, -158, -22,
                  0.007, (0, 0.004, 0), M["paint"], COL_BODY, bone="chest",
                  nu=20, nv=6, bevel=0.004)
cut = box("CUT_Grille", (0.104, 0.06, 0.070), (0, -0.12, 1.322), None, COL_CUT,
          bevel=0.0)
cut_holes(chest, [cut])
# 腹部 / 侧板 / 背板 / 领口
arc_panel("PUR7_TorsoPanel_Belly", 0.168, 0.112, 1.062, 1.186, -136, -44, 0.006,
          (0, 0.004, 0), M["paint_dark"], COL_BODY, bone="chest", bevel=0.003)
for s, a0, a1 in (("L", -14, 14), ("R", 166, 194)):
    arc_panel("PUR7_TorsoPanel_Side_%s" % s, 0.176, 0.116, 1.080, 1.408, a0, a1,
              0.006, (0, 0.004, 0), M["paint_dark"], COL_BODY, bone="chest",
              nu=8, nv=6, bevel=0.003)
arc_panel("PUR7_TorsoPanel_Back", 0.174, 0.112, 1.070, 1.418, 44, 136, 0.006,
          (0, 0.004, 0), M["paint"], COL_BODY, bone="chest", nu=16, nv=6,
          bevel=0.003)
panel("PUR7_TorsoCollar", (0.306, 0.164, 0.008), (0, 0.002, 1.438), M["paint_dark"],
      COL_BODY, solid=0.006, bevel=0.003, bone="chest")
# 旧皮夹克（参考图的主要体量来源）：开放前襟的整体壳 + 立领 + 前襟压边
# 前襟开口约 68°，露出胸格栅、电压表与修补甲；两侧与后背连续包覆增加躯干厚度。
arc_shell("PUR7_Jacket_Body", (0.192, 0.130), (0.206, 0.144), 1.045, 1.432,
          -56, 236, 0.012, (0, 0.004, 0), M["leather_dark"], COL_BODY,
          bone="chest", nu=32, nv=10, bevel=0.004, bulge=0.012)
arc_shell("PUR7_Jacket_Collar", (0.096, 0.092), (0.086, 0.082), 1.418, 1.468,
          -58, 238, 0.009, (0, 0.004, 0), M["leather_dark"], COL_BODY,
          bone="chest", nu=24, nv=4, bevel=0.003)
for s, sx in (("L", 1.0), ("R", -1.0)):
    box("PUR7_Jacket_Lapel_%s" % s, (0.034, 0.010, 0.330),
        (0.128 * sx, -0.126, 1.262), M["leather"], COL_BODY,
        bevel=0.003, seg=2, bone="chest")

# 格栅：窄开口 + 深腔 + 4 根边框角条 + 真条 + 内部机械填充
box("PUR7_GrilleCavity", (0.100, 0.066, 0.072), (0, -0.090, 1.322), M["dark"],
    COL_BODY, bevel=0.006, bone="chest")
# 开口四边框条（避免整块面板堵住开口）
for tag, size, loc in (("T", (0.114, 0.009, 0.007), (0, -0.128, 1.359)),
                       ("B", (0.114, 0.009, 0.007), (0, -0.128, 1.285)),
                       ("L", (0.007, 0.009, 0.080), (-0.054, -0.128, 1.322)),
                       ("R", (0.007, 0.009, 0.080), (0.054, -0.128, 1.322))):
    box("PUR7_GrilleRail_%s" % tag, size, loc, M["steel"], COL_BODY,
        bevel=0.002, bone="chest")
# 内部：散热鳍片（横向叠片）
for i in range(4):
    box("PUR7_GrilleFin_%d" % (i + 1), (0.072, 0.010, 0.005),
        (0, -0.096, 1.302 + i * 0.012), M["steel_dark"], COL_BODY,
        bevel=0.001, bone="chest")
# 内部：铜线圈 / 线束 / 断条
cyl("PUR7_GrilleCoil", 0.014, 0.030, (0.030, -0.082, 1.336), M["brass"],
    COL_BODY, rot=(0, D(90), 0), verts=16, bone="chest")
for tag, pts, rad, mat in (
        ("A", [(0.030, -0.062, 1.352), (0.038, -0.100, 1.334),
               (0.012, -0.108, 1.306)], 0.0040, M["wire_red"]),
        ("B", [(-0.030, -0.062, 1.356), (-0.044, -0.100, 1.328),
               (-0.020, -0.108, 1.298)], 0.0034, M["wire_blue"]),
        ("C", [(-0.008, -0.060, 1.360), (-0.004, -0.104, 1.340),
               (0.026, -0.110, 1.312)], 0.0030, M["rubber"])):
    hose("PUR7_GrilleWire_%s" % tag, pts, rad, mat, COL_BODY, res=12,
         bone="chest")
# 格栅条：3 根竖条 + 1 根断条
for i, x in enumerate((-0.036, 0.0, 0.036)):
    box("PUR7_GrilleSlat_%02d" % (i + 1), (0.014, 0.007, 0.062),
        (x, -0.118, 1.322), M["steel"], COL_BODY, bevel=0.002, bone="chest")
box("PUR7_GrilleSlat_04", (0.014, 0.007, 0.028), (0.018, -0.116, 1.298),
    M["steel"], COL_BODY, rot=(D(-22), 0, D(9)), bevel=0.002, bone="chest")

# 老式电压表
cyl("PUR7_GaugeBezel", 0.028, 0.016, (-0.074, -0.126, 1.398), M["steel"], COL_BODY,
    rot=(D(90), 0, 0), verts=22, bone="chest")
_add_quad("PUR7_GaugeFace", 0.042, 0.042, (0, 0, 1, 1), M["dark"], COL_BODY,
          (-0.074, -0.136, 1.398), bone="chest")
_add_quad("PUR7_GaugeGlow", 0.034, 0.034, (0, 0, 1, 1),
          mat_solid("MAT_GaugeGlow", "#5FBE92", rough=0.3, emission="#4BE0A0", emit=1.2),
          COL_BODY, (-0.074, -0.137, 1.398), bone="chest")
box("PUR7_GaugeNeedle", (0.003, 0.003, 0.026), (-0.074, -0.139, 1.404), M["sticker_red"],
    COL_BODY, rot=(0, 0, D(30)), bevel=0.001, bone="chest")
bolt("PUR7_GaugeHub", (-0.074, -0.139, 1.398), M["brass"], COL_BODY,
     rot=(D(90), 0, 0), r=0.0035, bone="chest")

# 胸甲螺栓 + 锈流
for i, (x, z) in enumerate(((0.120, 1.408), (-0.120, 1.408), (0.128, 1.218),
                            (-0.128, 1.218), (0.150, 1.318), (-0.150, 1.318))):
    bolt("PUR7_ChestBolt_%d" % (i + 1), (x, -0.108, z), M["steel"], COL_BODY,
         rot=(D(90), 0, 0), r=0.0062, bone="chest")
for i, (x, z, ln) in enumerate(((0.121, 1.400, 0.060), (-0.121, 1.400, 0.040),
                                (0.129, 1.210, 0.070))):
    cyl_between("PUR7_ChestRust_%d" % (i + 1), (x - 0.003, -0.109, z - 0.005),
                (x + 0.003, -0.109, z - ln), 0.0018, M["rust"], COL_BODY,
                verts=6, r2=0.0005, smooth=False, bone="chest")

# 腹部检修门（肋骨 + 铰链）
panel("PUR7_BellyHatch", (0.150, 0.006, 0.100), (0, -0.116, 1.112), M["paint_dark"],
      COL_BODY, solid=0.008, bevel=0.003, bone="chest")
for i in range(2):
    box("PUR7_BellyRib_%d" % (i + 1), (0.126, 0.010, 0.008),
        (0, -0.124, 1.090 + i * 0.030), M["steel"], COL_BODY, bevel=0.002,
        bone="chest")
bolt("PUR7_BellyHinge", (-0.068, -0.121, 1.112), M["steel"], COL_BODY,
     rot=(0, D(90), 0), r=0.0055, bone="chest")
bolt("PUR7_BellyLatch", (0.066, -0.121, 1.148), M["brass"], COL_BODY,
     rot=(D(90), 0, 0), r=0.0055, bone="chest")

# 同色钣金修补（左腹 + 4 铆钉）
patch = panel("PUR7_RepairPatch_Chest", (0.074, 0.005, 0.086), (0.084, -0.114, 1.130),
              M["paint_patch"], COL_BODY, rot=(D(0), D(0), D(4)), solid=0.006,
              bevel=0.003, bone="chest")
dent(patch, (0.105, -0.121, 1.152), 0.030, 0.002)
for i, (dx, dz) in enumerate(((0.030, 0.034), (-0.030, 0.034), (0.030, -0.034),
                              (-0.030, -0.034))):
    rivet("PUR7_ChestPatchRivet_%d" % (i + 1), (0.084 + dx, -0.119, 1.130 + dz),
          M["paint_patch"], COL_BODY, rot=(D(90), 0, 0), r=0.0035, bone="chest")

# 肩盖 + 肩螺栓
for s, x in (("L", 0.204), ("R", -0.204)):
    sphere("PUR7_ShoulderCap_%s" % s, 0.072, (x, 0.004, SHO_Z), M["paint"], COL_BODY,
           scale=(1.0, 1.06, 0.86), seg=26, bone="chest")
    torus("PUR7_ShoulderRing_%s" % s, 0.064, 0.006, (x, 0.004, SHO_Z - 0.008),
          M["steel"], COL_BODY, rot=(0, 0, 0), major_seg=24, minor_seg=6, bone="chest")
    # 肩甲分块：两道环带做成钣金接缝
    torus("PUR7_ShoulderSeamA_%s" % s, 0.070, 0.004, (x, 0.004, SHO_Z + 0.014),
          M["steel_dark"], COL_BODY, rot=(0, 0, 0), scale=(1.0, 1.06, 1.0),
          major_seg=26, minor_seg=6, bone="chest")
    torus("PUR7_ShoulderSeamB_%s" % s, 0.056, 0.0035, (x, 0.004, SHO_Z + 0.042),
          M["steel_dark"], COL_BODY, rot=(0, 0, 0), scale=(1.0, 1.06, 1.0),
          major_seg=22, minor_seg=6, bone="chest")
    for i, (dy, dz) in enumerate(((-0.036, 0.028), (0.036, 0.028), (0.0, -0.040))):
        bolt("PUR7_ShoulderBolt_%s_%d" % (s, i + 1),
             (x + (0.052 if x > 0 else -0.052), 0.004 + dy, SHO_Z + dz),
             M["steel"], COL_BODY, rot=(0, D(90) if x > 0 else D(-90), 0),
             r=0.005, bone="chest")

# 颈部 + 领巾
cyl("PUR7_Neck", 0.040, 0.070, (0, -0.002, 1.452), M["steel_dark"], COL_BODY,
    verts=18, bone="neck")
cyl("PUR7_NeckRing", 0.047, 0.010, (0, -0.002, 1.424), M["rust"], COL_BODY,
    verts=20, bone="neck")
torus("PUR7_BandanaKnot", 0.052, 0.010, (0, -0.004, 1.448), M["bandana"], COL_PROPS,
      scale=(1.0, 0.9, 1.0), rot=(0, 0, 0), major_seg=24, minor_seg=8, bone="neck")
bmf = bmesh.new()
bmesh.ops.create_grid(bmf, x_segments=5, y_segments=7, size=0.5)
for v in bmf.verts:
    v.co.x *= 0.130 * (0.55 + 0.45 * (v.co.y + 0.5))
    v.co.y *= 0.150
    v.co.z += math.sin(v.co.x * 26.0 + v.co.y * 12.0) * 0.006
band = _finish(bmf, "PUR7_BandanaFlap", M["bandana"], COL_PROPS, (0, -0.135, 1.352),
               (D(78), 0, 0), (1, 1, 1), True, "chest", 0.002, 2)
md = band.modifiers.new("Solid", "SOLIDIFY")
md.thickness = 0.0025
apply_mods(band)
dent(band, (0.012, -0.150, 1.330), 0.04, 0.003)

# 骨盆
box("PUR7_Pelvis", (0.286, 0.176, 0.150), (0, 0.004, 0.958), M["paint"], COL_BODY,
    bevel=0.026, seg=3, bone="hips")
panel("PUR7_PelvisPlate_Front", (0.150, 0.006, 0.100), (0, -0.088, 0.958),
      M["paint_dark"], COL_BODY, solid=0.006, bevel=0.003, bone="hips")
panel("PUR7_PelvisPlate_Back", (0.150, 0.006, 0.100), (0, 0.090, 0.958),
      M["paint_dark"], COL_BODY, solid=0.006, bevel=0.003, bone="hips")
for i, (x, z) in enumerate(((0.118, 0.998), (-0.118, 0.998), (0.118, 0.918),
                            (-0.118, 0.918))):
    bolt("PUR7_PelvisBolt_%d" % (i + 1), (x, -0.086, z), M["steel"], COL_BODY,
         rot=(D(90), 0, 0), r=0.0055, bone="hips")

# ---------------------------------------------------------------- 手臂与手（标准人形五指）

def limb_frame(p0, p1):
    """肢体局部坐标：本地 +Z 沿肢体向下，本地 +Y 朝身体正前方。"""
    d = (Vector(p1) - Vector(p0)).normalized()
    x = Vector((0, -1, 0)).cross(d)
    if x.length < 1e-6:
        x = Vector((1, 0, 0))
    x.normalize()
    y = d.cross(x).normalized()
    rot = Matrix((x, y, d)).transposed().to_euler()
    mid = (Vector(p0) + Vector(p1)) * 0.5
    return rot, mid, (Vector(p1) - Vector(p0)).length


def limb_plates(prefix, p0, p1, rx, ry, bone, mat, gap=0.024, thick=0.008,
                front=(52, 128), back=(-128, -52)):
    """两片弧面钣金护套（前/后），中间留缝露出内部伺服。"""
    rot, mid, ln = limb_frame(p0, p1)
    z0, z1 = -ln * 0.5 + gap, ln * 0.5 - gap
    arc_shell(prefix + "_F", (rx, ry), (rx, ry), z0, z1, front[0], front[1],
              thick, mid, mat, COL_BODY, bone=bone, rot=rot, nu=14, nv=5,
              bevel=0.004)
    arc_shell(prefix + "_B", (rx, ry), (rx, ry), z0, z1, back[0], back[1],
              thick, mid, mat, COL_BODY, bone=bone, rot=rot, nu=14, nv=5,
              bevel=0.004)


ARM = {}

for side, sx in (("L", 1.0), ("R", -1.0)):
    sh = Vector((SHO_X * sx, 0.004, SHO_Z))
    el = Vector((0.222 * sx, -0.012, ELB_Z))
    wr = Vector((0.238 * sx, -0.030, 0.838))
    b_sh = "shoulder_%s" % side
    b_up = "upperarm_%s" % side
    b_fo = "forearm_%s" % side
    b_ha = "hand_%s" % side
    ARM[side] = (sh, el, wr)

    # 肩球窝（在肩盖内侧）
    sphere("PUR7_ShoulderBall_%s" % side, 0.050, sh, M["steel_dark"], COL_BODY,
           seg=22, bone=b_sh)
    cyl("PUR7_ShoulderServo_%s" % side, 0.040, 0.024,
        (sh.x + 0.026 * sx, sh.y - 0.004, sh.z - 0.012), M["steel"], COL_BODY,
        rot=(0, D(90), 0), verts=18, bone=b_sh)
    for i, (dy, dz) in enumerate(((-0.022, 0.0), (0.0, 0.0), (0.022, 0.0))):
        bolt("PUR7_ShoulderServoBolt_%s_%d" % (side, i + 1),
             (sh.x + 0.039 * sx, sh.y - 0.004 + dy * 0.6, sh.z - 0.012 + dz),
             M["brass"], COL_BODY, rot=(0, D(90 * sx), 0), r=0.0035, bone=b_sh)

    # 上臂：深色伺服内芯 + 锥形前后护套 + 侧面液压杆 + 三角肌护甲片
    rot_up, mid_up, ln_up = limb_frame(sh, el)
    cyl_between("PUR7_UpperArmCore_%s" % side, sh + Vector((0, 0, -0.042)),
                el + Vector((0, 0, 0.030)), 0.047, M["dark"], COL_BODY,
                verts=18, r2=0.039, bone=b_up)
    g = 0.030
    for tag, a0, a1 in (("F", 60, 120), ("B", -120, -60)):
        arc_shell("PUR7_UpperArm%s_%s" % (tag, side), (0.070, 0.066), (0.058, 0.054),
                  -ln_up * 0.5 + g, ln_up * 0.5 - g, a0, a1, 0.010, mid_up,
                  M["paint"], COL_BODY, bone=b_up, rot=rot_up, nu=16, nv=6,
                  bevel=0.005, bulge=0.03)
    # 侧面中缝的两根液压杆（前套与后套之间露出的机械结构）
    for k, a in ((1, 6), (2, 174)):
        cyl_between("PUR7_UpperArmRod_%s_%d" % (side, k),
                    limb_pt(rot_up, mid_up, a, 0.052, 0.050, -ln_up * 0.5 + 0.020),
                    limb_pt(rot_up, mid_up, a, 0.046, 0.044, ln_up * 0.5 - 0.030),
                    0.0085, M["chrome"], COL_BODY, verts=12, bone=b_up)
        cyl_between("PUR7_UpperArmRodSleeve_%s_%d" % (side, k),
                    limb_pt(rot_up, mid_up, a, 0.052, 0.050, -ln_up * 0.5 + 0.018),
                    limb_pt(rot_up, mid_up, a, 0.050, 0.048, -ln_up * 0.5 + 0.100),
                    0.0125, M["steel_dark"], COL_BODY, verts=12, bone=b_up)
    # 三角肌护甲片（肩球下方，向外侧翘起）
    arc_shell("PUR7_DeltoidPlate_%s" % side, (0.074, 0.070), (0.066, 0.062),
              -ln_up * 0.5 - 0.020, -ln_up * 0.5 + 0.070, 20, 160, 0.008,
              mid_up, M["paint_dark"], COL_BODY, bone=b_up, rot=rot_up,
              nu=14, nv=4, bevel=0.004, bulge=0.05)
    for k, a in ((1, 40), (2, 140)):
        rivet("PUR7_DeltoidRivet_%s_%d" % (side, k),
              limb_pt(rot_up, mid_up, a, 0.080, 0.076, -ln_up * 0.5 + 0.030),
              M["steel"], COL_BODY, rot=(0, D(90), 0), r=0.004, bone=b_up)
    # 上臂检修小盖 + 螺钉
    panel("PUR7_UpperArmHatch_%s" % side, (0.036, 0.005, 0.052),
          (mid_up.x + 0.004 * sx, mid_up.y + 0.064, mid_up.z + 0.032),
          M["paint_dark"], COL_BODY, solid=0.004, bevel=0.002, bone=b_up)
    for i in (-1, 1):
        screw("PUR7_UpperArmScrew_%s_%d" % (side, i),
              (mid_up.x + (0.012 * i) * sx + 0.004 * sx, mid_up.y + 0.070,
               mid_up.z + 0.032 + 0.018 * i),
              M["steel"], COL_BODY, rot=(D(90), 0, 0), r=0.003, bone=b_up)

    # 肘：横向铰链 + 两侧轴承端盖 + 油污环 + 双液压杆
    cyl("PUR7_ElbowHinge_%s" % side, 0.050, 0.074, el, M["steel_dark"], COL_BODY,
        rot=(0, D(90), 0), verts=24, bone=b_fo)
    for k in (-1, 1):
        cyl("PUR7_ElbowCap_%s_%d" % (side, k), 0.030, 0.014,
            (el.x + 0.044 * k, el.y, el.z), M["steel"], COL_BODY,
            rot=(0, D(90), 0), verts=20, bone=b_fo)
        torus("PUR7_ElbowBearing_%s_%d" % (side, k), 0.026, 0.0045,
              (el.x + 0.050 * k, el.y, el.z), M["chrome"], COL_BODY,
              rot=(0, D(90), 0), major_seg=18, minor_seg=6, bone=b_fo)
    torus("PUR7_ElbowOil_%s" % side, 0.046, 0.006, (el.x, el.y + 0.008, el.z - 0.004),
          M["oil"], COL_BODY, rot=(0, D(90), 0), major_seg=20, minor_seg=6,
          bone=b_fo)
    pA = Vector((0.214 * sx, 0.058, 1.238))
    pB = Vector((0.228 * sx, 0.046, 1.062))
    cyl_between("PUR7_ArmPistonSleeve_%s" % side, pA, pA + (pB - pA) * 0.42,
                0.013, M["steel_dark"], COL_BODY, verts=14, bone=b_up)
    cyl_between("PUR7_ArmPistonRod_%s" % side, pA + (pB - pA) * 0.30, pB,
                0.0075, M["chrome"], COL_BODY, verts=12, bone=b_fo)

    # 前臂：内芯 + 上粗下细的前后护套 + 外侧护腕甲 + 腕箍 + 通风槽 + 数据口
    rot_fo, mid_fo, ln_fo = limb_frame(el, wr)
    cyl_between("PUR7_ForearmCore_%s" % side, el + Vector((0, 0, 0.006)),
                wr + Vector((0, 0, -0.010)), 0.044, M["dark"], COL_BODY,
                verts=18, r2=0.034, bone=b_fo)
    for tag, a0, a1 in (("F", 62, 118), ("B", -118, -62)):
        arc_shell("PUR7_Forearm%s_%s" % (tag, side), (0.062, 0.058), (0.048, 0.044),
                  -ln_fo * 0.5 + 0.024, ln_fo * 0.5 - 0.016, a0, a1, 0.009,
                  mid_fo, M["paint"], COL_BODY, bone=b_fo, rot=rot_fo, nu=16,
                  nv=6, bevel=0.004, bulge=0.03)
    # 外侧护腕甲 + 铆钉（让前臂轮廓不再是细圆柱）
    arc_shell("PUR7_BracerPlate_%s" % side, (0.066, 0.062), (0.050, 0.046),
              -ln_fo * 0.5 + 0.030, -ln_fo * 0.5 + 0.120, 74, 106, 0.008,
              mid_fo, M["paint_dark"], COL_BODY, bone=b_fo, rot=rot_fo,
              nu=10, nv=4, bevel=0.004, bulge=0.04)
    for k, dz in ((1, 0.040), (2, 0.100)):
        rivet("PUR7_BracerRivet_%s_%d" % (side, k),
              limb_pt(rot_fo, mid_fo, 90, 0.070, 0.066, -ln_fo * 0.5 + dz),
              M["steel"], COL_BODY, rot=(0, D(90), 0), r=0.004, bone=b_fo)
    torus("PUR7_WristCuff_%s" % side, 0.044, 0.009, (wr.x, wr.y, wr.z + 0.004),
          M["steel"], COL_BODY, rot=rot_fo, major_seg=22, minor_seg=8, bone=b_fo)
    for i in range(3):
        box("PUR7_ForearmVent_%s_%d" % (side, i + 1), (0.032, 0.006, 0.005),
            (wr.x, wr.y - 0.051, 0.884 + i * 0.013), M["dark"], COL_BODY,
            rot=(D(-6), 0, 0), bevel=0.001, bone=b_fo)
    panel("PUR7_WristPort_%s" % side, (0.030, 0.005, 0.022),
          (wr.x + 0.004 * sx, wr.y + 0.047, wr.z + 0.020), M["steel_dark"],
          COL_BODY, solid=0.004, bevel=0.002, bone=b_fo)

    # 皮夹克袖子：上臂/前臂整圈包覆，直接补足参考图的手臂体量
    arc_shell("PUR7_SleeveUpper_%s" % side, (0.086, 0.080), (0.073, 0.069),
              -ln_up * 0.5 + 0.018, ln_up * 0.5 - 0.058, -178, 178, 0.010,
              mid_up, M["leather_dark"], COL_BODY, bone=b_up, rot=rot_up,
              nu=22, nv=6, bevel=0.004, bulge=0.015)
    arc_shell("PUR7_SleeveFore_%s" % side, (0.072, 0.068), (0.055, 0.051),
              -ln_fo * 0.5 + 0.040, ln_fo * 0.5 - 0.024, -178, 178, 0.009,
              mid_fo, M["leather_dark"], COL_BODY, bone=b_fo, rot=rot_fo,
              nu=22, nv=6, bevel=0.004, bulge=0.01)
    torus("PUR7_SleeveCuff_%s" % side, 0.058, 0.009,
          (wr.x, wr.y - 0.004, wr.z + 0.026), M["leather"], COL_BODY,
          rot=rot_fo, major_seg=22, minor_seg=8, bone=b_fo)

    # 手：掌 + 手背护板 + 指根横梁 + 五指（每指两节）
    hand_c = Vector((0.242 * sx, -0.040, 0.788))
    box("PUR7_Palm_%s" % side, (0.082, 0.034, 0.062), hand_c, M["paint_dark"],
        COL_BODY, bevel=0.012, seg=3, bone=b_ha)
    panel("PUR7_PalmBack_%s" % side, (0.076, 0.006, 0.052),
          (hand_c.x, hand_c.y + 0.018, hand_c.z), M["paint"], COL_BODY,
          solid=0.005, bevel=0.003, bone=b_ha)
    box("PUR7_KnuckleBar_%s" % side, (0.086, 0.024, 0.012),
        (hand_c.x, hand_c.y - 0.008, hand_c.z - 0.033), M["steel"], COL_BODY,
        bevel=0.004, seg=2, bone=b_ha)

    # 五指：间距拉开 + 长度不等 + 指根高低/前后错开（拱形指节），读作分开的手指
    fingers = (("index", -0.033, 0.040, 0.031, 0.003, 0.000),
               ("mid", -0.011, 0.045, 0.034, 0.000, -0.003),
               ("ring", 0.011, 0.039, 0.030, -0.004, 0.002),
               ("pinky", 0.033, 0.031, 0.025, -0.010, 0.007))
    for fname, dx, l1, l2, dz, dy in fingers:
        b_fn = "finger_%s_%s" % (fname, side)
        b_fn2 = "finger_%s_02_%s" % (fname, side)
        base = Vector((hand_c.x + dx * sx, hand_c.y - 0.010 + dy,
                       hand_c.z - 0.036 + dz))
        p1 = base + Vector((0, -0.004, -l1))
        p2 = p1 + Vector((0, -0.013, -l2))
        sphere("PUR7_FingerBase_%s_%s" % (fname, side), 0.0095, base,
               M["steel"], COL_BODY, seg=14, bone=b_fn)
        cyl_between("PUR7_FingerSeg1_%s_%s" % (fname, side), base, p1,
                    0.0072, M["steel"], COL_BODY, verts=12, r2=0.0068, bone=b_fn)
        # 指节铰链：横轴销 + 轴承球
        cyl("PUR7_FingerHinge_%s_%s" % (fname, side), 0.0050, 0.014, p1,
            M["chrome"], COL_BODY, rot=(0, D(90), 0), verts=10, bone=b_fn2)
        sphere("PUR7_FingerJoint_%s_%s" % (fname, side), 0.0082, p1,
               M["steel_dark"], COL_BODY, seg=12, bone=b_fn)
        cyl_between("PUR7_FingerSeg2_%s_%s" % (fname, side), p1, p2,
                    0.0068, M["steel"], COL_BODY, verts=12, r2=0.0056, bone=b_fn2)
        sphere("PUR7_FingerTip_%s_%s" % (fname, side), 0.0058, p2,
               M["steel_dark"], COL_BODY, seg=12, bone=b_fn2)
        # 指腹橡胶垫
        box("PUR7_FingerPad_%s_%s" % (fname, side), (0.009, 0.004, 0.019),
            (p1.x, p1.y - 0.009, p1.z - 0.011), M["rubber"], COL_BODY,
            bevel=0.002, bone=b_fn)

    # 拇指（掌心内侧，向前下方）
    b_th = "finger_thumb_%s" % side
    b_th2 = "thumb_02_%s" % side
    tb = Vector((hand_c.x - 0.040 * sx, hand_c.y - 0.014, hand_c.z + 0.012))
    t1 = tb + Vector((-0.014 * sx, -0.022, -0.026))
    t2 = t1 + Vector((0, -0.012, -0.024))
    sphere("PUR7_ThumbBase_%s" % side, 0.012, tb, M["steel_dark"], COL_BODY,
           seg=14, bone=b_th)
    cyl_between("PUR7_ThumbSeg1_%s" % side, tb, t1, 0.0098, M["steel"],
                COL_BODY, verts=12, r2=0.0088, bone=b_th)
    cyl("PUR7_ThumbHinge_%s" % side, 0.0060, 0.018, t1, M["chrome"], COL_BODY,
        rot=(0, D(90), 0), verts=10, bone=b_th2)
    sphere("PUR7_ThumbJoint_%s" % side, 0.0095, t1, M["steel_dark"], COL_BODY,
           seg=12, bone=b_th)
    cyl_between("PUR7_ThumbSeg2_%s" % side, t1, t2, 0.0088, M["steel"],
                COL_BODY, verts=12, r2=0.0068, bone=b_th2)
    sphere("PUR7_ThumbTip_%s" % side, 0.0072, t2, M["steel_dark"], COL_BODY,
           seg=12, bone=b_th2)
    # 手背护甲（拱形）+ 三颗螺钉
    arc_shell("PUR7_HandBackPlate_%s" % side, (0.044, 0.036), (0.040, 0.032),
              -0.040, 0.026, 40, 140, 0.006, (hand_c.x, hand_c.y + 0.008, hand_c.z),
              M["paint"], COL_BODY, bone=b_ha, rot=(D(90), 0, 0), nu=12, nv=3,
              bevel=0.003, bulge=0.05)
    for k, (dx, dz) in ((1, (-0.020, -0.018)), (2, (0.020, -0.018)),
                        (3, (0.0, 0.020))):
        screw("PUR7_HandBackScrew_%s_%d" % (side, k),
              (hand_c.x + dx * sx, hand_c.y - 0.006, hand_c.z + dz),
              M["steel"], COL_BODY, rot=(D(90), 0, 0), r=0.003, bone=b_ha)

# ---------------------------------------------------------------- 腿与工装靴

LEG = {}

for side, sx in (("L", 1.0), ("R", -1.0)):
    hip = Vector((0.095 * sx, 0.004, HIP_Z))
    knee = Vector((0.098 * sx, -0.006, KNEE_Z))
    ank = Vector((0.100 * sx, 0.004, ANK_Z))
    b_th = "thigh_%s" % side
    b_sn = "shin_%s" % side
    b_ft = "foot_%s" % side
    b_to = "toe_%s" % side
    LEG[side] = (hip, knee, ank)

    # 髋：球窝 + 横向伺服盘 + 油污
    sphere("PUR7_HipBall_%s" % side, 0.070, hip, M["steel_dark"], COL_BODY,
           seg=24, bone=b_th)
    cyl("PUR7_HipServo_%s" % side, 0.052, 0.032,
        (hip.x + 0.044 * sx, hip.y + 0.002, hip.z), M["steel"], COL_BODY,
        rot=(0, D(90), 0), verts=20, bone=b_th)
    torus("PUR7_HipOil_%s" % side, 0.064, 0.006,
          (hip.x, hip.y + 0.004, hip.z - 0.014), M["oil"], COL_BODY,
          rot=(0, D(90), 0), major_seg=22, minor_seg=6, bone=b_th)

    # 大腿：深色内芯 + 上粗下细前后护甲 + 外侧髋甲 + 中缝双液压杆
    rot_th, mid_th, ln_th = limb_frame(hip, knee)
    cyl_between("PUR7_ThighCore_%s" % side, hip + Vector((0, 0, -0.020)),
                knee + Vector((0, 0, 0.030)), 0.072, M["dark"], COL_BODY,
                verts=20, r2=0.058, bone=b_th)
    for tag, a0, a1 in (("F", 56, 124), ("B", -124, -56)):
        arc_shell("PUR7_Thigh%s_%s" % (tag, side), (0.100, 0.092), (0.078, 0.072),
                  -ln_th * 0.5 + 0.030, ln_th * 0.5 - 0.034, a0, a1, 0.011,
                  mid_th, M["paint"], COL_BODY, bone=b_th, rot=rot_th, nu=18,
                  nv=7, bevel=0.005, bulge=0.035)
    # 股四头肌护甲片（前侧凸起一层）
    arc_shell("PUR7_QuadPlate_%s" % side, (0.104, 0.096), (0.086, 0.080),
              -ln_th * 0.5 + 0.040, ln_th * 0.5 - 0.090, 68, 112, 0.009,
              mid_th, M["paint_dark"], COL_BODY, bone=b_th, rot=rot_th,
              nu=12, nv=5, bevel=0.005, bulge=0.05)
    for k, (a, z) in ((1, (72, -0.120)), (2, (108, -0.120)),
                      (3, (72, 0.090)), (4, (108, 0.090))):
        rivet("PUR7_QuadRivet_%s_%d" % (side, k),
              limb_pt(rot_th, mid_th, a, 0.108, 0.100, z),
              M["steel"], COL_BODY, rot=(0, D(90), 0), r=0.0045, bone=b_th)
    # 侧面中缝：套筒 + 活塞杆
    for k, a in ((1, 4), (2, 176)):
        cyl_between("PUR7_ThighRodSleeve_%s_%d" % (side, k),
                    limb_pt(rot_th, mid_th, a, 0.074, 0.068, -ln_th * 0.5 + 0.024),
                    limb_pt(rot_th, mid_th, a, 0.070, 0.064, -ln_th * 0.5 + 0.140),
                    0.0145, M["steel_dark"], COL_BODY, verts=14, bone=b_th)
        cyl_between("PUR7_ThighRod_%s_%d" % (side, k),
                    limb_pt(rot_th, mid_th, a, 0.072, 0.066, -ln_th * 0.5 + 0.120),
                    limb_pt(rot_th, mid_th, a, 0.068, 0.062, ln_th * 0.5 - 0.040),
                    0.0085, M["chrome"], COL_BODY, verts=12, bone=b_th)
    # 大腿外侧加固条
    panel("PUR7_ThighPlate_%s" % side, (0.011, 0.084, 0.124),
          (mid_th.x + 0.098 * sx, mid_th.y - 0.004, mid_th.z - 0.010),
          M["steel"], COL_BODY, solid=0.006, bevel=0.003, bone=b_th)
    for i, dz in enumerate((-0.040, 0.040)):
        rivet("PUR7_ThighRivet_%s_%d" % (side, i + 1),
              (mid_th.x + 0.104 * sx, mid_th.y - 0.006, mid_th.z - 0.010 + dz),
              M["steel"], COL_BODY, rot=(0, D(90), 0), r=0.004, bone=b_th)

    # 膝：粗铰链 + 两侧轴承端盖 + 护膝板 + 油污
    cyl("PUR7_KneeHinge_%s" % side, 0.062, 0.106, knee, M["steel_dark"], COL_BODY,
        rot=(0, D(90), 0), verts=26, bone=b_sn)
    for k in (-1, 1):
        cyl("PUR7_KneeCap_%s_%d" % (side, k), 0.034, 0.014,
            (knee.x + 0.058 * k, knee.y, knee.z), M["steel"], COL_BODY,
            rot=(0, D(90), 0), verts=18, bone=b_sn)
        torus("PUR7_KneeBearing_%s_%d" % (side, k), 0.030, 0.005,
              (knee.x + 0.065 * k, knee.y, knee.z), M["chrome"], COL_BODY,
              rot=(0, D(90), 0), major_seg=18, minor_seg=6, bone=b_sn)
    panel("PUR7_KneeShield_%s" % side, (0.092, 0.008, 0.100),
          (knee.x, knee.y - 0.060, knee.z + 0.004), M["paint"], COL_BODY,
          solid=0.009, bevel=0.006, bone=b_sn)
    torus("PUR7_KneeOil_%s" % side, 0.058, 0.006,
          (knee.x, knee.y + 0.004, knee.z - 0.006), M["oil"], COL_BODY,
          rot=(0, D(90), 0), major_seg=22, minor_seg=6, bone=b_sn)

    # 小腿：内芯 + 前胫甲（窄）+ 后腓肠肌鼓包 + 侧面卡扣
    rot_sn, mid_sn, ln_sn = limb_frame(knee, ank)
    cyl_between("PUR7_ShinCore_%s" % side, knee + Vector((0, 0, 0.010)),
                ank + Vector((0, 0, -0.010)), 0.060, M["dark"], COL_BODY,
                verts=20, r2=0.040, bone=b_sn)
    # 前胫甲：窄长、上宽下窄
    arc_shell("PUR7_ShinF_%s" % side, (0.072, 0.066), (0.050, 0.046),
              -ln_sn * 0.5 + 0.030, ln_sn * 0.5 - 0.020, 64, 116, 0.010,
              mid_sn, M["paint"], COL_BODY, bone=b_sn, rot=rot_sn, nu=14,
              nv=7, bevel=0.005, bulge=0.04)
    # 后腓肠肌：上段鼓、下段收（椭圆壳 + 中段鼓起 0.14）
    arc_shell("PUR7_Calf_%s" % side, (0.084, 0.076), (0.052, 0.048),
              -ln_sn * 0.5 + 0.026, ln_sn * 0.5 - 0.040, -124, -62, 0.011,
              mid_sn, M["paint"], COL_BODY, bone=b_sn, rot=rot_sn, nu=14,
              nv=7, bevel=0.005, bulge=0.14)
    # 腓肠肌内侧的小块护板
    arc_shell("PUR7_CalfPlate_%s" % side, (0.078, 0.070), (0.058, 0.054),
              -ln_sn * 0.5 + 0.040, ln_sn * 0.5 - 0.090, -112, -68, 0.007,
              mid_sn, M["paint_dark"], COL_BODY, bone=b_sn, rot=rot_sn,
              nu=10, nv=4, bevel=0.004, bulge=0.10)
    # 侧面中缝：卡扣 + 细杆
    for i, z in ((1, -0.100), (2, 0.060)):
        box("PUR7_ShinClip_%s_%d" % (side, i), (0.014, 0.010, 0.026),
            (ank.x + 0.056 * sx, ank.y + 0.012, 0.300 + z * 0.6),
            M["steel"], COL_BODY, bevel=0.003, bone=b_sn)
    for k, a in ((1, 6), (2, 174)):
        cyl_between("PUR7_ShinRod_%s_%d" % (side, k),
                    limb_pt(rot_sn, mid_sn, a, 0.052, 0.048, -ln_sn * 0.5 + 0.040),
                    limb_pt(rot_sn, mid_sn, a, 0.044, 0.040, ln_sn * 0.5 - 0.040),
                    0.0075, M["chrome"], COL_BODY, verts=12, bone=b_sn)
    # 踝：球关节 + 竖向伺服
    sphere("PUR7_AnkleBall_%s" % side, 0.042, ank, M["steel_dark"], COL_BODY,
           seg=20, bone=b_ft)
    cyl("PUR7_AnkleServo_%s" % side, 0.030, 0.018, (ank.x, ank.y, ank.z - 0.030),
        M["steel"], COL_BODY, verts=16, bone=b_ft)

    # 尖头牛仔靴：薄底 + 尖头锥 + 堆叠方跟 + 高靴筒（参考图造型）
    box("PUR7_BootSole_%s" % side, (0.104, 0.190, 0.020),
        (0.100 * sx, 0.000, 0.014), M["rubber"], COL_BODY, bevel=0.007, seg=3,
        bone=b_ft)
    # 尖头：横置锥体，锥尖朝前并微微上翘
    cyl("PUR7_BootToe_%s" % side, 0.044, 0.170,
        (0.100 * sx, -0.088, 0.052), M["boot"], COL_BODY,
        rot=(D(84), 0, 0), verts=16, r2=0.008, bone=b_to)
    box("PUR7_BootWelt_%s" % side, (0.098, 0.170, 0.012),
        (0.100 * sx, 0.004, 0.030), M["leather_dark"], COL_BODY, bevel=0.005,
        seg=2, bone=b_ft)
    box("PUR7_BootVamp_%s" % side, (0.088, 0.140, 0.076),
        (0.100 * sx, -0.018, 0.068), M["boot"], COL_BODY, bevel=0.020, seg=3,
        bone=b_ft)
    # 方跟（堆叠跟，高于前掌）
    box("PUR7_BootHeel_%s" % side, (0.090, 0.068, 0.062),
        (0.100 * sx, 0.084, 0.036), M["boot"], COL_BODY, bevel=0.009, seg=3,
        bone=b_ft)
    box("PUR7_BootShaft_%s" % side, (0.082, 0.098, 0.180),
        (0.100 * sx, 0.008, 0.190), M["boot"], COL_BODY, bevel=0.022, seg=3,
        bone=b_ft)
    # 鞋面缝线（细条）
    cyl_between("PUR7_BootSeam_%s" % side,
                (0.100 * sx - 0.036, -0.082, 0.108), (0.100 * sx + 0.036, -0.082, 0.108),
                0.0022, M["leather_dark"], COL_BODY, verts=8, bone=b_to)

    # 靴刺：柄 + 星形轮
    spur_base = Vector((0.102 * sx, 0.132, 0.058))
    cyl_between("PUR7_SpurStem_%s" % side, spur_base, spur_base + Vector((0, 0.012, -0.016)),
                0.0055, M["steel"], COL_BODY, verts=10, bone=b_ft)
    cyl("PUR7_SpurRowel_%s" % side, 0.026, 0.007,
        spur_base + Vector((0, 0.016, -0.022)), M["steel"], COL_BODY,
        rot=(0, D(90), 0), verts=16, bone=b_ft)
    for i in range(6):
        a = D(60 * i)
        cyl("PUR7_SpurPoint_%s_%d" % (side, i + 1), 0.006, 0.012,
            (spur_base.x, spur_base.y + 0.016 + 0.032 * math.cos(a),
             spur_base.z - 0.022 + 0.032 * math.sin(a)), M["steel"], COL_BODY,
            rot=(a, 0, 0), verts=6, r2=0.001, bone=b_ft)

# ---------------------------------------------------------------- 牛仔帽（真弹孔 / 压扁帽冠 / 羽毛）

hat_c = Vector((0, -0.006, 1.724))
# 牛仔帽檐：前翘后压呈弧形（前侧 Z 高、后侧 Z 低）
brim = revolve("PUR7_Hat_Brim", [(0.132, 0.024), (0.170, 0.012), (0.214, -0.004),
                                 (0.248, -0.010), (0.270, -0.008)], 56, hat_c,
               M["felt"], COL_PROPS, scale=(1.0, 1.10, 1.0), bone="hat")


def cloth_wobble(o, r_min, amp_r, amp_z, freq):
    """把硬壳顶点的半径/高度打乱一点，读作软布而非塑料壳。"""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    for v in bm.verts:
        r = math.hypot(v.co.x, v.co.y)
        if r < r_min:
            continue
        n = noise.noise(Vector((v.co.x * freq, v.co.y * freq, 0.37)))
        k = 1.0 + amp_r * n
        v.co.x *= k
        v.co.y *= k
        v.co.z += amp_z * n
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


cloth_wobble(brim, 0.20, 0.010, 0.002, 14.0)
md = brim.modifiers.new("Solid", "SOLIDIFY")
md.thickness = 0.005
md.offset = 0
apply_mods(brim)
bevel_edges(brim, 0.002, 2)
# 帽檐弧线：前侧上翘、后侧下压（牛仔帽形制，幅度加强）
bmb = bmesh.new()
bmb.from_mesh(brim.data)
for v in bmb.verts:
    nx = max(-1.0, min(1.0, v.co.x / 0.27))
    ny = max(-1.0, min(1.0, v.co.y / 0.29))
    # 两侧上卷、前檐略压、后檐略抬
    v.co.z += 0.034 * nx * nx + 0.011 * ny - 0.0015
bmb.to_mesh(brim.data)
bmb.free()
brim.data.update()
# 两侧檐角略上卷
dent(brim, (0.272, 0.0, 1.748), 0.055, -0.010)
dent(brim, (-0.272, 0.0, 1.748), 0.055, -0.010)
# 两个真弹孔 + 一道破口
for i, (x, y, r) in enumerate(((0.062, -0.126, 0.0062), (-0.036, -0.168, 0.0042))):
    cut_holes(brim, [cyl("CUT_HatHole_%d" % (i + 1), r, 0.05, (x, y, 1.740),
                         None, COL_CUT, verts=16)])
cut_holes(brim, [box("CUT_HatTear", (0.016, 0.05, 0.02), (0.168, -0.096, 1.738),
                     None, COL_CUT, rot=(0, 0, D(28)), bevel=0.0)])
# 帽冠：高一点、上窄下宽，圆顶 + 前后折痕（牛仔帽形制）
crown = cyl("PUR7_Hat_Crown", 0.152, 0.128, (0, -0.006, 1.788), M["felt"], COL_PROPS,
            verts=44, r2=0.120, bone="hat")
cloth_wobble(crown, 0.0, 0.012, 0.002, 18.0)
crown_top = sphere("PUR7_Hat_CrownTop", 0.122, (0, -0.006, 1.848), M["felt"],
                   COL_PROPS, scale=(1.0, 1.04, 0.34), seg=32, bone="hat")
# 顶部真实开槽：前后贯通的帽冠折痕，白模/成片都能读出来
cut_holes(crown_top, [box("CUT_HatCrease", (0.014, 0.340, 0.060),
                          (0, -0.006, 1.905), None, COL_CUT, bevel=0.0)])
# 前脸捏痕 + 两侧上部收腰
dent(crown, (0.0, -0.148, 1.790), 0.070, 0.055)
dent(crown, (0.106, -0.040, 1.836), 0.052, 0.032)
dent(crown, (-0.106, -0.040, 1.836), 0.052, 0.032)
dent(crown, (0.068, 0.118, 1.810), 0.060, 0.016)
dent(crown, (-0.068, 0.118, 1.810), 0.060, 0.014)
# 帽带（一圈实体皮箍 + 前侧铜扣）
revolve("PUR7_Hat_Band", [(0.150, 0.030), (0.159, 0.033), (0.159, 0.056),
                          (0.150, 0.059)], 48, hat_c, M["leather_dark"], COL_PROPS,
        scale=(1.0, 1.06, 1.0), closed=True, bone="hat")
box("PUR7_Hat_BandBuckle", (0.030, 0.014, 0.024), (0.0, -0.166, 1.766),
    M["brass"], COL_PROPS, bevel=0.003, bone="hat")
bolt("PUR7_Hat_Pin", (0.126, -0.086, 1.766), M["brass"], COL_PROPS,
     rot=(D(90), 0, D(16)), r=0.009, bone="hat")
bolt("PUR7_Hat_Pin2", (-0.108, -0.108, 1.766), M["brass"], COL_PROPS,
     rot=(D(90), 0, D(-14)), r=0.006, bone="hat")
# 羽毛（右侧，向后上方）
bmf = bmesh.new()
bmesh.ops.create_grid(bmf, x_segments=6, y_segments=10, size=0.5)
for v in bmf.verts:
    t = v.co.y + 0.5
    v.co.x *= 0.030 * (0.35 + 0.65 * math.sin(math.pi * min(1.0, t * 1.1)))
    v.co.y *= 0.150
    v.co.z += math.sin(v.co.x * 60.0 + t * 8.0) * 0.002
feather = _finish(bmf, "PUR7_Hat_Feather", M["bandana"], COL_PROPS,
                  (0.160, 0.066, 1.772), (D(-30), D(14), D(22)), (1, 1, 1), True,
                  "hat", 0.0, 1)
md = feather.modifiers.new("Solid", "SOLIDIFY")
md.thickness = 0.0016
apply_mods(feather)

# ---------------------------------------------------------------- 腰带 / 枪套 / 水壶 / 手雷

revolve("PUR7_Belt", [(0.148, 0.932), (0.158, 0.942), (0.158, 1.006), (0.148, 1.014)],
        48, (0, 0.004, 0), M["leather"], COL_BODY, scale=(1.0, 0.64, 1.0),
        closed=True, bone="hips")
# 大圆盘带扣（牛仔扣）：外环 + 内盘 + 中心铆钉
torus("PUR7_BuckleRing", 0.048, 0.007, (0, -0.100, 0.972), M["brass"], COL_BODY,
      rot=(D(90), 0, 0), major_seg=28, minor_seg=8, bone="hips")
cyl("PUR7_BuckleDisc", 0.040, 0.010, (0, -0.100, 0.972), M["brass"], COL_BODY,
    rot=(D(90), 0, 0), verts=24, bone="hips")
bolt("PUR7_BuckleHub", (0, -0.108, 0.972), M["steel_dark"], COL_BODY,
     rot=(D(90), 0, 0), r=0.009, bone="hips")
# 弹药环（前侧 8 个）
for i in range(8):
    a = D(-52 + i * 14.8)
    x = 0.156 * math.cos(a)
    y = 0.004 + 0.100 * math.sin(a)
    cyl("PUR7_BulletLoop_%d" % (i + 1), 0.0085, 0.028, (x, y - 0.012, 0.966),
        M["brass"], COL_BODY, verts=10, bone="hips")
    cyl("PUR7_BulletTip_%d" % (i + 1), 0.0065, 0.016, (x, y - 0.012, 0.985),
        M["steel_dark"], COL_BODY, verts=8, r2=0.002, bone="hips")

# 右腿枪套
box("PUR7_Holster", (0.062, 0.040, 0.180), (-0.192, 0.006, 0.760),
    M["leather_dark"], COL_PROPS, rot=(D(-6), D(4), D(-6)), bevel=0.016, seg=3,
    bone="holster")
box("PUR7_HolsterFlap", (0.070, 0.012, 0.070), (-0.196, -0.018, 0.828),
    M["leather"], COL_PROPS, rot=(D(-8), 0, D(-6)), bevel=0.006, seg=2,
    bone="holster")
for i, dz in enumerate((0.672, 0.846)):
    box("PUR7_HolsterStrap_%d" % (i + 1), (0.074, 0.016, 0.012),
        (-0.188, 0.006, dz), M["leather"], COL_PROPS, bevel=0.003, bone="holster")
bolt("PUR7_HolsterStud", (-0.160, -0.020, 0.812), M["brass"], COL_PROPS,
     rot=(0, D(-90), 0), r=0.006, bone="holster")
# 左轮（插在枪套内，露转轮 / 枪管 / 击锤）
cyl("PUR7_RevolverDrum", 0.028, 0.052, (-0.196, -0.014, 0.868), M["steel_dark"],
    COL_WEAPONS, rot=(D(78), 0, 0), verts=16, bone="holster")
box("PUR7_RevolverFrame", (0.032, 0.054, 0.026), (-0.196, -0.034, 0.884),
    M["steel_dark"], COL_WEAPONS, rot=(D(78), 0, 0), bevel=0.004, seg=2,
    bone="holster")
cyl("PUR7_RevolverBarrel", 0.013, 0.100, (-0.196, -0.078, 0.897), M["steel"],
    COL_WEAPONS, rot=(D(78), 0, 0), verts=12, bone="holster")
box("PUR7_RevolverHammer", (0.012, 0.016, 0.030), (-0.196, 0.010, 0.884),
    M["steel"], COL_WEAPONS, rot=(D(14), 0, 0), bevel=0.002, bone="holster")
# 左后腰水壶
cyl("PUR7_Canteen", 0.044, 0.090, (0.162, 0.082, 0.944), M["steel_dark"],
    COL_PROPS, verts=18, bone="canteen")
cyl("PUR7_CanteenCap", 0.018, 0.016, (0.162, 0.082, 0.996), M["brass"],
    COL_PROPS, verts=12, bone="canteen")
# 两枚手雷（腰前）
for i, (x, y) in enumerate(((0.070, -0.086), (0.098, -0.066))):
    cyl("PUR7_Grenade_%d" % (i + 1), 0.020, 0.052, (x, y, 0.938),
        M["steel_dark"], COL_BODY, verts=14, bone="hips")
    cyl("PUR7_GrenadeCap_%d" % (i + 1), 0.011, 0.014, (x, y, 0.970),
        M["brass"], COL_BODY, verts=10, bone="hips")
    torus("PUR7_GrenadePin_%d" % (i + 1), 0.010, 0.0022, (x + 0.014, y, 0.968),
          M["steel"], COL_BODY, rot=(D(90), 0, 0), major_seg=12, minor_seg=5,
          bone="hips")

# ---------------------------------------------------------------- 背部电池包 / 塑料袋 / 拖地电线

box("PUR7_BatteryCase", (0.226, 0.086, 0.226), (0, 0.148, 1.236), M["paint_dark"],
    COL_BODY, bevel=0.020, seg=3, bone="battery")
panel("PUR7_BatteryPlate", (0.204, 0.006, 0.204), (0, 0.194, 1.236), M["paint"],
      COL_BODY, solid=0.006, bevel=0.004, bone="battery")
for i in range(4):
    box("PUR7_BatteryVent_%d" % (i + 1), (0.150, 0.010, 0.008),
        (0, 0.198, 1.168 + i * 0.024), M["dark"], COL_BODY, bevel=0.0015,
        bone="battery")
cyl("PUR7_BatteryTerm_Pos", 0.014, 0.020, (0.070, 0.150, 1.354), M["rust"],
    COL_BODY, verts=12, bone="battery")
cyl("PUR7_BatteryTerm_Neg", 0.014, 0.020, (-0.070, 0.150, 1.354), M["steel_dark"],
    COL_BODY, verts=12, bone="battery")
# 电量刻度贴纸
panel("PUR7_BatteryLabel", (0.070, 0.005, 0.040), (-0.058, 0.198, 1.320),
      M["sticker"], COL_BODY, solid=0.002, bevel=0.001, bone="battery")
for i in range(6):
    box("PUR7_BatteryBar_%d" % (i + 1), (0.006, 0.003, 0.014),
        (-0.080 + i * 0.009, 0.201, 1.320), M["sticker_red"] if i < 2 else M["dark"],
        COL_BODY, bevel=0.0, bone="battery")
for i, (x, z) in enumerate(((0.096, 1.318), (-0.096, 1.318), (0.096, 1.156),
                            (-0.096, 1.156))):
    bolt("PUR7_BatteryBolt_%d" % (i + 1), (x, 0.196, z), M["steel"], COL_BODY,
         rot=(D(90), 0, 0), r=0.006, bone="battery")
# 塑料袋（塞在电池下沿）
bmf = bmesh.new()
bmesh.ops.create_grid(bmf, x_segments=10, y_segments=8, size=0.5)
for v in bmf.verts:
    v.co.x *= 0.210
    v.co.y *= 0.130
    v.co.z += (math.sin(v.co.x * 34.0) * math.cos(v.co.y * 28.0)) * 0.020
bag = _finish(bmf, "PUR7_PlasticBag", M["bag"], COL_BODY, (0, 0.150, 1.116),
              (D(-96), 0, 0), (1, 1, 1), True, "battery", 0.0, 1)
md = bag.modifiers.new("Solid", "SOLIDIFY")
md.thickness = 0.0025
apply_mods(bag)

# 拖地电线（两根，从电池底部拖到地面，走身体后侧，避免从腿前穿帮）
hose("PUR7_PowerCable_A",
     [(0.060, 0.170, 1.142), (0.086, 0.214, 0.980), (0.108, 0.250, 0.640),
      (0.150, 0.292, 0.280), (0.214, 0.360, 0.028), (0.332, 0.430, 0.014),
      (0.420, 0.470, 0.030)], 0.0095, M["rubber"], COL_BODY, res=10,
     bone="wire_bundle")
hose("PUR7_PowerCable_B",
     [(-0.048, 0.190, 1.150), (-0.084, 0.248, 0.960), (-0.128, 0.302, 0.560),
      (-0.184, 0.362, 0.220), (-0.256, 0.420, 0.026), (-0.336, 0.462, 0.016)],
     0.0072, M["wire_blue"], COL_BODY, res=10, bone="wire_bundle")
for i, (x, y, z) in enumerate(((0.214, 0.360, 0.028), (-0.256, 0.420, 0.026))):
    cyl("PUR7_CablePlug_%d" % (i + 1), 0.014, 0.030, (x, y, z + 0.010),
        M["steel_dark"], COL_BODY, rot=(D(90), 0, 0), verts=12, bone="wire_bundle")

# ---------------------------------------------------------------- 武器：左轮（右手）

GX = -0.246
box("PUR7_GunGrip", (0.030, 0.042, 0.074), (GX, -0.020, 0.756), M["leather_dark"],
    COL_WEAPONS, rot=(D(-12), 0, 0), bevel=0.012, seg=2, bone="socket_pistol")
box("PUR7_GunFrame", (0.028, 0.100, 0.046), (GX, -0.078, 0.800), M["steel"],
    COL_WEAPONS, bevel=0.006, seg=2, bone="socket_pistol")
cyl("PUR7_GunCylinder", 0.029, 0.044, (GX, -0.060, 0.802), M["chrome"],
    COL_WEAPONS, rot=(D(90), 0, 0), verts=20, bone="socket_pistol")
cyl_between("PUR7_GunBarrel", (GX, -0.086, 0.807), (GX, -0.232, 0.807), 0.0135,
            M["steel_dark"], COL_WEAPONS, verts=16, r2=0.0112,
            bone="socket_pistol")
cyl_between("PUR7_GunEjector", (GX, -0.090, 0.792), (GX, -0.206, 0.792), 0.006,
            M["steel"], COL_WEAPONS, verts=10, bone="socket_pistol")
box("PUR7_GunTopStrap", (0.024, 0.086, 0.008), (GX, -0.076, 0.825), M["steel"],
    COL_WEAPONS, bevel=0.002, bone="socket_pistol")
box("PUR7_GunFrontSight", (0.006, 0.012, 0.009), (GX, -0.222, 0.818),
    M["steel"], COL_WEAPONS, bevel=0.0015, bone="socket_pistol")
box("PUR7_GunHammer", (0.012, 0.020, 0.026), (GX, -0.024, 0.832), M["steel"],
    COL_WEAPONS, rot=(D(-22), 0, 0), bevel=0.002, bone="socket_pistol")
torus("PUR7_GunTriggerGuard", 0.018, 0.0032, (GX, -0.043, 0.773), M["steel"],
      COL_WEAPONS, rot=(0, D(90), 0), major_seg=16, minor_seg=6,
      bone="socket_pistol")
box("PUR7_GunTrigger", (0.005, 0.006, 0.018), (GX, -0.043, 0.780), M["steel"],
    COL_WEAPONS, bevel=0.001, bone="socket_pistol")
for i in range(6):
    a = D(60 * i)
    cyl("PUR7_GunChamber_%d" % (i + 1), 0.0068, 0.010,
        (GX + 0.0175 * math.cos(a), -0.083, 0.802 + 0.0175 * math.sin(a)),
        M["dark"], COL_WEAPONS, rot=(D(90), 0, 0), verts=8, bone="socket_pistol")

# ---------------------------------------------------------------- 武器：能量步枪（斜挎背部）

R_BUTT = Vector((0.172, 0.212, 1.016))
R_MUZ = Vector((-0.122, 0.206, 1.448))
rot_r, mid_r, len_r = limb_frame(R_BUTT, R_MUZ)


def _t(u):
    return R_BUTT + (R_MUZ - R_BUTT) * u


box("PUR7_RifleStock", (0.034, 0.062, 0.200), _t(0.12), M["boot"], COL_WEAPONS,
    rot=rot_r, bevel=0.010, seg=2, bone="socket_back")
box("PUR7_RifleReceiver", (0.040, 0.054, 0.230), _t(0.38), M["steel_dark"],
    COL_WEAPONS, rot=rot_r, bevel=0.008, seg=2, bone="socket_back")
panel("PUR7_RifleSidePlate", (0.006, 0.044, 0.180), _t(0.38), M["paint"],
      COL_WEAPONS, rot=rot_r, solid=0.004, bevel=0.002, bone="socket_back")
cyl_between("PUR7_RifleBarrel", _t(0.52), _t(1.0), 0.0145, M["steel_dark"],
            COL_WEAPONS, verts=16, r2=0.0115, bone="socket_back")
for i in range(3):
    torus("PUR7_RifleCoil_%d" % (i + 1), 0.022, 0.005, _t(0.62 + i * 0.10),
          M["brass"], COL_WEAPONS, rot=rot_r, major_seg=18, minor_seg=6,
          bone="socket_back")
cyl_between("PUR7_RifleMuzzle", _t(0.96), _t(1.04), 0.018, M["chrome"],
            COL_WEAPONS, verts=14, r2=0.014, bone="socket_back")
box("PUR7_RifleSight", (0.014, 0.020, 0.060), _t(0.56), M["steel"],
    COL_WEAPONS, rot=rot_r, bevel=0.003, bone="socket_back")
box("PUR7_RifleGrip", (0.024, 0.048, 0.072), _t(0.30) + Vector((0, 0.020, -0.020)),
    M["leather_dark"], COL_WEAPONS, rot=rot_r, bevel=0.008, bone="socket_back")
torus("PUR7_RifleLever", 0.026, 0.005, _t(0.36) + Vector((0, 0.012, -0.034)),
      M["steel"], COL_WEAPONS, rot=(0, D(90), 0), major_seg=16, minor_seg=6,
      bone="socket_back")
box("PUR7_RifleMag", (0.026, 0.034, 0.090), _t(0.44) + Vector((0, -0.030, 0.010)),
    M["steel"], COL_WEAPONS, rot=rot_r, bevel=0.004, bone="socket_back")
for i, (u, side) in enumerate(((0.20, -1), (0.46, 1), (0.72, -1))):
    rivet("PUR7_RifleRivet_%d" % (i + 1), _t(u) + Vector((0.022 * side, 0.030, 0)),
          M["steel"], COL_WEAPONS, rot=rot_r, r=0.004, bone="socket_back")

# ---------------------------------------------------------------- 骨架（45 骨，刚性绑定）

BONES = [
    # 名称, head, tail, 父骨, 连接
    ("root", (0, 0, 0.0), (0, 0, 0.18), None, False),
    ("hips", (0, 0.004, 0.90), (0, 0.004, 1.00), "root", False),
    ("spine", (0, 0.004, 1.00), (0, 0.004, 1.13), "hips", False),
    ("chest", (0, 0.004, 1.13), (0, 0.004, 1.40), "spine", True),
    ("neck", (0, 0.0, 1.402), (0, 0.0, 1.478), "chest", False),
    ("head", (0, 0.0, 1.478), (0, 0.0, 1.716), "neck", True),
    ("led_screen", (0, -0.100, 1.604), (0, -0.132, 1.604), "head", False),
    # 天线挂在电池包后侧、竖直向上，完全避开帽檐
    ("antenna", (0.098, 0.206, 1.330), (0.150, 0.500, 1.640), "chest", False),
    ("flag", (0.150, 0.500, 1.640), (0.215, 0.500, 1.615), "antenna", False),
]
for s, sx in (("L", 1.0), ("R", -1.0)):
    BONES += [
        ("shoulder_%s" % s, (0.088 * sx, 0.004, 1.404),
         (0.205 * sx, 0.004, 1.415), "chest", False),
        ("upperarm_%s" % s, (0.205 * sx, 0.004, 1.415),
         (0.222 * sx, -0.012, 1.108), "shoulder_%s" % s, True),
        ("forearm_%s" % s, (0.222 * sx, -0.012, 1.108),
         (0.238 * sx, -0.030, 0.838), "upperarm_%s" % s, True),
        ("hand_%s" % s, (0.238 * sx, -0.030, 0.838),
         (0.242 * sx, -0.042, 0.756), "forearm_%s" % s, True),
    ]
    for fn, dx, l1, l2, dz, dy in (("index", -0.033, 0.040, 0.031, 0.003, 0.000),
                                   ("mid", -0.011, 0.045, 0.034, 0.000, -0.003),
                                   ("ring", 0.011, 0.039, 0.030, -0.004, 0.002),
                                   ("pinky", 0.033, 0.031, 0.025, -0.010, 0.007)):
        p0 = Vector((0.242 * sx + dx * sx, -0.050 + dy, 0.752 + dz))
        p1 = p0 + Vector((0, -0.004, -l1))
        p2 = p1 + Vector((0, -0.013, -l2))
        BONES.append(("finger_%s_%s" % (fn, s), tuple(p0), tuple(p1),
                      "hand_%s" % s, False))
        BONES.append(("finger_%s_02_%s" % (fn, s), tuple(p1), tuple(p2),
                      "finger_%s_%s" % (fn, s), True))
    BONES.append(("finger_thumb_%s" % s,
                  (0.202 * sx, -0.054, 0.800), (0.188 * sx, -0.076, 0.774),
                  "hand_%s" % s, False))
    BONES.append(("thumb_02_%s" % s,
                  (0.188 * sx, -0.076, 0.774), (0.188 * sx, -0.088, 0.750),
                  "finger_thumb_%s" % s, True))
for s, sx in (("L", 1.0), ("R", -1.0)):
    BONES += [
        ("thigh_%s" % s, (0.095 * sx, 0.004, 0.925),
         (0.098 * sx, -0.006, 0.487), "hips", False),
        ("shin_%s" % s, (0.098 * sx, -0.006, 0.487),
         (0.100 * sx, 0.004, 0.098), "thigh_%s" % s, True),
        ("foot_%s" % s, (0.100 * sx, 0.004, 0.098),
         (0.102 * sx, -0.092, 0.056), "shin_%s" % s, True),
        ("toe_%s" % s, (0.102 * sx, -0.092, 0.056),
         (0.102 * sx, -0.186, 0.044), "foot_%s" % s, False),
        ("spur_%s" % s, (0.102 * sx, 0.132, 0.058),
         (0.102 * sx, 0.150, 0.026), "foot_%s" % s, False),
    ]
BONES += [
    ("hat", (0, -0.006, 1.722), (0, -0.006, 1.860), "head", False),
    ("holster", (-0.192, 0.006, 0.760), (-0.192, 0.006, 0.880), "hips", False),
    ("canteen", (0.162, 0.082, 0.944), (0.162, 0.082, 1.026), "hips", False),
    ("belt", (0, 0.004, 0.940), (0, 0.004, 1.002), "hips", False),
    ("battery", (0, 0.148, 1.236), (0, 0.148, 1.362), "chest", False),
    ("socket_pistol", (-0.246, -0.040, 0.790), (-0.246, -0.210, 0.790), "hand_R", False),
    ("socket_back", (0.060, 0.210, 1.140), (0.060, 0.210, 1.300), "chest", False),
    ("wire_bundle", (0.060, 0.170, 1.142), (0.300, 0.400, 0.040), "chest", False),
]
print("BONE_DEF", len(BONES))
assert len(BONES) == 55, "bone count %d" % len(BONES)

arm_data = bpy.data.armatures.new("PUR7_Rig")
rig = bpy.data.objects.new("PUR7_Rig", arm_data)
COL_RIG.objects.link(rig)
rig.show_in_front = True
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
ebs = arm_data.edit_bones
for name, h, t, parent, connect in BONES:
    b = ebs.new(name)
    b.head = Vector(h)
    b.tail = Vector(t)
    b.roll = 0.0
    if parent:
        b.parent = ebs[parent]
        b.use_connect = connect
bpy.ops.object.mode_set(mode="OBJECT")
rig.select_set(False)

# 刚性绑定：保留世界变换
bone_names = {b[0] for b in BONES}
missing = sorted({b for _, b in BINDS if b not in bone_names})
print("BIND_MISSING_BONES", missing)
for obj, bname in BINDS:
    if obj.name not in bpy.data.objects:
        continue
    mw = obj.matrix_world.copy()
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = bname
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.matrix_world = mw

# 表情状态标记（真正的表情由 set_face.py 写形态键/关键帧）
rig["face_expr"] = "neutral"

UNBOUND = [o.name for o in bpy.data.objects
           if o.type in {"MESH", "CURVE", "FONT"} and o.parent is None]

# ---------------------------------------------------------------- 灯光 / 相机

COL_LIGHT = bpy.data.collections.get("COL_LIGHT_TEMP")
if COL_LIGHT is None:
    COL_LIGHT = bpy.data.collections.new("COL_LIGHT_TEMP")
    scene.collection.children.link(COL_LIGHT)


def area(name, loc, target, energy, size, color):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    ld.color = color
    o = bpy.data.objects.new(name, ld)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    COL_LIGHT.objects.link(o)
    return o


area("LIGHT_Key", (-1.5, -2.2, 2.55), (0, 0, 1.05), 520, 1.4, (1.0, 0.94, 0.86))
area("LIGHT_Fill", (1.9, -1.9, 1.55), (0, 0, 1.00), 140, 1.8, (0.72, 0.80, 0.95))
area("LIGHT_Rim", (0.7, 2.6, 2.10), (0, 0, 1.25), 700, 1.0, (1.0, 0.82, 0.62))

cam_d = bpy.data.cameras.new("CAM_Character")
cam_d.lens = 52.0
cam = bpy.data.objects.new("CAM_Character", cam_d)
cam.location = (0.55, -4.85, 1.06)
d = Vector((0, 0, 1.02)) - Vector(cam.location)
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
scene.collection.objects.link(cam)
scene.camera = cam

if scene.world is None:
    scene.world = bpy.data.worlds.new("World")
scene.world.use_nodes = True
bg = scene.world.node_tree.nodes.get("Background")
if bg:
    bg.inputs["Color"].default_value = (0.025, 0.027, 0.032, 1.0)
    bg.inputs["Strength"].default_value = 0.35

# 清掉临时布尔集合
cut_coll = bpy.data.collections.get("COL_CUTTER_TMP")
if cut_coll is not None:
    for o in list(cut_coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(cut_coll)

# ---------------------------------------------------------------- 保存与统计

for o in bpy.data.objects:
    o.select_set(False)

bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)

zmin, zmax = 1e9, -1e9
xmin, xmax = 1e9, -1e9
ymin, ymax = 1e9, -1e9
for o in bpy.data.objects:
    if o.type != "MESH" or o.name.startswith("CUT_"):
        continue
    for corner in o.bound_box:
        w = o.matrix_world @ Vector(corner)
        zmin = min(zmin, w.z)
        zmax = max(zmax, w.z)
        xmin = min(xmin, w.x)
        xmax = max(xmax, w.x)
        ymin = min(ymin, w.y)
        ymax = max(ymax, w.y)

MESHES = [o for o in bpy.data.objects if o.type == "MESH"]
FACES = sum(len(o.data.polygons) for o in MESHES)
print("=== BUILD REPORT ===")
print("OBJECTS", len(bpy.data.objects), "MESHES", len(MESHES),
      "MATERIALS", len(bpy.data.materials), "BONES", len(rig.data.bones))
print("FACES", FACES)
print("BOUNDS X %.3f..%.3f Y %.3f..%.3f Z %.3f..%.3f" % (xmin, xmax, ymin, ymax, zmin, zmax))
print("HEIGHT %.3f  HEAD_RATIO %.2f" % (zmax - zmin, (zmax - zmin) / (HEAD_TOP - HEAD_BOT)))
print("UNBOUND", UNBOUND)
print("COLLECTIONS", {c.name: len(c.objects) for c in bpy.data.collections})
print("SAVED", OUT_BLEND)
