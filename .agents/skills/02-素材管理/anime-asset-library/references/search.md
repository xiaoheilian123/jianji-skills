# 组合查询和预览

从[入口](../SKILL.md)设置 `$py`、`$ctl`。默认查本机索引。加 `--profile live` 查正式库当前主版。只有净尾版或其他附件时可能零命中，改用 `show --profile live --code <编号>`。流畅预览只供粗选，证据和下载均锁定原片，精确帧用本机同版文件核对 PTS。单独使用快捷参数、`--query`（UTF-8 JSON 文件）或 `--query-json`，不要混用。`--limit` 只影响返回数，`total` 为完整命中数。示例中的角色甲、角色乙按实际人物名称替换。

```powershell
& $py -I -B -X utf8 $ctl search --person 角色甲 --action 回头 --action 转身
& $py -I -B -X utf8 $ctl search --text '角色甲 回头'
& $py -I -B -X utf8 $ctl search --person 角色甲 --resolution-tier 4K
& $py -I -B -X utf8 $ctl search --text '4K 宽银幕'
& $py -I -B -X utf8 $ctl search --resolution 3840x2160
& $py -I -B -X utf8 $ctl search --query-json '{"people":[{"name":"角色甲","all_action":["微笑"]},{"name":"角色乙","all_action":["回头"]}]}'
& $py -I -B -X utf8 $ctl search --query-json '{"people":[{"name":"角色甲","any_action":["转身","转头"],"exclude_marked":["闭眼"]}],"duration_us":[1000000,2000000],"prefer":["external_subtitle"]}'
```

| 字段 | 语义 |
| --- | --- |
| `code`、`work`、`episode`、`codec` | 精确文本，跨字段求交。作品和集号按目录原值填写 |
| `resolution_tier`、`resolution` | 前者为检索分组，后者按精确宽高匹配，接受 `x`、`X`、`×`。可与作品、人物、动作和字幕叠加 |
| `text`、`cue` | 前者按空白拆词，不区分大小写。每个词都要在同一片段的原始关键词、人物及别名、已确认出现的标签及别名、分辨率中至少命中一处。后者查该片段内的外挂字幕文本，返回片内起止微秒 |
| `people` | 数组内每组绑定不同人物。同组支持 `person_id`、`name`、`stage`、`emotion` 与下面的动作条件。使用角色名或已有别名，遇重名再限定作品 |
| `all_action`、`any_action` | 分别要求全中或至少中一项。顶层条件另建一个不限姓名的人物组。要求某人做动作时把条件写进他那一组 |
| `exclude_marked`、`require_absent` | 写在人物组内。前者排除已知出现，未标也会保留。后者要求该人物有全片已复核的缺席证据，未知不能入选 |
| `scene_all`、`scene_any` | 场景标签全部满足或任一满足，和人物条件同时成立 |
| `simultaneous` | 默认 false，只要求同片段。true 要求动作或场景有已知帧区间且相交，区间首含尾不含。仅姓名或无时段证据无法证明同时 |
| `duration_us`、`duration_scope` | 闭区间整数微秒，默认 `segment` 片段，可用 `file` 整个文件 |
| `require_subtitle`、`prefer` | 布尔值筛有无外挂字幕。`["external_subtitle"]` 只优先展示带字幕结果 |
| `review_state` | 只接受 `confirmed`。未知标签、类型不符、未定义字段返回输入错误 |

## 分辨率与画幅

`resolution` 是宽×高，`resolution_label` 用于展示，`resolution_tier` 仅用于剪辑分组。以下为项目约定，竖屏按交换后的边长归类，精确搜索区分方向。卡片、目录和预览共用同一套规则。

| 实际尺寸 | 显示名 | 搜索分组 |
| --- | --- | --- |
| 1920×1080 | 1080p | 1080p |
| 2048×1080 | DCI 2K | 2K |
| 2560×1440 | QHD | 2K |
| 3840×2160 | 4K UHD | 4K |
| 4096×2160 | DCI 4K | 4K |
| 3840×1608 等 3840、4096 宽且高度低于 2160 的视频 | 4K 宽银幕 | 4K |

要 16∶9 的 4K 画布就用 `--resolution 3840x2160`。按 `--text QHD` 或 `--text 1440p` 找 QHD。异常尺寸标未知，其他有宽高的非标准尺寸显示原值。只由像素尺寸不能判断原生清晰度、插值、扫描方式或黑边。主版读取清单，历史和净尾在本机详情缺值时只探测该版本的视频流。旧共享版本无宽高记录时显示未知。

## 运动余量与画风核对

查到可用版本后，先按用途筛镜。给导演的每条候选在原有编号、版本和时间码旁标出采用理由或缺口，未知项留空并注明待核实。以下信息只用于本片选镜，不能作为新增检索参数或正式词条。

