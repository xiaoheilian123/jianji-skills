---
name: anime-intro-design
description: 用可复用的开场模板给已剪好的视频做独立片头，按横屏或竖屏正片适配，支持只看样片、确认后接正片和收录其他开场。用户要 X 型开场、旋转抽卡、牌阵选中接正片、Codex 电脑端开场、输入指令后点击成片、复用已确认的片头或扩充开场模板时使用。普通剧情开头、卡点剪法和教程分析走导演或剪辑风格技能。
---

# 开场设计

1. 从[开场目录](index.md)选用户点名或已确认的模板。只要方案或收录模板时，停在相应范围。只看开场时提供独立预览。明确要完整版时再拼接。常规剪辑不自动加片头。
2. 确认**不含旧片头的指定正片**。从实际工程取片名、文案、数字和可用画面。按模板写一份 UTF-8 JSON，置于该作品工作区，保留旧版本。只把公开文案写进配置。不得把参考片水印、账号、路径、素材文件名或其他项目带入画面。
3. 默认按正片实际显示尺寸和帧率制作。电脑端模板的桌面风格和输出画幅分开处理。该模板横屏、竖屏都保持 UI 比例，播放卡片从本版正片第 0 帧取图，推满后仍是同一构图。只要 16∶9 桌面展示时才用 `--canvas desktop`，其输出为 3840×2160、48 fps。另加 `--max-edge 1280` 可快速看小样。接正片前用原尺寸重渲染。
4. 先看 `frames.png`，再核听 `intro.mp4` 和检查关键帧。要求改版时复制配置并另开输出目录。原指令、滑块时长、点击落点等以用户认可版为准。交付时区分独立样片和合片。

[X 型开场](templates/x-reveal/guide.md) 用 `--template x-reveal`。双翼错时交会，斜缝扩张后圆周拖影收回正片首帧。适合有清晰焦点和外围点光的画面，另有可关的合成音效。示范与试接

[旋转抽卡](templates/card-draw/guide.md) 用 `--template card-draw`，可单出牌阵开场，停在选中牌背接翻转卡组，或展开到正片首帧。检查指针对位与换卡落点。

## 运行

[通用入口](scripts/intro.py)从项目根目录调用。准备 Python 3.12、NumPy、Pillow、OpenCV、SciPy 和支持 NVENC 或 libx264 的 FFmpeg。工具已在 PATH 时可省略 `--bin-dir`。找不到时先查本机已安装版本。

```powershell
. ./scripts/tools.ps1 -TaskId 'intro-preview'
$py = $vision
$entry = '.agents/skills/05-组合剪法与模板/anime-intro-design/scripts/intro.py'
& $py -B -X utf8 $entry list
& $py -B -X utf8 $entry render --template codex-desktop --config $config --body $body --out $preview --bin-dir $bin
```

`$config` 是按所选模板填写的配置文件，`$body` 是指定正片，`$preview` 和下方 `$final` 均使用尚不存在的新目录。渲染时保存 `stills` 原图、`plan.json`（设置、源文件摘要、实际帧数及声音事件）、`intro.wav`、`intro.mp4`、`frames.png` 和 `verified.json`。输出目录存在时另选新名。渲染中断的目录不作交付。

### 接入指定正片

```powershell
& $py -B -X utf8 $entry join --preview $preview --body $body --out $final --bin-dir $bin
```

[拼接](scripts/join.py)核对片头与正片摘要、尺寸、时基和帧率，生成 `joined.mp4` 与 `verified.json`。兼容时直拷 H.264 并比对每包时间和摘要，否则高质量重编码。用户要求画面不损失时加 `--copy-only`，不兼容会停止拼接并保留样片。**音频会重编为 48 kHz 双声道 AAC**。要求音频也逐包无损时，另做与源音轨兼容的封装并验证。正片无音轨时接等长静音。不能把重编码结果标为无损。

- [取帧](scripts/media.py)要求单路 SDR、方形像素、恒定帧率，支持直角旋转。编码要求偶数宽高。合片最多一条混音，拒绝内封字幕。素材异常时核对原文件或另存可用母版，保留原件。
- 如果原工程使用 NVENC 且已知峰值码率，渲染片头时可用 `--nvenc-maxrate 80` 等参数匹配，单位 Mbps。源文件的平均码率不能代替峰值。即使宽高、帧率相同，参数集不同也可能无法直拷。以合片报告的 `video_mode`、`video_packets_verified` 为准。
- 按报告中的 `body_start_frame` 抽看接点前后，检查卡片和正片首帧是否对齐、人物是否挤压、按钮是否干净退场。听接点前后约一秒，确认音效尾音、对白起音和重拍。按 `body_start_seconds` 平移需要交付的外挂字幕并另存。完整视频按[审片](../../09-精修与质量控制/anime-edit-review/SKILL.md)检查。独立 UI 沿用已确认包装，正片已有片名和署名时避免重复。
- 已通过解码、逐帧时间检查和抽看是三种不同证据。交付说明画幅、时长、拼接模式、核验范围及未验证项。

[模板说明与使用条件](index.md)
