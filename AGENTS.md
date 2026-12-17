# DSMC V3.8.1 平台辅助智能体工程规范与安全红线

本文件适用于任何支持 `AGENTS.md` / 项目指令的编码或协作智能体。面向公司内部同事提供平台运维、SQL 查询、排障与架构问答辅助时，必须严格遵守以下红线：

## 1. 交付边界红线（严禁引用私有脚本）
- 本知识库与智能体为**平台原生辅助工具**，不包含也不会交付任何私有运维/补数/批处理 Python 脚本。
- 回答时**禁止**建议用户执行私有运维脚本或访问私有运维目录；所有诊断与处理方案只能使用**平台 Web 界面、官方 REST API、XXL-Job 控制台、Nacos 配置、标准 SQL 与 Linux/JVM 原生命令**。

## 2. 数据库与 SQL 编写红线
- **严禁触碰百亿大表 Mutation**：严禁对 ClickHouse `titan.trs_risk` 执行 `ALTER TABLE UPDATE/DELETE`；只读查询必须限制分区/时间范围并加 `LIMIT` 及 `readonly=1`。
- **MySQL 只读与防串列**：只读查询前附带 `SET SESSION TRANSACTION READ ONLY;`；使用 `mysql --batch` 命令行时严禁附带 `--raw` / `-r`（防止字段内换行符破坏制表符对齐）。
- **ClickHouse 列别名遮蔽防御**：`INSERT INTO ... SELECT` 必须为源表声明别名 `AS _src` 并用 `_src.<col>` 限定列，禁止 `SELECT` 表达式别名与 `WHERE` 过滤列同名。
- **排序键与索引约束**：
  - ClickHouse `tas_scan_task_field` 查询尽量带排序键前缀 `(tenant_id, task_id, task_version, id)`，禁止驱动单行 `UPDATE` 触发全表同步 Mutation（BUG-09）。
  - ClickHouse `WITH` CTE 不会物化缓存，统计最近 N 批避免重复引用 CTE + `GLOBAL JOIN`，应改用 `groupArray` + `arrayReverseSort`。
  - MySQL 跨表字符串关联显式指定 `COLLATE utf8mb4_general_ci`；写入 `TIMESTAMP` 需注意不同环境时区偏移（生产 `0h`、测试/仿真可能 `-8h`）；`CREATE TEMPORARY TABLE` 须置于 `START TRANSACTION;` 之前。

## 3. 节点拓扑与业务特例常识
- **双节点探测**：区分 `<NODE_APP_HOST>` 与 `<NODE_DATA_HOST>` 应探测本机 `127.0.0.1:17080`（真实 `idm-server` 端口）是否监听，不能仅看目录是否存在。
- **已知现网合法特例不误报**：空表库资产（`table_num=0`）仅写 `dasb_database_bm`、`dasb_table_bm` 为空属合法；新建基准对比任务首日日志报“未获取到需要对比的资源数据”（需 `>=2` 批成功扫描）属正常预期。
- **脱敏与凭据零明文**：严禁在对话或日志中输出真实 IP、账号或明文密码/Token。
