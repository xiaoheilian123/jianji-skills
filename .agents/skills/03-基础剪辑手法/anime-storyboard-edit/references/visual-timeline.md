# 画面精剪计划与验证

沿用[本机入口](../../../01-导演与策划/anime-edit-director/references/tools.md)和分镜 JSON，按需读取[关键帧、速度与转场](../../anime-motion-design/SKILL.md)或[蒙版与多轨](../../anime-visual-effects/SKILL.md)。普通顺切可作参照。正式制作逐处设计转场，另存[剪法设计与实际帧界](../../../01-导演与策划/anime-edit-director/references/创意验收.md)，不把验收字段塞进渲染器的计划。效果计划只填文档列出的字段，不传滤镜命令或任意表达式。渲染计划时间单位为秒，预检 `clip_frames` 用成片帧，区间含起点、不含终点。

## 同一份计划如何配合

正式制作的预检使用 `workflow.py edit $storyboard --check --clip-frames`。普通顺切省略 `--clip-frames` 时保留旧输出，不包含帧界。精剪始终输出帧界。

多段之间要共享人物、在旧前景下插入回忆或随前段移动时，先按[段落编排](段落编排.md)展开为下述分镜。段名与相对定位留在编排输入中，原分镜的 `at` 仍指最终成片秒。

