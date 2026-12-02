# 人形机器人建模交接笔记（锈仔 P-UR7）

环境：Blender 5.2.3 LTS 无头模式；`D:\blender_work\tools\blender\blender.exe --background --factory-startup --python <脚本>`，cwd 建议 `f:\wyb\blender短片`。
主脚本：`scripts\build_character.py`（每次执行重建整个 `D:\blender_work\assets\character.blend`）。

---

## 1. 比例规范（当前 v3 实测值）

单位米，原点在脚底中心，**-Y 为正面**，+Z 向上。

| 段 | 数值 | 说明 |
|---|---|---|
| 头高（含壳） | 0.244 | HEAD_BOT 1.478 → HEAD_TOP 1.722 |
| 身体总高 | 1.722 | 不含帽；7.06 头身 |
| 含帽总高 | 约 1.89 | 帽顶 1.891（宽檐帽会略降） |
| 颈 | 1.424 → 1.478（0.054） | `PUR7_Neck` 中心 1.452 |
| 躯干 | 肩 1.415 / 胸中心 1.255 / 胯 0.925 | 躯干高约 0.49 |
| 大腿 | 0.925 → 0.487（0.438） | 膝 0.487 |
| 小腿 | 0.487 → 0.098（0.389） | 踝 0.098 |
| 肩宽 | 0.41（肩球中心 ±0.205） | 含肩盖外缘约 0.46 |
| 上臂 | 1.415 → 1.108（0.307） | 肘 1.108 |
| 前臂 | 1.108 → 0.838（0.270） | 腕 0.838 |
| 手 | 0.838 → 约 0.70 | 指尖到大腿中段 |
| 腿宽（大腿壳外径） | 0.20 | 上粗下细，膝端 0.156 |
| 小腿壳 | 膝端 0.144 → 踝端 0.10，后腓肠鼓起 | |

**做正常人体比例的对齐技巧**
1. 先定 `总高 = 7.2 × 头高`，头高 ≈ 0.245 m → 1.75 m 左右；头顶 = 总高，下巴 = 头顶 - 头高。
2. 用「二分法」从头顶往下排：下巴 / 乳头线≈0.75×总高 / 脐≈0.62 / 胯≈0.53 / 膝≈0.285 / 踝≈0.06。
3. 肩点放在「下巴往下 0.6 个头高」，肩宽 ≈ 2 个头宽（头宽 ≈ 0.78 头高）。
4. 肘落在腰线（≈0.63×总高），腕落在胯下一点（≈0.49×总高）；指尖 ≈ 大腿中段。
5. 侧面看，耳、肩峰、大转子、膝、外踝大致在一条垂线，避免驼背。
6. 摆好骨架后**先渲一张正交侧视**，用剪影检查：肩宽 / 胯宽 ≈ 1.5，腿长 ≈ 0.5 总高。

---

## 2. 常用 bpy / bmesh 套路（可直接复制）

### 基本体
```python
# 立方体（bmesh，便于后续倒角与自定义缩放）
bm = bmesh.new()
bmesh.ops.create_cube(bm, size=1.0)
for v in bm.verts:
    v.co.x *= sx; v.co.y *= sy; v.co.z *= sz
me = bpy.data.meshes.new("N"); bm.to_mesh(me); bm.free()
ob = bpy.data.objects.new("N", me); bpy.context.collection.objects.link(ob)

# 圆柱/圆台
bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False,
                      segments=24, radius1=r, radius2=r2, depth=h)

# 两点之间放圆柱（肢体骨架最常用）
d = Vector(p1) - Vector(p0)
rot = d.to_track_quat("Z", "Y").to_euler()
cyl(name, r, d.length, (Vector(p0)+Vector(p1))/2, mat, coll, rot=rot)
```

