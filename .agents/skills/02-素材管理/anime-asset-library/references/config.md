# 共享素材库

## 复用网页项目的本机配置

默认关闭。需要接入已部署的本机服务时，在项目根目录的 `jianji.local.toml` 中设置 `[library]` 下的 `enabled = true`。本机、试点、正式分别读取 `local_port`、`test_port`、`live_port`，命令行 `--port` 优先，始终连接本机。只有 `auto_query_samples = true` 才由导演主动查样。只有 `auto_publish_samples = true` 才允许技巧样片预演与发布，仍需符合本次授权。未配置时直接使用本地文件剪辑，不尝试连接。

剪辑方使用 [HTTP 客户端](../scripts/assetctl.py)。在剪辑工具根目录使用剪辑环境或其他可用的 Python 3.12。客户端只用标准库，通过 127.0.0.1 访问帧库，无需自行加载数据库驱动、对象存储 SDK 或服务私有配置。

| 数据范围 | 客户端命令参数 | 默认端口 | 对应的配置项 |
| --- | --- | --- | --- |
| 本机 | 省略 profile | 17865 | `library.local_port` |
| 合成试点 | `--profile test` | 17866 | `library.test_port` |
| 正式库 | `--profile live` | 17868 | `library.live_port` |

仓库提供剪辑客户端。查询前，先确认部署方提供的兼容服务已在本机运行。端口不同可在 HTTP 子命令后加 `--port <端口>`。正式服务也能读取本机索引与本机验收记录，例 `doctor --local --port $settings.library.live_port`。访问范围以参数与服务实际启用的模式共同确定。服务不可用时先核对启动模式、端口和接口版本，禁止自动切换数据范围或重试写入。

下例的 `$person` 使用实际角色名，`$code` 从已核实的查询结果中选择。

```powershell
. ./scripts/tools.ps1
$remotePy = $py
$ctl = '.agents/skills/02-素材管理/anime-asset-library/scripts/assetctl.py'
& $py -I -B -X utf8 $ctl doctor --local
& $py -I -B -X utf8 $ctl tags
& $py -I -B -X utf8 $ctl search --profile live --person $person --action 回头
& $py -I -B -X utf8 $ctl show --profile live --code $code
```

从查询结果取得已核实的正式版本和附件后，用 `download --profile live --version <版本> --output <新文件>`，必要时加 `--role subtitle --language <语言> --ordinal <序号>`。服务端核验版本、附件、范围和完整对象，客户端核实版本、长度和 SHA-256 后独占落盘。目标必须在素材目录外且尚未存在。共享 `doctor` 检查 PostgreSQL，不证明对象可读写。

## 打标使用最新正式词表

`tags`、`evidence`、`suggest` 及发布后补标的默认端口为 17868。仅有本机索引时，请先确认正式服务可用。自定义端口须指向启用了正式库的服务。普通检索仍可单独查询本机索引。

`tags` 返回当前正式版的有效词，核对 `scope=live`、`release_id`、`head_revision` 和 `snapshot_digest`。查词和取证会按对应发布标识与修订号请求帧库保存本机快照。同一修订复用已验证的快照，版本变化时按新修订保存。完整快照还包含已合并的历史词。打标只使用本次 `tags` 返回的有效词，不直接读取初版文件或历史快照。服务或同步失败时先排查并重新查词。

## 服务端边界

- 由服务端独立管理运行环境和应用权限。禁止复制配置、输出密码、签名链接或对象键。
- HTTP 支持检索、详情、按版本取回、盘点、索引、帧核验、词表、事件、待办、新剪预演与送验、按批对账，以及[发布后补标](post-ai.md)。HTTP 接口只接受固定业务参数。上传仍需单独启用获准设备和批次，用户确认与审核保留在网页。
- `lock`、`restore`、`snapshot`、`project-refs`、取证、标注、审核、词表对比、盲测评估、验收、队列复查和试点同步都走 HTTP。客户端读取用户指定的 JSON，输出到本机新文件，服务端不接收任意磁盘目录、命令行或程序路径。离线维护 CLI 仅供帧库独立运维，剪辑端没有子进程回退。
- 与部署方核对服务数据根、索引和媒体版本。`paths.assets` 和 `paths.projects` 应分别指向同一数据根下的 `素材/` 和 `项目/`。用 `doctor --local` 核对已有索引与 CSV 摘要。不符时先确认目录，禁止在空目录盲目重建。剪辑端不会启动服务或修改服务配置。
- 多个数据根应分别启动服务并以 `--port` 区分。`--accepted` 只允许重放完全匹配的已有验收回执。
