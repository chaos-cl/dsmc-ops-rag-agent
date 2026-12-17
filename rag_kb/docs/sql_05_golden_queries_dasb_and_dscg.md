---
doc_id: sql_05_golden_queries_dasb_and_dscg
title: Golden SQL 模板库（二）：DASB 基准与 DSCG 分类分级（MySQL + CK）
domain: sql
intent: [golden_sql, dasb_query, dscg_query, clickhouse_query]
tables: [tas_asset_db_service, tas_asset_ext, dasb_asset_ext, dasb_benchmark_scan_task, dasb_benchmark_scan_resource, dasb_benchmark_scan_log, dasb_table_bm, dasb_database_bm, tas_scan_task, tas_task_asset_relation, tas_scan_task_field, tas_scan_task_table, tas_scan_task_file]
bug_ids: [R1, R14, BUG-06, BUG-07, BUG-09, PERF-01]
components: [mysql, clickhouse]
risk_level: readonly
---

# Golden SQL 模板库（二）：DASB 基准与 DSCG 分类分级（MySQL + ClickHouse）

## 1. 排查可扫描 DB 资产缺失 `dasb_asset_ext` 或 `default_auth` 隐形凭据陷阱（MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT
    t.id AS asset_id,
    t.asset_name,
    t.server_ip,
    t.meta_update_state,
    d.id AS dasb_ext_id,
    d.default_auth,
    CASE WHEN e.auth_param IS NOT NULL AND TRIM(e.auth_param) != '' THEN 1 ELSE 0 END AS has_main_auth
FROM tas_asset_db_service t
LEFT JOIN dasb_asset_ext d ON d.db_service_id = t.id
LEFT JOIN tas_asset_ext e ON e.db_service_id = t.id
WHERE IFNULL(t.delete_flag, 0) = 0
  AND t.meta_update_state = 50
  AND (d.id IS NULL OR IFNULL(d.default_auth, 0) = 0)
ORDER BY t.id;
```

## 2. 精确排查 DSCG `tas_task_asset_relation` 孤儿占用行（BUG-07，MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT r.id, r.task_id, r.asset_id, r.task_type, r.tenant_id
FROM tas_task_asset_relation r
LEFT JOIN tas_scan_task t ON t.id = r.task_id
WHERE t.id IS NULL
LIMIT 200;
```

## 3. 核查近 7 天 DSCG 任务执行与队列卡死态势（MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT
    task_type,
    task_status,
    COUNT(*) AS cnt,
    MAX(update_time) AS latest_update
FROM tas_scan_task
GROUP BY task_type, task_status
ORDER BY task_type, task_status;
```

## 4. 按排序键前缀高效查 DSCG 待核查字段数（ClickHouse `readonly=1`）
```sql
-- 严格带上 is_latest = 1，并尽量按 tenant_id / task_id 过滤以命中排序键前缀
SELECT
    tenant_id,
    task_id,
    task_type,
    data_resource_id,
    template_id,
    count() AS uncheck_field_cnt
FROM titan.tas_scan_task_field
WHERE tenant_id = 2
  AND is_latest = 1
  AND check_status = 0
GROUP BY tenant_id, task_id, task_type, data_resource_id, template_id
ORDER BY uncheck_field_cnt DESC
LIMIT 100;
```

## 5. ClickHouse 25.8 监控系统状态（Mutation 积压 + Projection 物化状态）
```sql
-- 1) 检查是否有积压或卡住的异步 Mutation（正常应为 0）
SELECT database, table, mutation_id, command, create_time, parts_to_do, latest_fail_reason
FROM system.mutations
WHERE is_done = 0
ORDER BY create_time;

-- 2) 核对 DASB 基准概览投影状态（PERF-01 缓解措施）
SELECT database, table, name, type
FROM system.projections
WHERE database = 'titan'
  AND table LIKE 'dasb_%_bm';
```

## 6. 单遍零 `GLOBAL JOIN` 查询 DASB 最近两次基准表数对比（ClickHouse）
```sql
-- 利用 groupArray + arrayReverseSort 消除 WITH CTE 7 次扫表放大
SELECT
    group_id AS biz_system_id,
    scans[1].1 AS latest_scan_time,
    toUInt64(scans[1].2) AS latest_scan_count,
    if(length(scans) >= 2, CAST(scans[2].1, 'Nullable(DateTime64(3))'), CAST(NULL, 'Nullable(DateTime64(3))')) AS prev_scan_time,
    if(length(scans) >= 2, toUInt64(scans[2].2), toUInt64(0)) AS prev_scan_count
FROM (
    SELECT
        group_id,
        arrayReverseSort(x -> x.1, groupArray((task_start_time, scan_cnt))) AS scans
    FROM (
        SELECT biz_system_id AS group_id, task_start_time, count() AS scan_cnt
        FROM titan.dasb_table_bm
        WHERE biz_dept_id = <DEPT_ID>
        GROUP BY biz_system_id, task_start_time
    )
    GROUP BY group_id
)
ORDER BY biz_system_id ASC
LIMIT 50;
```
