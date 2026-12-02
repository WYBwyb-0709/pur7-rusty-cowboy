# 锈仔 P-UR7 角色资产清单（character.blend · v5 形态键表情 + 皮夹克体量）

**工程根**：`D:\blender_work`
**模型文件**：`D:\blender_work\assets\character.blend`（不打包贴图，外部引用 `D:\blender_work\textures\`）
**生成脚本**：`f:\wyb\blender短片\scripts\build_character.py`（可重复执行，每次重建整个文件）
**校验脚本**：`f:\wyb\blender短片\scripts\verify_character.py`
**预览脚本**：`f:\wyb\blender短片\scripts\render_character_previews.py`（`-- --quick` 快迭代；`-- action legs` 只渲部分镜头）
**表情工具**：`f:\wyb\blender短片\scripts\set_face.py`（形态键预设 + 关键帧）

> 磁盘规则：渲染 / 贴图 / 缓存全部写 D 盘（`renders` / `textures` / `cache`），F 盘只保留最终成片与脚本文档。

---

## 1. 尺度、原点与朝向

| 项 | 值 |
|---|---|
| 单位 | 米制（unit scale 1.0） |
| 头高 | **0.244 m**（HEAD_BOT 1.478 → HEAD_TOP 1.722） |
| 身体总高（不含帽） | **1.722 m** |
| 头身比 | **7.06 头身**（1.722 / 0.244），标准成年男性比例 |
| 含帽总高 | **1.891 m**（帽顶） |
| 肩宽 | 0.46 m（肩盖外缘 ±0.204，含肩球 ±0.256） |
| 关键高度 | 肩 1.415 / 肘 1.108 / 腕 0.838 / 胯 0.925 / 膝 0.487 / 踝 0.098 |
| 臂展落点 | 指尖 ≈ 0.70 m，自然下垂到大腿中段 |
| 原点 | `PUR7_Rig` 位于世界 (0, 0, 0)，脚底中心 |
| 朝向 | **-Y 为正面**（脸、胸格栅、枪口指向 -Y）；**+Z 向上** |
| 左右约定 | 角色自身右侧 = 世界 **-X**（`_R` 后缀）；左侧 = 世界 **+X**（`_L` 后缀） |
| 绑定方式 | 机械刚性：所有硬表面物体 `parent_type='BONE'` + 单位父逆矩阵，**不使用蒙皮权重** |

复用：`File > Link/Append` → `character.blend` → Collection `COL_RIG` + `COL_BODY` + `COL_LED` + `COL_PROPS` + `COL_WEAPONS` 一起引用；`PUR7_Rig` 是唯一控制器。

---

## 2. 集合分层（492 物体 / 482 网格 / 26 材质 / 55 骨）

| 集合 | 内容 | 物体数 |
|---|---|---|
| `COL_RIG` | `PUR7_Rig`（骨架，55 骨） | 1 |
| `COL_BODY` | 头壳、黑玻璃面板、发光眼条/嘴线、躯干、夹克、四肢、背包、拖地电线 | 429 |
| `COL_LED` | 面板裂纹与裂纹亮线（物理几何，不再有图集屏） | 6 |
| `COL_WEAPONS` | 左轮、能量步枪（各自多零件挂 socket 骨） | 35 |
| `COL_PROPS` | 牛仔帽、腰带、枪套、水壶、手雷、塑料袋 | 17 |
| `COL_LIGHT_TEMP` | 三点布光（可整组删除，不影响角色） | 3 |

---

## 3. 造型要点（v3 落地方式）

- **体态**：取消 v2 全部怪异拼装件（拖把杆小腿、旱冰轮、吸尘器软管手臂、扳手食指、缺指手）。两腿两手统一为「钣金前后护套 + 伺服关节端盖 + 液压杆 + 卡扣」的标准人形机械肢体，站姿干净、无驼背、无短腿长臂。
- **四肢构造**：`limb_frame()` 局部坐标系（+Z 沿肢体向下、+Y 朝身体正前），前后弧面护套留中缝露出内芯与油污环；每段肢体都带比目鱼板 / 外侧加固条 / 铆钉 / 检修盖 / 通风槽。
- **旧型号气质**：紫漆 `#7B4FA8` 主色，褪色用 1.6 尺度噪波在 0.54–0.78 区间局部发白；清漆层 Coat Tint 偏黄 `#C9AE6E`；边缘 Pointiness + 5.5 尺度噪声驱动掉漆到底漆/裸金属；沿 Z 拉伸的锈流从螺丝孔与接缝下淌；朝上法线面覆灰尘；关节环状油污。左腹一处同色钣金修补（4 铆钉 + 轻压痕）。
- **身份符号保留**：v4 黑玻璃面板 + 蓝色发光眼条/嘴线 + 裂纹（参考图的“双眼+嘴”脸型）、牛仔帽（真弹孔 2 处 + 撕裂口 + 顶部贯通折痕 + 皮箍 + 羽毛）、腰带枪套（右腿）、靴刺、背部电池包 + 两根拖地电线、零星胶带。
- **帽檐外缘上翘**（剖面 0.214 m 处抬 0.032 m），帽冠收窄并做前后深压痕与两侧收腰，帽带加粗加深对比。
- **身体体量（v5）**：参考图的上身体量主要来自皮夹克，因此不放大机械骨架，而是加一层开放前襟的深色皮夹克——`PUR7_Jacket_Body` 连续包覆躯干两侧与后背（前襟开口约 68°，露出胸格栅/电压表/修补甲），`PUR7_Jacket_Collar` 立领，左右 `PUR7_Jacket_Lapel_*` 前襟压边；上臂/前臂各加一圈 `PUR7_SleeveUpper/Fore_*` 皮袖与 `PUR7_SleeveCuff_*` 袖口。躯干外轮廓半径从 0.182 增至 0.206，上臂外径从 0.070 增至 0.086，前臂从 0.062 增至 0.072，肩部剪影与参考图更接近，同时保留原有紫色装甲与机械细节。

