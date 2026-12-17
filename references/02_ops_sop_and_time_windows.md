# 02 平台原生运维时间窗、只读巡检与资产接入指引

> 完整细节分散于 `rag_kb/docs/ops_01~04`，本手册汇总平台业务时间窗、原生只读检查手段与新资产纳管前置条件（不含任何私有脚本）。

## 一、业务时间窗与操作避让规则
- **`09:30 – 13:30`**（DASB 对比错峰期）：仅做只读查询与界面常规操作；禁 CK 大写入/DDL/重启 DASB。
- **`14:00 – 17:30`**（**空闲运维变更窗**）：适合配置调整、索引/Projection 维护、任务调优、服务验证重启。
- **`18:00 – 09:00`**（DASB 扫描错峰期）：仅只读探测与常规监控；禁改 DASB 调度或大表 DDL。
- **`20:00 – 08:00`**（DSCG 跑批错峰期）：避开高并发 Mutation。
- **核心红线**：① 严禁对 ClickHouse `titan.trs_risk` 执行 Mutation；② MySQL 只读查询带 `SET SESSION TRANSACTION READ ONLY;`，CK 带 `readonly=1`；③ `mysql --batch` 禁 `--raw`；④ 警惕空表库无 `table_bm` 与新建对比任务首日无差异等合法特例。

## 二、平台原生周/日常只读巡检与取证
1. **主机水位**：`<NODE_APP_HOST>` `df -h`（根分区 `/` 需 `<75%`）；`<NODE_DATA_HOST>` `free -h`（排查 Swap/OOM）；`ss -lnt | grep 17080` 确认真实 `idm-server` 节点。
2. **DASB / DSCG / CK**：在平台管理界面与 XXL-Job 控制台检查失败/阻塞任务；在 ClickHouse 查 `system.mutations WHERE is_done = 0` 确认无积压。
3. **DSCG 卡死先取证再重启**：先用 `jcmd <PID> Thread.dump_to_file` / `jstack` 检查 `taskqueue-claim` 虚拟线程与 `err.log`（排查 BUG-01/02），停机前先备份 `err.log` 并留足 `>=45s` 优雅停机时间（BUG-05）。

## 三、新数据库资产接入全链路前置条件（DASB → DSCG）
1. **资产与凭据就绪**：`tas_asset_db_service.delete_flag = 0 AND meta_update_state = 50`，`tas_asset_ext.auth_param` 有效，且 **`dasb_asset_ext.default_auth = 1`**（若为 `0`/`NULL` 且自定义凭据为空会连接失败，见 `R1`）。
2. **DASB 扫描与对比**：大型库（`>5万` 表）独立建任务，普通库按「部门+系统」`<=10` 库/组，防重复纳管；扫描 Cron 错峰 `18:00–09:00`，对比 Cron 错峰 `09:30–13:30`（`>=2` 批扫描后才有对比结果）。
3. **DSCG 识别与分类分级**：需上游 DASB 至少产出 1 轮成功快照后再建识别（`task_type=1`）与分类分级（`task_type=2`）任务；因生产默认未初始化级联 Job（`BUG-08`），需为两类任务分别配置夜间错峰 Cron。
4. **数据核查避坑**：使用平台 UI「**一键核查**」或官方接口 `POST /dscg/scan/check/checkAllField`，勿逐字段点击「确认」（`BUG-09`）。
