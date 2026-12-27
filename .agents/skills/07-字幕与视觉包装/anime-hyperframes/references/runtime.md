# 本地环境与排障

[执行入口](../SKILL.md)使用[项目环境](../../../01-导演与策划/anime-edit-director/references/tools.md)。脚本仅启动技能目录中的 CLI。依赖见[版本清单](../package.json)与[锁文件](../package-lock.json)。本机已安装，其他机器先核对 Node.js ≥ 22.19、npm、Python、Pillow、FFmpeg 和 FFprobe。安装需联网，按任务授权执行。不要上传素材。

```powershell
$hf = Join-Path $root '07-字幕与视觉包装/anime-hyperframes'
npm.cmd install --prefix $hf --ignore-scripts --no-audit --no-fund
```

由[渲染脚本](../scripts/render_layer.py)为子进程提供媒体工具路径和 `HYPERFRAMES_NO_TELEMETRY=1`。它会读 `doctor --json` 的 `renderReady`，运行结构检查、浏览器检查和单进程 PNG 序列渲染。CLI 缺浏览器时，使用下列命令在子进程下载匹配版本。桌面不需要启动编辑器。

```powershell
& $py -I -B -X utf8 -c "import os,subprocess,sys; subprocess.run(['node',sys.argv[1],'browser','ensure'],env=dict(os.environ,HYPERFRAMES_NO_TELEMETRY='1'),check=True)" "$hf/node_modules/hyperframes/bin/hyperframes.mjs"
```

## 依赖自带的技能

分类后，本机 Codex 扫描不到 `node_modules` 深处的入口。[hyperframes](../skills/hyperframes/SKILL.md)、[hyperframes-cli](../skills/hyperframes-cli/SKILL.md)、[media-use](../skills/media-use/SKILL.md) 保留原技能名和触发描述，执行时读取已安装版本。升级依赖时核对三份入口的名称、描述和原文相对路径。

## 双落点示例

以下合成计划给出两个点，使用 `--cue 1 --effect thread --snap-frame 26`。帧区间为 [12,36)，落点在局部第 14 帧。用于图形时点位名不参与绘制。

```json
{"width":640,"height":360,"fps":24,"duration":2,"cues":[
  {"text":"牵丝","start":0.5,"end":1.5,"parts":[
    {"text":"牵","x":128,"y":187},
    {"text":"丝","start":0.75,"x":503,"y":145}
  ]}
]}
```

## 常见失败

- 缺运行条件时查看 `doctor.log`，核对 Chrome、FFmpeg、FFprobe、磁盘和缓存。语音合成与 Docker 可选。环境不满足时保留现有方案，明确说明缺项。不要把普通淡入说成已完成指定特效。
- `lint.log` 检查结构，`check.log` 核对运行时和布局。检查 `render.log`、帧号、RGBA 和 Alpha。透明背景不能铺底色。个别画面很暗时用黑白两种背景核对。100% 透明的首尾帧可以存在，整段空白或解码摘要不同须停下排查。
- [渲染模板](../assets/overlay.html)使用可定位的 GSAP 暂停时间线。透明度独立于 SVG 几何属性，避免合并属性导致时间线尾部冲突。新效果先在合成测试图上验证。模板、CLI 或浏览器更新后，复核同一帧与同一段的效果。
- 用[预览脚本](../scripts/preview_layer.py)对照锁画底片和同一声音。缺少声音的纯图形预览可用审片的 `--allow-silent`。若只有带烧录歌词的版本，不叠第二遍字。先找无字底片和分轨。
- [整轨合并](../scripts/merge_layer.py)拒绝覆盖和异规格文件。无法复用旧时间轴时回查未取整的计划和原视频帧率。重新合整轨时选未加同一效果的版本。渲染中断后换新版本目录，保留日志，勿把残留文件当成验证结果。
- 用项目 Python 加 `-I -B -X utf8` 分别运行[渲染计划测试](../scripts/test_render_layer.py)、[字轨合并测试](../scripts/test_merge_layer.py)及[原字幕测试](../../anime-lyric-design/scripts/test_titles.py)。浏览器、合成和预览另用上述双落点和真实工程实测。
