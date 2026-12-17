---
doc_id: ops_02_platform_daily_ops_and_onboarding
title: 平台原生日常巡检、DASB 与 DSCG 全链路配置及新资产纳管指引
domain: ops
intent: [onboarding, new_asset, dasb_setup, dscg_create, daily_inspection, scheduling]
tables: [sys_buz_system, tas_asset_db_service, tas_asset_ext, dasb_asset_ext, dasb_benchmark_scan_task, dasb_benchmark_compare_task, tas_scan_task, tas_task_asset_relation, xxl_job_info]
bug_ids: [R1, R4, R7, R14, DSCG-07, DSCG-08]
components: [dsmc-asset, dsmc-dasb-server, dsmc-dasb-center, dsmc-dscg-service, xxl-job-admin]
risk_level: readonly
---

# 平台原生日常巡检、DASB 与 DSCG 全链路配置及新资产纳管指引

## 一、平台周/日常原生只读巡检要点
建议每周在空闲窗口（`14:00–17:30`）通过平台界面与只读查询核对以下 4 项健康度：
1. **主机与服务存活**：核查 `<NODE_APP_HOST>` 根分区 `/` `< 75%`、`<NODE_DATA_HOST>` 内存/Swap 稳定、Nacos 注册中心 34 个微服务实例在线。
2. **DASB 基准任务健康度**：在平台「数据安全基准 → 任务管理」及 XXL-Job 控制台检查活跃扫描与对比任务无大面积超时失败；通过 MySQL 只读 SQL 检查无重复纳管资产冲突。
3. **DSCG 新分类分级健康度**：在平台「新分类分级 → 任务管理」检查无长期卡在「运行中」的僵尸任务；在 ClickHouse 只读查询 `system.mutations` 确认 `is_done = 0` 的积压数为 `0`。
4. **风险与订阅健康度**：确认 MySQL `dsmcp_risk` 处置链路正常、`dsmp-subscription` Quartz 调度与 ClickHouse 6 张 `dsmp_subscription_*` 表无报错。

## 二、新接入数据库资产全链路纳管前置条件与步骤（DASB → DSCG）
> **严格顺序**：资产登记与测连通过 → 确认 `dasb_asset_ext` 就绪 → 建 DASB 基准扫描任务并跑完首轮 → 建 DASB 对比任务（待 `>=2` 批扫描后生效）→ 建 DSCG 识别与分类分级任务 → 核查确认。

### 1. 前置就绪条件（MySQL 只读核查）
新数据库资产必须在 `tas_asset_db_service` 满足：
- `delete_flag = 0`（有效未删除）；
- `meta_update_state = 50`（元数据更新成功）；
- `tas_asset_ext.auth_param` 具备有效凭据且平台连通性测试通过；
- **`dasb_asset_ext` 关键核查（`R1` 防坑）**：必须存在对应 `db_service_id` 记录；且若使用主资产凭据，`default_auth` 必须为 `1`（若为 `0` 或 `NULL` 且自定义凭据为空，扫描器会覆盖主凭据导致连接失败）。

### 2. DASB 扫描与对比任务错峰配置原则
- **资产分组**：大型库（`>5万` 表）建议单独成组，普通库按「部门(`sys_buz_system.dept_id`) + 业务系统」每组 `<=10` 库拆分，避免单任务超时。
- **错峰时间窗**：
  - 扫描任务 Cron 均匀分布于 **`18:00 – 次日 09:00`**（约每 10 分钟错开触发，重型库等距穿插）；
  - 对比任务 Cron 分布于 **`09:30 – 13:30`**（`task_type = '0'` 相邻两次结果对比）。
- **防重复纳管原则（`R14`）**：同一数据库资产不能同时被多个基准扫描（或对比）任务占用，建任务前需联合核对主表 `data_resource_ids`、`_resource` 子表（关联有效主表）以及通配任务。

### 3. DSCG 识别与分类分级任务创建及级联说明
- **前提**：目标库资产已在 ClickHouse `dasb_table_bm` / `dasb_field_bm` 产出了至少 1 轮成功基准快照。
- **创建顺序**：先创建 `task_type = 1`（数据类型识别任务）→ 再创建 `task_type = 2`（分类分级任务），错峰调度于 **`20:00 – 08:00`**。
- **重要说明（`BUG-08`）**：3.8.1 源码虽实现了 `baselineScanCompletionJob` 与 `dataTypeScanCompletionJob` 级联 Handler，但生产默认未在 `xxl_job_info` 初始化，因此需为识别任务与分类分级任务分别配置独立的夜间错峰 Cron（识别早于分类），或手动按 `识别 → 分类` 顺序触发。
- **占用冲突排查（`BUG-07`）**：若前端报「资产已被其他任务占用」但界面查不到冲突任务，通常是 `tas_task_asset_relation` 中存在主表已删的孤儿行，需通过 SQL 关联 `tas_scan_task` 核实。
