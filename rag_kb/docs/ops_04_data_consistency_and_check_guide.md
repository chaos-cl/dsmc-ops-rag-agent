---
doc_id: ops_04_data_consistency_and_check_guide
title: 平台数据核查、跨表一致性核对与 DDL 升级校验指引
domain: ops
intent: [data_check, consistency, dscg_check, ddl_order]
tables: [dsmcp_risk, dsmcp_risk_handle, dsmcp_risk_order, trs_risk, tas_scan_task_field, tas_scan_task_file, tas_task_asset_relation, dsmp_subscription, ml_ch_tag_result]
bug_ids: [BUG-06, BUG-09, CORE-04, F5]
components: [dsmc-dscg-service, dsmp-subscription, mltags-module, idm-server]
risk_level: readonly
---

# 平台数据核查、跨表一致性核对与 DDL 升级校验指引

## 1. DSCG 数据核查正确操作方式（规避 `BUG-09`）
- **不要在前端「字段级视图」逐字段点击「确认 → 确定」**：当前版本驱动会将单行 `UPDATE` 改写为全表同步 Mutation，单次耗时 11～14.5 分钟且不会联动置 `check_status = 1`。
- **推荐做法**：使用平台 UI「**一键核查**」，或调用官方后端接口 `POST /dscg/scan/check/checkAllField`（携带登录鉴权 Token），由服务端统一联动更新 ClickHouse 字段表、表视图、MySQL `tas_scan_check_task_record` 及 `tas_task_asset_relation.check_status = 1`。

## 2. 风险告警处置双向一致性核对原则
- 平台风险处置涉及 **MySQL 侧 8 张表**联动：
  - IDM 侧 4 表：`trs_risk` ↔ `idm_risk_handle` ↔ `trs_risk_ext` ↔ `trs_risk_approve_history`；
  - 省分处置侧 4 表：`dsmcp_risk` ↔ `dsmcp_risk_handle` ↔ `dsmcp_risk_order` ↔ `dsmcp_risk_order_flow`。
- 排查页面状态不一致时（如列表显示已处置但点开无工单/无流转记录），应按上述 8 表关联核查是否存在单边写入或审批流缺失；**严禁为对齐状态去修改 ClickHouse `titan.trs_risk` 大表**。

## 3. 3.8.1 升级部署易漏 SQL / DDL 校验清单
如环境为从 3.8.0 升级或补丁合并，重点核查以下 4 处易漏库表对象：
1. **MySQL 升级包基准校验**：必须使用 1103 修正版 `U3.8.0.260630@3.8.1.260930.sql`（早期基线包同名 SQL 含 `CREATE TABLE IF NOT EXISTS IF NOT EXISTS` 语法错误）；并确认 `dsmc-province-common`（8 张 `dsmcp_snapshot_*`）与 `dsmc-asset`（`dsmc_smp_audit_rule`）的 `umysql` 增量脚本已执行。
2. **`dasb_asset_ext` 存量补充**：确保 `tas_asset_db_service` 中存量库资产已同步到 `dasb_asset_ext`，否则基准任务界面选不到旧库。
3. **发布订阅 ClickHouse 6 张流水表（`F5`）**：确认 `titan` 库已建齐 `dsmp_subscription_{api_call,kafka_push,sftp_push,syslog_push}_record` 与 `dsmp_subscription_{kafka,syslog}_push_ledger`；注意 `dsmp_subscription.switch_status` 中 `0` 代表启用。
4. **多级标签 CK 统一事实表 & DSCG 核查列（`BUG-06`）**：确认已执行 `ml_ch_tag_result.sql`（缺此表会导致多级标签打标全失败），且 `titan.tas_scan_task_file` 已通过 `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` 补齐 `check_desc` 等列。
