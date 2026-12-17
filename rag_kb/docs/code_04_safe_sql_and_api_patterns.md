---
doc_id: code_04_safe_sql_and_api_patterns
title: 核心逻辑片段（四）：ClickHouse 与 MySQL 高性能安全 SQL / 映射重写范式
domain: code_logic
intent: [sql_optimization, clickhouse_projection, safe_sql_pattern, mysql_safe_pattern]
tables: [dasb_table_bm, dasb_field_bm, tas_scan_task_field]
bug_ids: [PERF-01, PERF-04, BUG-09, R12]
components: [dsmc-dasb-server, dsmc-dscg-service, clickhouse, mysql]
risk_level: readonly
---

# 核心逻辑片段（四）：ClickHouse 与 MySQL 高性能安全 SQL / 映射重写范式

## 1. ClickHouse `WITH CTE` 改写为单遍 `groupArray` 范式（根治 `PERF-01`）
ClickHouse 不会物化 `WITH` CTE，`Common.xml` 中多次引用 CTE 会使单表被扫描 7 次。改用原生数组函数可压成 1 次扫描并命中 `prj_overview_agg` 投影：

```sql
SELECT
    group_id AS biz_system_id,
    scans[1].1 AS latest_scan_time,
    toUInt64(scans[1].2) AS latest_scan_count,
    if(length(scans) >= 2, CAST(scans[2].1, 'Nullable(DateTime64(3))'), CAST(NULL, 'Nullable(DateTime64(3))')) AS prev_scan_time,
    if(length(scans) >= 2, toUInt64(scans[2].2), toUInt64(0)) AS prev_scan_count,
    toInt64(latest_scan_count) - toInt64(prev_scan_count) AS diff_count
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
ORDER BY biz_system_id ASC;
```

## 2. ClickHouse `INSERT ... SELECT` 防列别名遮蔽范式（`R12`）
```sql
-- 必须为源表指定别名 _src，禁止在 SELECT 中起与 WHERE 过滤列同名的 AS 别名
INSERT INTO `titan`.`<TARGET_TABLE>` (`id`, `task_start_time`, `create_time`, ...)
SELECT
    _src.`id`,
    toDateTime64('2026-11-01 01:00:00.000', 3),
    addDays(_src.`create_time`, -7),
    ...
FROM `titan`.`<TARGET_TABLE>` AS _src
WHERE _src.`task_id` = <TASK_ID>
  AND _src.`task_start_time` = toDateTime64('2026-11-08 01:00:00.000', 3);
```

## 3. MySQL 命令行只读安全范式（禁 `--raw` + 只读事务）
```bash
# 使用 MYSQL_PWD 传密，禁止命令行 -p明文；禁止 --raw/-r（防止字段换行破坏列对齐）
MYSQL_PWD="<DB_PASSWORD>" mysql -h<MYSQL_HOST> -P3306 -u<DB_USER> \
  --default-character-set=utf8mb4 --batch --quick -D idss_dsmcp \
  -e "SET SESSION TRANSACTION READ ONLY; SELECT COUNT(*) FROM sys_buz_system WHERE IFNULL(delete_flag,0)=0;"
```
