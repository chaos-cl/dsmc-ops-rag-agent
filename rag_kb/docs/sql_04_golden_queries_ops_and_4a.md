---
doc_id: sql_04_golden_queries_ops_and_4a
title: Golden SQL 模板库（一）：系统资产、风险处置、审计日志与 4A 台账（只读）
domain: sql
intent: [golden_sql, sql_query, ops_query, 4a_query, risk_query]
tables: [sys_buz_system, sys_department, tas_asset_db_service, dsmcp_risk, dsmcp_risk_handle, dsmcp_risk_order, trs_risk, sys_audit_event, ums_sys_log, dsmc_sdd_sensitive_upload_log, sdd_discover_task]
bug_ids: [DATA-01, DATA-03, DATA-05]
components: [mysql]
risk_level: readonly
---

# Golden SQL 模板库（一）：系统资产、风险处置、审计日志与 4A 台账（只读）

> 所有查询均建议在会话前执行 `SET SESSION TRANSACTION READ ONLY;`（MySQL）或附带 `readonly=1`（ClickHouse）。

## 1. 核查有效业务系统清单（全平台基准口径）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT b.id AS biz_system_id, b.business_name, b.dept_id, d.depart_name
FROM sys_buz_system b
LEFT JOIN sys_department d ON d.id = b.dept_id
WHERE IFNULL(b.delete_flag, 0) = 0
ORDER BY b.id;
```

## 2. 风险告警处置率与多表一致性核对（MySQL，不碰 CK `trs_risk`）
```sql
SET SESSION TRANSACTION READ ONLY;
-- 统计指定时间窗口内省分风险表处置状态分布
SELECT
    handle_state,
    order_handle_state,
    COUNT(*) AS cnt
FROM dsmcp_risk
WHERE create_time >= DATE_SUB(NOW(), INTERVAL 30 DAY)
GROUP BY handle_state, order_handle_state;

-- 排查存在未同步工单/处置明细的异常状态风险记录
SELECT r.id, r.event_id, r.handle_state, r.order_handle_state, r.create_time
FROM dsmcp_risk r
WHERE r.create_time >= DATE_SUB(NOW(), INTERVAL 30 DAY)
  AND (
    (r.handle_state = 1 AND NOT EXISTS (SELECT 1 FROM dsmcp_risk_handle h WHERE h.risk_id = r.id))
    OR (r.order_handle_state = 1 AND NOT EXISTS (SELECT 1 FROM dsmcp_risk_order o WHERE o.risk_id = r.id))
  )
LIMIT 100;
```

## 3. 检查操作日志异常未来时间戳与近期操作密度
```sql
SET SESSION TRANSACTION READ ONLY;
-- sys_audit_event 未来毫秒时间戳排查
SELECT COUNT(*) AS future_cnt, MAX(event_time) AS max_event_ms
FROM sys_audit_event
WHERE event_time > (UNIX_TIMESTAMP(NOW()) + 3600) * 1000;

-- ums_sys_log 按月操作分布
SELECT DATE_FORMAT(create_time, '%Y-%m') AS ym, COUNT(*) AS log_cnt
FROM ums_sys_log
WHERE create_time >= DATE_SUB(NOW(), INTERVAL 6 MONTH)
GROUP BY ym
ORDER BY ym;
```

## 4. 4A 关联表级一般分类分级（3/4 小级）统计（复刻 UI `/sdd/tableDataList/normal/list` 口径）
*(注：`<TEMPLATE_ID>` 需先从 `sdd_classification_template` 查询对应有效模板 ID，`tas_asset_db_table_<TEMPLATE_ID>` 为动态模板表。)*
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT
    g.grade_name,
    COUNT(*) AS table_cnt,
    SUM(CASE WHEN e.jx_db_id IS NOT NULL AND TRIM(e.jx_db_id) != '' THEN 1 ELSE 0 END) AS linked_4a_cnt
FROM `tas_asset_db_table_<TEMPLATE_ID>` a
LEFT JOIN tas_asset_db_service e ON e.id = a.db_service_id
LEFT JOIN sdd_grade_info g ON g.id = a.grade_id
WHERE a.tenant_id = 2
  AND a.check_state = 1
  AND g.grade_name IN ('一般级-第3小级', '一般级-第4小级')
GROUP BY g.grade_name;
```

## 5. 4A 敏感数据上报同步日志只读检索（MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT
    l.id,
    l.task_id,
    t.task_name,
    l.upload_status,
    l.upload_time,
    l.create_by
FROM dsmc_sdd_sensitive_upload_log l
LEFT JOIN sdd_discover_task t ON t.id = l.task_id
WHERE l.upload_time >= DATE_SUB(NOW(), INTERVAL 30 DAY)
ORDER BY l.upload_time DESC
LIMIT 200;
```
