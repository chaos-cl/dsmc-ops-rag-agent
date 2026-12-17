---
doc_id: bug_03_dscg_service_and_ck_bug06_10
title: DSCG 业务服务、核查转圈、重扫报错与 CK 缺列故障（BUG-06 ~ BUG-10）
domain: troubleshooting
intent: [dscg_check_hang, dscg_rescan_error, ck_schema_drift, bug_06, bug_07, bug_08, bug_09, bug_10]
tables: [tas_scan_task, tas_task_asset_relation, tas_scan_task_table, tas_scan_task_field, tas_scan_task_file, xxl_job_info]
bug_ids: [BUG-06, BUG-07, BUG-08, BUG-09, BUG-10, DSCG-03, DSCG-07, DSCG-08, DSCG-10, DSCG-11]
components: [dsmc-dscg-service, clickhouse-jdbc, xxl-job-admin]
risk_level: readonly
---

# DSCG 业务服务、核查转圈、重扫报错与 CK 缺列故障（BUG-06 ~ BUG-10）

## 1. `BUG-06` [P1]：非结构化文件一键核查报 `NO_SUCH_COLUMN_IN_TABLE: check_desc`
- **调用链**：`UnstructuredCheckController.fileCheckAll` → `CheckCkScanTaskFileMapper.batchUpdateFileCheckStatus`。
- **根因**：3.8.1 两份 ClickHouse 升级脚本（`dsmc-dscg-service/config/uck/1.0.0/updateck.sql` 与 `clickhouse-dsmc-data/initdb.d/U3.8.1.260930.sql`）定义分叉且缺存量表 `ALTER TABLE ADD COLUMN`，导致 `titan.tas_scan_task_file` 等表缺少 `check_desc` 等新增列。
- **处置方案**：在 `14:00–17:30` 空闲窗比对 `DESCRIBE TABLE titan.tas_scan_task_file` 与最新 DDL，仅做安全的增量 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`（严禁改写现有数据）。

## 2. `BUG-07` [P2]：前端新建 DSCG 任务报「资产已被其他任务占用」但页面找不到任务
- **根因**：`AssetDataService.saveTaskAssetRel` 调用 `listOccupiedAsset` 时未 `INNER JOIN tas_scan_task`、未过滤已删历史任务残留的 `tas_task_asset_relation` 孤儿行及 `tenant_id`。
- **只读核查**：关联 `tas_task_asset_relation r LEFT JOIN tas_scan_task t ON t.id = r.task_id` 查找 `t.id IS NULL` 的孤儿占用行；若确认属已删任务残留，需在备份确认后由 DBA/运维评估清理或推动研发修复联查逻辑。

## 3. `BUG-08` [P2]：为何 DASB 扫描完成后没有自动触发 DSCG 识别/分类分级？
- **根因**：源码 `ScanCompletionJobHandler` 中虽实现了 `baselineScanCompletionJob` 与 `dataTypeScanCompletionJob`，但升级包 SQL 未在 `xxl_job_info`（DSCG 执行器组）初始化这两条记录。
- **现状规避**：在平台任务管理为「数据类型识别」与「分类分级」配置独立的夜间错峰 Cron 调度（识别早于分类），或手动按 `识别 → 分类` 顺序触发。

## 4. `BUG-09` [P0]：单字段数据核查点「确定」转圈 11～14.5 分钟卡死
- **根因实证**（ClickHouse `system.query_log`）：
  1. `ClickHouseJdbcRepository.updateFieldConfirmDataInfoLightweight` 编写的是轻量 `UPDATE titan.tas_scan_task_field SET ... WHERE id = ? SETTINGS allow_experimental_lightweight_update = 1`；
  2. **但 `clickhouse-jdbc` 驱动将其改写为同步重量级 Mutation**：
     `ALTER TABLE titan.tas_scan_task_field UPDATE ... WHERE id = ? SETTINGS mutations_sync=1, allow_experimental_lightweight_update = 1`；
  3. 且 `WHERE id = ?` 缺少排序键前缀 `(tenant_id, task_id, task_version, id)`，每次同步重写整张 9,000+ 万行（75.7 GiB）大表，单次耗时 **675s ～ 872s**（11～14.5 分钟）；
  4. 同源附带问题：确认接口仅改 `confirm_status = 1` 未同步置 `check_status = 1`；台账列表 `GLOBAL IN` 分页单次扫描 1.22 亿行耗时 45~47s。
- **平台原生绕过方案**：日常核查请使用平台 UI「**一键核查**」或官方接口 `POST /dscg/scan/check/checkAllField`，**避免在页面逐字段点击「确认」**；待核查数量可通过 `sql_05` 只读 SQL 在 ClickHouse 查询。

## 5. `BUG-10` [P1]：字段级重扫报 `Rescan source records not found, rescanTaskId=xxx`
- **根因**：`ClassificationService.handleReScanTask` 直接采用前端传来的 `detail.getTaskType()`（常误传为 `1`）赋值 `rescanTaskType`，未以数据库 `tas_scan_task.task_type`（如分类任务 `task_type=2`）为准，导致引擎去查 `task_id = xxx AND task_type = 1` 返回 0 行报错。
- **影响**：得益于 `BUG-02` 热修，引擎拦截 `IllegalArgumentException` 后不会再崩溃卡死；根治需产线后端以库内 `tasScanTask.getTaskType()` 为准。
