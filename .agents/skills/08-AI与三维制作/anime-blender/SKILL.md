---
name: anime-blender
description: 用配置的便携版 Blender 后台导入静态 GLB、搭建或修改三维场景、调整材质和相机、保存可编辑的 .blend 并渲染 PNG。可从已标定的连续路面镜头跟踪地面特征，反求三维摄像机并导入相机关键帧。适合继续编辑已保存的 Blender 工程、做产品或角色展示和透明静帧。按尺寸搭建参数化零件或导出 STEP 优先用 sculta。单图不会自动变成精细角色模型。
---

# Blender 三维场景与渲染

从项目根目录运行。工程操作使用 `tools.blender` 指向的便携版 Blender 4.5.18 LTS 自带的 Python 和 `bpy`。安装目录须包含 `blender.exe` 和 `portable/`。外部 Python 负责启动，地面跟踪可单独运行。程序缺失时见安装和验证记录，不要擅自换用其他版本。

先确定源文件和版本、要保留的内容及交付格式。只咨询时直接解释。工作区沿用 `paths.projects` 下的 `作品/主题/工作区`，给输出分配未使用的版本目录。后台进程只能读取已保存的工程。用户在图形界面操作时，先确认要接续的磁盘版本，避免覆盖正在编辑的文件。

## 从连续路面镜头恢复相机

已有固定焦距和静态平坦路面时，按[地面相机跟踪](references/地面相机跟踪.md)用带 OpenCV 的 Python 标定首帧与跟踪地面。给定水平机位高度，或至少四个地面标记的已知坐标。先核对逐帧跟踪质量，再把相机轨迹交给方块隧道，或用项目 Blender 另存只含关键帧相机的新工程并复开核验。跟踪丢失或地面不可靠就分段重标，或改手动运镜。参见样本与限制。

## 从 GLB 开始

[启动器](scripts/run.py) 的 `preview` 调用[静态模型预览脚本](scripts/preview.py)。示例中的目标目录必须尚不存在。

```powershell
. ./scripts/tools.ps1
$run = '.agents/skills/08-AI与三维制作/anime-blender/scripts/run.py'
$work = Join-Path $settings.paths.projects 'Sculta/建模示例/工作区'
& $py -I -B -X utf8 $run preview "$work/小猫.glb" "$work/Blender小猫_v002" --yaw 15 --pitch 6 --size 768 --transparent
if ($LASTEXITCODE -ne 0) { throw 'Blender 未完成，查看首条异常和输出目录' }
```

- 适用对象为资源内嵌的静态 GLB。先看原图或参考视角。默认相机在 Blender 的 −Y 侧，Z 向上。`--yaw` 正值朝 +X 转，`--pitch` 正值从上方俯拍，单位为度。默认均为 0。对已有动画、变形器、特殊灯光或指定相机，按下节编写任务脚本。
- 新增正交相机和三盏面光，按原始网格顶点取景，使用 Cycles CPU 渲染。默认 960 像素方图，`--size` 指定边长，`--transparent` 启用透明背景。相机与灯光在 `Preview Studio` 集合中。保留原模型的几何和材质，不自动补贴图。
- 生成同名 `.blend`，重新打开核对网格对象、独立网格、三角面、材质数和尺寸，输出 `preview.png` 和 `check.json`。脚本比较的是导入后和复开后的状态。另对照源模型核验，避免忽略导入阶段的损失。

## 接续工程或定制建模

按需求把可信的任务脚本保存在对应工作区。用 `& $py -I -B -X utf8 $run 任务脚本.py 参数` 启动新的后台进程。参数从 `sys.argv[sys.argv.index("--")+1:]` 读取。启动器使用出厂设置、离线模式并禁用工程自动脚本，仍会执行指定的 Python 文件。不要直接运行素材附带的未知脚本。

- 从零建模时先清空默认场景，确定单位、比例和可单独修改的对象。已有工程用 `bpy.ops.wm.open_mainfile(filepath=str(src.resolve()), load_ui=False, use_scripts=False)` 打开，再取 `bpy.context.scene`。只出图时无需写回工程，要求改工程时另存新路径。检查操作结果包含 `FINISHED`，失败应抛出异常。
- 参考薇尔莉特特写脚本从已有工程换机位渲染。脚本里的部件数和相机坐标只适合该版本。指定三渲二时先做一张同机位样图，对照原画检查脸部阴影、发束、眼睛、轮廓和配色，再决定如何改材质或几何。
- 交付前打开 PNG，查看裁切、朝向、遮挡和材质。透明图另验 Alpha。复开新工程核对对象与外部资源。布光效果以渲染图为准。附工程、预览及验证范围。若图像缺件或贴图失效，查依赖和导入记录。若报输出目录已存在，保留目录并另选版次。

需要参数化几何时可先用 [Sculta](../sculta/SKILL.md) 导出 GLB，再接入上述流程。
