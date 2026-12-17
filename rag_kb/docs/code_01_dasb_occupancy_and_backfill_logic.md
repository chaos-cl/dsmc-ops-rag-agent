---
doc_id: code_01_dasb_occupancy_and_backfill_logic
title: 核心逻辑片段（一）：DASB 资产占用校验逻辑与特征表/相似表算法
domain: code_logic
intent: [dasb_occupancy, getBuzIdAssetsMap, expandConnectParams, feature_analysis, similar_table]
tables: [dasb_benchmark_scan_task, dasb_benchmark_scan_resource, dasb_benchmark_compare_task, dasb_benchmark_compare_resource, dasb_asset_ext, dasb_table_bm]
bug_ids: [R1, R12, R14]
components: [dsmc-dasb-server, dsmc-dasb-center, dsmc-dasb-task]
risk_level: readonly
---

# 核心逻辑片段（一）：DASB 资产占用校验逻辑与特征表/相似表算法

## 一、`CommonManager.getBuzIdAssetsMap` 资产占用判定口径（R14）
在平台 `dsmc-dasb-server` 中，检查某一数据库资产是否已被现网 `dasb_benchmark_scan_task`（或对比任务）占用，需综合以下 4 类口径：
1. **主表显式列表**：`dasb_benchmark_scan_task.data_resource_ids` 逗号分隔列表中的资产 ID；
2. **资源关联子表**：`dasb_benchmark_scan_resource.resource_id` 关联到活跃主表（`INNER JOIN dasb_benchmark_scan_task t ON t.id = r.scan_task_id`）；
3. **系统通配任务**：`data_resource_ids` 为空但指定了 `business_system_ids`，代表占用了这些业务系统下的全部 DB 资产；
4. **部门通配任务**：`data_resource_ids` 与 `business_system_ids` 均为空但指定了 `business_dept_id`，代表占用了该部门下的全部 DB 资产。

## 二、`TaskBenchmarkScanServiceImpl.expandConnectParams` 隐形凭据陷阱（R1）
- 反编译逻辑显示：扫描器组装数据库连接参数时，会读取 `dasb_asset_ext.default_auth`；
- 当 `default_auth` 为 `0` 或 `NULL` 时，代码会**强制使用 `dasb_asset_ext.scan_username` / `scan_password` 覆盖主资产 `tas_asset_ext.auth_param`**（即使自定义账号密码为空，也会覆写为空导致连接认证失败）；
- 只有当 `default_auth = 1` 时，才继承主资产凭据。

## 三、`dsmc-dasb-task` 特征表与相似表核心算法
1. **大表识别（`FeatureAnalysisExcutor`）**：采用 Apache Commons Math `R_7` 四分位算法计算动态阈值 `Q3 + 1.5 * (Q3 - Q1)`（含过滤阈值与样本 `< 4` 时的兜底阈值）；临时表/中间表/备份表/不活跃表则使用内置规则表达式经 JS `ScriptEngine` 计算。
2. **相似表聚类（`SimilarTableServiceImpl`）**：由 3 个守护线程消费队列 `dasb:similar-table-analysis:queue`，流式读取 ClickHouse `dasb_field_bm`，对同库内字段集合完全一致的表进行聚类，名称最短/字典序最小的表在 `dasb_table_bm.table_role` 标记为 `TEMPLATE`，其余标记为 `CHILD` 并关联 `template_table`。
3. **1114 补丁对比分支修复**：修复了 `CompareTaskExecutor` 中 `!ASSET_TYPE_FILE` 条件反转 Bug，确保 DB 与 FILE 对比各自走正确分支，并支持 ClickHouse 集群模式下的 `ON CLUSTER` 更新。
