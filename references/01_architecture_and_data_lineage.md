# 01 架构拓扑与跨服务数据血缘速查手册

> 本手册整合 `rag_kb/docs/arch_01~03` 与 `rag_kb/codebase_service_table_index.json` 核心事实，供编码 Agent 快速定位服务职责、数据库枢纽与异步总线。

## 一、六层技术底座与双节点角色
- **事务库**：MySQL `8.0.46`（`<MYSQL_HOST>:3306/idss_dsmcp`，时区偏移 `0h`；仿真 `<SIM_HOST>` 为 `-8h`）
- **分析库**：ClickHouse `25.8.28.1`（`<NODE_DATA_HOST>:8123/:9000/titan`，仿真 `<SIM_HOST>` 为 `23.8.16.40`）
- **缓存与流**：Redis `7.4.10`（`:6379`）+ Kafka 双集群（K2 采集 / K1 分析入库 / AI 异步回写）+ MinIO + SFTP
- **双节点探测铁律**：通过探测本机 `127.0.0.1:17080` 是否监听区分角色：
  - `<NODE_APP_HOST>`（未监听 `17080`）：运行 `sdd`、核心微服务、DASB 5 组件、`dsmc-dscg-service`、`dsmc-dscg-engine`、XXL-Job，仅保留 `env.sh` 拷贝。
  - `<NODE_DATA_HOST>`（监听 `17080`）：运行真实 `idm-server`、`dsmp-subscription`、ClickHouse、Redis、MinIO、内部 Kafka；涉及写本机 `.xls` / 硬链接月报（`p12_trace` / `m6_report`）必须在此节点执行。

## 二、7 大跨服务数据枢纽（303 张共享表）
1. **组织权限主数据**：`ums_sys_user` / `sys_department` / `sys_buz_system`（`dept_id` 为全平台第一关联主键）/ `sys_user_business` / `sys_menu_api`。
2. **全域资产主数据**：`tas_asset_db_service` + `tas_asset_ext` + `dasb_asset_ext`（基准扩展，缺失则基准任务选不到旧库）；`tas_asset_app_{service,api}`；`tas_asset_misc_service`。
3. **DASB 基准枢纽**：MySQL 控制面 `dasb_benchmark_{scan,compare}_{task,resource,log}` ↔ ClickHouse `dasb_{database,table,field,view,account,permission,password,synonym,dir,file}_bm` & `dasb_{field,file}_sample`（SM4 加密）。
4. **分类分级双轨**：
   - 传统 SDD（MySQL）：`tas_asset_db_table_{templateId}` / `tas_asset_db_data_comb` / `tas_data_ledger`；
   - 新版 DSCG（MySQL + CK）：MySQL `tas_scan_task` / `tas_task_asset_relation` → CK `tas_scan_task_{table,field,file}` / `dscg_changed_*_manifest` / 6 张 `tas_scan_task_*_statistics`。
5. **流转监测与风险 8 表**：CK `titan_record`（触发 `mv_asset_stats`/`resources`/`tree_stats`）& `titan.trs_risk`（严禁 Mutation）；MySQL 8 表处置闭环（`trs_risk`/`idm_risk_handle`/`trs_risk_ext`/`trs_risk_approve_history` + `dsmcp_risk`/`dsmcp_risk_handle`/`dsmcp_risk_order`/`dsmcp_risk_order_flow`）。
6. **发布订阅（1110）**：MySQL `dsmp_subscription*` + 11 张 `QRTZ_*`（唯一用 Quartz 的服务）↔ CK 6 张 `dsmp_subscription_*_{record,ledger}`。
7. **多级标签（1114/1120）**：MySQL 29 张 `ml_*` ↔ CK 宽表 + 统一事实表 `ml_ch_tag_result`（必须手工执行两份 CK DDL）。

## 三、深度服务映射检索
执行 `python3 tools/rag_search.py --service <服务名>` 可查询任意 34 个微服务的 Controllers、Feign、XXL-Job、Kafka Topic 及读写表清单。
