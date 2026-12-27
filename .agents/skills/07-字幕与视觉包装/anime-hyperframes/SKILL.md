---
name: anime-hyperframes
description: 在已锁定的漫剪时间线上用 HyperFrames 制作、复用或局部修改水波跟字、按拍断开的红线、消散光点等透明图层，生成对照短样或合入歌词轨。普通对白、基础字组动画、剪点与变速沿用原技能。
---

# 漫剪透明动效

按用户描述的意象、重音和动作选择一种效果，先比较短样。只给方案时不建工程。基础淡入、缩放、模糊直接用[歌词技能](../anime-lyric-design/SKILL.md)。底片、变速、遮挡和真实切点由[画面效果](../../03-基础剪辑手法/anime-visual-effects/SKILL.md)和[分镜](../../03-基础剪辑手法/anime-storyboard-edit/references/visual-timeline.md)确定。不要让水波、光点或线条遮住眼睛、手势和字幕。没有合适留白就减弱、移位或撤掉。

## 素材适用条件

按锁画版给出效果区间、落点坐标、要保护的主体和起音或动作时刻。逐字效果需有实际字组和时间，纯图形可按动作定位。按效果最大范围查看画面，跨镜时两侧都要有空间。

| 动效 | 适合的输入 | 何时调整或停用 |
| --- | --- | --- |
| 水波跟字 | 起音能分开，字组周围有扩散空间，波纹最宽时仍能读字 | 快唱使多圈盖在一起时只突出重音或缩小半径，仍抢字就取消 |
| 红线牵引与断开 | 两个能分清的端点，中间有可走线的空间，断点对应一次分离或重音，后面能看到回弹 | 内置模板用固定端点。随手腕移动需各自的可靠轨迹，见牵绊实例。只有一个点、遮挡后无法定位或线要穿脸时不用固定线硬接 |
| 光点消散 | 起点有清楚的动作或字头，向上有留白，光点与底画亮度可区分 | 换景后漂到眼睛、手势或硬字上时移位或缩短寿命。背景已有密集高光、光点难辨时撤掉 |

本地模板中水波、光点每次脉冲在句尾截短后仍需至少 3 帧。断线需要恰好两个不同坐标，区间为 `[F,E)` 时断开帧在 `F+1` 至 `E−2` 之间。实际可读性仍须正常速度复看。

## 从当前版本开始

1. 读[本机入口](../../01-导演与策划/anime-edit-director/references/tools.md)设置 `$py`、`$root`、`$wf`，核对旧版和锁画后帧数。只修改指定图层。普通工作流不需要 Node。首次安装、缺依赖或换电脑见[环境与排障](references/runtime.md)。
2. 使用现有歌词 JSON 的 `width/height/fps/duration/cues`。每句有 `text/start/end` 和像素中心 `x/y`，分字时由 `parts` 给出字组文本、中心和可选 `start`。时间用成片秒，帧号从零起，区间取 `[round(start*fps), round(end*fps))`。只支持整数帧率的锁画计划，分数帧率不可擅自改为近似整数。
3. 无歌词的图形用独立计划，复用同样的时间和像素坐标。用简短的点位名作 `text`，不写入 SRT。模板只画图形，文字和字体仍由原字轨提供。双落点的例子见[示例](references/runtime.md#双落点示例)。
4. 把这次的参数和输出放在作品 `工作区/HyperFrames/效果/新版本/`，每次用新目录。设置 `$plan`、`$out` 和从 1 开始的句序号 `$cue`。用 `$bin` 指向核实过的 FFmpeg 和 FFprobe 目录。每一步先看退出码和核验结果，失败时保留日志和上一版。

```powershell
$hf = Join-Path $root '07-字幕与视觉包装/anime-hyperframes'
$render = Join-Path $hf 'scripts/render_layer.py'
& $py -I -B -X utf8 $render $plan $out --cue $cue --effect ripple --bin-dir $bin
```

| 用户想要 | 渲染参数与取舍 |
| --- | --- |
| 水波跟字 | `--effect ripple` 按每个字组起音扩散。按字距决定 `--radius` 像素和 `--life` 帧数，每个脉冲至少留 3 帧，句尾自动截短。 |
| 红线绷断 | `--effect thread --snap-frame 1585` 仅作示意。取两个不同的坐标作端点，线从句首开始牵引，断开点用成片帧号，须在句内留出回弹时间。提前两帧就用上次断点减 2。 |
| 光点消散 | `--effect lights --seed 2026` 随字组起音向上散开，保留种子才能复现分布。 |
| 只调局部 | `--color '#ffdfae'`、`--strength 0.45`、`--dx 12 --dy -8` 控制颜色、强度、整体像素偏移。强度范围为 0.001 至 1，初始 0.9。 |

复用时先核对版本和模板，以下命令沿用上一版的句序号、坐标和其他参数。若上次强度为 0.9，新值 0.45。计划摘要改变时从原计划重新选句，不能把已合入同一个效果的字轨再当原轨。

```powershell
& $py -I -B -X utf8 $render $plan $newOut --reuse "$out/settings.json" --strength 0.45 --bin-dir $bin
```

## 看样和交付

- 成功时 `settings.json` 留下输入摘要、选句、参数与版本，`index.html` 和本地 GSAP 可重跑，`frames/` 保留透明 PNG，`effect.mov` 是区间内的无声 QTRLE/ARGB，`verification.json` 记录起止帧、逐帧最大 Alpha、解码像素摘要与耗时。检查 `check.log` 中的警告。图层无声符合预期。
- `$base` 用从零起的锁画底片，`$lyrics` 用同规格整条原透明歌词轨，`$mix` 用从零起的总混。已有底片声音时省略 `--mix`，纯图形省略 `--lyrics`。预览左右各缩至一半，左原版、右效果版，前后各留最多一秒。只显示指定轨，最终还要核对对白和片名。只要样片时停在这里。

```powershell
& $py -I -B -X utf8 "$hf/scripts/preview_layer.py" $base $out --lyrics $lyrics --mix $mix --bin-dir $bin
& $py -I -B -X utf8 $wf review "$out/compare.mp4"
```

- 要合入字轨时，从 `verification.json` 读取成片入点。默认将动效置于原字下。输入应为单路无声、零起恒帧率 QTRLE/ARGB。区间外逐帧检查 RGBA。仅当已有包含完整新字形的替换层且要求替换时才用 `--mode replace`，不要用纯装饰层替换歌词。

```powershell
$m = Get-Content -LiteralPath "$out/verification.json" -Raw -Encoding utf8 | ConvertFrom-Json
& $py -I -B -X utf8 "$hf/scripts/merge_layer.py" $lyrics "$out/effect.mov" "$out/lyrics.mov" --start-frame $m.start --bin-dir $bin
```

- 完整交付用新 `lyrics.mov` 对齐零秒，按本片已有合成方式带回对白、片名、混音。独立图形在分镜图层用 `start=0`、`end=frames/fps`、`at=入点帧/fps`，保留原画轨和音轨。切勿把局部特效当整片字轨。
- 按[审片](../../09-精修与质量控制/anime-edit-review/SKILL.md)检查合成片总帧数、区间边界、明暗底边缘、手机尺寸、声音及落点。对照无效果版本，检查主体和字形，按实际依赖登记 `titles` 或 `edit` 及 `review`。试验版单独登记，保留原版。见本地试点和接入方案。