---

## 4. 骨骼（55 根，全部 `rotation_mode='XYZ'`、`roll=0`；v4 手指增加第二指节骨）

```
root
└─ hips
   ├─ spine
   │  └─ chest
   │     ├─ neck
   │     │  └─ head
   │     │     ├─ led_screen
   │     │     └─ antenna ── flag
   │     ├─ hat / socket_back / wire_bundle
   │     ├─ shoulder_L ── upperarm_L ── forearm_L ── hand_L
   │     │     └─ finger_index_L / finger_mid_L / finger_ring_L / finger_pinky_L / thumb_L
   │     ├─ shoulder_R ── upperarm_R ── forearm_R ── hand_R
   │     │     ├─ finger_index_R / finger_mid_R / finger_ring_R / finger_pinky_R / thumb_R
   │     │     └─ socket_pistol
   │     ├─ holster / canteen / belt
   ├─ thigh_L ── shin_L ── foot_L ── toe_L ── spur_L
   └─ thigh_R ── shin_R ── foot_R ── toe_R ── spur_R
```

- 手指骨存在但 fingers 的 A 级姿态控制未做 IK；手部为刚性两节指 + 关节球（每指 `finger_*_01` + `finger_*_02` 两节）。
- `socket_pistol` 挂 `hand_R` 下，左轮刚性跟随手掌；`socket_back` 挂 `chest`，步枪斜挎。
- `eye/aim` 约束未使用；姿态直接写 `rotation_euler`（注意 pose bone 默认 `QUATERNION`，脚本里已统一改 `XYZ`）。

---

## 5. 材质（`MAT_*` 命名，实际保存 26 个）

