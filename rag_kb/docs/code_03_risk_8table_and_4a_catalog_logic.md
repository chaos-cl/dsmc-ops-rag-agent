---
doc_id: code_03_risk_8table_and_4a_catalog_logic
title: 核心逻辑片段（三）：风险处置 8 表流转与 SDD 表清单查询口径
domain: code_logic
intent: [risk_8table, sdd_table_catalog, normal_list_sql]
tables: [trs_risk, idm_risk_handle, trs_risk_ext, trs_risk_approve_history, dsmcp_risk, dsmcp_risk_handle, dsmcp_risk_order, dsmcp_risk_order_flow, tas_asset_db_table_template, tas_asset_db_service, sdd_grade_info]
bug_ids: [CORE-01, CORE-09, DATA-02, DATA-05]
components: [idm-server, idm-task, dsmc-province-common, dsmc-safe-operation, sdd]
risk_level: readonly
---

# 核心逻辑片段（三）：风险处置 8 表流转与 SDD 表清单查询口径

## 一、平台风险告警处置 8 表双向联动逻辑
1. **流转入库路径**：实时流风险先由 `trs-sink` 写入 ClickHouse `titan.trs_risk`（海量明细，只读查询用），再由 `idm-task` (`RiskMergeByCkTask`) 归并进入 MySQL 处置表。
2. **MySQL 处置闭环 8 张表**：
   - **IDM 底座 4 表**：`trs_risk` ↔ `idm_risk_handle` ↔ `trs_risk_ext`（状态枚举：`'已审核'` / `'误报'` / `'白名单'`） ↔ `trs_risk_approve_history`；
   - **省分处置 4 表**：`dsmcp_risk` ↔ `dsmcp_risk_handle` ↔ `dsmcp_risk_order` ↔ `dsmcp_risk_order_flow`（工单多步流转轨迹）。
3. **关键排障点**：
   - 若省分同步报错，重点查 `dsmcp_risk.ai_result` 默认值（`CORE-01`）；
   - 若「处置中心 → 风险接口」500 超时，重点查 `<NODE_DATA_HOST>` `idm-server` 的 ClickHouse Druid 连接池 `GetConnectionTimeoutException`（`CORE-09`）。

## 二、传统 SDD 表级一般分类分级清单 UI 查询口径（`/sdd/tableDataList/normal/list`）
根据反编译 `TableDataListServiceImpl` 与 `AssetDbTableTemplateMapperR.tableDataListWhere`，前端「分类分级清单 → 数据表清单」精确查询口径如下：
1. **表源**：`tas_asset_db_table_<template_id> a LEFT JOIN tas_asset_db_service e ON e.id = a.db_service_id`。
2. **核心过滤条件**：
   - `a.tenant_id = <tenant_id>`
   - `a.check_state = 1`（已核查生效）
   - `a.grade_id IN (<grade_ids>)`（如一般级-第3小级 / 一般级-第4小级）
   - 若按部门/系统/资产过滤：`e.department_id IN (...)` / `e.business_id IN (...)` / `a.db_service_id IN (...)`；
   - 若仅筛关联 4A 的资产：`(e.jx_db_id IS NOT NULL AND TRIM(e.jx_db_id) != '')`。
3. **口径细节（易错点）**：前端列表默认**不过滤** `e.delete_flag = 0`；编写统计 SQL 时若与页面总行数对齐，须保持一致口径。
4. **分类标签解析**：`a.label_id` 可能为逗号分隔 ID 串或 JSON 数组格式（如 `"[12,15]"`），需清洗括号引号后关联分类字典表翻译为分类名称。
