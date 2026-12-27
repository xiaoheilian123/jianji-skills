---
name: jianji
description: 在当前项目中查阅素材标签分类、离线标注和检索，用本地视频、字幕和音频找镜头、剪片、做卡点转场、混音、字幕、局部改版或审片。适用于“帮我剪一条短片”“按这首歌卡点”“只查时间码”等请求。单纯讨论播放器或视频代码时不触发。
---

# 在当前项目剪片

此入口适用于项目内安装。剪辑工具在项目根目录的 `.jianji/`。先确认 `.jianji/.jianji-installed`、`.jianji/AGENTS.md`、`.jianji/.venv/Scripts/python.exe` 和 `.jianji/scripts/jianji.py` 存在。缺少时按来源仓库的 `INSTALL.md` 在原项目恢复并验证，不使用其他项目的副本或宿主 Python。

1. 阅读 `.jianji/AGENTS.md` 中与剪辑相关的约定和 `.jianji/docs/skill-catalog.md`。这些约定只用于本次剪辑，保留当前项目的其他规则。仅用本次指定的文件。不要自行启用帧库、上传、调用付费工具或重写宿主配置。
2. 以下命令从**原项目根目录**执行。统一入口为 `.jianji\.venv\Scripts\python.exe -I -B -X utf8 .jianji/scripts/jianji.py`。先追加 `env` 核对配置。处理媒体时在子命令前加 `--task 任务名`，每次调用都传同一任务名。用 `--task 任务名 env` 查看 `task.temp`、`task.cache` 和 `tools.ffmpeg_dir`。专项说明里的技能根目录为 `.jianji/.agents/skills/`，`$wf` 对应此工作流，`$py` 为上述专用解释器。用户提供的相对路径从原项目解析，分镜中的相对路径从分镜文件解析。
3. 查时间码读 `$root/02-素材管理/story-shot-finder/SKILL.md`，整片创作读 `$root/01-导演与策划/anime-edit-director/SKILL.md`，局部修改按技能目录选专项。新剪默认先给镜头方案，用户要求直接剪时按范围执行。只要方案时不渲染。
4. 给入口追加 `shots probe "视频路径"` 探测视频，`edit "分镜路径" --check --clip-frames` 预检。授权渲染后另存到未占用的路径，核验成片并报告文件、规格与未验证项。
5. 查询分类用 `tags categories`，查词用 `tags list --category 动作 --query 回头`。本地标注、扩展和检索先读 `.jianji/.agents/skills/02-素材管理/anime-asset-library/references/离线标签.md`。从原项目根目录运行时索引用 `--index .jianji/.local/镜头.jsonl`。只记录实际核实且有授权的片段。明确需要正式词表时使用正式流程，不能把本地索引当成正式库。
