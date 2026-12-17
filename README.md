# DSMC V3.8.1 辅助运维与 SQL RAG 智能体套件

本套件将 **DSMC V3.8.1** 平台的调研、架构血缘、SQL 字典、故障根因、性能优化与平台原生运维经验沉淀为**面向公司团队共享、严格脱敏、不含私有运维脚本**的可迁移智能体与 RAG 知识库。

---

## 一、定位与边界说明
- **定位**：平台辅助类智能体（解决架构咨询、SQL 查询、故障排查、性能优化、平台原生操作与升级核对）。
- **不包含**：不包含任何本地私有 Python 运维/补数/批处理脚本或历史项目专项数据，所有输出均基于平台原生 UI、官方接口、中间件配置、标准 SQL 与 Linux/JVM 原生检查手段。

---

## 二、目录结构总览

```text
dsmc-v381-agent-kit/
├── README.md                                  # 本总指南
├── SKILL.md                                   # Agent Skills 开放标准入口
├── AGENTS.md                                  # 通用编码/协作智能体规范
├── config.example.env                         # 脱敏占位符环境变量模板
├── platforms/                                 # 低代码 / 对话平台适配包
│   ├── SYSTEM_PROMPT.md                       # 系统提示词（直接贴入 Dify / FastGPT / Coze / GPTs）
│   ├── ROUTING_AND_GUARDRAILS.md              # 意图路由与高危拦截规则
│   └── dify_fastgpt_ingest_guide.md           # Dify / FastGPT / RagFlow 导入参数建议
├── references/                                # 6 份精炼参考手册（供 Agent 直接读取）
│   ├── 01_architecture_and_data_lineage.md    # 6 层架构、34 服务交互、7 大数据枢纽、Kafka/Redis 拓扑
│   ├── 02_ops_sop_and_time_windows.md         # 时间窗、原生只读巡检、新资产核验与排查手段
│   ├── 03_known_bugs_and_hotfix_diffs.md      # 35 项实证问题、热修原理、性能优化与升级核对清单
│   ├── 04_sql_schema_and_dialect_guide.md     # 高频表字典、ClickHouse 25.8 vs MySQL 8.0 方言防坑卡
│   ├── 05_golden_sql_cookbook.md              # 生产验证的只读 SQL 查询模板库
│   └── 06_core_business_logic_snippets.md     # 精选核心业务逻辑骨架（源码口径、状态机与热修 Diff）
├── rag_kb/                                    # 切片优化型 RAG 知识库 + 深度研发索引
│   ├── docs/*.md                              # 21 份细粒度主题切片文档（含 YAML Frontmatter 元数据）
│   ├── chunks.jsonl                           # 标准化 JSONL 切片集（可直接导入外部向量库）
│   ├── codebase_service_table_index.json      # 34 服务 -> 表/Mapper/Job/Feign/Controller 精确索引
│   └── schema_catalog.json                    # 329 张 MySQL/ClickHouse 表结构与服务读写映射字典
└── tools/                                     # 知识库本地检索与自检工具（Python 3.6+ 标准库）
    ├── rag_search.py                          # 本地混合检索器（BM25 + 标识符加权 + Schema/服务查询）
    ├── build_rag_index.py                     # 知识库切片与 chunks.jsonl 重建器
    └── sanitize_audit.py                      # 严格脱敏与私有脚本零泄漏自检器
```

---

## 三、快速迁移到不同 Agent 环境

### 方式 1：本地编码 / 协作 Agent（Antigravity / Claude Code / Codex / Cursor / OpenCode）
1. 将本仓库复制到目标项目的 `.agents/skills/dsmc-v381-ops-architect/`（或全局 skills 目录）。
2. 如需本地检索知识或查询表结构/服务血缘，可运行套件自带检索工具：
   ```bash
   python3 tools/rag_search.py "DSCG 单字段确认转圈"
   python3 tools/rag_search.py --schema tas_scan_task_field
   python3 tools/rag_search.py --service dsmc-dasb-server
   ```

### 方式 2：低代码 Agent / RAG 平台（Dify / FastGPT / Coze / RagFlow / LangGraph）
1. **系统提示词**：复制 [`platforms/SYSTEM_PROMPT.md`](platforms/SYSTEM_PROMPT.md) 至智能体 System Prompt，并参考 [`platforms/ROUTING_AND_GUARDRAILS.md`](platforms/ROUTING_AND_GUARDRAILS.md)。
2. **知识库导入**：上传 `rag_kb/docs/*.md`（或导入预切分好的 `rag_kb/chunks.jsonl`）；参数配置见 [`platforms/dify_fastgpt_ingest_guide.md`](platforms/dify_fastgpt_ingest_guide.md)。
3. **Text-to-SQL 增强**：可将 `rag_kb/schema_catalog.json` 与 `references/05_golden_sql_cookbook.md` 作为辅助 Schema 上下文。
