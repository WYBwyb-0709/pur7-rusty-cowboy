# Blender 环境记录

> 记录日期：2026-10-31　适用项目：f:\wyb\blender短片

## 安装

- **blender.exe 绝对路径**：`f:\wyb\blender短片\tools\blender\blender.exe`
- **版本**：Blender 5.2.3 LTS（build 2026-10-22，hash e13b728c6880）
- **安装方式**：winget 安装失败（官方源 download.blender.org 返回 403 Forbidden），改用南京大学镜像的 Windows x64 便携 zip，解压到 `tools\blender`。
- 下载源：`https://mirror.nju.edu.cn/blender/blender-release/Blender5.2/blender-5.2.3-windows-x64.zip`
- 便携版未写入系统 PATH，所有脚本请使用上面的绝对路径调用。

## 可用性验证

| 项目 | 命令 | 结果 |
| --- | --- | --- |
| 版本 | `blender.exe --version` | `Blender 5.2.3 LTS` |
| Python / 建模 API | 见下方示例 1 | `BPY_OK 5.2.3 LTS`、`MESH_OK 4` |
| 320x180 渲染 | 见下方示例 2 | 生成 `tmp\blender_smoke_test.png`（36,086 字节，320x180） |

### 渲染后端结论（重要）

- **Cycles CPU：可用**，无头渲染稳定，当前唯一推荐的无头渲染后端。
- **EEVEE：无头不可用**。`--background` 下渲染直接崩溃（退出码 `-1073741819` / 0xC0000005，缺少图形上下文）。需要 GPU/图形界面时请用 GUI 打开 Blender 渲染。
- **Workbench：无头同样崩溃**（0xC0000005），原因同上。
- 因此后续批量/无头出图统一使用 `CYCLES` + `scene.cycles.device = 'CPU'`。

## 无头调用示例

示例 1：检查 Python 与建模 API

```powershell
& "f:\wyb\blender短片\tools\blender\blender.exe" --background --factory-startup --python-expr "import bpy, sys; print('BPY_OK', bpy.app.version_string); bpy.ops.mesh.primitive_uv_sphere_add(); print('MESH_OK', len(bpy.data.objects))"
```

示例 2：无头渲染测试图（Cycles CPU，脚本在 `tmp\blender_smoke.py`）

```powershell
& "f:\wyb\blender短片\tools\blender\blender.exe" --background --factory-startup --python "f:\wyb\blender短片\tmp\blender_smoke.py"
```

脚本核心设置：

```python
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = False
scene.render.resolution_x = 320
scene.render.resolution_y = 180
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = r"f:\wyb\blender短片\tmp\blender_smoke_test.png"
bpy.ops.render.render(write_still=True)
```

通用无头执行模式：

```powershell
& "f:\wyb\blender短片\tools\blender\blender.exe" --background --factory-startup --python <脚本.py>
```

## Blender MCP 插件状态

- Trae 插件 `trae-remote-official/blender` 已存在，配置为 `uvx mcp-for-blender==2.2.4`，通过 socket 连接 `localhost:9876`。
- **Blender 侧 Add-on 未安装**：`tools\blender\5.2\scripts\addons`、`addons_core` 及用户配置目录中均无 `blender_mcp.py`，也没有 `%APPDATA%\Blender Foundation` 配置目录（便携版首次运行尚未生成配置）。
- **`uv` / `uvx` 未安装**，Trae 的 MCP 服务当前无法启动（会报 `spawn uvx ENOENT`）。
- **结论：MCP 当前不可用**，且该 Add-on 依赖 Blender GUI（N 面板启动 socket 服务），**不支持纯 `--background` 连接**。无头工作流请直接用上面的命令行 + Python 脚本。

### 后续启用步骤（需要图形界面）

1. 安装 uv（含 uvx）并确保 Trae 能读取到 PATH。
2. 执行 `uvx mcp-for-blender==2.2.4 install-addon` 安装 Add-on。
3. 打开 Blender GUI，`Edit → Preferences → Add-ons`，搜索并启用 **Interface: MCP for Blender**。
4. 3D 视图按 `N`，在 **MCP for Blender** 面板点击 **Start MCP Server**（端口 9876），保持 Blender 运行。
5. 在 Trae 中启用 blender 插件并连接；使用期间不要关闭 Blender。
6. 仅本机使用，socket 无认证/加密，不要改为对外监听。
