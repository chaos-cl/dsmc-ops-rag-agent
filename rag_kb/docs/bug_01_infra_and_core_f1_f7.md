---
doc_id: bug_01_infra_and_core_f1_f7
title: 基础设施与核心平台缺陷排查（INF-01~05、CORE-01~09、F1~F7）
domain: troubleshooting
intent: [troubleshooting, core_bugs, infra, hotfix, f1_f7]
tables: [sys_audit_event, dsmcp_risk, titan.trs_risk, dsmp_subscription_api_call_record, dsmc_ext_interface_monitor, ums_sys_log]
bug_ids: [INF-01, INF-02, INF-03, INF-04, INF-05, CORE-01, CORE-02, CORE-03, CORE-04, CORE-05, CORE-06, CORE-07, CORE-08, CORE-09, F1, F2, F3, F4, F5, F6, PERF-02, DATA-01]
components: [idm-server, idm-task, dsmc-province-common, dsmc-compliance, dsmc-safe-operation, dsmp-subscription, sdd]
risk_level: readonly
---

# 基础设施与核心平台缺陷排查（INF-01~05、CORE-01~09、F1~F7）

## 一、基础设施与中间件高频隐患（INF-01 ~ INF-05）
- **`INF-01`（P0）：`<NODE_APP_HOST>` 根分区 `/` 空间告急（>90%）**：承载 Nacos、网关、22 个核心服务与 XXL-Job。根分区写满会引发全平台雪崩。排查：`df -h` + `du -xh --max-depth=2 /`；处置：清理或将大日志/包迁往 `/data`，保持 `<75%` 水位。
- **`INF-02`（P0）：`<NODE_DATA_HOST>` Swap 耗尽 + CK 百亿表无 TTL + Redis `maxmemory=0B`**：`titan.trs_risk`（百亿行级别）无 TTL 且 Redis 未设内存上限，高负载时易触发 OOM Killer 强杀 ClickHouse/Redis。需规划 `trs_risk` TTL 与 Redis `maxmemory`。
- **`INF-03 / INF-04`（P1）**：检查 `idm-pandoc/nodejs` 报表渲染依赖是否齐全；排查 Nacos / `env.sh` 中的测试占位残留与停服组件配置。
- **`INF-05` / `F4`（P1）：`<NODE_DATA_HOST>` `idm-server` 运营月报渲染崩溃**：新旧 `jruby` / `SnakeYAML` / `asciidoctorj-pdf` JAR 混杂所致，需统一标准化 `idm-server/lib` 依赖包版本。

## 二、核心平台源码与升级缺陷（CORE-01 ~ CORE-09 / F1~F6）
| 编号 | 现象与报错 | 根因定位 | 平台侧排查与修复要点 |
| :--- | :--- | :--- | :--- |
| **`CORE-01`** | `RiskEventConsumer` 报错，风险同步断链 | MySQL `dsmcp_risk.ai_result` 缺默认值 | 核查并补齐 `dsmcp_risk.ai_result` 字段默认值 |
| **`CORE-02`** | 合规检查任务连续失败 | `dsmc-compliance` 缺 `KaiGenGothicCN-*.ttf` 中文字体 | 检查字体目录并补齐缺失字体文件 |
| **`CORE-03` / `F3`** | **数据资产一本账报 500 `TooManyResultsException`** | Oracle 多 Schema 同名表触发 `WatermarkManagementMapper` 查询返回多行 | XML 热修：向 `getDbServiceId`/`getClassification`/`getTemplateId` SQL 末尾追加 `ORDER BY id DESC LIMIT 1` |
| **`CORE-04` / `F5`** | **订阅任务页报错 `UNKNOWN_TABLE`** | ClickHouse 升级包漏建 6 张 `dsmp_subscription_*_{record,ledger}` 流水表；`switch_status` 枚举为反向（`0`=启用） | 按 `1110_发布订阅修订版` 单机 `MergeTree` DDL 建齐 6 张订阅表 |
| **`CORE-05`** | 责任矩阵统计超过 100% + 跨月 1 日零点归零 | `dsmc-safe-operation` 统计查询未按业务系统去重 | 核查 `dsmc_system_upload_indicator` / `duty` 冗余数据，并推动产品代码去重 |
| **`CORE-06`** | `idm-task` 大屏 Job 报错 + `UnknownAssetService` SQL 错 + `AppApiTreeService` NPE | 4 个大屏 Job 缺 `cron` 参数及代码缺陷 | 核查 `xxl_job_info` 对应 Job 参数与产品版本修复 |
| **`CORE-07`** | 外部数据同步 Kafka 洪泛风险 | `dsmc-province-common` 同步水位空回退全分区扫 + 先改水位后异步发 + 多实例 `ROUND` 路由 | 在 XXL-Job 核查并控制相关同步 Job 并发/启停策略 |
| **`CORE-08` / `F6`** | **智能溯源列表抛 `JSONException`** | `TraceSourceTaskService` 按 `TraceSourceCluIpVo` JSON 数组反序列化 `clue_src_ip`/`clue_dest_ip` | 字段值必须符合标准 JSON 数组 `[{"startIp":"...","endIp":"","ipType":1}]`；另注意 `ums_sys_log` 用户名列仅 `varchar(16)` |
| **`CORE-09`** | **处置中心 → 风险接口 500 超时**（`GetConnectionTimeoutException: active 50, maxActive 50`） | `<NODE_DATA_HOST>` `idm-server` 的 ClickHouse Druid 连接池泄漏耗尽（`TitanRecordSurveyDrawDaoImpl` 等）；历史曾出现 `titan.trs_risk_mv_bak` 物化视图笔误 | Nacos `dsmc-idm-server.yaml` `clickhouse:` 段配置 `removeAbandoned: true`、`removeAbandonedTimeout: 300`、`logAbandoned: true`，异常时在 `<NODE_DATA_HOST>` 重启 `idm-server` 释放死连接 |
| **`F1` / `DATA-01`** | `sys_audit_event` 存在异常未来时间戳 | 14 位毫秒值误乘 10 写入 | 只读核查 `event_time > (UNIX_TIMESTAMP(NOW()) + 3600) * 1000` |
| **`PERF-02`** | SDD 数据标注清单极慢（`query` 20.7s / `count` 18.1s） | `tableTagList/query` 与 `fileTagList/query` 千万级表全量回表 + `filesort` | 通过复合索引消除回表与 `filesort`（需在升级后确认索引仍在） |
