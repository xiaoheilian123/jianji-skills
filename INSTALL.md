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

1. 确认能执行本机命令，有可用空间和目标目录权限。当前支持 Windows 10 22H2 或更新版本的 Windows x64。终端可用命令提示符或 Agent 的命令工具。运行 `uv --version`，缺失时说明用途，经用户同意后按 [uv 安装说明](https://docs.astral.sh/uv/getting-started/installation/)准备。无需单独安装 Python、PowerShell 7、FFmpeg 或 FFprobe。
2. 用用户给出的仓库地址获取完整源码。可用 Git 克隆，或下载完整源码到新目录。保留隐藏的 `.agents/`。已有完整源码时不重复下载。先记下用户工作区绝对路径，再切到源码根目录，确认存在本文件、`scripts/`、`.agents/skills/`、`pyproject.toml` 和 `uv.lock`。
3. 核对[安装入口](scripts/install.py)、[接入逻辑](scripts/install_project.py)、[复制清单](scripts/package.py)及[试剪脚本](scripts/smoke_test.py)。首次下载依赖通常需要联网。uv 管理 Python 3.12 和依赖缓存，每个工具目录有独立的 `.venv`。FFmpeg 和 FFprobe 从锁定的 Windows 包中成对解出，不修改系统 PATH。安装过程不要求额外部署服务、扫描用户素材或启用可选模型。

## 接入项目

在独立的源码目录中执行。把示例中的 `D:\视频项目` 替换成先前记录的已有工作区绝对路径，保留引号。按客户端选择技能目录，默认 `.agents/skills`，也支持 `.claude/skills`、`.github/skills`、`.cursor/skills` 或 `.codex/skills`。只选一个。

```text
uv run --no-config --managed-python scripts/install.py --project "D:\视频项目" --skills .agents/skills
```

工具目录是原项目下的 `.jianji/`。环境、配置和私有索引可以分别保存在其 `.venv/`、`jianji.local.toml` 和 `.local/`，默认工程输出到原项目的 `项目/`。只复制发布清单里的工具文件，在安装和试剪成功后才写入 `<技能目录>/jianji/SKILL.md`。不会覆盖宿主 README、AGENTS、Git 配置或 Python 环境。若同一项目只有入口，请从相同版本的源码重装。

## 独立使用

在完整仓库根目录中执行。工具目录就是仓库根目录，入口为 [AGENTS.md](AGENTS.md)。保留该目录，不注册全局技能。

```text
uv run --no-config --managed-python scripts/install.py
```

以上两种安装命令都支持在末尾添加 `--vision` 选装视觉依赖。已使用 PowerShell 的用户也可继续调用 [独立安装脚本](scripts/install.ps1) 或 [接入项目脚本](scripts/install-project.ps1)。兼容入口的 `-InstallTools` 只用于在明确同意后通过 WinGet 补装 uv。

## 核对结果

两种安装脚本都会检查环境，用 FFmpeg 生成 6 秒蓝红画面和测试音，按分镜试剪并核对输出。遇到异常或非零退出立即停止，报告失败步骤。只看到“基础剪辑环境检查通过”时仍需等试剪结束。

- 核对本次“基础试剪通过”的输出和预览路径。每次在配置的 `paths.temp`（默认工具根目录下的 `temp/`）建立新的 `install-check-*` 目录。检查其中的 `preview.mp4`、`review.json` 和 `result.json`，不要沿用上次报告。
- 预览应为 4 秒、1280×720、30 fps、120 帧，含 H.264 视频和 AAC 测试音。第 54 至 65 帧发生向左擦入。脚本检查转场前中后的颜色、音量、完整解码及软硬件逐帧对照。
- 仅硬件通道不受支持时，保留原始复核失败状态并列出 `pending_hardware`。报告“基础试剪通过，相关硬件解码未验证”。解码错误、帧不一致和其他检查失败都会中止安装。测试片只证明基础流程可运行。
- 从选定位置读回入口。客户端未自动识别时，可刷新技能列表或直接读安装器报告的入口文件。不要把入口文件存在当作客户端已识别。

进入本次实际安装的**工具目录**，在新的终端进程里复验。路径带空格时使用引号。每条命令都要检查退出码。

```text
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py env
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py tags categories
.venv\Scripts\python.exe -I -B -X utf8 scripts/jianji.py edit --help
```

确认 `detected.ffmpeg` 与 `detected.ffprobe` 同目录，未指定覆盖时都应在工具目录的 `.venv` 下。默认词典应为 7 类、768 个标准词。上述命令不写用户素材或标签。

回报安装位置、实际入口、试剪文件、未验证项和一个使用示例，例如“查看我提供的视频时长，再给我一个 15 秒的剪辑方案”。只要求安装时到此停止。

## 重试与修复

- 仅复测试剪可运行 `.venv\Scripts\python.exe -I -B -X utf8 scripts/smoke_test.py`。保留报错和对应检查目录。
- 项目安装支持同版重试，团队成员只克隆到同版入口时可在本机补装。遇到同名冲突、版本差异、重定向路径或不明虚拟环境时，保留原文件，报告冲突。不要删除、覆盖或自动升级已有版本。
