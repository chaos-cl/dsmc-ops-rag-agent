# 05 生产只读 Golden SQL 查询模板库

> 以下 SQL 均来自生产验证口径（详情按场景分列于 `rag_kb/docs/sql_04~05.md`），遵循 100% 只读与排序键裁剪规范。

## 1. 有效业务系统与部门归属（MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT b.id AS biz_system_id, b.business_name, b.dept_id, d.depart_name
FROM sys_buz_system b
LEFT JOIN sys_department d ON d.id = b.dept_id
WHERE IFNULL(b.delete_flag, 0) = 0
ORDER BY b.id;
```

## 2. 风险处置状态与一致性核对（MySQL，不碰 CK `trs_risk`）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT handle_state, order_handle_state, COUNT(*) AS cnt
FROM dsmcp_risk
WHERE create_time >= DATE_SUB(NOW(), INTERVAL 30 DAY)
GROUP BY handle_state, order_handle_state;
```

## 3. 排查 DB 资产缺失 `dasb_asset_ext` 或 `default_auth=0` 陷阱（MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT t.id AS asset_id, t.asset_name, t.meta_update_state, d.id AS dasb_ext_id, d.default_auth
FROM tas_asset_db_service t
LEFT JOIN dasb_asset_ext d ON d.db_service_id = t.id
WHERE IFNULL(t.delete_flag, 0) = 0 AND t.meta_update_state = 50
  AND (d.id IS NULL OR IFNULL(d.default_auth, 0) = 0);
```

## 4. 排查 DSCG 孤儿占用行（BUG-07，MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT r.id, r.task_id, r.asset_id, r.task_type, r.tenant_id
FROM tas_task_asset_relation r
LEFT JOIN tas_scan_task t ON t.id = r.task_id
WHERE t.id IS NULL LIMIT 200;
```

## 5. 按排序键前缀统计 DSCG 未核查字段（ClickHouse `readonly=1`）
```sql
SELECT tenant_id, task_id, task_type, data_resource_id, template_id, count() AS uncheck_field_cnt
FROM titan.tas_scan_task_field
WHERE tenant_id = 2 AND is_latest = 1 AND check_status = 0
GROUP BY tenant_id, task_id, task_type, data_resource_id, template_id
ORDER BY uncheck_field_cnt DESC LIMIT 100;
```

## 6. 4A 关联表级一般分类分级 3/4 级统计（MySQL）
```sql
SET SESSION TRANSACTION READ ONLY;
SELECT g.grade_name, COUNT(*) AS table_cnt,
       SUM(CASE WHEN e.jx_db_id IS NOT NULL AND TRIM(e.jx_db_id) != '' THEN 1 ELSE 0 END) AS linked_4a_cnt
FROM `tas_asset_db_table_<TEMPLATE_ID>` a
LEFT JOIN tas_asset_db_service e ON e.id = a.db_service_id
LEFT JOIN sdd_grade_info g ON g.id = a.grade_id
WHERE a.tenant_id = 2 AND a.check_state = 1
  AND g.grade_name IN ('一般级-第3小级', '一般级-第4小级')
GROUP BY g.grade_name;
```

## 7. ClickHouse Mutation 积压与 DASB 投影检查（ClickHouse）
```sql
SELECT database, table, mutation_id, command, create_time, parts_to_do, latest_fail_reason
FROM system.mutations WHERE is_done = 0 ORDER BY create_time;

SELECT database, table, name, type
FROM system.projections WHERE database = 'titan' AND table LIKE 'dasb_%_bm';
```