| 材质 | 用途 | 结构 |
|---|---|---|
| `MAT_PaintPurpleOld` | 主紫漆 | 5 层：漆(褪色) → 底漆 → 金属 → 锈 → 灰 |
| `MAT_PaintPurpleDark` | 侧板/腹甲/掌部 | 同上，色更深、脏更重 |
| `MAT_PaintPatchPurple` | 修补钣金 | 漆同色更新、掉漆少 |
| `MAT_SteelJoint` / `MAT_SteelDark` / `MAT_Chrome` | 关节、铰链、液压杆 | metal_plate PBR + 锈 + 灰 |
| `MAT_Brass` | 螺栓、扣 | 铜色调 |
| `MAT_RustSkin` | 锈件 | rusty_metal_04 |
| `MAT_OilGrime` | 关节油污 | 深色高光 + 噪波 |
| `MAT_LeatherOld/Dark` / `MAT_BootLeather` / `MAT_WorkGlove` | 皮带/靴/手套 | brown_leather 2K + 明度染色 |
| `MAT_HatFelt` / `MAT_FlagCloth` | 帽毡/小旗 | terry_cloth 2K |
| `MAT_Bandana` | 领巾/羽毛 | terry_cloth 染红 |
| `MAT_ChassisBlack` / `MAT_Rubber` / `MAT_TapePink` / `MAT_PlasticBag` / `MAT_StickerPaper` / `MAT_StickerRed` / `MAT_CanLabel` / `MAT_WireRed` / `MAT_WireBlue` / `MAT_DecalPaint` | 内芯、橡胶、胶带、塑料袋、贴纸、电线、丝印 | 纯色 + 噪波 + Bump |
| `MAT_LEDGlass` | 前脸黑玻璃面板 | 低粗糙、Clearcoat |
| `MAT_LED_EyeBlue` | 发光眼条 / 嘴线 / 裂纹亮线 | 深色底 + 蓝色自发光（`#3FB4FF`，强度 4） |
| `MAT_GaugeGlow` | 胸口电压表背光 | 绿色自发光 |

> 染色材质（皮革/毡/布）只取贴图**明度**，色相由 tint 决定，避免深色 tint 与深色贴图相乘后发黑。

---

## 6. 脸部与表情系统（v5 已完成）

- 脸型沿用 v4 参考图造型：`PUR7_FacePanel`（黑玻璃）+ 独立发光 `PUR7_Face_Eyes`（双眼条）+ `PUR7_Face_Mouth`（嘴线）+ 两段裂纹几何。
- **前提确认**：眼条与嘴线是独立发光几何体（`MAT_LED_EyeBlue`），不是材质遮罩，因此可以直接做形变。
- **方案选择**：采用「形态键为主、脚本/自定义属性为辅」，不恢复 v3 图集屏。理由：①参考图就是物理双眼条 + 嘴线，图集屏会把脸型拉回黑屏，偏离参考；②图集屏要重做 15 格贴图与 UV 驱动，改动面更大；③形态键直接复用现有低模发光片，成本最低，且可被任何动画软件/渲染器识别。
- **形态键**：`PUR7_Face_Eyes` 有 `blink / happy / angry / sad / surprise`；`PUR7_Face_Mouth` 有 `smile / frown / open / wide / tight / smirk`。眼睛左右岛方向相反，形态键按岛分别生成，避免一侧眼型反向。
- **预设**：`neutral / blink / happy / angry / sad / surprise / smirk`，由 `set_face.py` 组合形态键；`rig["face_expr"]` 记录当前预设名。
- **动画用法**：`set_face.py -- angry --frame 24` 会为全部形态键写入常量插值关键帧，可在同一段动画里切表情；也可在 Blender 形态键面板直接 K 帧。
- 旧图集代码（`led_atlas.py` / `MAT_LED_Screen` / `PUR7_LED_Screen`）保留为兼容分支：blend 里没有屏幕时自动走形态键。
- 表情预览：`render_character_previews.py` 的 `face("happy")` / `face("cool")` 已改为调用形态键；白模材质脚本也已识别新物体名。

---