补充静态 `mask.exclude`、`inner_stroke` 时参考[区域差集](../../anime-visual-effects/references/区域差集.md)。最后还可用 `mask.window` 与一层[静态窗口](段落编排.md#单用和组合)相交，原始透明度仍生效。

下例展示字段组合。第一镜放慢起势再加速，在手触到玻璃后叠入回忆。第二镜上叠一层窗边光线，沿水平方向揭开再淡出。实际制作先看原片，按镜头决定是否保留各项。文件相对计划定位，示例名须换成已核实的本地视频和总混。

```json
{
  "width": 1920, "height": 1080, "fps": 24,
  "clips": [
    {
      "source": "触碰.mp4", "start": 0.5, "end": 2,
      "note": "观众先看到手，接触时看清倒影",
      "motion": {
        "anchor": [0.6, 0.45], "easing": "ease_in_out",
        "keyframes": [{"time": 0, "scale": 1}, {"time": 1.4, "scale": 1.045}]
      },
      "speed_curve": [{"time": 0, "speed": 0.5}, {"time": 1.5, "speed": 1.5}],
      "transition_out": {"type": "dissolve", "duration": 0.5}
    },
    {"source": "回忆.mp4", "start": 0, "end": 1}
  ],
  "layers": [
    {
      "source": "窗光.mp4", "start": 0, "end": 0.75, "at": 1.25,
      "blend": "screen",
      "motion": {"keyframes": [
        {"time": 0, "opacity": 0}, {"time": 0.25, "opacity": 0.28},
        {"time": 0.7, "opacity": 0}
      ]},
      "mask": {"type": "linear", "direction": "right", "feather": 0.025,
        "keyframes": [{"time": 0, "center": [0, 0.5]}, {"time": 0.5, "center": [0.8, 0.5]}]}
    }
  ],
  "audio": "混音.wav"
}
```

## 静帧图层

`layers[].source` 可用与成片同尺寸的单帧 PNG，`start` 设为 0，`end` 表示显示秒数，`at` 仍为成片入点秒数。可设置运镜、蒙版、混合和效果，不能设置 `speed_curve`。主镜仍用视频。要做多幕入场或指针揭幕，分别看[纸片场景](../../../04-独立剪辑手法/anime-parallax-scene/SKILL.md)和[时钟转场](../../../04-独立剪辑手法/anime-mask-beat/references/时钟转场.md)。

## 图形层

`layers[]` 的 `graphic` 与 `source` 二选一。图形对象用 `type` 选择 [music_player](../../../07-字幕与视觉包装/anime-lyric-design/references/黑胶播放器.md)、[shutter、starburst](../../anime-visual-effects/references/收屏与星芒.md)、[tunnel](../../../04-独立剪辑手法/anime-mask-beat/references/方块隧道.md)、[electric_frame](../../anime-visual-effects/references/动态电光框.md)、[ring_text](../../../07-字幕与视觉包装/anime-lyric-design/references/环形文字.md) 或 [waveform](../../../06-声音设计/anime-sound-design/references/横向波形.md)。`start` 设 0，`end` 是显示时长，`at` 是成片入点，单位秒。图形每帧先生成透明画面，再沿用图层运镜、效果、蒙版和混合，不能做主镜、指定 `speed_curve` 或混入声音。波形从指定音轨取样，字体和音轨相对输入文件解析。要同时控制多张图及装饰可用[翻卡和独立图形](段落编排.md#翻卡和独立图形)。

`tunnel` 会投影到画幅，默认叠黑色镂空层。`camera.track` 采用相对分镜文件的路径，按本层实际帧数和输出帧率匹配。可用 [quad](../../anime-visual-effects/references/空间蒙版.md) 单独控制四角，或预制[透明轨](../../anime-visual-effects/references/动态轨道遮罩.md)。

## 相邻图层交叉叠化

主轨仍用 `transition_out`。要在已经排好的两条相邻叠加层间叠化，只在前层写 `"dissolve_next":true`。两层的起点和终点均须先后递增，交叠至少两帧，连续两次交叠不能重叠。前层结束后，后层从已播放到的时刻继续。最后一层不能开启此字段。

合成时让前后两层分别叠在同一底画上，再按交叠进度混合两幅结果。第 i 个交叠帧权重为 (i + 0.5) / 交叠帧数，从零计。蒙版相同时，羽化带内底片的比例保持稳定。需要自动取景与换镜时用[单侧动态回忆](段落编排.md#单侧动态回忆)。

## 对时与渲染

1. `start/end` 属于各自素材。曲线、运镜和蒙版的 `time` 从该镜或该层开始播放算起，均按变速后的局部时间。主镜和图层可选 [effects 画面效果](../../anime-visual-effects/references/picture-effects.md)。每个片段按速度取帧，运镜后依次处理运动模糊、残影、失焦、局部扭曲、微晃、RGB 色差、[径向模糊、径向色散和散景](../../anime-visual-effects/references/径向光效与光圈散景.md)、调色和光影、曝光偏移曲线、[切片位移](../../../04-独立剪辑手法/anime-mask-beat/references/切片错位回拼.md)，最后加蒙版。矩形生长或外框跟随用 [panel](../../../04-独立剪辑手法/anime-mask-beat/references/动态窗与接管.md)。主镜间先转场，最后按 `layers` 顺序叠图，`at` 相对最终成片。画幅不同等比适配。只处理画面，[字幕动画](../../../07-字幕与视觉包装/anime-lyric-design/SKILL.md#字幕动画)在锁画后另合成。
2. 主时间轴为各镜输出时长之和减去所有重叠时长，按累计边界取整到输出帧。例中主镜分别为第 [0,36)、[24,48) 帧，重叠 12 帧，图层为 [30,48)，最终 48 帧即 2 秒。预检返回 `clip_frames`、`layer_frames` 及总长。对照既定音乐、对白、歌词和片尾，在改动的每个切点核实锚点。用真实前后余量补重叠，勿截掉关键表演。
3. 有 `audio` 时直接取总混，须覆盖量化后的全长。没有时按主镜拼首条原声，缺音补静音，重叠段对原声交叉淡化。带原声的主镜变速须先按[声音设计](../../../06-声音设计/anime-sound-design/SKILL.md)制作成片总混。不会把图层声音自动混进去。
4. 用项目实际路径设置 `$plan`、未占用的 `$preview`，运行下列入口。预检失败时按镜头编号核对素材时长、曲线消耗、最后一镜、重叠和图层范围。预检读取计划和媒体信息，图形层还会载入字体或解码参考音轨，需另验实际画面。渲染保留源文件、旧计划和旧输出，产出 H.264/AAC MP4。用[审片流程](../../../09-精修与质量控制/anime-edit-review/SKILL.md)复核结果，保留可重跑 JSON。本地 MP4 不包含剪映原生轨道。

```powershell
& $py -I -B -X utf8 $wf edit $plan --check
& $py -I -B -X utf8 $wf edit $plan $preview
& $py -I -B -X utf8 $wf review $preview
```

操作实现见 [visual_edit.py](../scripts/visual_edit.py)。维护脚本时用同一 Python 运行 [关键帧及曲线测试](../../anime-motion-design/scripts/test_motion.py)、[蒙版与混合测试](../../anime-visual-effects/scripts/test_composite.py) 和 [工作流合成测试](../scripts/test_visual_edit.py)，均可直接用 `-I -B -X utf8` 启动。
