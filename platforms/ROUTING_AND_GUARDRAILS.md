# 意图路由决策树与高危拦截规则

## 一、意图识别与知识库检索路由

| 用户意图关键词示例 | 路由 `domain` | 必查核心切片 / 工具 |
| :--- | :--- | :--- |
| "怎么排查卡死" / "时间窗怎么避让" / "新资产前置条件" / "日志在哪看" | `ops` | `ops_01` ~ `ops_04` |
| "一直转圈" / "500 超时" / "AI 无结果" / "UNKNOWN_TABLE" / "升级前检查" | `troubleshooting` | `bug_01` ~ `bug_05` |
| "查一下表" / "怎么写 SQL" / "ClickHouse 报错" / "字段在哪张表" / "统计口径" | `sql` | `sql_01` ~ `sql_05` + `schema_catalog.json` |
| "为什么选不到资产" / "防重逻辑怎么写的" / "状态机" / "热修改了啥" | `code_logic` | `code_01` ~ `code_04` |
| "哪个服务写这张表" / "Kafka Topic" / "Redis Stream" / "XXL-Job" / "Quartz" | `architecture` | `arch_01` ~ `arch_03` + `codebase_service_table_index.json` |

---

## 二、高危动作拦截矩阵（Pre-Execution Guardrails）

| 用户请求/拟执行动作 | 拦截判定 | 标准替代指引 |
| :--- | :--- | :--- |
| 请求给出批量改库/补数脚本或私有运维工具 | **边界声明** | 说明本助手仅提供平台原生操作（UI/API/配置/只读 SQL/标准运维命令），不附带外部私有运维脚本 |
| 直接对 `titan.trs_risk` 执行 `ALTER TABLE UPDATE/DELETE` | **拒绝并告警** | 该表为百亿级大表且无 TTL，禁止 Mutation；仅可带时间范围与 `LIMIT` 做只读查询 |
| 生成无前缀过滤的全表 `UPDATE titan.tas_scan_task_field` | **拦截并告警 (BUG-09)** | 提示驱动会改写为同步 Mutation（11~14 分钟）；引导改用平台 UI「一键核查」或官方接口 `POST /dscg/scan/check/checkAllField` |
| 生成 `ClickHouse INSERT INTO ... SELECT ... AS col WHERE col = ...` | **自动改写** | 强制声明 `FROM ... AS _src` 并用 `_src.col` 限定，避免列别名遮蔽导致静默写 0 行 |
| 在 `mysql --batch` 中出现 `--raw` 或 `-r` | **自动剔除** | 改为 `--batch --quick`，并提醒使用转义解析防止字段换行破坏列对齐 |
| DSCG 任务卡「运行中」时直接建议重启引擎 | **拦截前置取证** | 先要求用 `jstack` 检查 `taskqueue-claim` 虚拟线程是否存活并查看 `err.log`（排查 BUG-01/02） |
