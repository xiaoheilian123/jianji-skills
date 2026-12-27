# X 型开场

用正片首帧试做约 2.6 秒的开场。把银光交点对准构图中心，例如一颗行星的中心。先用亮边引导目光，结尾退净拖影，停在能接住正片的首图。

模板标识 `x-reveal`。提供一份无旧片头的 SDR 恒定帧率正片和[配置](example.json)。使用实际首帧，首帧黑场、硬字幕或已被遮挡时先换方案。 [取材与节奏](../../../../04-独立剪辑手法/anime-edit-style/references/X型开场.md)

从项目根目录按[通用入口](../../SKILL.md#运行)设置 `$py`、`$entry`、`$bin`、`$body` 和未使用的 `$preview` 路径。用以下命令预览。需要修改时复制配置到工作区另存。

```powershell
$config = '.agents/skills/05-组合剪法与模板/anime-intro-design/templates/x-reveal/example.json'
& $py -I -B -X utf8 $entry render --template x-reveal --config $config --body $body --out $preview --bin-dir $bin
```

| 字段 | 默认值 | 约束与用途 |
| --- | --- | --- |
| `duration` | 2.6 | 1.5–6 秒，按输出帧率取整。声音按实际样本数伸缩 |
| `center` | [0.5, 0.5] | 两坐标各 0.1–0.9，按宽高归一化。交点、回拉与模糊共用 |
| `angle` | 32 | −180 到 180 度，正值顺时针，模板中 0 关闭圆周拖影 |
| `protect` | 0.12 | 0–1，按短边保护中央区域免受圆周拖影影响。径向冲击和曝光仍作用于画面 |
| `highlights` | 0.7 | 0–1，保留拖影中的亮点。过亮时调低 |
| `flash` | 0.9 | 0–1，0 撤掉额外曝光，保留银色扇面和斜线 |
| `gain` | 1 | 0–1，0 输出等长静音 |

空对象使用默认值。模板只读取首帧，通用入口的 `thumb_frames` 可选，四张缩图不参与合成。按 [X 型揭幕](../../../../04-独立剪辑手法/anime-mask-beat/references/X型交叉揭幕.md)、[圆周拖影](../../../../03-基础剪辑手法/anime-visual-effects/references/圆周拖影.md)、[科幻开场声](../../../../06-声音设计/anime-sound-design/references/科幻开场声.md)分别复用。想让镜头内的表演持续运动时，将逐帧效果用在该镜头上。

复查 `frames.png` 和 `intro.mp4` 中右侧到达时刻、中心亮峰、拖尾长度和末帧。默认第 0.53 秒撞击，约 0.76 秒曝光增强，1.85 秒拖影消退，2.30 秒回到原构图直至结束。音画实际时刻见 `plan.json` 的 `sound_events` 和 `scene.cues`，后者是目标秒数。首图在片头末尾短暂停留，正片从零帧起播。只在明确要求时[试接指定正片](../../SKILL.md#接入指定正片)，不要用低分辨率预览接原尺寸正文。

[实现](template.py) · [模板测试](../../scripts/test_x_intro.py) · 横竖屏与试接记录 · [模板目录](../../index.md)
