---
doc_id: arch_01_layers_and_services
title: DSMC V3.8.1 六层技术底座与 34 微服务拓扑
domain: architecture
intent: [architecture, topology, service_lookup, deployment]
tables: [sys_department, sys_buz_system, tas_asset_db_service]
bug_ids: [INF-01, INF-02, INF-03]
components: [idm-server, sdd, dsmc-dasb-server, dsmc-dscg-service, dsmc-dscg-engine, dsmp-subscription, mltags-module]
risk_level: readonly
---

# DSMC V3.8.1 六层技术底座与 34 微服务拓扑

## 一、六层数据持久化与交换底座
数管 V3.8.1 采用六层混合数据底座：
1. **事务与元数据底座（MySQL 8.0.46，库名 `idss_dsmcp`）**：承载组织权限（`ums_sys_*`）、业务系统与部门（`sys_department`、`sys_buz_system`）、全域资产主数据（`tas_asset_*`）、分类分级标准（`sdd_classification_*`、`sdd_grade_*`）、任务与工单控制面（`dasb_*_task`、`tas_scan_task`、`dsmcp_flow_dispose`、`xxl_job_info`）、3.8.1 新增控制面（`dsmp_subscription*`、`QRTZ_*`、`ml_*` 29 张、`dsmcp_snapshot_*` 8 张）。
2. **海量明细与分析底座（ClickHouse `25.8.28.1`，库名 `titan`）**：承载流转明细与风险基线（`titan_record`、`trs_risk`）、3.8.1 实时物化视图（`mv_asset_stats`、`mv_asset_resources`、`mv_tree_stats`、`dsmc_five_tuple_view_min`）、DASB 基准与样本库（`dasb_*_bm`、`dasb_*_sample`、`dasb_task_comparison_*`）、DSCG 结果与统计（`tas_scan_task_{table,field,file}`、`tas_scan_task_*_statistics`）、发布订阅台账（6 张 `dsmp_subscription_*`）及多级标签双模型（`ml_ch_tag_result` + 宽表）。
3. **高速缓存、锁与异步队列（Redis `7.4.10`）**：Gateway Token 会话缓存、DASB 任务分片队列、DSCG Redis Streams、SDD AI 异步上下文与审批分布式锁。
4. **实时流与事件总线（Kafka K2 / K1 / AI）**：K2 采集探针流量，经 `trs-process` 处理写入 K1，再由 `trs-sink` 消费写入 ClickHouse 与 MySQL；另有 AI 异步回写 Topic 与外部推送 Topic。
5. **对象存储（MinIO）**：敏感附件（`temporary` 桶）、规则快照、DASB 对比报告（`dasb-reports` 桶）与合规报告导出文件。
6. **外部文件交换（SFTP / FTP）**：发布订阅 SFTP 推数、外部系统资产/涉敏数据上报与合规备份。

## 二、生产双节点角色分工（严格脱敏拓扑）
| 节点占位符 | 核心组件与服务 | 运维特征与探测方式 |
| :--- | :--- | :--- |
| `<NODE_APP_HOST>` | `sdd`、核心微服务（`dsmc-asset`、`dsmc-province-common`、`dsmc-safe-operation`、`dsmc-compliance`、`dsmc-customization`、`dsmc-data-report`、`dsmc-flow-engine`、`dsmc-gateway` 等）、DASB 5 组件、`dsmc-dscg-service`、`dsmc-dscg-engine`（JDK 21）、`dsmc-dscg-engine-vector`（18989）、`xxl-job-admin` | 主控与应用计算节点；**本机 `127.0.0.1:17080` 未监听** |
| `<NODE_DATA_HOST>` | 真实 `idm-server`（`127.0.0.1:17080`）、`dsmp-subscription`、ClickHouse `25.8.28.1`（`:8123` / `:9000`）、Redis `7.4.10`（`:6379`）、MinIO、内部 Kafka | 数据与报表渲染节点；排查运营报告渲染、ClickHouse 与 `idm-server` 问题需登录此节点 |
| `<MYSQL_HOST>:3306` | 独立生产 MySQL `8.0.46`（`idss_dsmcp`） | `TIMESTAMP` 时区偏移 `0h` |
| `<SIM_HOST>` | 仿真/测试环境（MySQL 8.0，`-8h` 偏移 + ClickHouse `23.8.16.40`） | 仅用于隔离验证，严禁与生产混淆 |

> **节点判别技巧**：即使两节点均存在 `idm-server` 目录，也必须通过检测本机 `127.0.0.1:17080` 是否真实监听（如 `ss -lnt | grep 17080`）区分真实运行节点。

## 三、34 个核心微服务规模画像（关键模块）
- **流转与核心基座**：`idm-server`（2555 Java / 224 XML / 149 实体表）、`idm-task`（92 个 XXL-Job）、`idm-sdms`、`trs-process`、`trs-sink`、`ueba-base`（1088 Java）、`dsmc-gateway`、`dsmc-common`、`dsf-agent-server`
- **资产、合规与定开**：`dsmc-asset`（1256 Java / 109 表）、`dsmc-province-common`（1610 Java / 136 表）、`dsmc-safe-operation`（747 Java / 58 表）、`dsmc-compliance`、`dsmc-security-compliance`、`dsmc-desensify-verify`、`dsmc-customization`、`dsmc-data-report`（1362 Java / 111 表）、`dsmc-flow-engine`、`dsmc-linkage`
- **传统 SDD**：`sdd`（2472 Java / 166 XML / 118 表）、`holmes`（253 Java）、`processor`（716 Java）、`titan-tbs`
- **DASB 基准 5 组件**：`dsmc-dasb-server`（412 Java / 39 表）、`dsmc-dasb-center`（18901）、`dsmc-dasb-dispatcher`（18902）、`dsmc-dasb-scanner`、`dsmc-dasb-task`（18904 / 70 表）
- **DSCG 新分类分级**：`dsmc-dscg-service`（19110 / 758 Java / 61 表）、`dsmc-dscg-engine`（451 Java，JDK 21 虚拟线程）
- **3.8.1 新增子系统**：`dsmp-subscription`（322 Java / Quartz 调度）、`mltags-module`（29 张 `ml_*` 表）、`mltags-engine-module`（18 表）、`xxl-job-admin`（7073）
