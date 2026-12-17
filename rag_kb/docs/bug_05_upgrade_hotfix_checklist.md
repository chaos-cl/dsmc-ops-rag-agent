---
doc_id: bug_05_upgrade_hotfix_checklist
title: 厂商后续补丁或升级前的 6 项现场热修与数据库对象必检清单
domain: troubleshooting
intent: [upgrade_checklist, hotfix_audit, release_verification]
tables: [tas_scan_task_file, tas_scan_task_field, dasb_field_bm, dasb_table_bm]
bug_ids: [BUG-01, BUG-02, BUG-03, BUG-04, BUG-06, BUG-09, BUG-10, CORE-03, CORE-04, CORE-09, F3, F4, PERF-01, PERF-02]
components: [dsmc-dscg-engine, idm-server, dsmc-safe-operation, dsmc-dasb-server, clickhouse]
risk_level: readonly
---

# 厂商后续补丁或升级前的 6 项现场热修与数据库对象必检清单

在接收厂商 V3.8.1 新补丁包或 V3.8.2+ 升级包并在停服升级前后，**必须逐项核对以下 6 处现场配置与数据库对象**，避免被升级包覆盖回退或因类加载顺序产生冲突：

1. **`<NODE_APP_HOST>` `dsmc-dscg-engine/config/com/` 覆写 `.class` 文件（BUG-01 / BUG-02）**
   - 涉及路径：`<APP_HOME>/dsmc-dscg-engine/config/com/idss/dscg/server/runner/TaskQueueRunner.class` 与 `.../taskqueue/TaskQueueCoordinator*.class`。
   - **升级动作**：确认新版本官方 JAR 已彻底合入 `TaskQueueRunner(@Order >= 700)` 与 `claimLoop catch(Throwable)` 后，**升级时必须删除 `config/com/` 目录**，防止 `-cp config:lib/*` 旧覆写类遮蔽新版 JAR 逻辑！若新版未修复，则保留并校验兼容。
2. **`<NODE_APP_HOST>` `dsmc-dscg-engine` 向量与 AI 配置文件（BUG-03 / BUG-04）**
   - 核对 `config/env.sh` 与 `application-vectorengine.yml` 中 `bge-base-zh` / `onnx-dim: 768`（或确认新包已完整重建 `bge-large-zh` 1024 维 `templates/{1,78}`）。
   - 核对 `application-ai-engine.yml` 中 `batch-max-size: 100` 不被升级包回退成 `5000`。
3. **`<NODE_APP_HOST>` AI 服务 `DataSmartSortAPI` 配置与补丁**
   - 核对 `auth.py`（`expires_in`）、`client.py`、`settings.py`（思维链控制与上下文参数）未被镜像重建或升级覆盖。
4. **`<NODE_APP_HOST>` `WatermarkManagementMapper.xml` 热修（F3 / CORE-03）**
   - 确认新版 JAR 内置 XML 已在 `getDbServiceId`/`getClassification`/`getTemplateId` 中修复 Oracle 多 Schema `TooManyResultsException`（`ORDER BY id DESC LIMIT 1`）。
5. **`<NODE_DATA_HOST>` `idm-server/lib` 依赖（F4）与 Nacos `dsmc-idm-server.yaml`（CORE-09）**
   - 核对 28 个 JRuby / SnakeYAML / AsciidoctorJ JAR 包版本未混杂；
   - 核对 Nacos `dsmc-idm-server.yaml` 的 `clickhouse:` 段长期保留 `removeAbandoned: true / removeAbandonedTimeout: 300 / logAbandoned: true`；升级后在页面抽测 1 份安全运营月报下载与处置中心风险列表查询。
6. **MySQL 索引与 ClickHouse 表/Projection 结构（PERF-01 / PERF-02 / BUG-06 / F5）**
   - 核对 SDD 数据标注清单复合索引完好；
   - 核对 `dasb_{view,synonym,permission,table,field}_bm` 上的 `prj_overview_agg` / `prj_overview_ord` 投影完好；
   - 核对 ClickHouse `tas_scan_task_file` 等表 `check_desc` 列与 `dsmp_subscription_*` 6 张流水表完好，以及 `titan.trs_risk_mv_bak` 未被错误重新启用。