1. **动作余量**　连看起势、接触或转向、落定三个位置，按源文件实际显示时间记录。用同镜头内最早、最晚可用时间减算接触前后可用秒数。前后分别与[按拍分镜](../../../03-基础剪辑手法/anime-storyboard-edit/references/visual-timeline.md)需要的源时长核对，计入变速消耗和遮挡、入焦、收势。片段够长而关键动作过早截断时改用另一段或只取能读清的部分。
2. **连续群像**　选一张清楚的眼神或动作作为全组参照，按实际裁框比较眼位、脸高占比、线条粗细、背景复杂度和光向。不同作品先试同景别、同受光的一组，再挑一处有意的远近或色温变化。记录原画平移、推拉与静止，别把人物甩发当作相机运动。用[连续帧接镜](../../story-shot-finder/references/构图与色彩匹配.md#连续帧接镜)比较入出方向与亮部。
3. **原画质量**　同一源帧先看原尺寸线稿、暗部和天空渐变，再看最终裁框。区分原片柔光、动画停格、放大损失、旧版压制和转场失焦。高帧率封装与 4K 标签无法证明每帧有新动作或更精细的轮廓。问题只出在放大或合成时，交[精修同帧核对](../../../09-精修与质量控制/anime-edit-polish/references/画质增强与选择性补帧.md)处理。

交接示例可写作「编号和版本｜源区间｜动作接触点与前后余量｜画幅、眼位与运动方向｜质量和画风差异｜选用或保留理由」。没有同画风组或完整起落时，注明已核实范围，先在现有素材内调整镜长或替换衔接。补找、重裁、打标或上传分别按授权执行。

## 核对结果

- `keyword_sources` 按查询顺序列出每个 `term` 的 `sources`。`original` 对应原始编号、作品、集数、人物动作与技术信息，`person` 对应人物名或别名，`resolution` 对应分辨率，`tag` 对应本版确认出现的标签或别名。一个词可以同时命中多处。未用 `text` 时为空数组。驳回或待审项不会贡献 `tag`，原始文字仍可作为线索。
- `matched` 是精确命中人物及其标准标签，`labels` 为原始列。宽搜「角色甲 回头」可能命中角色甲在场、实际由角色乙回头的片段。只有在同一个人物组内同时匹配角色和动作，才能算作精确命中。
- 动作区间缺失时只能报告同片段。需要同框或同时发生的动作时，另查两者的逐帧证据。
- `show --code <素材编号>` 查所有可用版本。加 `--version` 锁定其中一版，找不到即报错。用 `probe --code <素材编号> --frame <帧号>` 复核位置，片内时间与原片时间分开交付。
- `snapshot` 接受相同查询和 `--output`，输出到素材目录外的新 HTML 路径。缩略图只复用旧页中路径、大小、修改时间和帧号一致的图片。缺图时保留文件入口，缺文件时标记未缓存。离线页不联网，文件被挪动或索引改变后需要重导。

```powershell
$view = Join-Path '.asset-library' ('素材库-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff') + '.html')
& $py -I -B -X utf8 $ctl snapshot --output $view
```

## 标注命令

先看[证据规则](tagging.md)。`tags` 返回版本和标签 ID，`show --code` 提供人物 ID 和版本。`submit --code <素材编号> --candidate <JSON文件>` 产生本机事件，`events [--version <版本>]` 查状态。审核时 `review --event <事件> --revision <当前修订号> --decision confirm` 或 `reject`。更正时用 `correct --event <事件> --revision <当前修订号> --code <编号> --candidate <新证据文件>`，用 `history --event <事件>` 查历史。`diff-taxonomy --old <旧词表> --new <新词表>` 比较按稳定 ID 组织的词表快照，不执行发布。

## 同框互动和身份

- 正式网页「更多筛选」中可选系列、作品、集数，从人物下拉选择带作品名的档案。只按姓名时可匹配多个来源。用 `--query-json` 或 `--query` 传 `series_id`、`work_id`、`episode_id`、`people[].person_id` 可精确限定。附带名称时还须与当前名称或人物别名相符，缺少映射不算命中。
- `search --profile live --person 角色甲 --with-person 角色乙` 查同片。加 `--co-present` 要求两人出场区间有交集。动作和场景同时成立还要勾选重叠帧证据。区间含首帧、不含尾帧。
- 加 `--interaction-tag <动作词ID> --direction directed` 限定从第一人指向第二人，交换人物检查反向。双向用 `mutual`。必须有审核过的关系、两端出场和相关动作证据。没有证据时不能断言动作不存在。
- 标签默认精确匹配。显式设置 `include_children` 为真才包含已发布的下级词。未启用层级时不扩大检索。
