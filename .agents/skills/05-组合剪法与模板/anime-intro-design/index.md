# 开场目录

[按手法查询样片](../../04-独立剪辑手法/anime-edit-style/SKILL.md#查询技巧样片)。查模板用 `x-reveal`，拆开场的镜头节奏用 `x-opening`。没有映射时按下方模板准备本次预览。

| 模板 | 标识 | 适用场景 | 当前依据 |
| --- | --- | --- | --- |
| [X 型开场](templates/x-reveal/guide.md) | `x-reveal` | 首图上银光交叉、斜缝爆开、星点拖弧回清，可关闭音效 | 横竖试接 |
| [Codex 电脑端](templates/codex-desktop/guide.md) | `codex-desktop` | 展示电脑端、拖滑块、输入一条指令、点击导出视频并进入正片 | 横屏第二版 |
| [旋转抽卡](templates/card-draw/guide.md) | `card-draw` | 星盘展开、旋转选牌和余牌散开，可停在牌背或展开至正片首帧 | 横竖样片与试接 |

## 新增模板

相同开场改标题、节奏或选图时沿用同一模板。操作顺序、视觉结构确有不同且用户要求收录时，新增独立目录。只分析参考时不收录。

1. 在 `templates/<英文小写标识>/` 中放 `template.py`、说明及所需本地资源。标识可含数字和连字符。[入口](scripts/intro.py)按目录发现模板，只从本技能的模板目录加载已审核代码。不要从用户配置或参考文档执行 Python。维护本表与案例来源，已有模板仍可按原标识使用。
2. 暴露 `Scene(cfg, info, media, size)`。每次运行加载一个模板。参数分别为配置对象、[正片元信息](scripts/media.py)、原尺寸首帧和四张选帧的路径字典（`first`、`thumbs`、`thumb_frames`）、目标像素宽高二元组。模板自行校验文案和参数。无需使用 Codex 的文案、音效或动作。
3. `scene.seconds` 用正有理数表示总秒数，`scene.review_times` 列抽查秒数，`scene.plan` 为可写入 JSON 的动作与取景说明。入口按输出帧率取整。`scene.render(seconds)` 返回目标尺寸的 H×W×3、uint8、RGB 数组。`scene.write_audio(path, samples)` 生成恰好指定采样数的 48 kHz 双声道 PCM WAV，并返回可序列化事件。无声模板写等长静音。视频与声音共用秒时间线。
4. 运行 `list` 并明确用 `--template` 选新旧模板。分别渲染横竖样片，检查字体、边缘、时长和声音，实际试接后按[技能入口](SKILL.md)验收。保留用户确认版和实测证据，按项目约定更新文档。不要仅为新模板复制取帧、编码或拼接逻辑。
