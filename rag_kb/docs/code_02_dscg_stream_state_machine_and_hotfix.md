---
doc_id: code_02_dscg_stream_state_machine_and_hotfix
title: 核心逻辑片段（二）：DSCG 调度状态机、热修 Diff 与一键核查接口契约
domain: code_logic
intent: [dscg_state_machine, hotfix_diff, api_contract, rescan_bug]
tables: [tas_scan_task, tas_scan_task_field, tas_scan_task_table, tas_task_asset_relation]
bug_ids: [BUG-01, BUG-02, BUG-09, BUG-10]
components: [dsmc-dscg-service, dsmc-dscg-engine, dsmc-dasb-center, dsmc-flow-engine]
risk_level: readonly
---

# 核心逻辑片段（二）：DSCG 调度状态机、热修 Diff 与一键核查接口契约

## 一、`dsmc-dscg-service` <-> `dsmc-dscg-engine` Redis Streams 状态机
1. **任务提交**：`dsmc-dscg-service` 向 Stream `data-processor:stream:event` 写入 `PROCESSOR_TASK_SUBMIT`（含 DAG 定义）。
2. **抢占与租约**：`dsmc-dscg-engine`（JDK 21 虚拟线程）通过 `XREADGROUP` 消费并写入 `{data-processor:tq}:runnable/meta`，经 Lua `claim` 抢占任务（租约 60s、心跳 15s、单机上限 4 任务），`taskqueue-janitor` 每 30s 回收超时租约（超 5 次转 `dead`）。
3. **规则 → 向量 → AI 流水线**：
   - Source 读 CK `dasb_{table,field,file}_bm` + `dscg_changed_*_manifest`；
   - 通过令牌桶网关调 `dsmc-dasb-center` `POST /dasb/center/sample/scan` 采样并 SM4 解密；
   - 规则引擎（`typeInfer`）→ 向量引擎（ONNX `bge-base-zh-v1.5` 768 维 topK=8 kNN）→ 未命中字段送外部 AI 服务（`batch-max-size=100`）经 Kafka `db_info_classify.results` 回写；
   - Sink 每 2000 条/批写入 CK `tas_scan_task_{table,field,file}`，并 `XADD data-processor:stream:monitor` 通知 `dsmc-dscg-service` 更新 `tas_scan_task` 终态。

## 二、现场关键热修代码对照（研发修复与升级核对依据）

### 1. `BUG-01` / `BUG-02`（`dsmc-dscg-engine/config/com/...` 覆写类）
```java
// BUG-01: TaskQueueRunner.java —— 推迟到 DataCenterRunner(@Order(600)) 之后启动
@Order(700) // 原版为 @Order(300)，导致 MetricsScanEngine.<clinit> 读空 DIC_MAP 抛 NPE
public class TaskQueueRunner implements ApplicationRunner { ... }

// BUG-02: TaskQueueCoordinator.java —— claimLoop 捕获 Throwable 防止虚拟线程静默死亡
while (running) {
    try {
        // claim & submit task
    } catch (InterruptedException ie) {
        Thread.currentThread().interrupt();
        break;
    } catch (Throwable t) { // 原版仅 catch (Exception)，漏捕 ExceptionInInitializerError
        log.error("claimLoop fatal error, keep alive", t);
    }
}
```

### 2. `BUG-10`（`ClassificationService.java::handleReScanTask` 定位缺陷）
```java
// 缺陷写法（L1071-1087）：未校验直接信任前端传入 detail.getTaskType()
// 导致分类任务(task_type=2)触发字段重扫时下发了 rescanTaskType=1，引擎查 CK 0 行抛错
// 正确修复原则：必须以库内实查的 tasScanTask.getTaskType() 赋值给 scanTask.taskType 与 rescanTaskType
```

### 3. `F3`（`WatermarkManagementMapper.xml` 纯文本热修）
```xml
<!-- 在 getDbServiceId / getClassification / getTemplateId SQL 末尾追加，防 Oracle 多 Schema 同名表报 TooManyResultsException -->
ORDER BY id DESC LIMIT 1
```

## 三、DSCG 原生一键核查接口契约（规避 `BUG-09` 单字段转圈）
- **待核查资源查询**：查 CK `titan.tas_scan_task_field` 中 `is_latest = 1 AND check_status = 0` 的 `(tenant_id, data_resource_id, template_id)`。
- **官方接口**：`POST /dscg/scan/check/checkAllField`（携带登录鉴权 `Authorization: Bearer <TOKEN>`）。
- **服务端联动动作**：由 `dsmc-dscg-service` 服务端统一更新 CK 字段表、表视图、MySQL `tas_scan_check_task_record` 及 `tas_task_asset_relation.check_status = 1`；若触发 `"UpDownGradeDb"` 升降级审批流，则自动联动 `dsmc-flow-engine` 并回调 `/dscg/scan/check/{checkAllFieldBack,checkBatchFieldBack}`。
