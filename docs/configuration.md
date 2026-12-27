# 配置与离线剪辑

首次安装按 [README](../README.md) 在 Windows x64 上准备 uv，安装器会管理 Python 3.12 和配套的 FFmpeg、FFprobe。直接提供本地视频和音乐即可剪辑。默认不连接帧库、不共享样片、不附加个人署名或固定话题。没有外部素材目录、音效索引、配音模型或 Blender 也可以做基础剪辑。

## 检查当前机器

在[工具目录](../README.md#安装)执行以下命令，检查配置、工作流和离线词典。仅查看信息不会创建工程或连接帧库。

```text
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py env
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py edit --help
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py tags categories
```

`detected` 表示找到了文件或目录。安装自检和试剪单独验证编码与解码。操作媒体时在子命令前加 `--task 任务名`。例如 `scripts/jianji.py --task first-cut env` 会创建并显示本次的 `task.temp` 和 `task.cache`。工具用前者为子进程设置 TEMP、TMP、TMPDIR，缓存按工具分目录保存在后者。每个任务用不同名称，每次命令都传本次的任务名。兼容 PowerShell 示例仍可使用 `. ./scripts/tools.ps1 -TaskId '任务名'`。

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

用户明确指定的文件和命令参数优先，其次为本机配置，再用默认值。配置内相对路径以工作区根目录为准。分镜中的相对路径仍以计划文件为准。FFmpeg 优先使用 `--bin-dir`，其次为 `tools.ffmpeg_dir`，默认使用工具目录 `.venv` 中的配套程序。没有安装该依赖的旧环境才查 PATH 和 `.runtime/ffmpeg/bin`。独立调用专项工具时可显式传 `--bin-dir` 和 `env` 显示的完整目录。旧版工程中的绝对路径保持原样，换机后请核实发行版、时基和源区间再重联。

## 可选帧库与样片

[离线标签](../.agents/skills/02-素材管理/anime-asset-library/references/离线标签.md)随项目提供。内置分类不需要连接服务，私有扩展通过 `--extra` 加载，索引与正式库独立。

只有已部署兼容的本机服务时才设置 `[library]` 下的 `enabled = true`。本机、试点和正式库使用各自端口，显式 `--port` 优先。服务端 `JIANJI_HOME` 对应数据根，剪辑端的素材与项目目录应分别为该根下的 `素材/`、`项目/`。参阅[连接说明](../.agents/skills/02-素材管理/anime-asset-library/references/config.md)。不自动改用另一套库。没有帧库时，正式词表、对账、入库、工程锁定与恢复不可用。

- `auto_query_samples` 仅控制导演是否主动查样片。关闭后仍可显式查询已启用的帧库。
- `auto_publish_samples` 仅用于学习收录流程中的技巧样片预演和发布。只在确认需要共享审核通过的演示时开启。普通素材、原片、工程不在此授权内。
- 离线时可以在根目录新建 `jianji.samples.json`，将手法名、ID 或你已核实的版本与看点组合映射到本地视频或 HTTPS 链接，例如 `{"转身换场":"示例/转身.mp4"}`。查询不会下载视频或打开网页。

```powershell
& $py -I -B -X utf8 $wf samples 转身换场
& $py -I -B -X utf8 $wf samples full-pullback-memory
```

指定版本时，把已核实的版本 UUID 和看点 ID 拼成 `版本UUID/看点ID`，再使用 `samples --reference` 查询。生成链接后仍需确认能播放并核实时间段。没有映射时按[手法索引](../.agents/skills/04-独立剪辑手法/anime-edit-style/index.md)设计，不能把文字说明当成实看样片。
