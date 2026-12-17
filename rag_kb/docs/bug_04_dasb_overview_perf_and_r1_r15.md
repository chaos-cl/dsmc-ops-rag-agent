---
doc_id: bug_04_dasb_overview_perf_and_r1_r15
title: DASB 基准概览超时根因（PERF-01）与基准业务 15 项避坑要点（R1–R15）
domain: troubleshooting
intent: [dasb_timeout, performance, projection, r1_r15, dasb_bugs]
tables: [dasb_field_bm, dasb_table_bm, dasb_database_bm, dasb_permission_bm, dasb_asset_ext, dasb_benchmark_scan_task, dasb_benchmark_compare_task]
bug_ids: [PERF-01, PERF-03, PERF-04, R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14, R15]
components: [dsmc-dasb-server, dsmc-dasb-center, dsmc-dasb-task, clickhouse]
risk_level: readonly
---

# DASB 基准概览超时根因（PERF-01）与基准业务 15 项避坑要点（R1–R15）

## 一、`PERF-01` [P0]：基准概览 `/api/dasb/benchmark/overview/queryScanStatsPage` 超时根因与优化
1. **四层叠加根因**：
   - **索引失配**：8 张 `dasb_*_bm` 表按 `PARTITION BY toDate(create_time)` 分区、按 `(id, create_time)` 排序，而概览接口按 `biz_dept_id` / `biz_system_id` / `data_resource_id` / `db_type` / `task_start_time` 过滤，导致**零分区裁剪、零主键命中**。
   - **CTE 内联放大 7 倍**：ClickHouse 不物化 `WITH scan_times ...`，`Common.xml` 中 `scan_times` 被直接/间接引用 5 次 + `UNION ALL` 2 次 = **单条 SQL 触发 7 次全表扫 + 5 次 `GLOBAL JOIN`**。
   - **Service 8 表 14 倍串行放大 + 分页错位 Bug + N+1**：PageHelper 对 8 张表各做一次 `count(0)` + 一次数据查询 = `7 × 2 × 8 = 112` 次串行全表扫；独立 `LIMIT 0,10` 后内存 `mergeDataByBuz` 在空表库/缺视图系统场景下返回超过 `pageSize` 条错位记录；循环内另对 `dasb_database_bm` 执行 N+1 次查询。
2. **临时缓解措施（ClickHouse 25.8 Projection）**：
   在 `dasb_{view,synonym,permission,table,field}_bm` 5 张大表建立 `prj_overview_agg`（按 5 维预聚合 `count()`）与 `prj_overview_ord`（窄列排序投影），可将单部门筛选从 2 分钟超时降至 10~39 秒。
3. **产线代码根治方案**：
   用 ClickHouse 原生 `groupArray((task_start_time, scan_cnt))` + `arrayReverseSort(x -> x.1, ...)` 替代 `WITH CTE + GLOBAL JOIN`，单表扫描从 7 次降为 1 次并 100% 命中 `prj_overview_agg`，将耗时降至 100~300 ms，同时在 `DasbBenchmarkOverviewService` 修复多表合并分页与 N+1 查询。

## 二、DASB 平台业务与数据库 15 项防坑要点（R1–R15）
- **R1（隐形凭据陷阱）**：`dasb_asset_ext.default_auth` 为 `0` 或 `NULL` 时，`TaskBenchmarkScanServiceImpl.expandConnectParams` 会强制使用空的 `scan_username`/`scan_password` 覆盖主资产 `tas_asset_ext.auth_param` 导致连接失败 → 使用主资产凭据时须保持 `default_auth = 1`。
- **R3 / R6（时间跨零点与强类型）**：跨午夜任务时间平移必须线性偏移天数，避免出现 `end_time < start_time`；ClickHouse SQL 时间字面量统一使用 `toDateTime64('YYYY-MM-DD HH:MM:SS.mmm', 3)`。
- **R4 / R7（XXL-JOB 调度字段规范）**：`xxl_job_info` 中 `trigger_next_time` 必须为严格大于 `NOW() + 60s` 的合法时间戳且 `misfire_strategy = 'DO_NOTHING'`；Cron `"0 %d %d * * ?"` 不得带尾随空格。
- **R8（外键级联清理顺序）**：`dasb_benchmark_scan_log` / `dasb_benchmark_compare_log`（及其 `_detail`）对任务主表建有外键约束，清理历史任务必须严格按 `_log_detail → _log → _resource → 主表` 顺序操作。
- **R9 / R13（现网已知特例）**：空表库资产（`table_num = 0`）仅写 `dasb_database_bm`、`dasb_table_bm` 为空属合法；新建对比任务首日无差异（需 `>=2` 批成功扫描）属正常预期。
- **R12（ClickHouse 列别名遮蔽）**：`INSERT INTO ... SELECT ... WHERE` 必须显式声明源表别名 `AS _src` 并用 `_src.<col>` 限定列，禁止表达式别名遮蔽过滤列。
- **R14（防重复纳管全口径）**：核查资产占用必须联合排查主表 CSV、`_resource` 子表（`INNER JOIN` 活跃主表过滤孤儿行）、以及 `data_resource_ids` 为空的系统/部门通配任务。
- **R15（周期去重窗口）**：评估周期任务覆盖度时需兼顾时间跨度与周级邻近窗口去重。
