---
doc_id: ops_03_native_diagnostics_and_commands
title: 平台原生故障取证手段（Linux / JVM / 日志 / 中间件只读排查）
domain: ops
intent: [diagnostics, jstack, logs, nacos, native_commands]
tables: []
bug_ids: [INF-01, INF-02, CORE-09, BUG-01, BUG-02, BUG-05]
components: [dsmc-dscg-engine, idm-server, clickhouse, redis, kafka]
risk_level: readonly
---

# 平台原生故障取证手段（Linux / JVM / 日志 / 中间件只读排查）

遇到多服务异常、接口 500 超时或引擎卡死时，**严禁未取证直接重启**（`BUG-05` 中 `04_helper.sh` 重启会覆盖 `.err.log` 现场）。请优先使用以下平台原生只读手段收集证据：

## 1. 主机资源与节点角色快速确认
```bash
# 检查磁盘空间（重点关注 <NODE_APP_HOST> 根分区是否 >= 75%）
df -h

# 检查内存与 Swap（重点关注 <NODE_DATA_HOST> Swap 是否耗尽及 OOM 风险）
free -h

# 区分真实 idm-server 节点（仅 <NODE_DATA_HOST> 真实监听 17080）
ss -lnt | grep 17080
```

## 2. DSCG 引擎卡死原生取证（`BUG-01` / `BUG-02` / `BUG-05`）
当平台 UI 显示 DSCG 任务长期「运行中」或全部排队不动时，在 `<NODE_APP_HOST>` 执行：
```bash
# 1) 定位引擎 PID 并导出线程转储（JDK 21 支持包含虚拟线程的 jcmd/jstack）
PID=$(pgrep -f DscgEngineApplication)
jcmd "$PID" Thread.dump_to_file /tmp/dscg_threads_$(date +%Y%m%d_%H%M%S).txt
# 或使用 jstack -l "$PID" > /tmp/dscg_jstack.txt

# 2) 检查关键虚拟线程 taskqueue-claim 是否存活（若消失则命中 BUG-02）
grep -n "taskqueue-claim\|taskqueue-heartbeat" /tmp/dscg_threads_*.txt

# 3) 查看并立即备份 stderr 崩溃堆栈与启动顺序日志
ls -la <APP_HOME>/dsmc-dscg-engine/logs/
tail -n 100 <APP_HOME>/dsmc-dscg-engine/logs/*DscgEngineApplication*.err.log
grep -n "DataCenter load complete\|claim loop started\|Unknown template" <APP_HOME>/dsmc-dscg-engine/logs/server.log | tail -n 30
```
- **停机保护（`BUG-05`）**：若确认需要重启 `dsmc-dscg-engine`，停机前先备份 `.err.log`；执行 `stop.sh` 后需等待 **`>= 45s`**（`StreamConsumer` 关闭约需 30s，默认 10s 会被 `kill -9` 截断）。

## 3. `idm-server` 500 超时连接池取证（`CORE-09`）
当「处置中心 → 风险接口」报 500 超时，在 `<NODE_DATA_HOST>` 检查 `idm-server` 日志：
```bash
grep -n "GetConnectionTimeoutException\|active 50, maxActive 50" <APP_HOME>/idm-server/logs/*.log | tail -n 20
```
同时在 Nacos 控制台核查 `dsmc-idm-server.yaml` 的 `clickhouse:` 配置段是否保留：
- `removeAbandoned: true`
- `removeAbandonedTimeout: 300`
- `logAbandoned: true`

## 4. ClickHouse 运行态与慢查取证（`BUG-09` / `PERF-01`）
通过 `clickhouse-client` 或 HTTP `readonly=1` 查询 `system.query_log` 与 `system.mutations`（SQL 模板见 `sql_05`），核实是否存在同步 Mutation 阻塞（`mutations_sync=1`）或亿行级 `GLOBAL IN` 扫表。
