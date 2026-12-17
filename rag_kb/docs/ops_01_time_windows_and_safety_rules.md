---
doc_id: ops_01_time_windows_and_safety_rules
title: 平台业务时间窗矩阵与数据库变更安全规范
domain: ops
intent: [time_window, safety_rules, redlines, scheduling]
tables: [titan.trs_risk, xxl_job_info]
bug_ids: [INF-01, INF-02, PERF-04]
components: [dsmc-dasb-server, dsmc-dscg-service, idm-server]
risk_level: readonly
---

# 平台业务时间窗矩阵与数据库变更安全规范

## 一、每日业务时间窗与操作避让规则
在平台日常运维、调度编排或执行数据库变更/索引维护时，必须避开高并发跑批时段：

| 时间段 | 平台核心调度负载 | 建议允许的动作 | 禁止动作 |
| :--- | :--- | :--- | :--- |
| **`09:30 – 13:30`** | DASB 基准对比任务错峰运行 | 只读 SQL 核查、界面常规查询、日志查看 | 禁止大批量 ClickHouse 写入 / DDL / 重启 DASB |
| **`14:00 – 17:30`** | **空闲运维变更窗口（推荐）** | **配置调整、索引/Projection 维护、任务错峰调优、服务验证与重启** | 变更前仍须评估影响面与备份 |
| **`18:00 – 09:00`** | DASB 基准扫描任务错峰运行 | 只读探测与常规监控 | 禁止改动 DASB 扫描调度或大表 DDL |
| **`20:00 – 08:00`** | DSCG 识别/分类分级错峰运行 | 控制并发低负载运行 | 禁止在 CK 大表上并发执行重型 Mutation |

## 二、平台数据库与系统操作安全铁律
1. **只读优先**：任何排查问题首先通过只读 SQL（MySQL 带 `SET SESSION TRANSACTION READ ONLY;`；ClickHouse 带 `readonly=1`）与只读日志/进程探查确认现场。
2. **严禁触碰 ClickHouse 百亿大表 Mutation**：`titan.trs_risk` 规模可达百亿行级，绝对禁止对其执行 `ALTER TABLE UPDATE/DELETE` Mutation。
3. **禁止 `mysql --batch` 附带 `--raw` / `-r`**：字段内包含换行符时，`--raw` 会破坏逐行制表符切分，导致解析串列。
4. **凭据零明文**：生产口令不得在文档、聊天或命令行明文传参（`mysql` CLI 应使用 `MYSQL_PWD` 环境变量或 `~/.my.cnf`）。
5. **磁盘与内存巡检水位**：
   - `<NODE_APP_HOST>` 根分区 `/` 需长期保持使用率 `< 75%`（警惕 Nacos/Gateway/微服务日志写满根分区，见 `INF-01`）；
   - `<NODE_DATA_HOST>` 需关注物理内存与 Swap 占用（警惕 ClickHouse 与 Redis 触发 OOM，见 `INF-02`）。
6. **已知合法业务特例（勿误判为故障）**：
   - 空表库资产（`table_num = 0`）基准扫描成功后，仅 `dasb_database_bm` 有记录而 `dasb_table_bm`/`dasb_field_bm` 为空属合法预期（`R9`）；
   - 新建 DASB 基准对比任务（`task_type = '0'` 相邻对比）在仅完成 1 轮扫描时，首次触发日志返回「未获取到需要对比的资源数据」属正常预期（至少需 `>= 2` 批成功扫描结果）；
   - 历史单批基准可能存在缺 `table_bm` 记录的历史数据特例，对比前需结合 `dasb_benchmark_scan_log_detail` 核实。
7. **测试隔离**：任何 DDL、SQL 批量更新或新配置上线前，必须在 `<SIM_HOST>` 测试/仿真环境验证，注意仿真库 `TIMESTAMP` 可能存在 `-8h` 时区差。
