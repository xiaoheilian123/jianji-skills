# 按能力查找剪辑技能

[项目剪辑入口 jianji](../integration/jianji/SKILL.md) · 按 [Agent 安装指南](../INSTALL.md)接入项目后，可直接说“用 jianji 查看这段视频的时长”。它会调度下列专项技能，无需逐个安装。

[可选配置与检查](configuration.md) · 默认离线。`paths` 定位工程和输入，`audio`、`tools` 定位音效、音色、字体、Blender 和媒体工具。下文的查库、对账、正式打标、锁定和共享仅在启用帧库时适用。主动查样和共享另需各自的开关。

关键镜默认由 Agent 自主比选。策划时探索多种选镜和剪法，确认制作后再按同一段声音和前后镜做重点短样。只有用户明确想选时才把相应备选交给用户决定。保留新剪方案确认、已选内容、锁定项和逐版验收。修改前检查跨镜引用，锁定、换案或恢复某一镜的某一部件均另存记录。详见[关键镜比选与改版](../.agents/skills/01-导演与策划/anime-edit-director/references/关键镜比选与改版.md)。

**直接供材**　用户给出原片、目录或 BGM 时，从导演、剧情找镜头和声音设计开始，只使用这批文件。先用本地脚本核对素材，分镜可直接引用区间。导演按配置只读匹配技巧样片，不扩大取材范围。查库取材、归档和上传另按用户要求执行。生图需核对当前平台的参考图输入和结果保存能力，不能生图时单列封面缺口。按根目录 README 安装 uv 环境，作品目录内的创作记录可随作品迁移。

