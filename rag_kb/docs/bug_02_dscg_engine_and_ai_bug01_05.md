---
doc_id: bug_02_dscg_engine_and_ai_bug01_05
title: DSCG 引擎卡死、AI 不可用与向量识别故障排查（BUG-01 ~ BUG-05）
domain: troubleshooting
intent: [dscg_hang, dscg_ai, dscg_engine, vector_engine, bug_01, bug_02, bug_03, bug_04, bug_05]
tables: [tas_scan_task, tas_scan_task_history_log]
bug_ids: [BUG-01, BUG-02, BUG-03, BUG-04, BUG-05, DSCG-01, DSCG-02, DSCG-04, DSCG-05, DSCG-06, DSCG-09]
components: [dsmc-dscg-engine, dsmc-dscg-engine-vector, DataSmartSortAPI]
risk_level: readonly
---

# DSCG 引擎卡死、AI 不可用与向量识别故障排查（BUG-01 ~ BUG-05）

## 一、第一时间原生只读取证（严禁未取证直接重启引擎！）
当 DSCG 识别或分类分级任务长期卡「运行中」或排队不动时，先在 `<NODE_APP_HOST>` 用原生 JVM/日志命令取证：
```bash
PID=$(pgrep -f DscgEngineApplication)
jcmd "$PID" Thread.dump_to_file /tmp/dscg_threads.txt
grep -n "taskqueue-claim\|taskqueue-heartbeat" /tmp/dscg_threads.txt
tail -n 100 <APP_HOME>/dsmc-dscg-engine/logs/*DscgEngineApplication*.err.log
grep -n "DataCenter load complete\|claim loop started" <APP_HOME>/dsmc-dscg-engine/logs/server.log | tail -n 20
```

## 二、BUG-01 ~ BUG-05 根因与平台侧措施矩阵

### 1. `BUG-01` [P0]：启动顺序竞争致 `MetricsScanEngine` 类初始化 NPE 崩溃
- **现象**：队列非空重启 `dsmc-dscg-engine` 时，首个被领取任务即触发崩溃并卡死。
- **堆栈特征**（`DscgEngineApplication.err.log`）：
  `Exception in thread "taskqueue-claim" java.lang.ExceptionInInitializerError ... Caused by: java.lang.NullPointerException ... at MetricsScanEngine.loadLocalDict(MetricsScanEngine.java:231)`
- **根因**：`TaskQueueRunner(@Order(300))` 早于 `DataCenterRunner(@Order(600))` 启动；虚拟线程立即领取任务触发 `MetricsScanEngine.<clinit>` 读取尚未加载完毕的 `DataCenter.DIC_MAP.get("地区代码")`，引发静态初始化永久失败。
- **热修原理**：在 `dsmc-dscg-engine/config/com/idss/dscg/server/runner/` 放置 `@Order(700)` 覆写类 `TaskQueueRunner.class`，利用 `-cp config:lib/*` 类加载优先级确保 `DataCenter load complete` 严格早于 `claim loop started`。

### 2. `BUG-02` [P0]：`claimLoop` 未捕 `Throwable/Error` 致虚拟线程静默死亡 + 心跳假活
- **现象**：线程转储中 `taskqueue-claim` 消失、`server.log` 无错误输出；同时 `taskqueue-heartbeat` 持续为僵尸任务续租，UI 永久显示「运行中」，后续任务全部饿死排队超时。
- **根因**：`TaskQueueCoordinator.claimLoop` 内外层仅 `catch (Exception)`，未捕获 `Error`（如 `ExceptionInInitializerError`）。
- **热修原理**：在 `config/com/idss/dscg/taskqueue/` 覆写 `TaskQueueCoordinator.class`，改为 `catch (Throwable)`（遇到 `InterruptedException` 正常 `break`）。

### 3. `BUG-03` [P1]：向量引擎默认 `bge-large-zh` 缺模板且 `onnx-dim` 硬编码
- **现象**：`server.log` 报错 `Unknown template: 1`、`preload_subtemplate=0`，向量识别全部失效。
- **根因**：默认配置指向 `bge-large-zh`（1024 维），但磁盘缺失 `templates/{1,78}`；且 `application-vectorengine.yml` 硬编码 `onnx-dim: 1024` 未对接 OPS 变量。
- **配置调整**：切用完整预置模板的 `bge-base-zh` / `bge-base-zh-v1.5` 并修改 `application-vectorengine.yml` 为 `onnx-dim: 768`（重启后核对日志确认 `template 1` 与 `template 78` 成功预加载）。

### 4. `BUG-04` & AI 思维链耗尽问题 [P0/P1]
- **AI 思维链耗尽（`DSCG-04`）**：大模型 MaaS 网关未关闭思考模式，思维链耗尽 1500 token 预算导致返回 `content` 为空，大批超时零结果 → 需在 AI 网关/服务端关闭思考模式或放宽输出预算。
- **批大小失配（`BUG-04`）**：`application-ai-engine.yml` 默认 `batch-max-size: 5000` 无法在 `batch-wait-timeout-ms: 300000`（5 分钟）内完成 → 下调 `batch-max-size: 100`；另需核对引擎 AI 鉴权 `expires_in` 语义及 Kafka 结果组 `dscg-ai-result-group` 的 SASL 配置。

### 5. `BUG-05` [P2]：启停脚本日志覆盖与停机时间过短
- **根因**：`04_helper.sh` 用 `2>` 单重定向每次重启覆盖 `err.log`；`stop.sh` 默认等待 10s 短于 `StreamConsumer` 约 30s 的关闭耗时。
- **运维规避**：停机前先备份 `err.log`，优雅停机等待 `>= 45s` 后再确认进程退出。
