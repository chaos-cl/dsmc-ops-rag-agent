---
doc_id: arch_03_kafka_redis_xxl_quartz
title: Redis 键空间、Kafka 双集群与 XXL-Job/Quartz 调度拓扑
domain: architecture
intent: [redis, kafka, xxl_job, quartz, feign]
tables: [xxl_job_info, xxl_job_group, QRTZ_JOB_DETAILS, QRTZ_TRIGGERS]
bug_ids: [CORE-06, CORE-07, DSCG-01, DSCG-02, DSCG-06, DSCG-10]
components: [dsmc-dasb-center, dsmc-dasb-task, dsmc-dscg-service, dsmc-dscg-engine, dsmp-subscription, idm-task]
risk_level: readonly
---

# Redis 键空间、Kafka 双集群与 XXL-Job/Quartz 调度拓扑

## 一、关键 Redis 键空间与 Streams
| 所属服务 | Redis 结构与 Key / Stream | 核心用途 |
| :--- | :--- | :--- |
| `dsmc-gateway` / `ueba-base` | Token 会话缓存 + 本地 Caffeine 二级缓存 | 登录态校验、Token 自动续期、权限拦截 |
| `dsmc-dasb-center` <-> `dispatcher` <-> `scanner` | `dasb:scanner:{ip}` (TTL 60s)、`dasb:task-stop` (Hash)、`dasb:task:{assign,prior,normal}`、`dasb:task-pause:{taskId}`、`dasb:task:sampling*`、`dasb:similar-table-analysis:queue` | Scanner 注册心跳中断、双车道任务队列、采样并发控制（单资产默认 5）、相似表分析队列 |
| `dsmc-dscg-service` <-> `dsmc-dscg-engine` | Redis Streams：`data-processor:stream:event`（任务提交）、`data-processor:stream:monitor`（进度/终态回传）、`data-processor:stream:control`（PAUSE/CANCEL）、`data-processor:stream:vector:{train,anchor}`；TaskQueue `{data-processor:tq}:runnable/meta`；`data-processor:checkpoint:{taskId}` (TTL 30d) | 新分类分级全量/增量扫描任务解耦调度、租约抢占（60s 租约 / 15s 心跳 / 单机上限 4 任务）、断点续跑与结果回写 |
| `sdd` | Hash：`ai:db-tasks` / `ai:ftp-tasks` (TTL 14d)；String：`ClassificationList` / `ImportantDataList` / `CoreDataList` | SDD AI v2 异步任务上下文缓存与导出审批开关 |

## 二、Kafka 双集群 Topic 划分
- **K2 集群（采集与探针侧）**：`httpTopic`、`httpFileTopic`、`dbTopic`、`extTopic`、`extSensitiveTopic`、`dnsTopic`、`k2StatFiveTuple`、`k2HeartBeat`、`k2StatFlow`、`k2NetDevice`、`k2ProbeDiagnose`。
- **K1 集群（流分析与入库侧）**：`k1Record{App,Db,Ext,Dns}`、`k1SampleRecord{App,Db,Ext}`、`k1Asset{App,Api,Account,Ip,Db,Schema,Table,Ext}`、`k1Tag`、`k1Stat`、`k1StatFiveTuple`、`k1StatFlow`、`k1NetDevice`、`k1Risk`、`k1BaselineResult`、`k1DataMap`、`k1AccountPasswordApp`、`k1HeartBeat`、`probe_warning`、**`k1UpdateAssetMessage`**（触发 `idm-sdms` 补齐 `idm_asset_*_service_buz`）。
- **AI 与外部 Topic**：`db_info_classify.results`、`ftp_classify.results`（注意引擎消费组 `dscg-ai-result-group` 需配置 SASL）；SDC 上报 Topic（`dsmc-province-common`）；发布订阅目标 Kafka Topic（`dsmp-subscription`）。

## 三、Feign 跨服务调用要点
- 审批流核心引擎 `dsmc-flow-engine` 与 `dsmc-asset`、`dsmc-dscg-service`、`dsmc-province-common`、`dsmc-safe-operation`、`sdd`、`dsmp-subscription` 双向通过 Feign 联动，审批回调接口包括 `/dscg/scan/check/{checkAllFieldBack,checkBatchFieldBack}`。
- `dsmp-subscription` 通过 Feign 调用 `dsmc-asset`、`dsmc-dasb-server` 与 `dsmc-flow-engine`。
- `mltags-module` 调用 `ms-mltags-engine-service`（默认 `http://127.0.0.1:6663/ms-mltags-engine`）。

## 四、XXL-Job 与 Quartz 调度分布
- **`idm-task`**：承载 92 个周期统计/归并 Job（含 `RiskMergeByCkTask`、`BuildBuzTask`、`Screen*Task` 等）。
- **`dsmc-dasb-center` (2)**：`DasbBenchmarkScanJobHandler`、`DasbConnectTestJobHandler`。
- **`dsmc-dasb-task` (6)**：`DasbBenchmarkCompareJobHandler`、`DasbAssetProbeJobHandler`、`DasbDiffPushJobHandler`、`DasbFeatureAnalysisJobHandler`、`DasbReportJobHandler`、`SyncDataJobHandler`。
  - *注*：`dsmc-dasb-server` 不经 XXL HTTP API，直接读写 MySQL `xxl_job_info` 与 `xxl_job_group`；写 `xxl_job_info` 时需计算严格大于 `NOW() + 60s` 的 `trigger_next_time` 并设 `misfire_strategy = 'DO_NOTHING'`。
- **`dsmc-dscg-service` (3)**：`dscgHomeStatistic`、`ScanTaskScanJobHandler`、`ScanClassificationJobHandler`；另有代码内存在但升级包未在 `xxl_job_info` 初始化的 `baselineScanCompletionJob` / `dataTypeScanCompletionJob`（`ScanCompletionJobHandler`，即 BUG-08）。
- **`dsmc-province-common` (5)**：含外部数据同步 `startSdcAssetToSftp`、`startSdcCombToSftp`、`strartSdcAppAndFlowKafka`、`strartSdcRiskToKafka`、`taiYueSOMPPull`。
- **`dsmp-subscription`**：唯一使用独立 Quartz（11 张 `QRTZ_*` 表）而非 XXL-Job 的服务。
