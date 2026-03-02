# regulation-diff

用于对比新旧法规（重点支持中文 `docx`），输出逐条差异表和影响分析，并可基于差异表生成总结文档。

## 这个 Skill 能帮你做什么（通俗版）

如果你有“旧版法规”和“新版法规”，它可以把原本要人工逐条对读的工作，变成结构化输出：

1. 自动找出每条法规的变化  
会判断是“新增、修改、拆分、合并、删除”还是“无实质变化”。

2. 生成可直接查看的差异表  
每一行都包含：新条文、对应旧条文、修改类型、差异点、修改意义。

3. 生成可汇报的总结（可选）  
自动整理修订重点、对业务的可能影响和建议动作。

## 你需要准备什么

- 新法规 `docx`（新版）
- 旧法规 `docx`（旧版）
- OpenAI 兼容模型 API Key（用于提供模型服务）

## 你会得到什么

- `final_table.md`：Markdown 差异表（便于阅读）
- `final_table.csv`：CSV 差异表（可用 Excel 打开）
- `summary.md`：自动总结文档（可选）

## 功能概览

- 从新旧法规 `docx` 提取条文（`第X条`）
- 以新法规为主进行候选召回（相似度）
- 使用 LLM 判定真实对应关系与修改类型
- 自动补齐未匹配旧条文为“删除”
- 输出 Markdown/CSV 差异表
- 基于最终 CSV 生成修订总结

## 目录结构

- `SKILL.md`：技能说明与规则
- `references/`：提示词模板和输出模板
- `scripts/`：完整处理流水线脚本

## 依赖

- Python 3.9+
- `python-docx`（用于解析 `docx`）

安装示例：

```bash
pip install python-docx
```

如需调用 LLM 脚本，需提供 API 配置：

```bash
export OPENAI_API_KEY="your_api_key"
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_MODEL="gpt-4o-mini"
```

也可在当前目录放 `.env`（脚本会读取）：

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
```

## 标准流程（推荐）

以下命令假设你在 `skills/regulation-diff` 目录执行。

### 1) 提取新旧法规条文

```bash
python3 scripts/extract_articles.py /path/to/new.docx --out new_articles.json
python3 scripts/extract_articles.py /path/to/old.docx --out old_articles.json
```

### 2) 召回旧条文候选

```bash
python3 scripts/recall_candidates.py new_articles.json old_articles.json \
  --topk 5 --threshold 0.3 --out candidates.json
```

### 3) LLM 生成映射与差异说明

```bash
python3 scripts/llm_generate_mapping.py candidates.json \
  --old-json old_articles.json \
  --out mapping_rows.json \
  --max-retries 3 --retry-sleep 2
```

可选断点续跑：

```bash
python3 scripts/llm_generate_mapping.py candidates.json \
  --old-json old_articles.json \
  --out mapping_rows.json --resume
```

### 4) 补齐删除项

```bash
python3 scripts/fill_deletions.py old_articles.json mapping_rows.json \
  --out deletions.json
```

### 5) 输出最终差异表

Markdown：

```bash
python3 scripts/output_table.py mapping_rows.json deletions.json \
  --out final_table.md
```

CSV：

```bash
python3 scripts/output_table_csv.py mapping_rows.json deletions.json \
  --out final_table.csv
```

### 6) 基于差异表生成总结（可选）

```bash
python3 scripts/summarize_from_table.py final_table.csv --out summary.md
```

## 输出字段说明

最终差异表列顺序：

1. 新法规序号
2. 新法规条文原文
3. 对应旧法规序号
4. 旧法规条文原文
5. 修改类型
6. 差异点描述
7. 修改意义

## 常见问题

### 1. 提示缺少 `python-docx`

安装：

```bash
pip install python-docx
```

### 2. LLM 调用失败或 401

检查：

- `OPENAI_API_KEY` 是否正确
- `OPENAI_BASE_URL` 是否为兼容接口
- `OPENAI_MODEL` 是否可用

### 3. 结果中新增/删除过多

建议先调参：

- 召回阈值 `--threshold`（默认 `0.3`）
- 召回数 `--topk`（默认 `5`）

并检查原始 `docx` 是否存在条文编号格式异常。

## 备注

- 当前召回基于 `difflib.SequenceMatcher` 字符串相似度。
- 最终“对应关系 / 修改类型 / 差异意义”以 LLM 结果为准。