[按制作流程查找](../README.md#剪辑流程与-skills) · [组合剪法与续剪](../AGENTS.md#组合剪法与续剪) · [默认交付](../AGENTS.md#质量与交付)

想让镜头慢慢推近，从 **03 基础剪辑手法** 找运镜。想让人物留在前面、回忆在身后闪过，从 **04 独立剪辑手法** 找前景保留和连续快闪。想把这段接在旋转光带后面，从 **05 组合剪法与模板** 找交接方式。

| 按创作需求查找 | 按制作需求查找 |
| --- | --- |
| [01 导演与策划](#01-导演与策划) · 想好整片讲什么 | [02 素材管理](#02-素材管理) · 定位、取材、查库 |
| [03 基础剪辑手法](#03-基础剪辑手法) · 调整镜头、色彩、时间与图层 | [06 声音设计](#06-声音设计) · 本地中文配音、配乐、标拍、原声 |
| [04 独立剪辑手法](#04-独立剪辑手法) · 挑一个效果 | [07 字幕与视觉包装](#07-字幕与视觉包装) · 字幕、片名、封面 |
| [05 组合剪法与模板](#05-组合剪法与模板) · 拆用、衔接、开场 | [08 AI 与三维制作](#08-ai-与三维制作) · 生图、建模、渲染 |
| [09 精修与质量控制](#09-精修与质量控制) · 保留原版改片、核对交付 | [运行环境与可选工具](#运行环境与可选工具) · 安装与配置 |

23 个项目技能各列一次。点击中文名看操作与限制，英文名对应现有技能目录。编号只用于查找。下表列出各项的使用条件，本地媒体处理共用[剪辑环境](../.agents/skills/01-导演与策划/anime-edit-director/references/tools.md)，取材与验收沿用[项目约定](../AGENTS.md)。

从已核实的本地文件按需取帧，用户指定来源优先。全任务帧缓存默认 1 GiB，最高 4 GiB。禁止落盘保存 `.bgr` 等裸帧缓存。见[取帧与缓存](../AGENTS.md#取帧与缓存)。

## 01 导演与策划

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [漫剪导演](../.agents/skills/01-导演与策划/anime-edit-director/SKILL.md)<br>`anime-edit-director` | 整片目标、可用素材、配乐或已有版本 | 剧情向作品先给出人物、起因、选择和结果，按首次观看能否复述复核关键转折。逐段查手法、设计剪法再选镜，每个转场必须使用剪辑技巧。以[创意验收](../.agents/skills/01-导演与策划/anime-edit-director/references/创意验收.md)核对实际交付。[镜头方案](../.agents/skills/01-导演与策划/anime-edit-director/SKILL.md#镜头方案与确认)、整片制作、重剪或抖音文案。[按画面和剪法选音效](../.agents/skills/01-导演与策划/anime-edit-director/SKILL.md#按画面和剪法选音效)，说明原声、补声落点或留白。从构思和选镜起[逐段设计与复核剪辑技巧](../.agents/skills/01-导演与策划/anime-edit-director/SKILL.md#逐段设计与复核剪辑技巧)，尽可能运用适合的剪法，写明触发点、可见变化、交接或留白依据。按配置匹配可用看点，逐镜附本机素材和样片链接及区间 | 新剪和大幅重剪默认确认方案后执行，说“直接剪”可跳过等待。制作前核对片源与旧脚本的缓存依赖。可[组合或原创剪法](../.agents/skills/01-导演与策划/anime-edit-director/SKILL.md#按段落组合手法)，交方案前对照原画核实剪法设计，制作后对照镜头意图复核成片。可按[构图和色彩](../.agents/skills/02-素材管理/story-shot-finder/references/构图与色彩匹配.md)比较跨作品候选，结合前后动作复选。同曲重剪先核对素材版本与混音，按已确认的剧情保留必要对白，再按原画、镜内动作和段落核对改动。 关键镜默认由 Agent 自主比选，按需交用户决定。 |

[查询技巧样片](../.agents/skills/01-导演与策划/anime-edit-director/references/tools.md#技巧样片与素材链接)时，同名手法结合用途选看点。素材缺失、暂无匹配样片和帧库未核实分别说明。只要构思时可以说「给我两个不同的开头，只做方案」。已有成片想保留节奏再打磨，去 [09 精修与质量控制](#09-精修与质量控制)。

## 02 素材管理

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [剧情找镜头](../.agents/skills/02-素材管理/story-shot-finder/SKILL.md)<br>`story-shot-finder` | 人物、事件或台词，原片或字幕 | 原片文件、集数、起止时间和核实依据 | 只要位置时停在时间码。字幕命中后仍要核对画面。`shots rank` 可按色相、明暗布局和已核实的主体信息[排序候选](../.agents/skills/02-素材管理/story-shot-finder/references/构图与色彩匹配.md)，标出缺失项。可同时比较前后镜的亮区位置、运动方向、景别变化和遮挡阶段。 |
| [漫剪素材库](../.agents/skills/02-素材管理/anime-asset-library/SKILL.md)<br>`anime-asset-library` | 离线查分类、标注及检索，或按作品、人物与动作、时长或版本查库 | [样片发布回执和手法链接](../.agents/skills/02-素材管理/anime-asset-library/references/技巧样片.md)、候选与依据、素材版本、标签清单或验收记录 | [离线标签](../.agents/skills/02-素材管理/anime-asset-library/references/离线标签.md)可按人和区间记录，无需帧库。正式查库通过本机 HTTP 服务。先查本机索引，已发布版本以正式库为准。只查候选时只读，连接失败不自动切换库。按画风、原画细节和运动余量分组，分开记录片源限制和待核项。 |
| [素材裁切与归档](../.agents/skills/02-素材管理/source-clip-extractor/SKILL.md)<br>`source-clip-extractor` | 确认的原片区间或要找的可复用片段 | 独立片段、原片位置，按需提取原声或同步字幕 | 先核对已有素材。登记和速览沿用现有索引，入库按版本验收 |

**按目的区分**　查“这句对白在哪一集”用剧情找镜头。查“库里有哪些版本”用素材库。要“裁出这段并保留原声”用素材裁切。组合检索时，动作须由指定人物完成。

**素材验收**　成片认可后先列新增素材，由用户[逐版确认](../.agents/skills/02-素材管理/anime-asset-library/SKILL.md#素材验收与登记)。[存量素材](../.agents/skills/02-素材管理/anime-asset-library/SKILL.md#存量素材)可按作品或批次勾选，跨批确认。上传另需授权。

**打标与复核**　默认用内置 7 类、768 词，私有扩展及记录留在工具目录的 `.local/`。按正式库要求打标时，每批开始和交付前用 [`assetctl.py tags`](../.agents/skills/02-素材管理/anime-asset-library/SKILL.md#打标先同步正式词表)核对正式词表的版本、修订号和摘要。只生成正式标签表也用正式 UUID，无法核实最新版时暂停打标。用户在网页手工保存的标签直接生效，AI 生成或导入的候选标签须另行复核。

## 03 基础剪辑手法

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [分镜剪辑](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/SKILL.md)<br>`anime-storyboard-edit` | 已定位的镜头、声音落点和保留项 | 逐处记录转场手法、前镜退出、后镜承接及可见变化，预检输出实际帧界。含逐镜调色安排的镜头表、分镜计划、时间线或粗剪 | 区分原片、已裁片和成片时间。按[内存预算](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/SKILL.md#按需取帧与内存缓存)流式或分批解码。组合后重核帧界。按[局部帧](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/references/段落编排.md#动态窗切片与换人)编排动态窗、切片、人物冲入及独立遮片和光层。可把[播放器](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/references/visual-timeline.md#图形层)作为独立层跨镜保留。用 [beat_run](../.agents/skills/04-独立剪辑手法/anime-beat-motion/references/按拍分组与连续甩镜.md) 生成逐镜图层，预检实际帧界。用[整幕缩入相框](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/references/整幕缩入相框.md)逐帧嵌套，内层可定格或续播。 记录稳定镜头 ID 和跨镜依赖，支持按帧试剪与压前摘要。 |
| [运镜与转场](../.agents/skills/03-基础剪辑手法/anime-motion-design/SKILL.md)<br>`anime-motion-design` | 前后镜、画面锚点和动作落点 | 关键帧、速度曲线、转场及实际时长 | 带原声的主镜变速需按成片时间准备总混。估算原镜运动，为旋转预留覆盖范围，让速度峰落在清晰段。 |
| [色彩设计与逐镜调色](../.agents/skills/03-基础剪辑手法/anime-color-grading/SKILL.md)<br>`anime-color-grading` | 剧情与乐句、场景光源、人物受光和保留项 | 段落色彩方案、逐镜参数和调色前后对照 | 从策划、选镜开始，初剪即按场景和人物分别调色。单独重调色保留原剪法、声音和字幕时序。只要方案时不渲染。[发光 CCD](../.agents/skills/03-基础剪辑手法/anime-color-grading/references/发光CCD.md)按灯光和肤色试调。用相近原画的清晰帧试调亮度和色度，限制肤色与雾景的改动。 记录调色所在合成阶段和受影响的引用帧。 |
| [画面特效与合成](../.agents/skills/03-基础剪辑手法/anime-visual-effects/SKILL.md)<br>`anime-visual-effects` | 底片、图层、处理区间，按需提供遮罩 | 应用 `grade`、LUT 和光影，输出独立透明层或合成画面 | 按用途选择已有遮罩、手绘轮廓、抠像或跟踪，专项依赖见下表。可独立调[圆周拖影](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/圆周拖影.md)、[径向光效、光圈散景](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/径向光效与光圈散景.md)，拆用[收屏和星芒](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/收屏与星芒.md)。可单用[扩圈](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/光圈晕开.md)、[镜头眩光](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/晴天光线.md)和[胶片纹理](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/胶片质感.md)。独立脚本可做[霜雪、撕裂和白框收光](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/纹理揭幕与撕裂.md)、[漫画局部运动与战斗光效](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/漫画分层与战斗光效.md)。 拆用[卡面方格、笔刷、卷页与点击开窗](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/图集转场.md)，独立逐帧合成。可用[同帧遮罩](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/人物回色.md)单独让人物回色，按镜控制入焦和出焦。缩图前提取点光源，分开调节光圈、辉光和整体提亮。[相册光效与飞溅](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/相册光效与飞溅.md)可单用旋云、彩虹、形状聚散、环境飘粒及定格人物液滴。可生成[随缩放速度变化的径向拖影和翻转花瓣](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/翻转花瓣与回拉拖影.md)。 |

### 从一个具体动作开始

| 基础操作 | 可以这样说 | 查看方法 |
| --- | --- | --- |
| 剪接与时间线 | 抬头后切到对方，保留抬头前的迟疑 | [顺切与精剪](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/SKILL.md#从顺切到精剪) · [镜头与图层的时间](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/references/visual-timeline.md) |
| 运镜与关键帧 | 以眼睛为中心缓慢推近，抬眼时停住 | [锚点、位移、缩放、旋转与缓动](../.agents/skills/03-基础剪辑手法/anime-motion-design/SKILL.md#写入计划) |
| 空间运镜 | 沿路面向前推，让地砖和两侧墙面共用一个消失点 | [手动相机与空间投影](../.agents/skills/03-基础剪辑手法/anime-motion-design/references/空间投影.md) · [地面相机跟踪](../.agents/skills/08-AI与三维制作/anime-blender/references/地面相机跟踪.md) |
| 时间控制 | 接触前加速，接触时放慢，回到原速 | [速度与动作落点](../.agents/skills/03-基础剪辑手法/anime-motion-design/SKILL.md#保留落点的微调) · [定格与往返](../.agents/skills/04-独立剪辑手法/anime-beat-motion/SKILL.md#先定节奏和动作) |
| 转场 | 手势匹配时硬切，回忆入口短叠化，前景经过时遮挡换景 | [按画面选转场](../.agents/skills/03-基础剪辑手法/anime-motion-design/SKILL.md#怎么选) · [遮挡与叠影](../.agents/skills/03-基础剪辑手法/anime-visual-effects/SKILL.md#选择合成方式) |
| 蒙版与合成 | 只让右半边出现回忆，边缘柔和，人物一直在上层 | [图层与蒙版](../.agents/skills/03-基础剪辑手法/anime-visual-effects/SKILL.md#图层与蒙版) · [单侧动态回忆](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/references/段落编排.md#单侧动态回忆) |
| 动态遮罩 | 让窗口四角随镜头移动，或用灰度视频控制画面显隐 | [动态四角与空间平面](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/空间蒙版.md) · [灰度或 Alpha 轨道遮罩](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/动态轨道遮罩.md)需与原画逐帧对齐，尺寸、帧率和帧数一致 |
| 抠像与跟踪 | 从连续镜头里分离人物，或跟随已画好的轮廓 | [自动抠像](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/自动人像抠像.md)需 RVM 权重、ONNX Runtime 和 OpenCV。[光流跟踪](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/人物遮罩跟踪.md)需首帧遮罩和 OpenCV |
| 色彩与光影 | 让云层更通透，保留逆光下的肤色和发丝 | [逐镜调色示例](../.agents/skills/03-基础剪辑手法/anime-color-grading/references/逐镜调色与肤色保护.md) · [调色与光影](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/picture-effects.md#调色与光影) · [局部保色](../.agents/skills/03-基础剪辑手法/anime-visual-effects/SKILL.md#选择合成方式) |
| 景深与运动效果 | 背景虚一点，快速挥手时带短残影 | [分层失焦](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/picture-effects.md#分层失焦) · [运动模糊和残影](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/picture-effects.md#运动模糊和残影) |
| 文字与声音 | 字幕淡入，台词起音前压低配乐 | [字幕动画](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/SKILL.md#字幕动画) · [混音与试听](../.agents/skills/06-声音设计/anime-sound-design/SKILL.md#设计与试听) |

## 04 独立剪辑手法

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [剪辑风格分析](../.agents/skills/04-独立剪辑手法/anime-edit-style/SKILL.md)<br>`anime-edit-style` | 教程、参考片、指定手法或画面目标 | 拆解、适用条件、可替换的层与组合建议 | [X 型开场](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/X型开场.md)可拆用。只分析不收录。明确收录时先查重并复用，自动生成缺少的独立、衔接与整套动态示例，启用共享后[上传并回查导演看点](../.agents/skills/02-素材管理/anime-asset-library/references/技巧样片.md)。按乐句选用[群像接力](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/群像接力.md)，可只借一环。可拆用[斜切扩圈](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/斜切光圈扩散.md)、[放映机](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/有声放映机与发光CCD.md)、[黑胶播放器](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/黑胶播放器入场.md)和[晴天光线](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/晴天光线与彩斑.md)。可选[跨作品同句反转](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/跨作品同句反转.md)和[双人宿敌对战](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/双人宿敌对战卡点.md)。 可选[同角色多画风图集](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/同角色多画风图集.md)，查看四卡、补格与转场样片。[双高潮风景群像 MAD](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/双高潮风景群像MAD.md)可拆用散景换焦、人物回色与闪黑接闪白。同曲复剪可对照两个高潮的换焦、动作和光色落点。从[手账式动态相册](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/手账式动态相册.md)拆用照片巡游、图文随动和四种交接。可按段落选择 16 项手法和 4 种衔接。对照[全屏回拉式回忆快闪](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/全屏回拉式回忆快闪.md)安排正脸对位、固定中心减速、短叠化和密集段提亮。有可用样片时按手法名查询并核对适用区间。区分实质不同的剪法候选与参数微调。 |
| [节奏卡点运镜](../.agents/skills/04-独立剪辑手法/anime-beat-motion/SKILL.md)<br>`anime-beat-motion` | 真实拍点、清晰动作或图片序列 | 逐拍运镜、翻卡、闪入、往返或人物提前入场 | 提前入场需可分离主体，往返只用于可逆动作，按预算分批取帧并逐帧编码。可单独设滑入缓动和方向拖影，或[绑定换底帧](../.agents/skills/04-独立剪辑手法/anime-beat-motion/references/人物冲入与换底.md)。按[实际拍点分组](../.agents/skills/04-独立剪辑手法/anime-beat-motion/references/按拍分组与连续甩镜.md)，核对角色交替，可在换组时连续甩镜。可[逐镜换焦、压暗或提亮](../.agents/skills/04-独立剪辑手法/anime-beat-motion/references/按拍分组与连续甩镜.md#连续换焦与明暗快切)，保留清晰段。分开检查切镜、动作、入焦、速度、光色与景别的落点，报告实际偏帧。用[中心套图快闪](../.agents/skills/04-独立剪辑手法/anime-beat-motion/references/中心套图快闪.md)按帧换图，末图回清。按主图落点排[全屏回拉与白闪](../.agents/skills/04-独立剪辑手法/anime-beat-motion/references/全屏回拉与白闪.md)，用正脸精修脚本输出固定光心的逐帧图层，按眼位、拍距调整交叠与白前减速。 |
| [蒙版卡点](../.agents/skills/04-独立剪辑手法/anime-mask-beat/SKILL.md)<br>`anime-mask-beat` | 画面序列、窗口位置、拍点与所需前景 | [X 型交叉揭幕](../.agents/skills/04-独立剪辑手法/anime-mask-beat/references/X型交叉揭幕.md)、拼贴、光带、分屏、几何揭幕、时钟或[方块隧道与光门](../.agents/skills/04-独立剪辑手法/anime-mask-beat/references/方块隧道.md) | 各自核对素材余量和层次。多段衔接由分镜编排。支持[动态窗接管](../.agents/skills/04-独立剪辑手法/anime-mask-beat/references/动态窗与接管.md)和[切片回拼](../.agents/skills/04-独立剪辑手法/anime-mask-beat/references/切片错位回拼.md)，区分多路素材和同一条运动。纵向开幕复用[切片回拼](../.agents/skills/04-独立剪辑手法/anime-mask-beat/references/切片错位回拼.md)。 |
| [人物转身衔接](../.agents/skills/04-独立剪辑手法/anime-turn-cut/SKILL.md)<br>`anime-turn-cut` | 起势到落定的连续动作、脸与肩的方向 | 动作匹配、入出点和切点建议 | 单张侧脸无法判定转向，按动作阶段和眼位复核 |
| [纸片分层场景](../.agents/skills/04-独立剪辑手法/anime-parallax-scene/SKILL.md)<br>`anime-parallax-scene` | 同画幅透明人物与前后景，或照片、位置与相机落点 | 多幕 2.5D 视差、错时入场和焦点变化 | 纸片分层用全幅图层。单人提前滑入用节奏卡点运镜。[空间照片编排](../.agents/skills/04-独立剪辑手法/anime-parallax-scene/references/空间照片编排.md)支持挂照巡游、螺旋收束、镜像接边和弧形照片墙。 |

### 按画面目的选取 101 项手法

| 目的 | 可单独使用的手法 |
| --- | --- |
| 人物表现 · 8 | [半脸对位](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/半脸对位.md)、[提前入场](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/提前入场.md)、[前景保留](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/前景保留.md)、[动作触发回忆](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/动作触发回忆.md)、[转身换场](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/转身换场.md)、[回眸接力](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/回眸接力.md)、[人物回色](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/人物回色.md)<br>[轮廓液滴飞溅](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/人物表现/轮廓液滴飞溅.md) |
| 节奏编排 · 15 | [非等距标拍](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/非等距标拍.md)、[横向波形](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/横向波形.md)、[特写停顿](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/特写停顿.md)、[曲线变速](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/曲线变速.md)、[正倒放往返](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/正倒放往返.md)、[整镜闪入](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/整镜闪入.md)、[连续快闪](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/连续快闪.md)、[交替渐显](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/交替渐显.md)、[局部黑白闪帧](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/局部黑白闪帧.md)<br>[乐句接力](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/乐句接力.md)<br>[放映机声](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/放映机声.md)<br>[四拍分组强化](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/四拍分组强化.md)、[连续甩镜](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/连续甩镜.md)<br>[中心套图快闪](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/中心套图快闪.md)、[连续减速回拉叠化](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/节奏编排/连续减速回拉叠化.md) |
| 蒙版展示 · 25 | [X 型交叉揭幕](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/X型交叉揭幕.md)、[自由拼贴](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/自由拼贴.md)、[双屏对照](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/双屏对照.md)、[单侧动态回忆](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/单侧动态回忆.md)、[四分屏留图](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/四分屏留图.md)、[旋转光带](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/旋转光带.md)、[时钟揭幕](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/时钟揭幕.md)<br>[分块显现](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/分块显现.md)、[留缝条带](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/留缝条带.md)、[异形拼块](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/异形拼块.md)、[几何开合](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/几何开合.md)、[新增区闪白](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/新增区闪白.md)<br>[羽化外框](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/羽化外框.md)、[边缘发光](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/边缘发光.md)、[动态电光框](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/动态电光框.md)、[扫光与脉冲](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/扫光与脉冲.md)<br>[动态开窗](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/动态开窗.md)、[切片错位回拼](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/切片错位回拼.md)、[对向收屏](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/对向收屏.md)<br>[对角斜切](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/对角斜切.md)、[光圈晕开](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/光圈晕开.md)<br>[霜雪侵蚀揭幕](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/霜雪侵蚀揭幕.md)、[故障撕裂](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/故障撕裂.md)<br>[笔刷涂抹揭幕](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/笔刷涂抹揭幕.md)<br>[旋云穿场](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/蒙版展示/旋云穿场.md) |
| 空间表现 · 41 | [圆周拖影](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/圆周拖影.md)、[分层入场](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/分层入场.md)、[视差换景](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/视差换景.md)、[焦点交接](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/焦点交接.md)<br>[同源前后景](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/同源前后景.md)、[旋转抽卡](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/旋转抽卡.md)、[卡片翻转](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/卡片翻转.md)<br>[微晃](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/微晃.md)、[局部扭曲闪入](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/局部扭曲闪入.md)、[动态色差](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/动态色差.md)<br>[透视路面](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/透视路面.md)、[墙顶错时显现](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/墙顶错时显现.md)、[光门](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/光门.md)<br>[径向模糊](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/径向模糊.md)、[径向色散](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/径向色散.md)、[光圈散景](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/光圈散景.md)、[星芒闪光](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/星芒闪光.md)<br>[圆环放大](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/圆环放大.md)、[镜头眩光](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/镜头眩光.md)、[胶片颗粒](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/胶片颗粒.md)、[胶片划痕](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/胶片划痕.md)、[放映明暗起伏](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/放映明暗起伏.md)、[发光CCD](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/发光CCD.md)<br>[漫画分层运动](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/漫画分层运动.md)、[蓄力与放电](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/蓄力与放电.md)、[漫画冲击帧](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/漫画冲击帧.md)<br>[卡面动态方格](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/卡面动态方格.md)、[弧面卷页](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/弧面卷页.md)、[鼠标点击弹性开窗](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/鼠标点击弹性开窗.md)<br>[整幕缩入相框](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/整幕缩入相框.md)、[空间照片巡游](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/空间照片巡游.md)、[绳夹挂照](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/绳夹挂照.md)、[螺旋照片阵列](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/螺旋照片阵列.md)、[弧形照片墙](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/弧形照片墙.md)<br>[镜像接边](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/镜像接边.md)、[沿线贴纸运动](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/沿线贴纸运动.md)、[彩虹弧光](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/彩虹弧光.md)、[轮廓粒子聚散](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/轮廓粒子聚散.md)、[环境飘粒](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/环境飘粒.md)、[缩放联动径向模糊](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/缩放联动径向模糊.md)、[翻转花瓣飘落](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/空间表现/翻转花瓣飘落.md) |
| 文字表现 · 12 | [短词快闪](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/短词快闪.md)、[跨镜歌词](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/跨镜歌词.md)、[故障聚字](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/故障聚字.md)、[环形文字](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/环形文字.md)<br>[黑胶播放器](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/黑胶播放器.md)<br>[作品信息条](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/作品信息条.md)、[打字机对白](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/打字机对白.md)<br>[图文随动](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/图文随动.md)、[手账气泡](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/手账气泡.md)、[放射标签](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/放射标签.md)、[双语歌词同步扫色](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/双语歌词同步扫色.md)、[逐字星芒闪烁](../.agents/skills/04-独立剪辑手法/anime-edit-style/techniques/文字表现/逐字星芒闪烁.md) |

不确定素材是否合适时，先查[素材适用条件](../.agents/skills/04-独立剪辑手法/anime-edit-style/SKILL.md#素材适用条件)。每个条目的末尾给出实现或验证依据，组合后的实际效果还要看交接处。

## 05 组合剪法与模板

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [开场设计](../.agents/skills/05-组合剪法与模板/anime-intro-design/SKILL.md)<br>`anime-intro-design` | 选定模板、正片规格、首镜和接入点 | 独立片头预览，要求合片时另存新版 | 先核对正片版本、帧率与音画接点。可用 X 型开场，模板条件见下方说明 查看模板样片。 |

### 22 套完整剪法与 28 种衔接

| 想呈现的画面 | 可拆用的完整剪法 | 两段怎么接 |
| --- | --- | --- |
| 快唱逐张回拉，长音保留表情 | [全屏回拉式回忆快闪](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/全屏回拉式回忆快闪.md) | [闪白撤立绘接长镜头](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/闪白撤立绘接长镜头.md)，复核面部对位和闪白次数 |
| 让上一幕变成相册里的照片，沿歌词巡游 | [手账式动态相册](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/手账式动态相册.md) | [连续缩景接人物入场](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/连续缩景接人物入场.md)、[旋云接照片巡游](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/旋云接照片巡游.md)、[照片墙闪白接螺旋](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/照片墙闪白接螺旋.md)、[套图快闪接粒子定格](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/套图快闪接粒子定格.md) |
| 银光交会后沿斜缝揭开主体 | [X 型开场](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/X型开场.md) | [斜切爆开接圆周拖影](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/斜切爆开接圆周拖影.md) |
| 两次风景高潮，中段回到人物 | [双高潮风景群像 MAD](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/双高潮风景群像MAD.md) | [散景换焦](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/散景换焦.md)、[闪黑接闪白](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/闪黑接闪白.md) |
| 用不同画风介绍同一角色 | [同角色多画风图集](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/同角色多画风图集.md) | [四张翻卡依次落位](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/四张翻卡依次落位.md)、[灰底彩窗相向滑入](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/灰底彩窗相向滑入.md) |
| 两句铺垫后借同一个线索转折 | [跨作品同句反转](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/跨作品同句反转.md) | [黑场旁白接对角揭幕](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/黑场旁白接对角揭幕.md) |
| 两人同拍回应、画风交接 | [双人宿敌对战卡点](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/双人宿敌对战卡点.md) | [漫画接动画](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/漫画接动画.md) |
| 斜缝展开后从中心恢复清晰 | [斜切光圈扩散](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/斜切光圈扩散.md) | [斜切接扩圈](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/斜切接扩圈.md) |
| 回忆放映、唱片提示或日光氛围 | [有声放映机与发光CCD](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/有声放映机与发光CCD.md)、[黑胶播放器入场](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/黑胶播放器入场.md)、[晴天光线与彩斑](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/晴天光线与彩斑.md) | 机械声随窗口启停，播放器独立跨镜，太阳被遮时收光 |
| 分人物按乐句轮换，局部放大或重新拼齐 | [群像接力](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/群像接力.md) | [多窗接整镜](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/多窗接整镜.md)、[人物冲入接换底](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/人物冲入接换底.md)、[散景换焦](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/散景换焦.md)、[收屏接星芒](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/收屏接星芒.md) |
| 路面逐块铺开，穿过光门换景 | [方块隧道与光门](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/方块隧道与光门.md) | [穿门接换景](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/穿门接换景.md)时，门芯遮满四角后再切，后镜的[曝光与偏移](../.agents/skills/03-基础剪辑手法/anime-visual-effects/references/picture-effects.md#光门后的曝光与偏移)分别回落 |
| 翻牌揭晓人物 | [卡片翻转卡点](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/卡片翻转卡点.md) | [抽卡接翻面](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/抽卡接翻面.md) |
| 从现实切到往事 | [信物触发单侧回忆](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/信物触发单侧回忆.md)、[旋转光带快闪开场](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/旋转光带快闪开场.md)、[人物回忆快闪](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/人物回忆快闪.md) | [信物接单侧回忆](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/信物接单侧回忆.md)、[光带转人物回忆](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/光带转人物回忆.md) |
| 多图拼贴后换底 | [Counter Attack 卡点](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/CounterAttack卡点.md) | [拼贴接分块换底](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/拼贴接分块换底.md)、[人物前景接分块](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/人物前景接分块.md)、[特写停顿接闪入](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/特写停顿接闪入.md) |
| 对照、分屏和揭幕 | [四分屏回忆卡点](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/四分屏回忆卡点.md)、[几何揭幕与双屏对照](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/几何揭幕与双屏对照.md) | [双屏转四格](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/双屏转四格.md)、[几何开合接力](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/几何开合接力.md)、[人物入场接扫光](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/人物入场接扫光.md) |
| 时间流逝与动作重音 | [时钟与纸片场景](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/时钟与纸片场景.md)、[牵丝戏变速卡点](../.agents/skills/04-独立剪辑手法/anime-edit-style/references/牵丝戏变速卡点.md) | [时钟转纸片场景](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/时钟转纸片场景.md)、[回眸接变速卡点](../.agents/skills/04-独立剪辑手法/anime-edit-style/combinations/回眸接变速卡点.md) |

先确定要[顺接、叠加、连续过渡还是只在窗口里换图](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/references/段落编排.md#四种组合关系)，再用[分镜编排](../.agents/skills/03-基础剪辑手法/anime-storyboard-edit/SKILL.md#组合或替换段落)锁定拍点、主镜和共享前景。上表按画面目的归类，衔接可跨行选用。

### 3 套独立开场模板

- [X 型开场](../.agents/skills/05-组合剪法与模板/anime-intro-design/templates/x-reveal/guide.md)以首帧制作交叉银光和星点弧线，支持独立关闭圆周拖影、曝光增强或合成音。
- [旋转抽卡](../.agents/skills/05-组合剪法与模板/anime-intro-design/templates/card-draw/guide.md)用于选中一张牌再揭晓首镜。只需翻面时可单用上面的卡片翻转。
- [Codex 电脑端](../.agents/skills/05-组合剪法与模板/anime-intro-design/templates/codex-desktop/guide.md)模拟输入指令、点击进入正片，需核对桌面字体与本地渲染依赖。

按[开场目录](../.agents/skills/05-组合剪法与模板/anime-intro-design/index.md)取用模板。只看开场就交独立预览，明确要求合片时再接指定正片。

## 06 声音设计

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [本地中文配音](../.agents/skills/06-声音设计/anime-voice-tts/SKILL.md)<br>`anime-voice-tts` | 指定音色和中文台词，例如“用曼波的声音读这句开场白” | 离线合成的独立 WAV 人声 | 仅按明确的角色配音或旁白合成请求使用。用配置的剪辑 Python 在独立进程中加载 `.local/gpt-sovits` 专用依赖，压缩包和音色模型保存在 `audio.voice_dir` 指定的目录。核听后按实际起音、停顿和收尾对时，需要混音时交给声音设计。 |
| [声音设计](../.agents/skills/06-声音设计/anime-sound-design/SKILL.md)<br>`anime-sound-design` | 实际音轨、要保留的对白和落点 | 选曲、拍点分组、音效候选、声音时间表、分轨、总混或波形 | [本地音效库](../.agents/skills/06-声音设计/anime-sound-design/references/本地音效库.md)可查 CC0 音效，按起音或最响点生成分轨事件。标拍用 NumPy、SciPy。配乐中夹带的异作对白须按来源核对。可合成[科幻开场声](../.agents/skills/06-声音设计/anime-sound-design/references/科幻开场声.md)，可按帧生成[放映机声](../.agents/skills/06-声音设计/anime-sound-design/references/放映机声.md)，另混独立音效轨。 记录混音版本、声音落点、尾响与跨镜依赖。 |

只需要拍点时，可单做[非等距标拍与分组](../.agents/skills/06-声音设计/anime-sound-design/SKILL.md#非等距标拍和分组)。要让音乐停下、原声接进来，先核对[配乐与对白来源](../.agents/skills/06-声音设计/anime-sound-design/SKILL.md#指定配乐与对白来源)，再安排[分轨与总混](../.agents/skills/06-声音设计/anime-sound-design/SKILL.md#生成分轨)。

## 07 字幕与视觉包装

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [歌词字幕与包装](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/SKILL.md)<br>`anime-lyric-design` | 已核实的文字与时序，或定稿画面和封面要求 | SRT、透明字轨、字幕合成、片名、署名或封面 | 画面排字需字体，透明字轨需支持 qtrle 的 FFmpeg。只改字幕保留底片和混音。可生成[黑胶播放器](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/references/黑胶播放器.md)透明图层。可按需生成[作品信息条和打字机对白](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/references/作品条与打字机对白.md)独立透明层。[动态相册图文](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/references/动态相册图文.md)可让题字随照片运动，生成气泡、放射标签和路径贴纸。快唱到长音可拆用[双语扫色与逐字星芒](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/references/双语扫色与逐字星芒.md)，输出透明字带。 记录字轨样式版本、可见区间和叠加顺序。 |
| [HyperFrames 局部动效](../.agents/skills/07-字幕与视觉包装/anime-hyperframes/SKILL.md)<br>`anime-hyperframes` | 锁画后的字组、坐标、起止帧和图形要求 | 水波、红线、光点等透明动效和局部对照 | 需整数帧率、Node.js、本地 CLI 和匹配浏览器。普通字幕无需启动 |

[视频署名](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/SKILL.md#视频署名)启用时在配置位置全程保留一枚。单片保留片名，动漫混剪默认不加片名。[抖音封面](../.agents/skills/07-字幕与视觉包装/anime-lyric-design/SKILL.md#抖音封面)默认共用一张底图，片名版加片名，启用署名时另加左上角 Logo，无标版保留无字纯图。

HyperFrames 自带的[动效制作](../.agents/skills/07-字幕与视觉包装/anime-hyperframes/skills/hyperframes/SKILL.md)、[命令行工具](../.agents/skills/07-字幕与视觉包装/anime-hyperframes/skills/hyperframes-cli/SKILL.md)和[素材处理](../.agents/skills/07-字幕与视觉包装/anime-hyperframes/skills/media-use/SKILL.md)随局部动效使用，不计入项目技能总数。

## 08 AI 与三维制作

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [AI 生图与改图](../.agents/skills/08-AI与三维制作/anime-image-gen/SKILL.md)<br>`anime-image-gen` | 画面要求或参考图，封面先选定稿帧 | 静帧、补画、分层素材或无字封面底图 | 生成依赖宿主内置生图工具。指定原画或已有底图时直接交包装 |
| [Sculta 三维建模](../.agents/skills/08-AI与三维制作/sculta/SKILL.md)<br>`sculta` | 尺寸、结构描述或参考图 | 可编辑几何模型、模型文件或视图 | 需 Node.js 及另装的 sculta-3d 0.4.6。适合按尺寸制作道具与零件 |
| [Blender 三维场景与渲染](../.agents/skills/08-AI与三维制作/anime-blender/SKILL.md)<br>`anime-blender` | 静态 GLB、已保存的工程或场景要求 | 材质、灯光、镜头、可编辑工程或渲染图 | 使用项目内 Blender 4.5.18 LTS 及自带 Python。续作另存版本 |

只需排版时，直接把已有底图交给[字幕与视觉包装](#07-字幕与视觉包装)。需要按尺寸建模时先做几何模型，再按需把静态 GLB 交给 Blender 布光和渲染。

要让方块路面跟随原镜推进，先看能否[从地面特征反求相机](../.agents/skills/08-AI与三维制作/anime-blender/references/地面相机跟踪.md)。镜头焦距须固定且已知，地面须平坦、静止，有足够纹理供标定和跟踪。逐帧轨迹可用于隧道编排，也可导入 Blender 生成只含相机和关键帧的工程。地面不可靠时改用[手动空间运镜](../.agents/skills/03-基础剪辑手法/anime-motion-design/references/空间投影.md)。

## 09 精修与质量控制

| 技能与入口 | 准备什么 | 可以拿到什么 | 使用条件 |
| --- | --- | --- | --- |
| [成片精修](../.agents/skills/09-精修与质量控制/anime-edit-polish/SKILL.md)<br>`anime-edit-polish` | 指定版本、保留项和要处理的瑕疵 | 另存精修版及改动前后对照 | 从同版片源按需重取，沿用已确认的调色，不重复套色。保留未要求变化的镜序、拍点、时长、混音和字幕时序。按需做[Anime4K 两倍超分与同镜选择性补帧](../.agents/skills/09-精修与质量控制/anime-edit-polish/references/画质增强与选择性补帧.md)，核对线条和遮挡。先比较同帧线条，再用留出的真实中间帧检查补帧误差。 按镜头和部件锁定、换案、回退并保留旧版。 |
| [审片与版本核对](../.agents/skills/09-精修与质量控制/anime-edit-review/SKILL.md)<br>`anime-edit-review` | 待查成片，按需给对照版本、分轨和字幕 | 正式成片由两名独立 Agent 分别对照技巧和盲看观感，逐个转场留实见证据并复验问题。带时间码的问题、技术检查与版本差异 | 从初剪起[逐段检查剪法与动作流畅性](../.agents/skills/09-精修与质量控制/anime-edit-review/SKILL.md#逐段检查剪法与流畅性)，[对照动作核听音效](../.agents/skills/09-精修与质量控制/anime-edit-review/SKILL.md#逐版音效复核)是否遗漏、重复、错位或盖住对白，复查肤色、明暗和跨镜颜色，核对本次无新增或改写的裸帧缓存。只审片时不改文件。按同一时间窗比较入出镜亮差、连续清晰时长与白峰，复看出焦过早和提亮过强的镜头。 核对候选短样、锁定区和压前逐帧变化。 |

每次导出后对实际成片做[全片软硬解码逐帧比对](../.agents/skills/09-精修与质量控制/anime-edit-review/SKILL.md#每次剪完都检查软硬解码)。解码、时序、画面检查和核听分别记录。要核实“只换了字幕，镜头和声音没动”，按[精修前后核对](../.agents/skills/09-精修与质量控制/anime-edit-review/SKILL.md#精修前后核对)比较帧时序和音频包，再看实际画面确认字幕已经合成。

## 运行环境与可选工具

[本机剪辑工具](../.agents/skills/01-导演与策划/anime-edit-director/references/tools.md) · [Python 环境清单](../.agents/skills/01-导演与策划/anime-edit-director/assets/environment.yml) · [帧库连接](../.agents/skills/02-素材管理/anime-asset-library/references/config.md) · [HyperFrames 环境](../.agents/skills/07-字幕与视觉包装/anime-hyperframes/references/runtime.md)

[返回能力目录](#按能力查找剪辑技能) · [按制作流程查找](../README.md#剪辑流程与-skills) · [手法索引](../.agents/skills/04-独立剪辑手法/anime-edit-style/index.md)
