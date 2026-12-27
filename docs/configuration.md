# 配置与离线剪辑

首次安装按 [README](../README.md) 准备 Windows x64、Python 3.12 和一对可用的 FFmpeg、FFprobe。直接提供本地视频和音乐即可剪辑。默认不连接帧库、不共享样片、不附加个人署名或固定话题。没有外部素材目录、音效索引、配音模型或 Blender 也可以做基础剪辑。

## 检查当前机器

在项目根目录打开 PowerShell。下列检查不连接帧库，也不创建工程。

```powershell
. ./scripts/tools.ps1
$settings.paths
$settings.detected
$settings.library
& $py -I -B -X utf8 $wf edit --help
```

`detected` 表示找到了哪些文件和目录，不代表模型、服务或编码已经通过实测。需要操作媒体时在独立的 PowerShell 进程里改用 `. ./scripts/tools.ps1 -TaskId '本次任务名'`，为每个任务使用不同的名称。这会把本进程及子进程的 TEMP、TMP、TMPDIR 设为 `paths.temp/本次任务名`。用 `$taskTemp` 保存中间文件，工具专用缓存放在 `$toolCache` 下的对应子目录。脚本不会更改系统或用户级环境变量。

## 只设置需要的选项

根目录没有 `jianji.local.toml` 时，可以复制 [配置示例](../jianji.example.toml) 后编辑。已有文件请直接修改，不要覆盖。本机配置和可选的 `jianji.samples.json` 均不进分发包。只读取本机配置，编辑示例不会改变运行行为。重启命令以读取新值。

| 设置 | 使用方式 |
| --- | --- |
| `paths.sources` | 原片目录列表。只在允许搜索全部配置目录时省略 `shots search` 的位置参数。指定文件后仅查指定范围。 |
| `paths.external_assets` | 额外只读的片段目录，按作品和版本核对后再选用。 |
| `paths.assets`、`paths.projects` | 默认是工作区下的素材、项目。前者存放可复用片段、索引和速览，后者按作品和主题管理工程。配置不触发搬迁。 |
| `audio` | 配乐、音效库和音色可分别指定。音效检索需要音效索引，配音需单独准备受支持的模型与依赖。 |
| `tools` | 可指定剪辑、视觉和调色解释器，FFmpeg 目录、系统字体目录与便携 Blender 安装目录。迁移包优先用 .venv 启动配置读取，也可向 tools.ps1 传入 `-Python`。 |
| `branding` | 启用后使用自选透明 PNG，可指定显示名和 top_right、top_left、bottom_right、bottom_left 四角位置。视频默认右上，封面片名版仍用左上。 |
| `publishing.hashtags` | 话题名数组，每项不含空格或井号。只控制文案，不授权发布。 |

用户明确指定的文件和命令参数优先，其次为本机配置，再用默认值。配置内相对路径以工作区根目录为准。分镜中的相对路径仍以计划文件为准。FFmpeg 优先使用 `--bin-dir`，其次为 `tools.ffmpeg_dir`，自动检测时查 PATH 和 `.runtime/ffmpeg/bin`。独立调用专项工具时可显式传 `--bin-dir $bin`。旧版工程中的绝对路径保持原样，换机后请核实发行版、时基和源区间再重联。

## 可选帧库与样片

只有已部署兼容的本机服务时才设置 `[library]` 下的 `enabled = true`。本机、试点和正式库使用各自端口，显式 `--port` 优先。服务端 `JIANJI_HOME` 对应数据根，剪辑端的素材与项目目录应分别为该根下的 `素材/`、`项目/`。参阅[连接说明](../.agents/skills/02-素材管理/anime-asset-library/references/config.md)。不自动改用另一套库。没有帧库时，正式词表、对账、入库、工程锁定与恢复不可用。

- `auto_query_samples` 仅控制导演是否主动查样片。关闭后仍可显式查询已启用的帧库。
- `auto_publish_samples` 仅用于学习收录流程中的技巧样片预演和发布。只在确认需要共享审核通过的演示时开启。普通素材、原片、工程不在此授权内。
- 离线时可以在根目录新建 `jianji.samples.json`，将手法名、ID 或你已核实的版本与看点组合映射到本地视频或 HTTPS 链接，例如 `{"转身换场":"示例/转身.mp4"}`。查询不会下载视频或打开网页。

```powershell
& $py -I -B -X utf8 $wf samples 转身换场
& $py -I -B -X utf8 $wf samples full-pullback-memory
```

指定版本时，把已核实的版本 UUID 和看点 ID 拼成 `版本UUID/看点ID`，再使用 `samples --reference` 查询。生成链接后仍需确认能播放并核实时间段。没有映射时按[手法索引](../.agents/skills/04-独立剪辑手法/anime-edit-style/index.md)设计，不能把文字说明当成实看样片。
