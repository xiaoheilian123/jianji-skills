---
name: jianji
description: 在当前项目中用本地视频、字幕和音频找镜头、剪片、做卡点转场、混音、字幕、局部改版或审片。适用于“帮我剪一条短片”“按这首歌卡点”“只查时间码”等请求。单纯讨论播放器或视频代码时不触发。
---

# 在当前项目剪片

此入口适用于项目内安装。剪辑工具在项目根目录的 `.jianji/`。先确认 `.jianji/.jianji-installed`、`.jianji/AGENTS.md`、`.jianji/.venv/Scripts/python.exe` 和 `.jianji/scripts/tools.ps1` 存在。缺少时按来源仓库的 `INSTALL.md` 在原项目恢复并验证，不使用其他项目的副本或宿主 Python。

1. 阅读 `.jianji/AGENTS.md` 中与剪辑相关的约定和 `.jianji/docs/skill-catalog.md`。这些约定只用于本次剪辑，保留当前项目的其他规则。仅用本次指定的文件。不要自行启用帧库、上传、调用付费工具或重写宿主配置。
2. 在当前项目根目录的 PowerShell 7 进程中执行 `. ./.jianji/scripts/tools.ps1 -TaskId '本次任务名'`，替换为本次独立名称。用 `$settings.paths` 确认输出、素材和工作路径。`$root` 是内置技能目录，`$py` 和 `$wf` 指向剪辑专用解释器和工作流。专项说明中的“仓库根目录”指 `.jianji/`，使用绝对路径调用工具，用户提供的相对路径从原项目解析。分镜里的媒体相对分镜文件解析。
3. 查时间码读 `$root/02-素材管理/story-shot-finder/SKILL.md`，整片创作读 `$root/01-导演与策划/anime-edit-director/SKILL.md`，局部修改按技能目录选专项。新剪默认先给镜头方案，用户要求直接剪时按范围执行。只要方案时不渲染。
4. 探测用户指定的视频可运行 `& $py -I -B -X utf8 $wf shots probe $file`。分镜预检用 `& $py -I -B -X utf8 $wf edit $plan --check --clip-frames`。授权渲染后另存到未占用的路径，核验实际成片，报告文件位置、规格与未验证项。
