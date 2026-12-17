---
doc_id: arch_02_data_hubs_lineage
title: 303 张跨服务共享表与七大核心数据枢纽血缘
domain: architecture
intent: [lineage, table_owner, cross_service, architecture]
tables: [ums_sys_user, sys_buz_system, sys_department, tas_asset_db_service, dasb_asset_ext, dasb_table_bm, dasb_field_bm, tas_scan_task, tas_scan_task_table, tas_scan_task_field, dsmcp_risk, titan_record, trs_risk, dsmp_subscription, ml_ch_tag_result]
bug_ids: [CORE-01, DSCG-07]
components: [dsmc-asset, dsmc-dasb-center, dsmc-dscg-service, idm-server, dsmp-subscription, mltags-module]
risk_level: readonly
---

# 303 张跨服务共享表与七大核心数据枢纽血缘

全平台 34 个微服务无数据库物理外键约束，依靠共享 MySQL `idss_dsmcp` 与 ClickHouse `titan` 形成 **303 张跨服务共享表的逻辑外键耦合**，归拢为 7 大核心枢纽：

## 1. 组织权限、业务系统与用户主数据枢纽（MySQL）
- **人员与权限**：`ums_sys_user`, `ums_sys_role`, `ums_sys_user_role`, `ums_sys_menus`, `ums_sys_org_dept`, `ums_sys_application`。主写入：`ueba-base`、`dsmc-common`、`dsmc-customization`（外部组织/账号同步）；消费方：全平台 15+ 微服务。
- **第一关联主键**：`sys_department`（部门）、`sys_buz_system`（业务系统）、`sys_user_business`（行级业务系统权限）。全平台跨资产、风险、合规、报表的第一关联主键；16 个微服务共读。
- **字典与接口权限**：`sys_dictionary`, `sys_config`, `sys_api`, `sys_menu_api`（`dsmc-gateway` 与权限层鉴权依据）。

## 2. 全域资产主数据枢纽（MySQL）
- **数据库资产唯一主表**：`tas_asset_db_service` + 扩展表 `tas_asset_ext`（含 `auth_param` 加密凭据）、`dasb_asset_ext`（基准扩展）、`sdd_asset_ext`（SDD 扩展）。
  - **关键血缘陷阱**：旧库资产若缺失 `dasb_asset_ext` 记录，基准扫描任务选不到该资产；需核查是否已由 `tas_asset_db_service` 同步补齐。
- **表级存量发现**：`tas_asset_db_table`、`tas_meta_asset_db`（注意与 ClickHouse 基准表 `dasb_table_bm` 并存）。
- **应用/API 资产**：`tas_asset_app_service`, `tas_asset_app_api`, `tas_asset_app_api_filings`, `tas_asset_cluster`, `tas_candidate_asset`（实时流量经 `trs-process → trs-sink` 自动发现，再经 Kafka `k1UpdateAssetMessage` 触发 `idm-sdms` 补齐 `idm_asset_*_service_buz`）。
- **文件/其他资产**：`tas_asset_misc_service` + `tas_asset_misc_service_ext`（3.8.1 新增支持进入 DASB 文件基准与 DSCG 文件分类分级）。
- **终端与五元组**：`trs_account`, `trs_ip`, `dsmc_terminal_resource`, `idm_asset_terminal`, `dsmcp_five_tuple`。

## 3. 数据库与文件基准枢纽（DASB：MySQL 控制 + ClickHouse 数据）
- **控制面（MySQL）**：`dasb_benchmark_scan_task` / `dasb_benchmark_scan_resource` / `dasb_benchmark_scan_log[_detail]`、`dasb_benchmark_compare_task` / `resource` / `log`、`dasb_feature_analysis_task`、`dasb_asset_probe_task`、`dasb_push_task`、`dasb_report_task`。
- **数据面（ClickHouse `titan`）**：
  - 结构化 8 项：`dasb_database_bm`, `dasb_table_bm`, `dasb_field_bm`, `dasb_view_bm`, `dasb_account_bm`, `dasb_permission_bm`, `dasb_password_bm`, `dasb_synonym_bm` + 加密样例 `dasb_field_sample`（视图 `v_dasb_field_sample`）。
  - 3.8.1 文件基准：`dasb_dir_bm`, `dasb_file_bm`, `dasb_file_sample`（视图 `v_dasb_file_sample`）及推送/对比表 `dasb_task_comparison_{dir,file}[_push_data]`。
