# 正式主版发布后 AI 补标

适用于已经逐版勾选、正式上传完成且本机仍保留同一主版和附件的素材。先按[连接说明](config.md)确认正式服务可用，实际端口按 `library.live_port` 配置。无需给网页开放批次上传权限。补标全程走本机网页接口，不向外部模型传输文件。素材通过验收也不会自动确认任何标签。

## 核对状态和取证

在剪辑工具根目录执行 [补标脚本](../scripts/post_ai.py)。选定具体编号后再运行取证，脚本不批量遍历或自动识别。

```powershell
. ./scripts/tools.ps1
$ai = '.agents/skills/02-素材管理/anime-asset-library/scripts/post_ai.py'
& $py -I -B -X utf8 $ai status
$folder = Join-Path $settings.paths.temp ("post-ai-" + [guid]::NewGuid().ToString("N"))
$task = & $py -I -B -X utf8 $ai capture --code $code --output $folder | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '取证未完成' }
$task.task_key
$task.evidence.subjects
$task.evidence.frames
```

- 状态按当前正式主版统计。无本机匹配回执为 `unverified`，未见 AI 交接为 `waiting`，仍有 AI 待审或冲突为 `review`，AI 候选已有审核结论为 `reviewed`，补标已处理且无单独 AI 事件为 `empty`。已发布前的 AI 候选和发布后补标都计入状态，历史导入、手工事件不算 AI。正式库中没有的本机素材不会出现在这份列表中。
- 取证前核对本机验收清单、全部附件、正式发布回执、当前主版和词表。加 `--output` 后客户端按取证编号下载并逐张校验 PNG，在新目录中查看证据。不传该参数只返回清单，证据帧由服务端保留。可用 `--frame` 指定从零开始的片内显示帧。补标使用正式版本 ID 和正式片段 ID。人物须在正式人物页完成认领，未认领人物仍可保留，但不能为其提交任何人物标签。场景需独立核对。
- 逐张查看连续帧，在 `$task.tags` 的有效词中选择。任务包含已认领人物的绑定、档案修订和可用参考帧指向，参考帧需要单独核实。只根据画面提议，按[证据要求](evaluation.md)保留不确定性。

## 先预演，再提交

将 UTF-8 JSON 回答保存到素材目录外的新文件 `$answer`。顶层仅包含 `task_key` 和 `candidates`。每个候选填写本次 `evidence.version_id`、`segment_id`、`subject_id`、`tag_id`、`release_id`、`frame_index`、`reason` 和 `evidence_kind="frames"`，可含 `confidence`。动作或镜头运动需至少两帧连续证据，并填写左闭右开的 `start_frame`、`end_frame`。只有实际看过而无足够证据时才提交空数组。未分析时保持待分析。

```powershell
$params = @('--code',$code,'--capture-id',$task.capture_id,'--response',$answer)
$preview = & $py -I -B -X utf8 $ai preview @params | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '预演未通过' }
$preview
```

逐项核对编号、人物、标签和依据。只在本次获准交接且预演状态为 `preview` 时执行。

```powershell
& $py -I -B -X utf8 $ai apply @params --preview-hash $preview.preview_hash
```

- 新事件进入正式库标签复核，等待人工确认。重复候选沿用已有决定。同一任务相同回答重放新增为零，状态 `existing`。如果网络中断，先用原任务和原回答重新预演。已交接任务如需更正，走正式复核。
- 词表、人物、文件、帧证据或主版变化时停止，核实后重新取证。已有审核决定在预演后发生变化时重新预演。不向本机已发布主版执行 `suggest --submit`。
- 没有本机同版文件或无法核实原回执时暂不支持补标，保留原资料待核对。
