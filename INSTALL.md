# Agent 安装指南

收到“帮我安装这个剪辑技能库”和仓库链接后，按下列步骤完成安装、试剪和回报。只安装时使用自带的合成测试，不需要用户提供视频、账号或帧库。

## 选择位置

先看用户指定的位置、客户端支持的技能目录和当前工作区。能够确定时自行选择，全程记录绝对路径。不要把刚下载的源码目录误当作用户原项目。

| 当前环境 | 做法 | 使用入口 |
| --- | --- | --- |
| 用户希望在已有项目使用，客户端支持项目技能 | 先记下项目根目录，在另一个新目录获取源码，执行[接入项目](#接入项目) | 该项目的 `<技能目录>/jianji/SKILL.md` |
| 没有绑定项目、需要独立使用或客户端不支持下列技能目录 | 按客户端和用户的目录约定，选一个持久可写的新目录放完整仓库，执行[独立使用](#独立使用) | 该目录下的 [AGENTS.md](AGENTS.md) 和[技能目录](docs/skill-catalog.md) |

只执行适合当前环境的一种方式。无法区分多个目标项目时先确认目标，不擅自写入用户全局技能目录。两种方式都保留所有专项技能和脚本，单独复制一个 `SKILL.md` 无法工作。

## 获取源码与检查环境

1. 在 Windows x64 的 PowerShell 7 x64 中操作。确认可用本地命令、磁盘空间和目录权限。当前锁文件只面向此平台。无法执行时说明具体限制。
2. 用用户给出的 GitHub 仓库地址克隆完整仓库，或将完整 ZIP 解压到新目录。保留隐藏目录 `.agents/`。已有可信本地源码可直接使用。下文 `$source` 指含有本文件、`scripts/`、`.agents/skills/`、`pyproject.toml` 和 `uv.lock` 的实际绝对路径。不要在源码根目录覆盖其他项目的文件。
3. 检查 [环境安装脚本](scripts/install.ps1)、[项目安装脚本](scripts/install-project.ps1)、[复制逻辑](scripts/install_project.py)和[试剪脚本](scripts/smoke_test.py)。在当前进程检查 `uv.exe`、`ffmpeg.exe`、`ffprobe.exe`。首次获取 Python 3.12 和依赖通常需要联网。用带 H.264 与 AAC 编码器的 FFmpeg，详见 [README](README.md#安装)。
4. 缺系统工具时说明缺项，经用户允许才在选定的安装命令后追加 `-InstallTools`，由 WinGet 安装缺失的 uv 或 FFmpeg。不要修改系统策略。安装时不启用帧库、署名或可选模型，不扫描用户素材。

使用 Git 时，先将 `$repo` 设为用户给出的 HTTPS 仓库地址，将 `$source` 设为已选的新目录绝对路径。已有源码或 ZIP 可跳过这段。

```powershell
git clone --depth 1 -- $repo $source
if ($LASTEXITCODE) { throw '克隆失败，请核对仓库地址或使用用户提供的完整 ZIP' }
```

## 接入项目

将 `$project` 设为用户原项目根目录的绝对路径。按客户端约定选择一个实际支持的位置赋给 `$skillRoot`。安装器接受 `.agents/skills`（默认）、`.claude/skills`、`.github/skills`、`.cursor/skills` 或 `.codex/skills`。不要为猜测客户端类型而在多个位置重复安装。

```powershell
& (Join-Path $source 'scripts/install-project.ps1') -ProjectPath $project -SkillRoot $skillRoot
$tools = Join-Path $project '.jianji'
$entry = Join-Path $project "$skillRoot/jianji/SKILL.md"
Get-Content -LiteralPath $entry -Encoding UTF8 -ErrorAction Stop
```

工具及专用 Python 环境在项目的 `.jianji/`，配置为 `.jianji/jianji.local.toml`。默认工程输出到原项目的 `项目/`。不用预建 `.jianji/`，不改写宿主的 README、AGENTS、Git 设置或 Python 环境。源码旁的个人配置和 `.runtime/` 不会随安装复制。首次安装优先让 FFmpeg 和 FFprobe 在当前 PATH 中可用。

## 独立使用

在选定的完整仓库里运行。保留该目录，后续从这里读取技能和执行脚本。不会注册全局命令或给其他工作区添加入口。

```powershell
& (Join-Path $source 'scripts/install.ps1')
$tools = $source
$entry = Join-Path $tools 'AGENTS.md'
Get-Content -LiteralPath $entry -Encoding UTF8 -TotalCount 12 -ErrorAction Stop
```

## 核对结果

两种安装脚本都会检查环境，用 FFmpeg 生成 6 秒蓝红画面和测试音，按分镜试剪并核对输出。遇到异常或非零退出立即停止，报告失败步骤。只看到“基础剪辑环境检查通过”时仍需等试剪结束。

- 核对本次“基础试剪通过”的输出和预览路径。每次在配置的 `paths.temp`（默认工具根目录下的 `temp/`）建立新的 `install-check-*` 目录。检查其中的 `preview.mp4`、`review.json` 和 `result.json`，不要沿用上次报告。
- 预览应为 4 秒、1280×720、30 fps、120 帧，含 H.264 视频和 AAC 测试音。第 54 至 65 帧发生向左擦入。脚本检查转场前中后的颜色、音量、完整解码及软硬件逐帧对照。
- 仅硬件通道不受支持时，保留原始复核失败状态并列出 `pending_hardware`。报告“基础试剪通过，相关硬件解码未验证”。解码错误、帧不一致和其他检查失败都会中止安装。测试片只证明基础流程可运行。
- 从选定位置读回入口。客户端未自动识别时，可刷新技能列表或直接读上面的 `$entry`。不要把入口文件存在当作客户端已识别。

在同一 PowerShell 进程用上面确定的 `$tools` 再确认当前窗口可以调用剪辑工具。

```powershell
. (Join-Path $tools 'scripts/tools.ps1')
if (-not $settings.detected.ffmpeg -or -not $settings.detected.ffprobe) { throw '请刷新 PATH 并复查 FFmpeg 和 FFprobe' }
& $py -I -B -X utf8 $wf edit --help
if ($LASTEXITCODE) { throw '分镜命令检查失败' }
```

回报安装位置、实际入口、试剪文件、未验证项和一个使用示例，例如“查看我提供的视频时长，再给我一个 15 秒的剪辑方案”。只要求安装时到此停止。

## 重试与修复

- 仅复测试剪可运行 `& (Join-Path $tools '.venv/Scripts/python.exe') -I -B -X utf8 (Join-Path $tools 'scripts/smoke_test.py')`。保留报错和对应检查目录。
- 项目安装支持同版重试，团队成员只克隆到同版入口时可在本机补装。遇到同名冲突、版本差异、重定向路径或不明虚拟环境时，保留原文件，报告冲突。不要删除、覆盖或自动升级已有版本。