- **血缘角色**：DASB 采集的基准与样本是 **`dsmc-dasb-task`**（对比/特征/相似表）、**`dsmc-dscg-engine`**（新分类分级零侵入消费）与 **`dsmp-subscription`**（对外发布订阅）的统一上游事实源。

## 4. 分类分级与敏感发现双轨枢纽（传统 SDD vs 新版 DSCG）
- **共享标准源（MySQL）**：`sdd_classification_template[_group]`, `sdd_classification_detail`, `sdd_classification_rule`, `sdd_grade_info`/`code`, `sdd_field_info`, `tbs_data_characteristics*`。
- **传统 SDD 轨（MySQL）**：`holmes`/`processor` 写入 `tas_asset_db_data_comb`（按 `tas_asset_column_partition` 900 万行分片）及模板动态表 `tas_asset_db_table_{templateId}` / `tas_asset_db_data_comb_{templateId}` → 汇总 `tas_data_comb_summary` / `tas_data_ledger` → 供给外报、脱敏核验与数据报告。
- **新版 DSCG 轨（MySQL 控制 + ClickHouse 结果）**：
  - MySQL 19 表：`tas_scan_task`, `tas_task_{asset,file}_relation`, `tas_{classify,grade}_task_template`, `tas_classify_check_order[_detail,_log]`, `sdd_engine_info` 等；
  - ClickHouse 结果：`tas_scan_task_table`, `tas_scan_task_field`, `tas_scan_task_file`, `dscg_changed_{table,file}_manifest` 及 6 张 `tas_scan_task_*_statistics` 预聚合表。

## 5. 实时流转监测、风险处置与合规枢纽（ClickHouse + MySQL）
- **ClickHouse**：`trs-sink` 写入 `titan_record`（触发 `mv_asset_stats`/`mv_asset_resources`/`mv_tree_stats`）、`titan_record_file`、`trs_risk`（百亿级大表，严禁 Mutation）、`baseline_result`、`trs_data_map`、`trs_stat_*`。
- **MySQL 闭环**：`idm-task` (`RiskMergeByCkTask`) 将 CK 风险归并至 MySQL `idm_risk_event` / `trs_risk_merged` / `dsmcp_risk`；与 `dsmcp_risk_handle`、`dsmcp_risk_order`、`dsmcp_risk_order_flow`、`trs_risk`、`idm_risk_handle`、`trs_risk_ext`、`trs_risk_approve_history` 构成双向处置闭环。

## 6. 发布订阅数据出口与台账枢纽（MySQL + ClickHouse）
- **MySQL**：8 张 `dsmp_subscription*` 业务表 + 11 张 `QRTZ_*` Quartz 集群调度表（**唯一用 Quartz 而非 XXL-Job 的服务**）。
- **ClickHouse**：6 张审计台账表（`dsmp_subscription_{api_call,kafka_push,sftp_push,syslog_push}_record` + `dsmp_subscription_{kafka,syslog}_push_ledger`），`ledger` 表以 `(subscription_id, data_key)` 与 `data_hash` 实现增量推送去重。

## 7. 多级标签双模型枢纽（MySQL + ClickHouse）
- **MySQL**：29 张 `ml_*` 表（由 `mltags-module` 启动自动创建）。
- **ClickHouse 双模型（升级部署需确认两份 SQL 已执行）**：① 动态宽表模型 `ml_ch_result_tables.sql`（配合 `ml_ck_slot` 动态 `ADD COLUMN`）；② 统一标签事实表 `ml_ch_tag_result.sql`（`ReplacingMergeTree`，记录 `(dimension_code, entity_key, tag_code, tag_value, version, is_deleted)`）。**漏执行 `ml_ch_tag_result.sql` 将导致打标任务全失败。**
