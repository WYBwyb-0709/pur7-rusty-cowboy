"""锈仔 P-UR7 表情切换（v5 形态键方案，兼容旧图集屏）。

前提：v5 的蓝色眼条 `PUR7_Face_Eyes` 与嘴线 `PUR7_Face_Mouth` 是独立发光几何体，
各自带一套形态键，因此可直接做形变表情；旧版 `PUR7_LED_Screen` 图集屏仍可用。

用法（命令行）：
  blender.exe --background assets/character.blend --python scripts/set_face.py -- happy
  blender.exe --background assets/character.blend --python scripts/set_face.py -- angry --frame 24
  blender.exe --background assets/character.blend --python scripts/set_face.py -- L07 --no-save

用法（脚本内）：
  import set_face
  set_face.set_face("happy")
  set_face.set_face("surprise", frame=48)   # 插入形态键关键帧，默认保存

`--frame N` 会把两套形态键全部按当前表情写关键帧（常量插值），
便于在同一段动画里切换表情；不传则只改当前状态。
"""
import os
import sys

import bpy

EYES = "PUR7_Face_Eyes"
MOUTH = "PUR7_Face_Mouth"

# 与 build_character.py 的 FACE_PRESET 保持一致
PRESET = {
    "neutral": {},
    "blink": {"blink": 1.0},
    "happy": {"happy": 1.0, "smile": 1.0},
    "angry": {"angry": 1.0, "frown": 1.0, "tight": 0.6},
    "sad": {"sad": 1.0, "frown": 1.0},
    "surprise": {"surprise": 1.0, "open": 1.0, "wide": 0.5},
    "smirk": {"happy": 0.25, "smirk": 1.0},
}

EXPRESSIONS = tuple(PRESET)

# 旧 15 表情名 → v5 形态键预设
ALIASES = {
    "l01": "happy", "^_^": "happy", "happy": "happy",
    "l02": "surprise", "!": "surprise", "alert": "surprise",
    "l03": "surprise", "?": "surprise", "question": "surprise",
    "l04": "surprise", "o_o": "surprise", "panic": "surprise",
    "l05": "blink", "x_x": "blink", "dead": "blink",
    "l06": "smirk", ";)": "smirk", "cool": "smirk",
    "l07": "happy", "heart": "happy",
    "l08": "sad", "lowbat": "sad", "battery": "sad",
    "l09": "sad", "...": "sad", "awkward": "sad",
    "l10": "angry", "rage": "angry",
    "l11": "happy", "note": "happy",
    "l12": "happy", "star": "happy",
    "l13": "blink", "zzz": "blink",
    "l14": "blink", "glitch": "blink",
    "l15": "neutral", "100%": "neutral", "full": "neutral",
    "off": "neutral", "l16": "neutral",
    "normal": "neutral", "neutral": "neutral",
}


def face_key(face):
    key = str(face).strip()
    key = ALIASES.get(key.lower(), key.lower())
    if key not in PRESET:
        raise KeyError("unknown face %r, available: %s" % (face, list(PRESET)))
    return key


def find_screen():
    o = bpy.data.objects.get("PUR7_LED_Screen")
    if o:
        return o
    for o in bpy.data.objects:
        if o.name.startswith("PUR7_LED_Screen"):
            return o
    raise RuntimeError("PUR7_LED_Screen not found")


def find_face_parts():
    return bpy.data.objects.get(EYES), bpy.data.objects.get(MOUTH)


def _apply_legacy(screen, key):
    import led_atlas
    names = [name for name, _, _ in led_atlas.EXPRESSIONS]
    idx = names.index(key) if key in names else 0
    screen["led_face"] = idx
    screen["led_row"] = idx // 4
    screen["led_col"] = idx % 4


def set_face(face, frame=None):
    """切换表情；有物理眼/嘴走形态键，否则回退旧图集屏。

    返回 (mode, key)。mode 为 "shapekeys" / "screen" / "none"。
    """
    key = face_key(face)
    eyes, mouth = find_face_parts()
    if eyes is not None and mouth is not None:
        preset = PRESET[key]
        for ob in (eyes, mouth):
            for kb in ob.data.shape_keys.key_blocks[1:]:
                kb.value = preset.get(kb.name, 0.0)
                if frame is not None:
                    ob.keyframe_insert(
                        data_path='data.shape_keys.key_blocks["%s"].value'
                        % kb.name, frame=frame)
        if frame is not None:
            for ob in (eyes, mouth):
                ad = ob.data.shape_keys.animation_data
                if ad and ad.action:
                    try:
                        for fc in ad.action.fcurves:
                            for kp in fc.keyframe_points:
                                kp.interpolation = "CONSTANT"
                    except AttributeError:
                        pass
        rig = bpy.data.objects.get("PUR7_Rig")
        if rig:
            rig["face_expr"] = key
        return "shapekeys", key

    try:
        screen = find_screen()
    except RuntimeError:
        return "none", key
    _apply_legacy(screen, key)
    return "screen", key


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    face = argv[0] if argv else "happy"
    frame = None
    for i, a in enumerate(argv):
        if a == "--frame" and i + 1 < len(argv):
            frame = int(argv[i + 1])
    save = "--no-save" not in argv
    mode, key = set_face(face, frame=frame)
    bpy.context.view_layer.update()
    print("FACE_SET", face, "->", key, "mode=", mode, "frame=", frame)
    if save:
        bpy.ops.wm.save_mainfile()
        print("SAVED", bpy.data.filepath)
