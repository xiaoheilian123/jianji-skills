# 第三方组件与可选资源

本项目的原创内容采用 [MIT 许可证](LICENSE)。下列第三方组件和资源需另行取得，并遵循各自的许可条款。发行包不附带用户素材、字体、语音模型、FFmpeg、Node.js 或 Blender。

| 用途 | 仓库中的依据 | 安装范围 |
| --- | --- | --- |
| Python 图像与信号处理 | [项目依赖](pyproject.toml) 和 [锁定版本](uv.lock) | uv 安装 Pillow、NumPy、SciPy。选择 `--vision` 时增加 OpenCV 和 ONNX Runtime。 |
| 视频解码、编码与探测 | [安装脚本](scripts/install.py) 和 [portable-ffmpeg-full](https://pypi.org/project/portable-ffmpeg-full/0.5.0/) | uv 按锁文件取得 Windows x64 的配套程序，解包在工具目录的 `.venv`。构建来源和许可见[上游说明](https://pypi.org/project/portable-ffmpeg/0.5.0/)及包内随附文件。仓库不打包这些二进制文件。 |
| 透明动效 | [Node 依赖](.agents/skills/07-字幕与视觉包装/anime-hyperframes/package.json) 和 [锁文件](.agents/skills/07-字幕与视觉包装/anime-hyperframes/package-lock.json) | 可选。HyperFrames 0.10.43 和 GSAP 3.15.1 由 npm 安装。锁文件含 registry.npmmirror.com 下载地址。三个嵌套入口转到本机安装的依赖文档。 |
| 参数化建模 | [Sculta 使用说明](.agents/skills/08-AI与三维制作/sculta/SKILL.md) | 可选。上游 [sculta-3d](https://github.com/wrong-nebula/sculta) 0.4.6 的包清单标注 GPL-3.0-or-later。本项目不附带其 WASM 或 JavaScript 程序。 |
| 三维场景 | [Blender 说明](.agents/skills/08-AI与三维制作/anime-blender/SKILL.md) | 可选。另行准备技能指定的便携版。 |
| 中文配音 | [资源清单](.agents/skills/06-声音设计/anime-voice-tts/resources/manifest.json) 和 [依赖清单](.agents/skills/06-声音设计/anime-voice-tts/requirements.txt) | 可选。GPT-SoVITS 引擎、基础权重、音色与参考音频需另备。 |

准备对外分享作品或模型时，分别核对所使用的片源、音乐、字体、音色、模型和第三方工具附带的使用说明与授权。文档中的片名与歌曲名仅用于说明剪辑方法。