### 倒角
```python
# 修改器（推荐，harden_normals 让硬边干净）
mb = ob.modifiers.new("Bev", "BEVEL")
mb.width = 0.004; mb.segments = 2
mb.limit_method = "ANGLE"; mb.angle_limit = math.radians(40)
mb.harden_normals = True
bpy.ops.object.modifier_apply(modifier=mb.name)   # 需 ob 为激活对象

# bmesh 倒角（无修改器，适合批处理）
bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.004, segments=2,
                affect="EDGES", profile=0.5, clamp_overlap=True)
```

### 薄板厚度（Solidify）+ 顺序
```python
md = ob.modifiers.new("Solid", "SOLIDIFY")
md.thickness = 0.008      # 米
md.offset = -1            # 向内侧长肉，保持外轮廓
```
顺序：Solidify → Bevel（先给厚度再倒角，倒角才不会塌）。

### 布尔开孔
```python
cut = box("CUT", (w, d, h), loc, None, coll_cut)      # 切割体单独集合
bo = ob.modifiers.new("Bool", "BOOLEAN")
bo.operation = "DIFFERENCE"; bo.object = cut
bo.solver = "EXACT"
bpy.context.view_layer.objects.active = ob
bpy.ops.object.modifier_apply(modifier=bo.name)
cut.hide_render = True     # 切割体不参与渲染
```

### 阵列
```python
ar = ob.modifiers.new("Arr", "ARRAY")
ar.count = 6
ar.use_relative_offset = True
ar.relative_offset_displace = (0, 0, 0.02)
```

### 曲线转网格（电线）
```python
cu = bpy.data.curves.new("Wire", "CURVE"); cu.dimensions = "3D"
sp = cu.splines.new("NURBS"); sp.points.add(len(pts) - 1)
for i, p in enumerate(pts): sp.points[i].co = (*p, 1)
sp.use_endpoint_u = True
cu.bevel_depth = 0.007; cu.bevel_resolution = 3
ob = bpy.data.objects.new("Wire", cu); coll.objects.link(ob)
bpy.context.view_layer.objects.active = ob
bpy.ops.object.convert(target="MESH")
```

### 镜像与对称
```python
# 方案 A：修改器
mi = ob.modifiers.new("Mirror", "MIRROR")
mi.use_axis[0] = True
# 方案 B（本项目用法）：循环 side/sx 手工生成两侧，命名 _L/_R，避免镜像后法线问题
for side, sx in (("L", 1.0), ("R", -1.0)):
    ...  # 所有 x 乘以 sx
```

### 父子绑定 / Bone Parent（机械刚性绑定）
```python
mw = ob.matrix_world.copy()
ob.parent = arm
ob.parent_type = "BONE"
ob.parent_bone = bone_name
ob.matrix_parent_inverse = Matrix.Identity(4)
ob.matrix_world = mw          # 先存后写回，保留世界位置
```

### 约束
```python
c = pb.constraints.new("COPY_ROTATION")
c.target = arm; c.subtarget = "head"
c = pb.constraints.new("IK"); c.target = empty_obj; c.chain_count = 2
```

### 材质节点（贴图 / noise / pointiness / bump）
```python
nt = mat.node_tree; L = nt.links
tc = nt.nodes.new("ShaderNodeTexCoord")          # Object 坐标：模型跟随不变形
L.new(tc.outputs["Object"], img.inputs["Vector"])
nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 5.5
geo = nt.nodes.new("ShaderNodeNewGeometry")      # Pointiness 取边角
ramp = nt.nodes.new("ShaderNodeValToRGB")
L.new(geo.outputs["Pointiness"], ramp.inputs["Fac"])
bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.3
L.new(nz.outputs["Fac"], bump.inputs["Height"])
L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
out = nt.nodes.new("ShaderNodeOutputMaterial")   # 千万别忘！漏了就是纯黑
L.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
```

### UV 展开
```python
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.02)
bpy.ops.object.mode_set(mode="OBJECT")
```

