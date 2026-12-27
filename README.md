# Jianji Skills

Jianji Skills 为本地 AI Agent 提供剪辑技能和脚本，适合动漫混剪、剧情短片和音乐卡点。项目采用 [MIT 许可证](LICENSE) 开源。给 Agent 视频、字幕或音乐，它可以帮你找镜头、排分镜、做转场、混音，再用本机工具导出 MP4。

**直接用自己的素材就能剪。** 基础剪辑无需帧库、数据库或额外的服务账号。当前支持 Windows x64 和 PowerShell 7 x64。

**23 个剪辑技能 · 101 项独立手法 · 28 种衔接 · 22 套完整剪法 · 3 套开场模板**

## 一句话安装

把下面第一行替换成本仓库的 GitHub 链接，整段发给能读写本地文件、运行命令的 Agent。

```text
<本仓库的 GitHub 链接>
请帮我安装 Jianji Skills。先读仓库里的 INSTALL.md，根据当前工作区选择安装位置，不要全局安装。装完用自带示例试剪，告诉我技能入口、预览文件位置和检查结果。
```

Agent 会按[安装指南](INSTALL.md)准备环境。首次下载依赖通常需要联网，安装缺少的系统工具前会先征求同意。试剪使用自动生成的画面和测试音，无需提供私人素材。

