# 发光 CCD 试色

夜景灯点、落日水面或背光白衣需要柔亮边缘时，先选同一时刻的干净原帧。以下是 [有声放映机与发光 CCD](../../../04-独立剪辑手法/anime-edit-style/references/有声放映机与发光CCD.md) 中可以拆用的 `effects` 对象。数值用于试色，未标定剪映滤镜。

```json
{
  "grade":{"contrast":1.08,"temperature":0.09,"saturation":0.94,"exposure":-0.08},
  "glow":{"threshold":0.62,"radius":0.024,"intensity":0.45},
  "vignette":{"radius":0.87,"intensity":0.39}
}
```

1. 先看冷暖交界、暗部和白点。示例略压曝光、微暖、收饱和，保留水面色差。蓝调夜景先撤暖色。已有校色时在原参数上调整，避免覆盖现有 LUT。
2. 按 [辉光和暗角](../../anime-visual-effects/references/picture-effects.md#调色与光影) 让亮处向四周轻微扩散。灯牌或眼白并成一片就抬阈值、降强度。暗景把暗角减弱或关闭，肤色单独保护。
3. 对照同帧原画检查轮廓、眼神光和暗发，再连看最亮、最暗与切点。需要放映质感时另加 [胶片纹理](../../anime-visual-effects/references/胶片质感.md)，字幕和署名保持干净。HDR 先核实转换，参数只试过 8 位 SDR 样片。

[返回逐镜调色](../SKILL.md)
