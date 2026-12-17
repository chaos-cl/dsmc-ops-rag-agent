# 03 已知生产缺陷、热修原理与升级核对总表

> 覆盖全周期 35 项实证缺陷（`INF-01~05`, `CORE-01~09`, `DSCG-01~11`, `PERF-01~04`, `DATA-01~05`）、F1~F6 与 R1~R15。

## 一、高频排障急救速查矩阵
| 故障现象 | 首选原生只读取证 | 已知根因与平台侧处置要点 |
| :--- | :--- | :--- |
| 多服务异常 / 磁盘告警 | `df -h` / `free -h` / Nacos 控制台 | 核查 `/` 空间（`INF-01` <75% 红线）、Swap/OOM（`INF-02`）、Nacos 服务列表 |
| 处置中心风险接口 500 超时 | 查 `<NODE_DATA_HOST>` `idm-server` 日志 `GetConnectionTimeoutException` | `CORE-09` Druid 连接池泄漏；核对 Nacos `removeAbandoned: true / 300s` 并重启释放 |
| 数据资产一本账 500 `TooManyResultsException` | 查 `WatermarkManagementMapper.xml` | `F3`：Oracle 多 Schema 同名表；确认 XML 含 `ORDER BY id DESC LIMIT 1` |
| 订阅页 `UNKNOWN_TABLE` | 查 CK `dsmp_subscription_*` 6 表 | `F5`：按 `1110` 单机 DDL 建齐 6 张订阅表；`switch_status=0` 为启用 |
| DSCG 任务长期卡死排队 | `<NODE_APP_HOST>` `jcmd <PID> Thread.dump_to_file` + `err.log` | `BUG-01/02`：`DataCenter load complete` 必须早于 `claim loop started`；核对 `config/com/` 覆写类 |
| DSCG AI 全超时无结果 / 缺向量模板 | 查 `server.log` `Unknown template` 与 AI 服务日志 | `DSCG-04`（AI 思维链耗尽 token）+ `BUG-03`（用 `bge-base-zh` + `onnx-dim: 768`）+ `BUG-04`（`batch-max-size: 100`） |
| DSCG 文件一键核查报缺 `check_desc` | `DESCRIBE TABLE titan.tas_scan_task_file` | `BUG-06`：3.8.1 CK 脚本分叉缺列；`14:00–17:30` 增量 `ALTER TABLE ADD COLUMN IF NOT EXISTS` |
| DSCG 单字段点「确认」转圈 11~14 分钟 | 查 CK `system.query_log` 是否有 `mutations_sync=1` | `BUG-09`：`clickhouse-jdbc` 改写为全表同步 Mutation；改用平台 UI「一键核查」或 `POST /dscg/scan/check/checkAllField` |
| DSCG 字段重扫报 `Rescan source records not found` | 查 `tas_scan_task.task_type` 与请求报文 | `BUG-10`：前端传错 `taskType`；待产线以库内 `tasScanTask.getTaskType()` 为准 |
| DASB 基准概览 `queryScanStatsPage` 超时 | 查 `system.projections` 与 `system.mutations` | `PERF-01`：`WITH CTE` 触发 8 表 112 次扫表；可建 `prj_overview_agg`/`ord` 投影缓解，根治需改用 `groupArray` + `arrayReverseSort` |

## 二、发版升级前 6 项热修必检清单
1. `<NODE_APP_HOST>` `dsmc-dscg-engine/config/com/` 覆写 `.class`（BUG-01/02）：正式 JAR 已修复时**必须删除**防类遮蔽；
2. `application-vectorengine.yml`（`bge-base-zh` / `dim=768`）与 `application-ai-engine.yml`（`batch=100`）；
3. AI 服务 `DataSmartSortAPI`（`auth.py` / `client.py` / `settings.py`）；
4. `WatermarkManagementMapper.xml`（`ORDER BY id DESC LIMIT 1`）；
5. `<NODE_DATA_HOST>` `idm-server/lib` 28 个 JRuby/AsciidoctorJ JAR（F4）与 Nacos `removeAbandoned`（CORE-09）；
6. MySQL 数据标注复合索引（PERF-02）、CK `dasb_*_bm` Projection（PERF-01）、`tas_scan_task_file.check_desc`（BUG-06）及 `dsmp_subscription_*` 6 表（F5）。