**怎么知道装好了？** 看到“基础试剪通过”后，打开 Agent 返回的 `preview.mp4`。视频长 4 秒，蓝色画面在第 2 秒左右从右向左换成红色。硬件解码的核验情况见[检查结果说明](INSTALL.md#核对结果)。

接着把自己的两段视频交给 Agent，试试这句话。

> 用这两段视频剪一个 15 秒的竖屏短片。让第一镜的回头动作接上第二镜，保留现场声音。先给我看镜头方案。

[手动安装](#安装) · [让助手剪片](#让助手剪片) · [4 秒实操](#命令行剪出第一段视频) · [怎么选剪法](#剪辑手法怎么选) · [配置](#配置) · [技能目录](#剪辑流程与-skills) · [常见问题](#常见问题) · [参与改进](#参与改进)

## 安装

按使用场景选一种安装方式。Agent 已经装好时，可直接跳到[让助手剪片](#让助手剪片)。

| 使用场景 | 安装方式 | 和 Agent 对话时打开 | 运行下文命令时所在的工具目录 |
| --- | --- | --- | --- |
| 在现有项目里剪片 | 按[接入项目](INSTALL.md#接入项目)安装 | 原项目根目录 | 原项目下的 `.jianji/` |
| 独立使用，或只用命令行 | 按下方步骤安装 | 下载的仓库根目录 | 下载的仓库根目录 |

**在已有 Git 项目里保护素材。** 安装器只为 `.jianji/` 设置忽略规则。默认的 `项目/` 和 `素材/` 在原项目根目录下，工程、成片和素材可能被 Git 收录。可以[把输出和素材目录设到仓库外](#配置)，也可以在确认两个目录都只存本机文件后，把以下两行加入原项目根目录的 `.gitignore`。

```gitignore
/项目/
/素材/
```

原片和音乐也可以留在仓库外。提交前用 `git status --short` 核对文件列表，已被跟踪的文件不会因新增忽略规则而自动移除。

### 手动独立安装

1. 克隆或下载完整仓库，保留隐藏目录 `.agents/`。
2. 在同时含有 `README.md`、`scripts/` 和 `uv.lock` 的根目录打开 PowerShell 7 x64。
3. 按本机情况选择一条命令。

```powershell
# 已经有 uv、ffmpeg 和 ffprobe
& ./scripts/install.ps1
```

```powershell
# 缺少工具，且同意使用 WinGet 安装时
& ./scripts/install.ps1 -InstallTools
```

安装程序用 uv 准备 Python 3.12 和独立的 `.venv`，按 [uv.lock](uv.lock) 安装 Pillow、NumPy、SciPy。环境检查后会自动试剪。请等到脚本正常结束，查看“基础试剪通过”及预览路径。个别硬件解码方式不可用时会标为未验证，详情见[验证说明](INSTALL.md#核对结果)。

- 手动安装可参考 [uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/) 和 [FFmpeg 下载入口](https://ffmpeg.org/download.html)。将 `ffmpeg.exe` 和 `ffprobe.exe` 一起放进 PATH 或项目的 `.runtime/ffmpeg/bin/`。建议选带 libx264、AAC 和 qtrle 的构建。
- 已安装后随时可用 `& ./scripts/check.ps1` 重新检查。需要自动跟踪、抠像等功能再运行 `& ./scripts/install.ps1 -Vision`。抠像模型单独准备。
- 只运行脚本无需 AI 助手。如果使用助手，请选择能读写本地项目并执行命令的客户端。

## 让助手剪片

**接入已有项目后**，在原项目根目录对 Agent 说「用 jianji」，再附上任务和素材路径。如果客户端没有自动识别，请它先读安装器报告的 `jianji/SKILL.md`，默认位置是 `.agents/skills/jianji/SKILL.md`。

**独立使用时**，在 Agent 中打开仓库根目录，可以把这句话放在需求前面。

> 先读 README.md 和 AGENTS.md，再按任务打开对应的 SKILL.md。只使用我指定的素材，不上传、不发布。需要生成文件时请在本机实际运行，并告诉我输出位置和未验证的部分。

| 想做什么 | 可直接改写的需求 | 会拿到什么 |
| --- | --- | --- |
| 先找镜头 | 在我给的三集视频和字幕里找“明天见”。我要说完后回头的近景，先别裁。 | 文件、时间码、动作和核实范围 |
| 先看方案 | 用这两段视频和我给的音乐设计 20 秒竖屏。第一句副歌落在回眸上，先给我看镜头方案。 | 每镜源区间、重拍、转场和素材缺口 |
| 直接剪 | 用这批素材直接剪 15 秒横屏。保留第一句对白，第二镜沿视线转到窗外，结尾停在空座位。 | 按环境实际能力生成视频、工程记录和检查结果 |
| 局部修改 | 只把成片 12 到 16 秒的音乐压低，保留对白、画面和字幕，另存新版。 | 指定范围的改版，旧版保留 |

新剪和大幅重剪默认先确认方案。说“直接剪”可跳过等待。工程默认在 `项目/作品/主题/`，明确要求归档的片段在 `素材/`。用户提供的原片可以留在原位置。

## 命令行剪出第一段视频

用同一段视频的两个区间做一次向左擦入，导出 4 秒、1280×720、30 fps 的预览。**直接运行会使用安装时生成的测试视频。** 想换成自己的素材，只需在第一行的引号里填入视频路径，建议选择至少 6 秒、带声音的片段。

在[工具目录](#安装)打开 PowerShell 7，在同一窗口依次执行两段命令。脚本会把视频的绝对路径写入任务目录里的分镜副本，保留仓库中的[示例分镜](examples/first-cut.json)。

```powershell
$source = ''
. ./scripts/tools.ps1 -TaskId ('first-cut-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))

if (-not $source) {
    $demo = Get-ChildItem -LiteralPath $settings.paths.temp -Directory -Filter 'install-check-*' |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $demo) { throw '找不到安装试剪目录，请在第一行填入视频路径' }
    $source = Join-Path $demo.FullName 'input.mp4'
}
$source = (Resolve-Path -LiteralPath $source -ErrorAction Stop).Path
$plan = Join-Path $taskTemp 'first-cut.json'
$preview = Join-Path $taskTemp 'preview.mp4'
$edit = Get-Content -LiteralPath './examples/first-cut.json' -Raw -Encoding utf8 | ConvertFrom-Json
foreach ($clip in $edit.clips) { $clip.source = $source }
$edit | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $plan -Encoding utf8NoBOM

& $py -I -B -X utf8 $wf shots probe $source
& $py -I -B -X utf8 $wf edit $plan --check --clip-frames
```

确认预检结果包含 `frames = 120` 和 `clip_frames = [[0,66],[54,120]]`，再导出并检查成片。

```powershell
& $py -I -B -X utf8 $wf edit $plan $preview
if ($LASTEXITCODE) { throw '导出失败，请检查上方报错' }
& $py -I -B -X utf8 $wf review $preview --duration 4 --fps 30 --size 1280x720
$preview
```

最后一行显示预览路径。打开视频，重点看 **1.8 秒到 2.2 秒**，第二镜应从画面右侧进入，向左铺满。

| 成片时间 | 原片区间 | 画面变化 |
| --- | --- | --- |
| 0.0–1.8 秒 | 第一镜 0.0–1.8 秒 | 只见第一镜 |
| 1.8–2.2 秒 | 第一镜 1.8–2.2 秒，第二镜 3.0–3.4 秒 | 两镜重叠 12 帧，边界向左移动 |
| 2.2–4.0 秒 | 第二镜 3.4–5.2 秒 | 第二镜占满画面 |

两镜各长 2.2 秒，扣掉 0.4 秒重叠，正好 4 秒。想比较方向，可以在 `$plan` 指向的副本里将 `wipe_left` 改成 `wipe_right`，给 `$preview` 换个新文件名再导出。省略 `audio` 会保留原声，也可以提供覆盖成片时长的总混文件。更多字段见[分镜说明](.agents/skills/03-基础剪辑手法/anime-storyboard-edit/SKILL.md#可重复的顺切预览)。

`review` 会尝试完整软件和硬件解码。请核对退出码、`ok` 和 `decode_check.ok`。缺少硬件支持时可能已有可播放的 MP4，但相应解码结果仍待验证。技术预览与作品的[正式审片流程](.agents/skills/01-导演与策划/anime-edit-director/references/创意验收.md)分开记录。

## 剪辑手法怎么选

先找出这一拍最值得看的东西。是一个眼神、一件物品，还是整群人同时发力？再决定上一镜怎样退出，下一镜怎样接住。

| 素材里有什么 | 可以试的剪法 | 剪的时候看哪里 |
| --- | --- | --- |
| 两个人都有转头近景 | [回眸接力](.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/回眸接力.md) | 在第一人转到一半时交给第二人。眼睛高度接近、转头方向一致，动作更连贯。 |
| 手里有车票、戒指或照片 | [信物接单侧回忆](.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/信物接单侧回忆.md) | 保留拿着物件的人，只让另一侧进入过去。物件出现后留一点辨认时间。 |
| 副歌里人物多、鼓点密 | [四拍分组强化](.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/四拍分组强化.md) | 每组首拍强调换人，后面三拍跟动作走，下一组首拍再改变构图。 |
| 多张正脸照片 | [中心套图快闪](.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/中心套图快闪.md) | 先固定眼位和画心，让新图从中心接管。最后一张多停半拍，让人看清。 |
| 两个人在不同地点做同一动作 | [双屏转四格](.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/双屏转四格.md) | 先建立左右呼应，重拍时只打开新增区域，别让四个窗口同时抢焦点。 |
| 一段录像要接一组旧照片 | [手账式动态相册](.agents/skills/04-独立剪辑手法/anime-edit-style/references/手账式动态相册.md) | 把刚才的整幕缩成第一页照片，下一张照片沿着同一移动方向进入。 |
| 一组风景要接两次音乐高潮 | [双高潮风景群像](.agents/skills/04-独立剪辑手法/anime-edit-style/references/双高潮风景群像MAD.md) | 第一轮留下颜色或轮廓，第二轮换人物、保留相同视觉线索。 |

**把三种手法串成一段**　例如一段 12 秒的告别。0–3 秒跟随人物低头，手里的车票进入画面。3–7 秒用单侧回忆在右边打开站台，左侧保留拿票的手。7–10 秒用两个人的回眸接力，眼睛落在相近位置。最后两秒落回手里的车票，让环境声先于画面结束。缺少可分离的前景时，可以用稳定的分屏保留车票。

[101 项独立手法](.agents/skills/04-独立剪辑手法/anime-edit-style/index.md#按画面目的选手法) · [28 种衔接](.agents/skills/04-独立剪辑手法/anime-edit-style/index.md#把两段接起来) · [22 套完整剪法](.agents/skills/04-独立剪辑手法/anime-edit-style/index.md#从完整段落里拆) · [3 套开场模板](.agents/skills/05-组合剪法与模板/anime-intro-design/index.md)

手法条目提供选材条件、镜头编排和观察重点。能直接执行的脚本与参数在对应技能内。不要把手法名称直接填进 `transition_out.type`。这个字段支持 `wipe_left`、`wipe_right`、`dissolve`、`fade_black` 和 `fade_white`。其他效果可组合图层、遮罩、运镜和时间线实现。

## 配置

只剪这次给出的文件，可以跳过配置。想记住常用目录时，请按安装方式编辑本机的 `jianji.local.toml`。**配置里的相对路径从配置文件所在目录算起，分镜里的相对路径从分镜 JSON 所在目录算起。**

### 接入已有项目

安装器已创建 `.jianji/jianji.local.toml`。以下示例把原片、素材和工程都放在原项目根目录下。保留已有的 `[paths]`，按需增改其中的字段，避免重复添加同名分组。

```toml
[paths]
sources = ["../原片"]
assets = "../素材"
projects = "../项目"
```

若要把素材和工程存到 Git 仓库外，可将 `assets`、`projects` 改成仓库外的本机绝对路径。改配置不会搬迁已有文件。

### 独立使用

在仓库根目录执行一次。已有配置会保留。

```powershell
if (-not (Test-Path -LiteralPath './jianji.local.toml')) {
    Copy-Item -LiteralPath './jianji.example.toml' -Destination './jianji.local.toml'
}
```

编辑 `jianji.local.toml`，例如把常用目录放在仓库根目录下。

```toml
[paths]
sources = ["./原片"]
external_assets = ["./常用片段"]
assets = "./素材"
projects = "./项目"

[audio]
bgm_dir = "./音乐"

[library]
enabled = false

[branding]
enabled = false
```

### 检查配置

两种安装方式都在各自的[工具目录](#安装)运行下面的命令，核对实际路径、工具和帧库开关。

```powershell
. ./scripts/tools.ps1
$settings.paths
$settings.detected
$settings.library
```

- **文件与缓存**　`paths.temp` 放任务中间文件，`paths.cache` 放工具缓存。明确指定的素材优先，已有工程不会自动搬迁。
- **帧库**　这是另行部署的本机素材检索与管理服务。关闭时可正常找镜、裁切、混音、剪辑和审片。正式标签、共享、工程恢复等能力才需要该服务。开启服务后，主动查样和发布演示还有各自的独立开关。
- **署名和文案**　默认不附带 Logo 或指定话题。要加署名，填写 `branding.logo` 并开启 `branding.enabled`。`publishing.hashtags` 只影响文案。
- **工具与扩展**　`tools.ffmpeg_dir` 可指定媒体工具目录。如需音效索引、Sculta 或生图能力，请按对应技能说明准备。

### 可选功能需要什么

| 功能 | 除基础安装外还需准备 |
| --- | --- |
| [自动人像抠像](.agents/skills/03-基础剪辑手法/anime-visual-effects/references/自动人像抠像.md) | 运行 `& ./scripts/install.ps1 -Vision` 安装视觉依赖，另备 RVM 模型。 |
| [补帧和超分辨率](.agents/skills/09-精修与质量控制/anime-edit-polish/references/画质增强与选择性补帧.md#运行条件) | 补帧需要视觉扩展，超分还要准备两份匹配版本的 Anime4K 文件。 |
| [中文配音](.agents/skills/06-声音设计/anime-voice-tts/SKILL.md#环境和复验) | 另备 GPT-SoVITS 引擎、依赖和授权音色。用配音脚本核验资源，再试听一条短句。 |
| [透明动效](.agents/skills/07-字幕与视觉包装/anime-hyperframes/references/runtime.md) | 需要 Node.js、npm 和技能目录内安装的 HyperFrames 依赖。 |
| [三维场景](.agents/skills/08-AI与三维制作/anime-blender/SKILL.md) | 另备便携版 Blender 4.5.18 LTS，将 `tools.blender` 指向含 `blender.exe` 和 `portable/` 的目录。 |

[全部配置项](jianji.example.toml) · [路径优先级和本地样片映射](docs/configuration.md) · [第三方组件](THIRD_PARTY.md)

## 剪辑流程与 Skills

接入项目后，[剪辑入口 `jianji`](integration/jianji/SKILL.md) 会按需调用下面的专项技能。例如“用 jianji 看一下这段视频”可以先拿到时长、画幅和帧率，无需逐个安装。

每个 Skill 是一份写给助手的操作说明，按需配套脚本、测试或示例。示例讲解如何判断镜头和安排落点，试剪时替换成你自己的素材与时间码。常见流程是找镜、分镜、画面合成、混音、字幕和审片。只找时间码时可以在第一步停下。

<details>
<summary>展开 9 类、23 个入口的用途与示例</summary>

| 入口 | 可以这样说 | 用途与交付 |
| --- | --- | --- |
| [漫剪导演](.agents/skills/01-导演与策划/anime-edit-director/SKILL.md) <br>`anime-edit-director` | 先做一版 30 秒的镜头方案。 | 安排段落、转场和声音，交付分镜或按约定制作成片。 |
| [剧情找镜头](.agents/skills/02-素材管理/story-shot-finder/SKILL.md) <br>`story-shot-finder` | 找出人物说完话抬眼的瞬间。 | 定位集数、原片时间码与候选镜头。 |
| [素材裁切](.agents/skills/02-素材管理/source-clip-extractor/SKILL.md) <br>`source-clip-extractor` | 截出 15 到 22 秒并带上字幕。 | 裁出视频、原声或字幕，记录源区间。 |
| [素材库客户端](.agents/skills/02-素材管理/anime-asset-library/SKILL.md) <br>`anime-asset-library` | 查角色转身的已入库片段。 | 按条件检索和核对版本，需要另行部署帧库。 |
| [分镜与时间线](.agents/skills/03-基础剪辑手法/anime-storyboard-edit/SKILL.md) <br>`anime-storyboard-edit` | 把两镜的重叠缩到 8 帧。 | 预检帧界、编排图层，渲染分镜。 |
| [运镜与变速](.agents/skills/03-基础剪辑手法/anime-motion-design/SKILL.md) <br>`anime-motion-design` | 在抬眼前放慢推近。 | 设计运动轨迹、速度曲线和交接。 |
| [逐镜调色](.agents/skills/03-基础剪辑手法/anime-color-grading/SKILL.md) <br>`anime-color-grading` | 统一两段夜景，保留面部暖色。 | 分析光色，提供逐镜调色参数或处理结果。 |
| [视觉合成](.agents/skills/03-基础剪辑手法/anime-visual-effects/SKILL.md) <br>`anime-visual-effects` | 让光带从人物身后穿过。 | 制作遮罩、光影和多轨效果。 |
| [剪法拆解](.agents/skills/04-独立剪辑手法/anime-edit-style/SKILL.md) <br>`anime-edit-style` | 拆解这段开场靠什么换景。 | 分析剪法、用料条件和可替换的部分。 |
| [节奏卡点](.agents/skills/04-独立剪辑手法/anime-beat-motion/SKILL.md) <br>`anime-beat-motion` | 让四个人分两拍依次入场。 | 安排翻卡、中心套图和人物入场。 |
| [蒙版与分屏](.agents/skills/04-独立剪辑手法/anime-mask-beat/SKILL.md) <br>`anime-mask-beat` | 让前景栏杆擦出下一幕。 | 设计局部开窗、遮挡和分屏揭幕。 |
| [转身衔接](.agents/skills/04-独立剪辑手法/anime-turn-cut/SKILL.md) <br>`anime-turn-cut` | 把两次回头接成一个动作。 | 比对姿态、运动方向和切点。 |
| [视差场景](.agents/skills/04-独立剪辑手法/anime-parallax-scene/SKILL.md) <br>`anime-parallax-scene` | 从近处照片移向远处人物。 | 拆分前后景，安排景深和焦点交接。 |
| [开场模板](.agents/skills/05-组合剪法与模板/anime-intro-design/SKILL.md) <br>`anime-intro-design` | 先看一个 X 型开场。 | 生成独立片头预览，按要求接入正片。 |
| [声音设计](.agents/skills/06-声音设计/anime-sound-design/SKILL.md) <br>`anime-sound-design` | 在第一句对白时压低音乐。 | 安排原声、节拍和音效，输出混音或分轨。 |
| [本地中文配音](.agents/skills/06-声音设计/anime-voice-tts/SKILL.md) <br>`anime-voice-tts` | 把这句旁白单独导出。 | 按已支持的音色生成 WAV，需另备引擎与模型。 |
| [字幕与包装](.agents/skills/07-字幕与视觉包装/anime-lyric-design/SKILL.md) <br>`anime-lyric-design` | 把副歌关键词做成逐字亮起。 | 制作字幕、透明字轨、片名和封面排版。 |
| [透明动效](.agents/skills/07-字幕与视觉包装/anime-hyperframes/SKILL.md) <br>`anime-hyperframes` | 单独做一层弹出式文字。 | 制作局部动画图层，需要 Node 扩展。 |
| [图像生成与编辑](.agents/skills/08-AI与三维制作/anime-image-gen/SKILL.md) <br>`anime-image-gen` | 用定稿参考帧设计竖版封面底图。 | 按可用的生图工具制作和留存图片，需独立能力。 |
| [几何建模](.agents/skills/08-AI与三维制作/sculta/SKILL.md) <br>`sculta` | 做一枚有独立指针的怀表。 | 生成可修改的几何脚本和模型，需另装 Sculta。 |
| [三维合成](.agents/skills/08-AI与三维制作/anime-blender/SKILL.md) <br>`anime-blender` | 把模型放到地面并匹配机位。 | 搭建场景、灯光、相机并渲染，需另装 Blender。 |
| [局部精修](.agents/skills/09-精修与质量控制/anime-edit-polish/SKILL.md) <br>`anime-edit-polish` | 只修转场边缘的闪烁。 | 保留其他已确认部分，另存新版并做同帧对照。 |
| [审片与检查](.agents/skills/09-精修与质量控制/anime-edit-review/SKILL.md) <br>`anime-edit-review` | 找出音画错位或转场不顺的位置。 | 给出解码结果、时间码和实看实听范围。 |

HyperFrames 扩展还保留 [动效制作](.agents/skills/07-字幕与视觉包装/anime-hyperframes/skills/hyperframes/SKILL.md)、[命令行](.agents/skills/07-字幕与视觉包装/anime-hyperframes/skills/hyperframes-cli/SKILL.md)、[媒体处理](.agents/skills/07-字幕与视觉包装/anime-hyperframes/skills/media-use/SKILL.md) 三个依赖入口，需先安装相应扩展。

</details>

查看[完整技能目录](docs/skill-catalog.md)和[助手协作约定](AGENTS.md)。项目只提供技能、工具和示例分镜。原片、音乐和模型由使用者自行准备。

## 常见问题

**助手没识别出技能怎么办？** 项目内安装后先刷新技能列表，或让助手读安装器报告的 `jianji/SKILL.md`。只有入口、没有 `.jianji/` 时，请它按 [安装指南](INSTALL.md)在本机补装。独立使用本仓库时，先读 [AGENTS.md](AGENTS.md)，再指定[导演入口](.agents/skills/01-导演与策划/anime-edit-director/SKILL.md)。

**为什么找不到视频？** 如果清理过试剪目录，请在第一行填入自己的视频路径。在试剪窗口运行 `Test-Path -LiteralPath $source`，确认结果为 `True`。路径里有空格时保留引号。更换素材后重新执行第一段命令，让探测和两个分镜都指向同一份视频。

**预检通过但没有 MP4？** `--check` 只做预检。导出时去掉该参数，并提供一个尚不存在的输出文件名。输出所在文件夹需要已经存在。

**没有样片链接怎么办？** 本地的手法说明可以直接阅读。没有独立的帧库或本地样片映射时，助手应说明缺少可播放示例，不影响供材剪辑。

**网页版能直接剪吗？** 仓库提供给本地助手和命令行使用。GitHub 页面用来读教程和下载代码。实际渲染需要本机能够读取素材并运行脚本。

## 参与改进

欢迎提交新剪法、改进脚本或报告问题。分享剪法时，写清需要什么素材、在哪一拍发生变化、前后镜怎样衔接，以及你实际验证过哪些效果。复现问题时优先使用合成素材。提交前请移除私人路径、账号、原片和工程记录。详见[贡献指南](CONTRIBUTING.md)。

## 许可与第三方资源

本项目的原创代码、Skill 指令和剪辑教程采用 [MIT 许可证](LICENSE)。你可以使用、修改和分发这些内容，也可以用于商业项目。分发副本或其中的实质性部分时，须保留版权声明和许可声明。

仅使用本工具剪辑自己的素材时，成片无需添加 Jianji Skills 的署名或水印。第三方工具、模型、字体、音色和素材分别遵循各自的授权条件，详见[第三方组件说明](THIRD_PARTY.md)。
