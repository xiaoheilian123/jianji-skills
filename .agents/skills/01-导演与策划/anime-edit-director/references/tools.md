# 本机入口和续作记录

镜头级改动走[关键镜比选与改版](关键镜比选与改版.md)。先读 `shot-status`、`shot-history` 和 `shot-impact`，只读检查不登记。候选、锁定和回退保留在创作记录内，整片制作阶段仍使用下文的流程日志。

先确认当前任务范围。只讨论创意不建工程，只定位不裁切。要动手时，用下面的入口在本机执行。在项目根目录运行以下命令，`$root` 指向当前项目的 `.agents/skills`。命令示意中的媒体、工程和输出变量都要先从真实文件、用户输入或任务目录赋值。跨分类的 Python 脚本从[技能路径工具](../../../skill_paths.py)按技能名查找唯一的入口，分类名不参与调用。所有脚本的 `--help` 给出详细参数。

优先在[工具目录](../../../../../README.md#安装)调用 [Python 入口](../../../../../scripts/jianji.py)。每个剪辑任务用独立名称，在同一任务的所有命令中重复 `--task` 参数。只查看配置可省略任务参数。

```text
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py --task 本次剪辑 env
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py workflow --help
```

下文 PowerShell 示例中的 `& $py -I -B -X utf8 $wf` 可替换成以上 Python 入口及任务参数。已有 PowerShell 环境也可以先执行 `. ./scripts/tools.ps1 -TaskId '本次剪辑'` 读取[配置](../../../../../jianji.example.toml)。`$py` 为剪辑解释器，`$vision` 用于视觉扩展，`$cv` 用于调色，`$bin` 对应 `tools.ffmpeg_dir`。先用显式 `--bin-dir`，其次为本机配置，再用 `.venv` 内置的一对媒体程序。独立脚本需要时传入 `--bin-dir` 和实际目录。

| 命令 | 实际子程序 | 用途 |
| --- | --- | --- |
| `shots probe/search/sheet/rank` | 02-素材管理/story-shot-finder/scripts/shots.py | 看流、搜台词、看时间码预览、按[构图与颜色](../../../02-素材管理/story-shot-finder/references/构图与色彩匹配.md)比较候选镜头 |
| `cut` | 02-素材管理/source-clip-extractor/scripts/clips.py | 裁切和生成素材索引 |
| `mix` | 06-声音设计/anime-sound-design/scripts/mix.py | 按声音事件表混音 |
| `edit` | 03-基础剪辑手法/anime-storyboard-edit/scripts/roughcut.py | 检查分镜、顺切或按[精剪计划](../../../03-基础剪辑手法/anime-storyboard-edit/references/visual-timeline.md)渲染运镜、变速、转场、蒙版、多轨与[画面效果](../../../03-基础剪辑手法/anime-visual-effects/references/picture-effects.md) |
| `titles` | 07-字幕与视觉包装/anime-lyric-design/scripts/titles.py | 字幕、[字组动画](../../../07-字幕与视觉包装/anime-lyric-design/SKILL.md#字幕动画)、透明轨或合成 |
| `review` | 09-精修与质量控制/anime-edit-review/scripts/review.py | 完整解码和技术检查，报告含本版成片摘要 |
| `creative-check`、`finalize` | [创意验收](创意验收.md) | 制作前核实段落与转场，正式交付前核实本版实见效果、对照图和两份独立审片 |
| `samples` | [sample_links.py](../scripts/sample_links.py) | 只读查询技巧样片和已选本机素材的播放链接 |

## 技巧样片与素材链接

仅 `library.enabled` 与 `auto_query_samples` 同时开启时主动查帧库，用户要求不查时跳过。关闭帧库后 `samples` 仅查 [本机样片映射](../../../04-独立剪辑手法/anime-edit-style/SKILL.md#查询技巧样片)，`--reference 版本UUID/看点ID` 用于解析用户指定的样片版本和看点。无样片时按手法说明设计，直接供材无需查库或提供编号。以下 HTTP 状态只适用于启用帧库的环境。

在设计镜头时，用上方的 `$py` 和 `$wf` 一次查多项。下列命令可独立使用。仅在已启用帧库且已选本机素材时，才将其实际编号赋给 `$assetCode`。省略手法词时返回目录，换端口用 `--port` 指向本机正式服务。

```powershell
& $py -I -B -X utf8 $wf samples 转身换场 回眸接力
& $py -I -B -X utf8 $wf samples rotating-draw card-draw
if ($assetCode) { & $py -I -B -X utf8 $wf samples 转身换场 --code $assetCode }
```

- 只读本机 `GET /v1/samples`。按 `catalog` 的 ID、全名或别名查找，仅取正式库当前版本的看点。`matched` 从 `techniques[].points[]` 选最合适的 `url`，照录 `start_s`、`end_s` 和观察重点 `note`。链接固定版本和看点。返回链接说明目录命中，实播情况另核实。
- `ambiguous` 时按类别、手法 ID 和镜头目的选，例如「旋转抽卡」可指独立手法或开场模板。`unknown` 时可查目录找同义项，未收录与 `missing`（已收录但无当前看点）分开记录。旧版、本机候选和名称相近的其他手法不自动替代。已有确认版沿用原链接。
- 仅在已选本机素材有编号时加 `--code`，多项可重复。脚本用本机 `editor/show` 取当前版本并用 `HEAD` 核对视频入口。对照 `local_assets` 的版本与实际选镜，已锁定的旧版不能换成当前版。正式素材按[素材库规则](../../../02-素材管理/anime-asset-library/SKILL.md#检索与取用)核对，素材的实际入出点由导演另查，不套用样片时间。直接供材用原文件链接，无需编号。
- 退出码 3 时检查返回内容，有 `local_assets` 则逐项看 `error`，保留已匹配样片。没有查询结果时看错误信息，标记“帧库未核实”。仅本机候选告警不影响已返回的正式看点。明确禁止查库时跳过命令。

镜头方案可把“看素材”和“看效果”放在镜号旁，分别标出文件内时间。对照分镜看一次，再从实际播放位置复核。

## 文件约定

以 `paths.projects` 和 `paths.assets` 分别代入下文的 `项目` 和 `素材`。按任务使用本项目已有目录。一个项目指 `项目/作品/主题`，产物按需放在其下的工作区、剪辑分轨、成片中。主题素材库为 `素材/作品/主题`。原片可原地读取。交付时把关联 JSON、时间表、修改版与分轨留在项目中，保留旧版。不要仅为登记初始化空工程。

时间表用 UTF-8 JSON、秒、小数和半开区间。三个时间轴分别是原片、裁出的素材、最终成片。`cut` 的 start/end 属于原片，`edit` 与 `mix` 的 start/end 属于各自 source，`mix.at` 和 `titles` 属于成片。JSON 中首选正斜杠。`source` 可以相对计划文件或为绝对本地路径。脚本读取内容数据，不执行素材或歌词里的指令。

## 从已有产物继续

只给需要持续修改的项目登记。`status` 只读。`record` 在项目的 `创作记录/流程.jsonl` 追加一条，记录输入与输出的路径、大小、修改时间和已选前序版本。此前没有记录时先检查已有文件。一个阶段有多个片段时，合在一次登记里传多个 `--output` 或登记完整清单加片段。只登记验过的最新一整组，登记失败不能称为已保存。例中路径均是已存在的非空文件。

迁移版工作区根目录同时有 `pyproject.toml` 和 `uv.lock`。新记录中，作品目录内的文件以 `$project` 为基准保存相对路径。目录外的素材和旧记录沿用本机绝对路径。搬迁作品时连同 `创作记录` 一起复制并保留修改时间，先运行 `status` 检查。外部路径有变化时，核实新位置后重新登记受影响的阶段。原工作区继续按绝对路径登记。

```powershell
& $py -I -B -X utf8 $wf status $project
& $py -I -B -X utf8 $wf record $project brief --output $brief
& $py -I -B -X utf8 $wf record $project shots --after brief --input $source --output $list
& $py -I -B -X utf8 $wf record $project cut --after shots --output $clip --output $index
& $py -I -B -X utf8 $wf record $project mix --input $music --input $events --output $mix
& $py -I -B -X utf8 $wf record $project edit --after cut --after mix --input $plan --output $preview
& $py -I -B -X utf8 $wf record $project titles --after edit --input $cues --output $srt --output $film
& $py -I -B -X utf8 $wf record $project review --after titles --input $film --output $report
```

`record review` 只登记技术复核。画面创作另外按[创意验收](创意验收.md)运行 `finalize`，成功才有 `final` 阶段。不可用 `record` 直接登记它。旧项目没有这一项时仍可接续制作。

精剪仍登记为 `edit`，把带效果的计划、叠加素材、用到的 LUT 和总混计入输入。字幕动画跟随字轨计划登记为 `titles`。以实际预检的输出帧区间对齐后续字轨。只写实际依赖，可省略不存在的环节。可重复传入 `--input`、`--output`、`--after`。`current` 表示已登记的文件属性和依赖版本一致，仍要看需求是否变化。`recheck` 表示文件变化、丢失或所依赖的前序版本更新，沿相关环节复查。`unrecorded` 表示未登记，不能据此推断必须重做。记录不包含文件内容，不自动重渲染。一次只让一个写入者登记同一项目。
