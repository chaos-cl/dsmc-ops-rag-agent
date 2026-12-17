# 06 核心业务逻辑骨架与高性能 SQL 范式手册

> 对应细分知识切片：`rag_kb/docs/code_01~04.md`。用于精确解答“业务口径怎么算”“代码为何报错”“SQL 为何慢或写不进数据”。

## 一、核心业务源码口径清单
1. **DASB 防重复纳管占用口径（`CommonManager.getBuzIdAssetsMap` / R14）**：
   - 必须联合排除：① 主表 `data_resource_ids` CSV；② `_resource` 子表 `INNER JOIN` 活跃主表（滤掉孤儿行）；③ 空 `data_resource_ids` 但指定 `business_system_ids` 的全系统通配任务；④ 空 `data_resource_ids` 且空 `business_system_ids` 的全部门通配任务。
2. **DASB 隐形凭据逻辑（`TaskBenchmarkScanServiceImpl.expandConnectParams` / R1）**：
   - `dasb_asset_ext.default_auth` 为 `0` 或 `NULL` 时，会用 `scan_username`/`scan_password` 强覆盖主资产凭据（即使为空），使用主资产凭据时必须保证 `default_auth = 1`。
3. **DSCG Redis Streams 状态机与热修核心（BUG-01 / 02 / 09 / 10）**：
   - `TaskQueueRunner` 覆写 `@Order(700)` 晚于 `DataCenterRunner(@Order(600))`；
   - `TaskQueueCoordinator.claimLoop` 改用 `catch (Throwable)` 防止虚拟线程静默死亡；
   - 核查使用 UI「一键核查」或 `POST /dscg/scan/check/checkAllField`，规避 `clickhouse-jdbc` 单行 Mutation 14 分钟转圈。
4. **风险处置 8 表流转与 SDD 表清单查询口径**：
   - MySQL 侧 `trs_risk` 4 表 + `dsmcp_risk` 4 表构成双向闭环；
   - `/sdd/tableDataList/normal/list` 联查 `tas_asset_db_table_<template_id>` 与 `tas_asset_db_service` 时默认不过滤 `e.delete_flag = 0`。

## 二、ClickHouse & MySQL 关键 SQL 重写范式
- **统计最近 N 批（根治 `PERF-01`）**：用 `groupArray((task_start_time, scan_cnt))` + `arrayReverseSort` 替代 `WITH CTE + GLOBAL JOIN`，单表扫描从 7 次降为 1 次并命中 `prj_overview_agg` 投影。
- **拷贝防列别名遮蔽（`R12`）**：`INSERT INTO tbl (...) SELECT ... FROM tbl AS _src WHERE _src.task_id = ...`。
- **MySQL 命令行**：使用 `MYSQL_PWD` 传密、`SET SESSION TRANSACTION READ ONLY;`、严禁 `--raw`。
