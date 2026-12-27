---
name: anime-voice-tts
description: 应用户明确要求，用本机 GPT-SoVITS 合成中文旁白、台词或漫剪开场白，交付可试听的独立 WAV。需另备曼波音色。普通对白提取、找音效、选曲、混音和单纯打字幕不调用。
---

# 本地中文配音

## 输入与范围

确认文案、音色及输出位置。照读指定文字，保留专名。仅明确要求合成时使用，单独配音不改视频。当前支持曼波中文短句。其他音色、语言或训练任务须另核对资源与授权，不能拿已有音色冒充。

## 生成

在剪辑项目根目录运行。用独立进程的 `-I` 隔离用户包，脚本只加载项目内的配音依赖。无需激活新 Conda 环境、启动常驻服务或发送台词到外部接口。

```powershell
. ./scripts/tools.ps1
$python = $py
$skill = '.agents/skills/06-声音设计/anime-voice-tts'
& $python -I -B -X utf8 "$skill/scripts/assets.py" check
if ($LASTEXITCODE -ne 0) { throw '配音资源核验失败，请检查本机音色和模型。' }
& $python -I -B -X utf8 "$skill/scripts/speak.py" --voice 曼波 --text '那天清晨，第一班车准时进了站。' --out (Join-Path $settings.paths.projects '作品/主题/声音/开场旁白.wav')
```

- 默认生成一条。选音时用 `--takes 3` 连续生成三个种子，默认起始 `--seed 1234`。后续文件加编号。同名 WAV 和 JSON 均受保护，换新文件名再生成。
- `--speed 1.0` 为原速。短视频可以先试 1.0 和 1.1。标点控制顿挫，长文按句分段。英文和特殊符号先确认中文读法，避免误删。
- 输出为独立的 48 kHz、24 位、单声道 WAV 和同名 JSON，记录台词、音素、速度、随机种子、时长和引擎版本。音素表不含字级时间。
- 逐条听实际 WAV。确认开头不缺字，专名读音正确，尾音完整，无明显杂音。若指定先口播后进歌，按实际发音标出词组、停顿和尾字收音。短静音可裁，保留自然尾音。用[声音设计](../anime-sound-design/SKILL.md)接歌，用[字幕设计](../../07-字幕与视觉包装/anime-lyric-design/SKILL.md)对字。换声音后重标时序。合片后再听封装音轨并按[审片要求](../../09-精修与质量控制/anime-edit-review/SKILL.md)查接点。

## 环境和复验

- 专用目录在项目的 `.local/gpt-sovits/`。引擎为 GPT-SoVITS v2，CPU 推理。用普通 jieba 提供中文分词，不加载在线多音字模型。新专名仍须核听。
- [资源清单](resources/manifest.json)记录来源、大小、摘要和对应模型。原始 ZIP 在 `audio.voice_dir` 指定的目录，三份音色资源在其子目录 `曼波`。本机缓存 `.local/mambo` 含引擎压缩包与基础权重。原资源已在位时直接使用。
- 推理缓存写入 `paths.cache` 下的 `gpt-sovits/`。重建时先检查版本、授权和目录。若需补下载，按清单的 URL 和 filename 获取，音色压缩包单独放到配置的音色目录。仅核实摘要后加载。勿用来历不明的同名权重替代，不放宽反序列化限制。
- 需要补装时，仅在专用目录执行下面的恢复命令。不要把上游整套训练和网页依赖安装到剪辑环境。运行时不需要联网。以下命令假设缓存齐全，目标包目录为空。跨项目用 [skill_paths.py](../../skill_paths.py) 定位入口。

```powershell
uv pip install --python "$python" --target '.local/gpt-sovits/packages' -r "$skill/windows-cpu.lock"
& $python -I -B -X utf8 "$skill/scripts/assets.py" engine voice frontend check
& $python -I -B -X utf8 "$skill/scripts/test_voice.py"
& $python -I -B -m pip check
```

[直接依赖](requirements.txt)及[环境版本清单](windows-cpu.lock)适用于 Windows x64、Python 3.12。若出现格式、缺包、摘要或磁盘错误，保留原件并报告具体缺口。音色授权与引擎代码授权分开核对。先用一句短旁白检查音色和起音。
