---
doc_id: sql_01_dialect_and_pitfalls
title: MySQL 8.0 与 ClickHouse 25.8 方言避坑与只读安全规范
domain: sql
intent: [sql_dialect, clickhouse_pitfalls, mysql_pitfalls, query_safety]
tables: [titan.trs_risk, titan.tas_scan_task_field, titan.dasb_field_bm]
bug_ids: [BUG-09, PERF-01, PERF-04, R6, R12]
components: [clickhouse, mysql]
risk_level: readonly
---

# MySQL 8.0 与 ClickHouse 25.8 方言避坑与只读安全规范

编写或生成任何平台 SQL 查询或数据脚本时，必须遵守以下数据库方言防坑规则：

## 一、ClickHouse `25.8.28.1`（兼容测试 `23.8.16.40`）七大防坑规则
1. **绝对禁止对 `titan.trs_risk` 执行 Mutation**：该表规模达百亿行级，严禁 `ALTER TABLE ... UPDATE/DELETE`；只读查询必须限制分区/时间范围并加 `LIMIT` 与 HTTP 参数 `readonly=1`。
2. **禁止 `INSERT ... SELECT` 列别名遮蔽（R12）**：
   ClickHouse 中 `SELECT` 表达式别名优先级高于源表列名。以下写法会令 `WHERE` 恒假而静默写 `0` 行：
   - ❌ 错误：`INSERT INTO tbl (task_start_time, ...) SELECT toDateTime64('...', 3) AS task_start_time, ... FROM tbl WHERE task_start_time = toDateTime64('...', 3)`
   - ✅ 正确：显式声明源表别名 `AS _src`，不在 `SELECT` 中起冲突别名，所有源表列写成 `_src.<col>`：
     ```sql
     INSERT INTO `titan`.`dasb_table_bm` (`id`, `task_start_time`, ...)
     SELECT ..., toDateTime64('2026-11-01 01:00:00.000', 3), ...
     FROM `titan`.`dasb_table_bm` AS _src
     WHERE _src.task_id = 56 AND _src.task_start_time = toDateTime64('2026-12-01 01:00:00.000', 3);
     ```
3. **日期时间统一强类型字面量（R6）**：统一使用 `toDateTime64('YYYY-MM-DD HH:MM:SS.mmm', 3)`，避免 `parseDateTime64BestEffort` 的解析歧义；天数平移使用 `addDays(_src.col, -N)`。
4. **CTE 不物化陷阱（PERF-01）**：ClickHouse 不会缓存 `WITH` CTE 结果，多次引用会重复全表扫描。统计最近 N 次扫描应使用原生 `groupArray(...)` + `arrayReverseSort(...)` 单遍聚合，避免 `WITH` + `GLOBAL JOIN`。
5. **排序键前缀裁剪（BUG-09）**：
   - `tas_scan_task_field` 排序键为 `(tenant_id, task_id, task_version, id)`，分区键 `(tenant_id, toYYYYMM(task_start_time))`。查询务必带上 `tenant_id` 与 `task_id` / `task_version` / `task_start_time`！
   - `dasb_table_bm` / `dasb_field_bm` 主表分区键为 `toDate(create_time)`、排序键 `(id, create_time)`；仅当命中 `prj_overview_agg` / `prj_overview_ord` 投影列的简单聚合时才避免全分区扫。
6. **避免驱动将轻量 `UPDATE` 改写为同步 Mutation**：在 `tas_scan_task_field` 上通过 `clickhouse-jdbc` 发 `UPDATE ... WHERE id = ?` 会被改写成全表同步 `ALTER TABLE UPDATE ... SETTINGS mutations_sync=1`（耗时 11~14 分钟），业务核查应走原生批量接口或页面「一键核查」。
7. **集群与单机 DDL 区分**：单机部署使用普通 `MergeTree`；集群 DDL 中的 `ON CLUSTER {cluster}` 仅用于集群模式，单机执行前须核对本地表与分布式表定义。

## 二、MySQL `8.0.46`（`idss_dsmcp`）五大防坑规则
1. **命令行解析严禁 `--raw` / `-r`**：`mysql --batch` 输出中字段内换行会被转义为 `\n`；附加 `--raw` 会把原始换行吐出导致按行 `\t` 切分列错位！必须禁用 `--raw` 并用单遍反转义处理 `\n \r \t \\ \0`。
2. **只读保护**：只读查询与导出会话开头强制执行 `SET SESSION TRANSACTION READ ONLY;`。
3. **跨表字符串关联字符集**：不同年代升级脚本建表排序规则可能存在差异，跨表 `JOIN` / `=` 字符串字段显式附加 `COLLATE utf8mb4_general_ci`。
4. **`TIMESTAMP` 时区偏移适配**：生产 MySQL 通常为 `0h`（东八区），部分测试/仿真环境可能为 `-8h`，涉及时间写入或对比前应先检查 `TIMESTAMPDIFF(SECOND, UTC_TIMESTAMP(), NOW())`。
5. **InnoDB 临时表事务边界**：`CREATE TEMPORARY TABLE` 必须写在 `START TRANSACTION;` 之前，否则会触发 InnoDB 隐式提交导致事务无法回滚。