## 7. 贴图来源与许可（全部 CC0 1.0，可商用）

目录：`D:\blender_work\textures\<set>\<set>_<map>_2k.jpg`，均 2K，含 albedo / normal / roughness / AO（部分含 metalness）。

| 贴图集 | 分辨率 | 用于 | 来源 / 许可 |
|---|---|---|---|
| `painted_metal_shutter` | 2K | 紫漆明度细节、底漆 | ambientCG · CC0 1.0 |
| `metal_plate` | 2K（+metalness） | 金属关节、枪件、机器人内芯 | ambientCG · CC0 1.0 |
| `rusty_metal_04` | 2K | 锈层 | ambientCG · CC0 1.0 |
| `rusty_corrugated_iron` | 2K | 备用锈件 | ambientCG · CC0 1.0 |
| `dirt` | 2K | 灰尘层 | ambientCG · CC0 1.0 |
| `sand_01` | 2K | 鞋底/地面污 | ambientCG · CC0 1.0 |
| `brown_leather` | 2K | 皮带、枪套、靴、手套 | ambientCG · CC0 1.0 |
| `terry_cloth` | 2K | 帽子毛毡、领巾、小旗 | ambientCG · CC0 1.0 |
| `denim_fabric_05` | 2K | 布片备用 | ambientCG · CC0 1.0 |
| `led_atlas.png` | 1024² | LED 表情图集 | 自制（可随工程分发） |

> `.blend` 不打包外部贴图；随工程交付时需同时拷贝 `textures` 目录。未使用的备用集（`asphalt_04`、`concrete_floor_worn_02`、`fabric_pattern_05`、`wood_planks`、`rusty_metal`）保留在目录中供环境镜头使用。

---

## 8. 关键物体命名速查

统一前缀 `PUR7_`；骨骼 `PUR7_Rig`；临时灯光/相机 `LGT_TMP_*` / `CAM_TMP_*`。

| 部位 | 代表物体 | 绑定骨 |
|---|---|---|
| 头 | `PUR7_HeadCore`、`PUR7_HeadPlate_F1..F4`、`PUR7_HeadEar_*`、`PUR7_HeadAntenna_*` | `head` |
| 脸 | `PUR7_FacePanel`、`PUR7_FaceFrame_*`、`PUR7_Face_Eyes`（形态键）、`PUR7_Face_Mouth`（形态键）、`PUR7_LED_Crack_*` | `head` / `led_screen` |
| 躯干 | `PUR7_TorsoCore`、`PUR7_TorsoPanel_Front/Belly/Side_*/Back`、`PUR7_GrilleCavity`、`PUR7_GrilleSlat_01..06` | `chest` |
| 夹克 | `PUR7_Jacket_Body`、`PUR7_Jacket_Collar`、`PUR7_Jacket_Lapel_L/R` | `chest` |
| 袖子 | `PUR7_SleeveUpper_L/R`、`PUR7_SleeveFore_L/R`、`PUR7_SleeveCuff_L/R` | `upperarm_*` / `forearm_*` |
| 修补 | `PUR7_RepairPatch_Chest`、`PUR7_ChestPatchRivet_1..4` | `chest` |
| 手臂 | `PUR7_ShoulderCap_*`、`PUR7_UpperArm_*_F/B`、`PUR7_ElbowHinge_*`、`PUR7_Forearm_*_F/B`、`PUR7_WristCuff_*` | `shoulder_*` / `upperarm_*` / `forearm_*` |
| 手 | `PUR7_Palm_*`、`PUR7_Finger_*_01/02`、`PUR7_Thumb_*` | `hand_*` / `finger_*` / `thumb_*` |
| 腿 | `PUR7_HipBall_*`、`PUR7_Thigh_*_F/B`、`PUR7_KneeHinge_*`、`PUR7_Shin_*_F/B`、`PUR7_Boot*` | `thigh_*` / `shin_*` / `foot_*` / `toe_*` |
| 靴刺 | `PUR7_Spur_*_Arm/Row/Tip_*` | `spur_*` |
| 帽子 | `PUR7_Hat_Brim`（弹孔）、`PUR7_Hat_Crown`、`PUR7_Hat_CrownTop`、`PUR7_Hat_Band`、`PUR7_Hat_Feather` | `hat` |
| 腰带 | `PUR7_Belt`、`PUR7_Belt_Buckle`、`PUR7_BulletLoop_*`、`PUR7_Holster*` | `belt` / `holster` |
| 背包 | `PUR7_BatteryPack`、`PUR7_BatteryPanel`、`PUR7_PowerCable_A/B`、`PUR7_CablePlug_*`、`PUR7_PlasticBag` | `battery` / `wire_bundle` |
| 武器 | `PUR7_GunGrip/GunFrame/GunCylinder/GunBarrel/...`、`PUR7_RifleReceiver/RifleBarrel/...` | `socket_pistol` / `socket_back` |

