---
doc_id: sql_03_clickhouse_core_tables
title: ClickHouse 核心表结构、分区/排序键与物化视图速查（titan）
domain: sql
intent: [clickhouse_schema, partition_key, order_by, projections]
tables: [dasb_database_bm, dasb_table_bm, dasb_field_bm, dasb_permission_bm, dasb_field_sample, dasb_file_bm, dasb_file_sample, tas_scan_task_table, tas_scan_task_field, tas_scan_task_file, dscg_changed_table_manifest, titan_record, trs_risk, dsmc_ext_interface_monitor, dsmp_subscription_api_call_record, ml_ch_tag_result]
bug_ids: [BUG-06, BUG-09, PERF-01, CORE-04, INF-02]
components: [clickhouse]
risk_level: readonly
---

# ClickHouse 核心表结构、分区/排序键与物化视图速查（`titan`）

> 完整 61 张 ClickHouse 表定义存储于 `rag_kb/schema_catalog.json`（可通过 `python3 tools/rag_search.py --schema <表名>` 精确查列）。

## 1. DASB 基准与样本库（`dasb_*`）
| 表名 | 分区键 (`PARTITION BY`) | 排序键 (`ORDER BY`) | 关键列与用途说明 |
| :--- | :--- | :--- | :--- |
| `dasb_database_bm` | `toDate(create_time)` | `(id, create_time)` | 基准库元数据；空表库资产唯一必有记录表（`table_num=0`） |
| `dasb_table_bm` | `toDate(create_time)` | `(id, create_time)` | 表基准（含 `biz_dept_id`, `biz_system_id`, `data_resource_id`, `db_type`, `task_id`, `task_start_time`, `table_role`, `template_table`）；含 `prj_overview_agg`/`ord` 与 `projection_increment_diff`/`metadata_stream` |
| `dasb_field_bm` | `toDate(create_time)` | `(id, create_time)` | 字段基准（十亿行级大表）；查询务必带 `biz_dept_id`/`biz_system_id`/`create_time` 或命中聚合投影 |
| `dasb_view_bm` / `dasb_permission_bm` / `dasb_synonym_bm` / `dasb_account_bm` / `dasb_password_bm` | `toDate(create_time)` | `(id, create_time)` | 其余 5 类结构化基准表；前 3 者建议配置 `prj_overview_*` 投影 |
| `dasb_dir_bm` / `dasb_file_bm` | — | — | 3.8.1 文件基准（含 SHA-256 指纹） |
| `dasb_field_sample` / `dasb_file_sample` | — | — | SM4 加密样例表（对应视图 `v_dasb_field_sample`、`v_dasb_file_sample`） |
| `dasb_task_comparison` 及子表 | — | — | 基准对比结果与差异明细 |

## 2. DSCG 新分类分级结果与统计（`tas_scan_task_*`）
| 表名 | 分区键 (`PARTITION BY`) | 排序键 (`ORDER BY`) | 关键业务字段 |
| :--- | :--- | :--- | :--- |
| `tas_scan_task_field` | `(tenant_id, toYYYYMM(task_start_time))` | `(tenant_id, task_id, task_version, id)` | `data_resource_id`, `db_name`, `table_name`, `column_name`, `task_id`, `task_type` (`1`/`2`), `template_id`, `task_version`, `is_latest` (`1`=当前最新，`0`=历史), `check_status` (`0`=未核查，`1`=已核查), `confirm_status`, `data_type_id`, `label_id`, `grade_id`, `check_desc` |
| `tas_scan_task_table` | 按租户/月份分区 | `(tenant_id, task_id, ...)` | 表级分类分级结果，含 `db_object_id`, `table_object_id` |
| `tas_scan_task_file` | 按租户/月份分区 | `(tenant_id, task_id, ...)` | 非结构化文件识别/分类分级结果；**注意 BUG-06**：需核查 `check_desc` 列存在性 |
| `dscg_changed_{table,file}_manifest` | — | — | 增量扫描差量清单 |
| `tas_scan_task_*_statistics` (6 表) | — | — | DSCG 首页预聚合统计（由 XXL-Job `dscgHomeStatistic` 刷新） |

## 3. 流转监测、对外接口、订阅与多级标签
- **`titan_record` / `titan_record_file` / `trs_data_map`**：实时流量与数据地图明细（`titan_record` 触发 `mv_asset_stats`, `mv_asset_resources`, `mv_tree_stats` 实时物化视图）。
- **`titan.trs_risk`**：百亿级风险流水表（`INF-02` 无 TTL，**绝对禁止 Mutation**）。
- **`dsmc_ext_interface_monitor`**：对外接口监测流水表。
- **`dsmp_subscription_{api_call,kafka_push,sftp_push,syslog_push}_record` + `_{kafka,syslog}_push_ledger`**：3.8.1 发布订阅 6 张流水与去重台账表（`F5`）。
- **`ml_ch_tag_result`**：多级标签统一事实表（`ReplacingMergeTree`，按 `(dimension_code, entity_key, tag_code, tag_value, version, is_deleted)` 存储）。
