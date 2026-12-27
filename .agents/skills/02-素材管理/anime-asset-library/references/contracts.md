# 验收清单、队列和项目依赖

先按[入口](../SKILL.md)设置 `$py`、`$ctl`。以验收结果和本次交付版本为准。禁止从文件修改时间猜测验收结果或把整棵目录直接入队。

## 待用户逐项确认的视频

成片认可和素材认可分开记录。成片通过后只整理本次新增的可复用镜头。用户未认可成片时不创建自动打标任务。准备预览所需的本机文件、版本和索引不会写入共享库。

完成原有视频入库后运行 `index`。以下变量取自本次验收。`$ids` 为本次新增或重裁的编号数组。`$projectId` 取稳定的作品和主题，`$revision` 取实际交付版，`$deviceId` 用设备的非敏感标识，`$batchId` 在首次验收时生成并随工程验收记录保存，重试时继续使用。单独取材也使用稳定的主题和批次。不要为每次重试重新生成标识。

```powershell
& $py -I -B -X utf8 $ctl index
if ($LASTEXITCODE -ne 0) { throw '索引未更新，保留旧版并核对盘点结果' }
$batchArgs = @('intake', '--device-id', $deviceId, '--project-id', $projectId, '--revision', $revision, '--batch-id', $batchId)
foreach ($id in $ids) { $batchArgs += @('--code', $id) }
& $py -I -B -X utf8 $ctl @batchArgs --dry-run
if ($LASTEXITCODE -ne 0) { throw '预演失败，禁止入队' }
```

对照 `items`、清单、附件、摘要和来源时间，核对所有预期版本。程序按当前主版与目录里有独立证据的净尾版生成条目。新净尾版未建立独立版本、附件缺失或信息不一致时停止并列出缺口，不能默认为通过。无关旧版不入队。核实清单后创建待验收列表。

```powershell
& $py -I -B -X utf8 $ctl @batchArgs --propose
if ($LASTEXITCODE -ne 0) { throw '待验收清单未生成' }
```

将运行中的本机网页链接发给用户，提示进入「素材验收」。主版与净尾版可分别播放，默认均未勾选。禁止代理勾选、代发确认或把成片好评当作逐项许可。新剪素材逐版勾选，[存量清单](publish.md#存量迁移前)允许用户跨批选择并确认。用户确认保留后，选择与待办在同一个本地事务中保存。全部跳过时没有新增待办。批次决定不可改写，内容变化或重新提交需使用新批次。旧的 `--accepted` 只能重放内容完全相同的已批准批次，不能授权任何版本。

用户选完后再执行以下检查，核对当前设备和批次，只对勾选的主版调用取证和候选命令。仅选择净尾版不授权主版。若遗漏选择、文件变化或没有回执，停在本地验收，绝不自动补选。已跳过的文件不删除。

```powershell
& $py -I -B -X utf8 $ctl delivery --device-id $deviceId --batch-id $batchId
```

全队列查询用 `pending`。`recheck` 会重新校验并写回多个批次的状态，仅在需要核查整个队列时单独执行。

## 独立产物

按清单校验构造 UTF-8 JSON。下例为字段占位，替换成经过验收的实际值。文件路径相对本次根目录，按 `/` 分隔。只允许本地普通文件。SHA-256 从实际文件计算，取小写。默认根为 `素材/`。其他数据根由帧库另开本机端口，`enqueue`、`pending` 和 `recheck` 使用同一 `--port`。

```json
{
  "schema_version": 1,
  "device_id": "<设备标识>",
  "project_id": "<项目标识>",
  "revision": "<交付版本>",
  "batch_id": "<本批固定标识>",
  "accepted": true,
  "items": [{
    "item_id": "<本批唯一行标识>",
    "asset_id": "<已有素材ID或新生成的UUID>",
    "purpose": "独立音效",
    "source": {"generated_by": "<实际生成步骤与版本>"},
    "required_roles": ["main"],
    "files": [{
      "role": "main",
      "path": "<相对路径>",
      "size": 1234,
      "sha256": "<64位摘要>"
    }]
  }]
}
```

- 从原片裁出的文件将 `source` 换成 `source_id`、`start_us`、`end_us` 三个字段组成的对象。区间为原片整数微秒，首含尾不含。重裁可另填 `parent_version`。
- 每项一个 `main`。配套文件按 `role`、`language`、`ordinal` 区分。清单不保存凭据、签名链接或临时下载地址。来源 JSON 作为本地核对资料，正式共享前要去除设备路径。
- `enqueue --manifest <文件> --dry-run` 校验，确认后同参数去掉 `--dry-run` 登记。相同设备和批次键的内容必须一致。独立文件与另一个视频批次使用不同批次 ID。字节变化由 `recheck` 标为冲突，重新验收后另开批次。`outbox.sqlite3` 为本机待办，`annotations.sqlite3` 存复核事件，`catalog.sqlite3` 可从原始清单和媒体重建。
- 入队不自动增加搜索卡片。当前可按标签检索经原视频清单登记的片段。未分类文件、独立音频和效果层只做盘点与清单登记。

## 旧工程

`lock --project <工程目录或引用文件> --revision <实际版本> --output <新锁文件.json>` 解析静态引用及可识别的时间区间。工程必须在服务端数据根的 `项目/` 下，例如 `--project "项目/作品/主题"`。客户端只提交相对路径的各级名称，服务端按已配置的工程与素材目录定位。目录外的工程使用帧库独立维护工具处理。核查 `complete`、`external_sources`、`issues`。对脚本只做静态检查，不运行工程代码。同一编号的主版与历史版不可互换，核对实际引用路径、帧数和摘要。

`restore --lock <锁文件> --target <新空目录> --dry-run` 检查文件与区间。授权取回时才用 `--apply`，客户端按服务端短期恢复编号逐文件下载，核对锁中的大小与 SHA-256，全部成功后写入新空目录并生成 `paths.json`。恢复编号在同一服务进程内有效 30 分钟，最多保留最近 32 份，过期后重新核对并执行。不覆盖旧工程，不自动修改原工程路径，外部原片和动态引用需另行核实。成功复制部分文件仍不能宣称完整工程可重建。