---

## 9. 预览渲染

输出目录：`D:\blender_work\renders\`

| 镜头 | 文件 | 机位 | 分辨率 |
|---|---|---|---|
| 正面全身 | `preview_v3_front.png` | (0, -5.30, 1.05) · 50mm | 1920×1080 |
| 3/4 全身 | `preview_v3_3q.png` | (-2.60, -3.60, 1.48) · 42mm | 1920×1080 |
| 背面全身 | `preview_v3_back.png` | (0.70, 4.35, 1.16) · 42mm | 1920×1080 |
| LED + 帽子特写 | `preview_v3_led_hat.png` | (0, -1.12, 1.66) · 85mm | 1080×1350 |
| 持武器动作 | `preview_v3_action.png` | (-2.70, -3.45, 1.50) · 40mm | 1920×1080 |
| 腿部关节近景 | `preview_v3_legs.png` | (-1.18, -2.20, 0.80) · 48mm | 1920×1080 |

渲染设置：Cycles CPU、AgX（Medium High Contrast，曝光 -0.40）、Glare Fog Glow、体积尘仅最终模式开启。
预览脚本会自动切表情：站姿/腿部用 `happy`，持枪动作镜头用 `smirk`；也可单独运行
`blender.exe --background D:\blender_work\assets\character.blend --python scripts\set_face.py -- sad` 后再渲染。

白模验收：`scripts/render_clay.py`（`--build` 生成 `character_clay.blend`；`--shot head|front|3q|side`；快迭代加 `--samples 16 --scale 60`）。输出 `clay_*.png`；v5 当前头/帽/正面验收图为 `clay_head.png`、`clay_front.png`、`clay_3q.png`。

---

## 10. 已知限制

- CPU 渲染（i5-5250U，无 GPU），1080p / 96 spp 单帧约数分钟；EEVEE 无头模式在本机崩溃，故固定 Cycles。
- 帽子、靴子、皮革的贴图以**明度**染色，近距离看织纹方向较统一（无自定义 UV 展开的人工做旧贴图）。
- 手指仅两节刚性结构，不能做精细抓握；左轮为「握持在掌心外」的刚性挂载（`socket_pistol`），未做手指包握。
- 拖地电线是曲线转网格的静态形状，绑定在 `wire_bundle` 单骨上，无法逐段抖动。
- v5 面部为独立发光眼条/嘴线 + 形态键，已接 7 个预设；未加下颌骨，张嘴由嘴线形态键 `open` 表现，不做机械开合。
- 眼条/嘴线是零厚度的发光片，贴脸正负 15° 内最稳；大角度侧看会暴露无厚度，需要时可加薄壳。
- 形态键是线性叠加：左右眼、嘴的键可组合；极端叠加（如 blink+happy 同时 1.0）会互相抵消，脚本只使用预设组合。
- 旧的 15 格图集屏仍保留在 `led_atlas.py` 中，但没有接回 v5 脸；如要恢复会回到 v3 黑屏脸。
