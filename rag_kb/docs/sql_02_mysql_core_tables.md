---
doc_id: sql_02_mysql_core_tables
title: MySQL 核心表结构与字段语义速查（idss_dsmcp）
domain: sql
intent: [mysql_schema, table_dictionary, columns]
tables: [sys_department, sys_buz_system, ums_sys_user, ums_sys_log, sys_audit_event, tas_asset_db_service, tas_asset_ext, dasb_asset_ext, dasb_benchmark_scan_task, dasb_benchmark_scan_resource, dasb_benchmark_scan_log, dasb_benchmark_compare_task, tas_scan_task, tas_task_asset_relation, dsmcp_risk, dsmcp_risk_handle, dsmcp_risk_order, trs_risk, xxl_job_info, dsmp_subscription]
bug_ids: [R1, R14, DSCG-07, DATA-01]
components: [mysql]
risk_level: readonly
---

# MySQL 核心表结构与字段语义速查（`idss_dsmcp`）

> 完整 268 张 MySQL 表与全量列定义存储于 `rag_kb/schema_catalog.json`（可通过 `python3 tools/rag_search.py --schema <表名>` 精确查列）。以下为高频核心表及字段陷阱：

## 1. 组织、系统与审计日志
- **`sys_department`**：`id`, `depart_name`, `parent_id`, `tenant_id`
- **`sys_buz_system`**：`id`, `business_name`, `business_code`, `dept_id`（业务系统所属部门以此 `dept_id` 为准）, `tenant_id`, `delete_flag`（有效系统 `delete_flag = 0`）
- **`ums_sys_user`**：`user_id`, `user_name`, `real_name`, `dsmc_dept_id`, `del_flag`（`0`=未删）, `status`
- **`ums_sys_log`**：操作日志主表。**已知限制（CORE-08）**：用户名列长度仅 `varchar(16)`，长账号可能截断。
- **`sys_audit_event`**：系统审计事件（含 `event_time` 毫秒时间戳，注意排查 14 位异常未来时间）。

## 2. 资产主数据与凭据扩展
- **`tas_asset_db_service`**：数据库资产主表。关键列：`id`, `asset_name`, `server_ip`, `server_port`, `instance_name`, `schema_name`, `protocol_type` / `db_type`, `department_id`, `business_id`, `delete_flag`（`0`=有效）, `meta_update_state`（`50`=元数据更新成功）, `jx_db_id`（非空代表关联外部 4A 资产 ID）, `tenant_id`。
- **`tas_asset_ext`**：`db_service_id`, `auth_param`（JSON 加密存储账号口令/Kerberos 等主连接凭据）。
- **`dasb_asset_ext`**：`db_service_id`, `asset_type`（`'DB'`/`'FILE'`）, `base_type`, `default_auth`（**关键陷阱 R1**：`1`=使用主资产凭据；`0`/`NULL` 会强制用本表 `scan_username`/`scan_password` 覆盖主凭据！）, `default_version`。
- **`tas_asset_misc_service` / `tas_asset_misc_service_ext`**：文件/邮件/其他资产主表与扩展表。

## 3. DASB 基准控制面
- **`dasb_benchmark_scan_task`**：`id`, `task_name`, `base_type`（`'DB'`/`'FILE'`）, `data_resource_ids`（逗号分隔资产 ID；空值代表通配）, `business_system_ids`, `business_dept_id`, `task_cron`, `enable_status`, `xxl_job_id`, `update_time`。
- **`dasb_benchmark_scan_resource`**：`scan_task_id`, `resource_id`（查询有效占用需 `INNER JOIN dasb_benchmark_scan_task` 过滤已删任务孤儿行）。
- **`dasb_benchmark_scan_log` / `dasb_benchmark_scan_log_detail`**：`scan_task_id`, `task_start_time`, `status`（`40`/`SUCCESS` 等，外键级联顺序：`_detail → _log → _resource → 主表`）。
- **`dasb_benchmark_compare_task` / `_resource` / `_log`**：`task_type`（`'0'`=相邻两次扫描结果对比）, `data_resource_ids`, `task_cron`。

## 4. DSCG 新分类分级控制面
- **`tas_scan_task`**：`id`, `tenant_id`, `task_name`, `task_type`（`1`=数据类型识别，`2`=分类分级）, `template_id`, `task_status`, `task_version`, `cron_expression`, `xxl_job_id`, `create_user`。
- **`tas_task_asset_relation`**：`task_id`, `asset_id`（关联库资产 ID）, `task_type`, `check_status`（`1`=已核查）, `tenant_id`。**注意 BUG-07**：存在历史任务删除后的孤儿占用行，查询有效占用必须 `INNER JOIN tas_scan_task`。
- **`tas_scan_check_task_record` / `tas_classify_check_order[_detail,_log]`**：核查与升降级审批单记录。

## 5. 风险处置闭环与调度/订阅
- **IDM 侧 4 表**：`trs_risk`（MySQL 风险主表，区别于 CK `titan.trs_risk`）、`idm_risk_handle`、`trs_risk_ext`、`trs_risk_approve_history`。
- **省分处置侧 4 表**：`dsmcp_risk`、`dsmcp_risk_handle`、`dsmcp_risk_order`、`dsmcp_risk_order_flow`。
- **调度表**：`xxl_job_info`（`job_group`, `job_cron`, `executor_handler`, `executor_param`, `trigger_status`, `trigger_next_time`, `misfire_strategy`, `author`）；`QRTZ_*`（`dsmp-subscription` 专用）。
- **发布订阅与上报**：`dsmp_subscription`（**注意 CORE-04**：`switch_status` 中 `0`=启用）、`dsmc_sdd_sensitive_upload_log`、`sdd_discover_task`。