### 集合与命名
- 集合：`COL_RIG / COL_BODY / COL_LED / COL_WEAPONS / COL_PROPS / COL_LIGHT_TEMP / COL_CUTTER_TMP`
- 物体统一前缀 `PUR7_`，后缀 `_L/_R`；骨骼 `PUR7_Rig`；材质 `MAT_*`；临时 `TMP_*` / `CUT_*`。

---

## 3. 踩过的坑（都是真事）

1. **材质纯黑**：两处叠 bug——① `MixRGB` 用 `COLOR` 模式时，明度来自 tint 而不是贴图，深 tint × 深贴图 ≈ 黑；正确做法是 `RGBToBW` 取贴图明度、线性缩放后再乘 tint。② `node_tree.nodes.clear()` 之后忘记建 `ShaderNodeOutputMaterial`，BSDF 没接到输出 → 纯黑。**每次清空节点树后先建输出节点**。
2. **贴图打包与路径**：`.blend` 不打包外部贴图（显式禁止），贴图留在 `D:\blender_work\textures\`，`docs\character_manifest.md` 记来源与许可；搬家后要同步改脚本里的路径常量。
3. **无头模式 EEVEE/Workbench 崩溃**：本机只能 `CYCLES` + `CPU`（无 GPU）。`scene.cycles.device = "CPU"`。
4. **渲染临时目录**：必须显式 `bpy.context.preferences.filepaths.temporary_directory = r"D:\blender_work\cache"`；否则 C 盘（0.1 GB）会被写爆。
5. **保存时磁盘写满**：报 `RuntimeError: Error: No error` 或 `No space left on device`，不是脚本问题。保存前先查盘（本项目 F 盘只留成片，所有输出写 D）。
6. **Blender 5.x shader 输入名**：`ShaderNodeMixRGB` 的 `Fac` 是别名（实际 socket 叫 Factor）；pose bone 默认 `rotation_mode='QUATERNION'`，直接写 `rotation_euler` 无效，先 `rotation_mode="XYZ"`。
7. **无头合成器 API**：`scene.node_tree` 不存在，用 `bpy.data.node_groups.new(name, "CompositorNodeTree")` + `scene.compositing_node_group`；`CompositorNodeComposite` 不存在，用 `NodeGroupOutput`。
8. **渲染偶发写盘锁**：`OpenImageIO write failed: Could not open file`。规避：**一个镜头一个独立 Blender 进程**，并让命令跑在沙箱外；失败最多重试两次。
9. **任务被 30 秒 hook 超时打断**：不要一次排几十个工具调用；按「改脚本 → 重建存盘 → 单镜头渲染 → 看回报」小步走。
10. **布尔开孔过大**：切割体几乎等于面板尺寸时，面板会被切穿露出内部，渲染成"开膛"。开孔宽高控制到面板的 55–65%，内部再放暗腔与机械件。

---

## 4. 做一个人形角色最省事的构建顺序

1. **定骨架数值**：写死头高/总高/各关节 Z 与 X 偏移（一张常量表，后面全部引用）。
2. **先做体块**：头盒、躯干盒、骨盆盒、四肢用「内芯圆柱 + 两块弧面护套」各一段，不做细节。
3. **渲正交三视图**（正面/侧面/背面，1080p 灰底），只改比例，直到剪影能读。
4. **加结构**：关节（铰链/轴承/端盖/油污环）→ 护甲板与分缝 → 螺栓铆钉 → 检修盖与通风槽。
5. **加身份件**：帽、腰带枪套、背包电线、武器；武器先做 socket 定位再建模型。
6. **绑定**：建骨架 → 每个物体 Bone Parent（存 `matrix_world` 再写回）→ 渲一段动作验证不脱节。
7. **白模验收**：统一中灰哑光，只留形体；审过再上材质。
8. **材质**：先做无贴图的纯色分层（漆/底漆/金属/锈/灰），确认分层遮罩位置对了，最后才接 2K PBR 贴图。
9. 每步 `save_as_mainfile` 存盘；材质版与白模版存成两个文件，不覆盖。
