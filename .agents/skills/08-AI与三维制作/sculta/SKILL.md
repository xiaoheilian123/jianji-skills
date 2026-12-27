---
name: sculta
description: 使用本地 Sculta 从文字、尺寸或参考图手工拆解并搭建可编辑的几何模型。适合三维道具、简化卡通摆件、建筑构件、零件、倒角与开孔，生成 GLB、STL、OBJ、STEP、3MF、PNG 视图和 SVG 三视图。只做图片写实重建、人物绑定或视频合成时不触发。
---

# Sculta 三维几何建模

在本项目内用 [Sculta](https://github.com/wrong-nebula/sculta) 的官方 `sculta-3d@0.4.6` WASM 命令行。需 Node.js 18 或更高版本。公开仓库不附带此第三方程序。仅需要三维建模时按下方命令在项目目录内单独安装，首次下载需联网。

## 接到需求时

- 只问能力或可行性时先解释。要建模时，明确主体、用途和需要的格式。未指定格式的展示模型可交付可编辑的 `.sculta`、可旋转查看的 `.glb` 和一张四视图。
- 有参考图时，先看图，按主体轮廓、比例、对称轴、前后遮挡和主色拆成部件，再写几何脚本。PNG、JPG 不能直接传给 `eval` 建模。只给单视图时说明背面和深度的假设。可做简化造型，不承诺恢复人脸、毛发或原图纹理。不要自行下载图生模型或上传图片。
- 漫剪道具按画面中实际占比确定细节。先做轮廓和主色，再处理高光、刻度和小装饰。表针等可能单独调整的部件分别命名。仅有静态模型时不声称已生成动画。
- 沿用任务目录。已有剪辑项目的产物放在对应的 `项目/作品/主题/工作区` 下，按版次另存。不要把成品放进技能目录。涉及装配、打印或尺寸精度时先核对实际单位和必要尺寸，示意图不可当作精确尺寸依据。

## 写模型

从项目根目录运行 PowerShell。其他工作目录下把 `$skill` 指向本文件所在目录。

```powershell
$skill = (Resolve-Path -LiteralPath '.agents/skills/08-AI与三维制作/sculta').ProviderPath
$cli = Join-Path $skill 'node_modules/sculta-3d/bin/sculta.mjs'
if (-not (Test-Path -LiteralPath $cli -PathType Leaf)) {
    npm install --prefix $skill --no-save --package-lock=false --ignore-scripts sculta-3d@0.4.6
    if ($LASTEXITCODE) { throw 'Sculta 安装失败。' }
}
node $cli --version
node $cli spec
```

- 用 UTF-8 无 BOM 保存脚本。Z 轴向上，基础体默认居中，旋转用度。先用 `units("mm")` 声明毫米，默认单位为米。GLB 输出自动换算到米、Y 轴向上，STL 和 OBJ 保留模型单位数值。
- 以标量控制尺寸。用 `box`、`cyl`、`sphere`、`extrude2d`、`revolve` 等搭形，沿管道做 `cut`、`add`、`bevel`、`move` 和 `mat`。临时切削体用下划线开头，最终部件单独命名。装配体保留独立部件，不要为了导出强行合并。
- 例如下面是带一个贯穿孔的圆角小挂片。可参考[怀表脚本](assets/pocket-watch.sculta)学习多部件、刻度阵列与指针角度。复杂操作按需运行 `node $cli spec --topic curves`，可换为 `scene`、`uv`、`remesh` 或 `deform`。

```text
units("mm")
width = 36
_hole = cyl(2,6,at=(-13,0,0))
tag = box(width,18,3) | bevel(vertical,2,3) | cut(_hole)
  | mat("brass",color=(0.92,0.65,0.28),metallic=0.7,roughness=0.28)
```

## 验证与交付

以下命令假定 `$src` 已指向本次脚本，`$out` 是尚不存在的新输出目录。CLI 会覆盖同名文件。多部件用 `--scene`，否则只导出最后修改的部件。按请求选用输出选项。

```powershell
$null = New-Item -ItemType Directory -Path $out -ErrorAction Stop
$glb = Join-Path $out 'model.glb'
$png = Join-Path $out 'preview.png'
$result = node $cli eval --strict --scene --json --out $glb --render $png --view quad --size 1024 $src
if ($LASTEXITCODE -ne 0) { throw "Sculta 执行失败 $result" }
$report = $result | ConvertFrom-Json -ErrorAction Stop
if (-not $report.ok) { throw "模型检查失败 $result" }
$report.parts
```

- 检查实际部件名、包围盒、体积、孔与预期的连通性。实体应有正体积、`watertight=true`、`non_manifold_edges=0`、`boundary_edges=0`。严格检查失败就定位几何问题，不要关闭检查。装配用途再用 `node $cli lint --json $src` 复核接触与穿插。单件闭合不代表整个装配可直接打印。
- 打开 PNG 检查主体、颜色、缺件和遮挡。单视角可选 `front`、`back`、`left`、`right`、`top`、`iso`。需要三视图时加 `--draw` 和 SVG 路径。一个命令只用一个 `--out`，需要多种模型格式时分别运行。检查实际输出可读且非空，附源文件、模型与预览链接，注明推测的尺寸或背面。
- 本包的 CLI 输入是脚本或标准输入。网格导入另需通过包内 JS API 的 `session.insertAsset` 注册数据。`.blend` 导出另需可用的本机 Blender。不要把预览 PNG 当作已抠好的透明图层。

