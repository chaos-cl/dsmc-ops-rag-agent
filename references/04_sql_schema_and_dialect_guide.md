# 04 数据库字典与方言避坑指南

> 完整 329 张表结构（268 MySQL + 61 ClickHouse）存储于 `rag_kb/schema_catalog.json`，随时运行 `python3 tools/rag_search.py --schema <表名>` 查看全部列与类型注释。

## 一、ClickHouse `25.8.28.1` 方言核心避坑
1. **绝不对 `titan.trs_risk` 执行 Mutation**；只读查询必须带时间过滤、`LIMIT` 与 `readonly=1`。
2. **`INSERT INTO ... SELECT` 列别名遮蔽防御（R12）**：源表必须声明 `AS _src`，过滤列统一写成 `_src.<col>`，严禁 `SELECT` 中出现与 `WHERE` 列同名的 `AS` 别名。
3. **时间字面量**：统一用 `toDateTime64('YYYY-MM-DD HH:MM:SS.mmm', 3)`，平移用 `addDays(_src.col, -N)`。
4. **CTE 不物化（PERF-01）**：避免多次引用 `WITH` CTE + `GLOBAL JOIN`；求最近 N 批聚合改用 `groupArray((task_start_time, cnt))` + `arrayReverseSort`。
5. **排序键前缀裁剪**：查询 `tas_scan_task_field` 务必带 `(tenant_id, task_id, task_version)` 或 `toYYYYMM(task_start_time)`，禁止无前缀扫描或单行驱动 `UPDATE`（BUG-09）。

## 二、MySQL `8.0.46` 方言核心避坑
1. **`mysql --batch` 严禁 `--raw` / `-r`**，使用单遍正则反转义 `\n \r \t \\ \0`。
2. **只读会话**：开头执行 `SET SESSION TRANSACTION READ ONLY;`。
3. **跨表关联**：字符串关联列显式指定 `COLLATE utf8mb4_general_ci`。
4. **时区与临时表**：`TIMESTAMP` 写入自适应 `0h`（生产）/ `-8h`（仿真）；`CREATE TEMPORARY TABLE` 必须置于 `START TRANSACTION;` 之前。

## 三、最常用核心表一览
- **MySQL (`idss_dsmcp`)**：`sys_department`, `sys_buz_system` (`dept_id`), `ums_sys_user`, `ums_sys_log`, `sys_audit_event`, `tas_asset_db_service`, `tas_asset_ext`, `dasb_asset_ext` (`default_auth`), `dasb_benchmark_{scan,compare}_{task,resource,log}`, `tas_scan_task`, `tas_task_asset_relation`, `dsmcp_risk`/`_handle`/`_order`/`_order_flow`, `trs_risk`/`idm_risk_handle`/`trs_risk_ext`/`trs_risk_approve_history`, `xxl_job_info`, `dsmp_subscription` (`switch_status=0` 启用), `dsmc_sdd_sensitive_upload_log`。
- **ClickHouse (`titan`)**：`dasb_{database,table,field,view,account,permission,password,synonym,dir,file}_bm`, `dasb_{field,file}_sample`, `tas_scan_task_{table,field,file}`, `dscg_changed_{table,file}_manifest`, `tas_scan_task_*_statistics`, `titan_record`, `trs_risk` (禁 Mutation), `dsmc_ext_interface_monitor`, `dsmp_subscription_*_{record,ledger}`, `ml_ch_tag_result`。
