# Dify / FastGPT / RagFlow 知识库导入与调优指南

## 一、推荐导入文件清单

在低代码 RAG 平台中，**不要**把原始 27 份大报告直接上传（单篇过长、含历史过时中间态数据、且未按检索切片优化），建议按以下优先级导入：

1. **核心切片知识库（首选，共 21 份）**：`rag_kb/docs/*.md`
   - 每份文件聚焦单一主题（100~250 行），顶部带有结构化 YAML Frontmatter（`doc_id`、`domain`、`tables`、`bug_ids`、`components`、`risk_level`）。
2. **结构化预切分 JSONL（适合脚本批量入库或自建向量库）**：`rag_kb/chunks.jsonl`
   - 已按 Markdown 二级/三级标题智能切分，保证**代码块、SQL 语句、Markdown 表格不被截断**。
3. **SQL 与代码映射增强（可选第二知识库 / 工具数据源）**：
   - `references/05_golden_sql_cookbook.md`（高频 SQL 查询模板）
   - `rag_kb/schema_catalog.json`（329 张表结构 JSON，适合接入 Text-to-SQL 插件或函数工具）
   - `rag_kb/codebase_service_table_index.json`（34 服务映射 JSON，适合研发级检索工具）

---

## 二、各平台分段与检索参数建议

| 平台 | 分段策略 | 推荐参数 | 检索模式 |
| :--- | :--- | :--- | :--- |
| **Dify** | 父子分段或自定义分段 | 分段标识符 `\n## ` 或 `\n### `；最大长度 `1000~1200` tokens；重叠 `80` tokens；关闭"自动删除代码块换行" | **混合检索（向量 + 全文 BM25）**，`TopK = 6`，开启 Rerank，Score 阈值 `0.35` |
| **FastGPT** | 按 Markdown 标题切分 / JSONL 导入 | Chunk 长度 `800~1200` 字符；开启"问题优化/QA 补全"对 `bug_ids` 与 `tables` 生成索引标签 | **混合检索 + RRF 融合**，`TopK = 6~8` |
| **RagFlow** | `Manual` 或 `Laws/Q&A` 保留表格 | 保留完整表格与代码块边界，开启关键词提取（尤其保护下划线表名 `tas_scan_task_field` 不被分词拆碎） | **Hybrid Search**，Keyword 权重 `0.4` + Vector 权重 `0.6` |
| **Coze** | 自定义分段（按 `### `） | 单段 `<= 1200` 字符，保留原始表名与命令参数 | 混合检索，`TopK = 5~6` |

---

## 三、提示词与安全配置建议

1. 将 [`SYSTEM_PROMPT.md`](SYSTEM_PROMPT.md) 填入智能体的「系统提示词 / 人设与回复逻辑」。
2. **模型温度（Temperature）**：建议设为 **`0.1 ~ 0.2`**（运维指令与 SQL 生成必须强确定性，禁止发散编造字段名）。
3. **上下文窗口分配**：若使用 `16K~32K` 模型，控制知识库召回总字符在 `6000~8000` 字以内；若使用 `128K` 模型，可将 `references/` 下 6 份精炼手册直接挂为常驻上下文或知识库优先层。
4. **安全提示**：本知识库已通过 `tools/sanitize_audit.py` 严格脱敏，所有环境信息均为占位符，可安全导入企业内外或公网云端 LLM 平台；**请勿**在后续微调中把真实 `env.sh` 密码或线上 Token 粘贴进公开知识库。
