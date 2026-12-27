# 如何参与改进

项目按技能组织。先在 [技能目录](docs/skill-catalog.md) 找到对应入口，再查阅该目录下的脚本、参考文档与测试。

## 报告问题

请写明 Windows、Python 和 FFmpeg 版本，运行的命令、预期结果与实际报错。涉及时间线时附帧率、源区间和成片帧号。优先用合成素材或可以分享的短片复现。请移除本机路径、服务信息、账号和凭据。

## 增加或修改剪法

1. 先在[手法索引](.agents/skills/04-独立剪辑手法/anime-edit-style/index.md)查重。若只是速度或强度不同，在原条目补充适用条件。
2. 独立手法说明观众先看哪里、何时发生变化、怎样退出。跨镜衔接要描述前镜退出和后镜接住的依据，并说明素材余量。
3. 修改脚本时保留现有测试，补充受影响的用例。新增命令同时写明输入、产物和失败条件。核对 README、技能目录和 AGENTS 中的入口。
4. 标明验证范围。方案、预检、实际渲染、完整播放和带声复核分别记录。不要把本地案例、媒体、服务回执或私有配置带入提交。

## 在本机检查

从项目根目录打开 PowerShell 7，按 [安装说明](README.md#安装) 准备环境。在一个新窗口执行以下检查。

```powershell
. ./scripts/tools.ps1 -TaskId 'contributor-check'
& $py -I -B -X utf8 -m unittest discover -s (Split-Path -Parent $wf) -p 'test_*.py'
if ($LASTEXITCODE) { throw '导演工作流测试失败' }
& $py -I -B -X utf8 ./scripts/test_install_project.py
if ($LASTEXITCODE) { throw '项目安装器测试失败' }
& $py -I -B -X utf8 ./scripts/test_smoke_test.py
if ($LASTEXITCODE) { throw '试剪结果判定测试失败' }
& ./scripts/package.ps1 -Check
```

修改媒体处理逻辑后，用 [4 秒示例](README.md#命令行剪出第一段视频) 做一次预检和实际导出，再核对转场起止帧。运行 `& ./scripts/package.ps1` 可生成新 ZIP，遇到同名文件会停止。发布前逐项检查包内文件与第三方资源，确认原创部分许可证。
