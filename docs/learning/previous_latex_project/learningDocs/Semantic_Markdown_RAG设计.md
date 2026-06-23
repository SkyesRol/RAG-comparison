# Semantic Markdown RAG 设计记录

本文记录一个新的解析与分块方向：把 LaTeXML XML / ParsedDoc / structured artifacts 转成面向 RAG 的 `semantic_markdown`，再基于 Markdown 标题与块级语法做层级 chunk、embedding 和召回。

核心观点：

```text
Markdown 不是事实源。
Markdown 是语义分块中间表示。

事实源仍然是：
1. 原始 LaTeX / LaTeXML XML
2. ParsedDoc JSONL
3. formulas / tables / figures / citations 等 structured artifacts
```

## 1. 为什么考虑 Markdown

普通纯文本的主要问题是边界不明显：

- 标题、段落、列表、表格、公式、图注会被揉成连续文本。
- chunk 阶段只能按 token 长度或简单换行切分，容易切断语义单元。
- 小 chunk 命中后，很难稳定回到所属章节、图表或公式上下文。
- 科研论文中的证据经常依赖 caption、table、formula、citation key，这些对象需要清晰锚点。

Markdown 的优势是边界天然清楚：

| Markdown 结构 | RAG 中的语义作用 |
| --- | --- |
| `# / ## / ###` | 章节层级，适合作为 parent chunk |
| 段落 | 最小自然语言 evidence chunk |
| fenced block | 公式、表格、图、算法等对象块 |
| list | 步骤、贡献、实验发现 |
| table-like block | 表格语义对象 |
| HTML comment / directive | 保存 source anchor，不污染正文太多 |

因此，Markdown 可以作为一种面向 chunk 的结构化文本，而不只是人工阅读格式。

## 2. 不应直接嵌入原始 XML

虽然 LaTeXML XML 有完整结构，但不建议把原始 XML 字符串直接塞进 Markdown 或 embedding 文本。

原因：

1. XML 标签噪音大，会污染 embedding。
2. XML 序列化形式不等于语义内容。
3. 大量属性、命名空间、布局标签对检索贡献低。
4. 原始 XML 过长，会显著增加 chunk token 成本。
5. 后续 prompt 中展示原始 XML，可读性差。

正确做法是：

```text
LaTeXML XML
  -> 抽取语义节点
  -> 清洗为 Markdown 语义块
  -> 每个块保留 xml_id / artifact_id / xpath / section_path 等回指锚点
```

也就是说，嵌入 Markdown 的不是 XML 原文，而是 XML 中的语义结果。

## 3. 推荐资产层级

后续不应该只保存一种文本，而应保留多层资产：

| 资产 | 角色 | 是否事实源 | 是否可用于 embedding |
| --- | --- | --- | --- |
| 原始 LaTeX source | 最初事实源，可复跑 parser | 是 | 否 |
| LaTeXML XML | 结构化事实源，保留 section/object 层级 | 是 | 间接使用 |
| ParsedDoc JSONL | 下游统一 schema，含 `canonical_text + sections` | 是 | 是 |
| structured artifacts | formulas/tables/figures/citations/bibliography | 是 | 是 |
| semantic_markdown | 面向 chunk 的语义中间表示 | 否，属于 projection | 是 |
| chunks JSONL | 检索最小单元与 parent 映射 | 否，派生产物 | 是 |

`semantic_markdown` 可以作为 embedding 的主输入之一，但不应成为唯一可回溯存储。

## 4. 目标链路

```mermaid
flowchart TD
    A["arXiv LaTeX source"] --> B["LaTeXML XML"]
    A --> C["MyParse ParsedDoc fallback"]
    B --> D["ParsedDoc + structured artifacts"]
    C --> E["Fallback ParsedDoc"]
    D --> F["semantic_markdown"]
    E --> F
    F --> G["Markdown-aware chunking"]
    G --> H["small chunks for embedding"]
    G --> I["parent / section chunks for context return"]
    H --> J["Vector search"]
    J --> K["hit small chunk"]
    K --> L["return parent chunk + source anchors"]
```

## 5. Semantic Markdown 形态

示例：

```md
# WEQA: Wearable hEalth Question Answering with Query-Adaptive Agentic Reasoning
<!-- doc_id=2606.18147 parser=latexml_v0 -->

## Abstract
<!-- block_id=2606.18147::abstract -->

...

## 1 Introduction
<!-- section_id=S1 section_path="Introduction" source=latexml -->

Smartwatches and other wearable devices...

:::figure id="S1.F1" path="figures/task_examples.pdf"
Caption: Examples of heterogeneous wearable health questions and the computational requirements.
:::

## 3 Method
<!-- section_id=S3 section_path="Method" source=latexml -->

### 3.1 Query-Aware Planning
<!-- section_id=S3.SS1 section_path="Method > Query-Aware Planning" -->

...

:::table id="S4.T1"
Caption: Breakdown of analytical reasoning performance.
Columns: Method | Granularity | MAPE | MAE | Aggregate Accuracy
Row: WEQA | hourly | 4.3 | 9.2 | 94.0
:::

:::formula id="S3.E1" mode="display"
TeX: ...
:::

:::citations
cosentino2024towards, xu2025lsm
:::
```

这里的 `:::figure` / `:::table` / `:::formula` 是一种自定义 directive。它比直接写 XML 更适合 embedding，也比普通自然语言更容易被 chunker 识别。

## 6. Parser 不同质量下的生成策略

### 6.1 LaTeXML 高质量

当 LaTeXML 成功，且 benchmark 没有明显低分风险：

```text
LaTeXML XML section tree
  -> Markdown headings
LaTeXML figure/table/formula/citation nodes
  -> Markdown directive blocks
ParsedDoc canonical_text
  -> 作为 section/paragraph 文本来源或校验来源
```

此时不需要靠标题行做模糊匹配，因为 XML 自身已经有 section 层级。

### 6.2 LaTeXML 低质量但仍有部分 artifacts

例如 `2606.18147`：

- LaTeXML 有 XML。
- 但只解析出 1 个 section，正文严重截断。
- artifacts 也只保留了少量 figure/table/citation。

此时应使用：

```text
MyParse sections
  -> semantic_markdown 主骨架
LaTeXML partial artifacts
  -> 尝试按 section_path / text overlap / nearby caption 挂回
```

如果挂载不可靠，宁可把 artifacts 放入单独的 `Unaligned Artifacts` 区域，并标注低置信度。

### 6.3 LaTeXML 失败

如果 LaTeXML 没有 XML，或 benchmark 极低：

```text
MyParse ParsedDoc
  -> semantic_markdown
```

这时只能保留：

- 标题
- abstract
- section headings
- section text
- MyParse 能保留下来的 `<cit.>`、`<ref>`、table text、caption text 等弱结构

后续若要补强图表公式，需依赖 source-level regex 或 PDF parser。

## 7. Markdown-aware Chunking 设计

建议使用两级或三级 chunk：

```text
document
  -> section parent chunk
      -> paragraph small chunk
      -> figure caption chunk
      -> table chunk
      -> formula neighborhood chunk
```

### 7.1 小 chunk

用于 embedding 和向量召回：

| 小 chunk 类型 | 内容 |
| --- | --- |
| paragraph | 单个或少量相邻段落 |
| figure | figure caption + path + nearby section title |
| table | caption + columns + rows summary |
| formula | TeX + nearby explanatory text |
| citation context | citation key + 引用所在句/段 |

### 7.2 大 chunk / parent chunk

用于最终返回给 LLM：

| parent 类型 | 内容 |
| --- | --- |
| section | 完整 section |
| subsection | 完整 subsection |
| object neighborhood | object 前后若干段 + artifact |

检索策略：

```text
embed/search 小 chunk
  -> 命中 chunk_id
  -> 根据 parent_id 找 section/subsection
  -> 返回 parent chunk
  -> 附带 artifact metadata 和 source anchors
```

这样可以同时获得：

- 小 chunk 的精确召回。
- 大 chunk 的完整上下文。
- artifact 的可回溯证据。

## 8. Chunk Metadata 建议

每个 chunk 至少保存：

```json
{
  "chunk_id": "2606.18147::S3::p004",
  "doc_id": "2606.18147",
  "parent_id": "2606.18147::S3",
  "chunk_type": "paragraph",
  "section_path": ["Method", "Query-Aware Planning"],
  "source_parser": "latexml_v0",
  "source_anchor": {
    "xml_id": "S3.p4",
    "artifact_id": null,
    "markdown_start_line": 120,
    "markdown_end_line": 138
  },
  "text": "..."
}
```

对于图表公式：

```json
{
  "chunk_type": "table",
  "artifact_id": "S4.T1",
  "parent_id": "2606.18147::S4",
  "text": "Caption: ... Columns: ... Rows: ...",
  "artifact": {
    "caption": "...",
    "paths": [],
    "raw_text": "..."
  }
}
```

## 9. 风险与约束

### 9.1 Markdown 仍然是有损投影

即使是 semantic markdown，也会比 XML 少一些细节：

- XML 原始层级和属性不会全部保留。
- 表格单元格结构可能被压平成文本。
- MathML 可能只保留 TeX-like 文本。
- citation 的上下文范围需要额外定义。

因此必须保留 XML / JSONL / artifacts 作为事实源。

### 9.2 不要从 Markdown 反推事实源

Markdown 是派生产物。不要让后续逻辑依赖“从 Markdown 重新 parse 出准确 artifact”。

正确方向是：

```text
XML / ParsedDoc / artifacts
  -> semantic_markdown
  -> chunks
```

而不是：

```text
semantic_markdown
  -> 重新猜测 formulas/tables/figures/citations
```

### 9.3 低质量 LaTeXML 不能强行作为主骨架

以 `2606.18147` 为例：

| 指标 | LaTeXML |
| --- | ---: |
| `canonical_text_chars` | 4621 |
| `sections` | 1 |
| `text_token_recall` | 0.0529 |
| `benchmark_score` | 0.0 |

这种情况下，semantic markdown 的主骨架必须 fallback 到 MyParse，否则 chunk 会在源头丢失大部分论文。

## 10. 实现路线建议

### Step 1: 定义 semantic markdown schema

新增字段或派生产物：

```text
data/parsed/semantic_markdown/docs.v0.jsonl
```

每条记录：

```json
{
  "doc_id": "...",
  "parser_source": "latexml|myparse|hybrid",
  "markdown": "...",
  "blocks": [
    {
      "block_id": "...",
      "block_type": "section|paragraph|figure|table|formula|citation",
      "section_path": [],
      "source_anchor": {}
    }
  ]
}
```

### Step 2: 先实现 MyParse -> semantic_markdown

因为 MyParse 最稳定，先用它验证 markdown-aware chunking：

```text
ParsedDoc.sections
  -> Markdown headings
section.text
  -> paragraphs
```

### Step 3: 实现 LaTeXML -> semantic_markdown

将 `formulas/tables/figures/citations/bibliography` 作为 directive blocks 插入对应 section。

### Step 4: 实现 hybrid fallback

规则：

```text
if LaTeXML benchmark_score >= threshold and parsed_sections sufficient:
    use LaTeXML semantic markdown
else:
    use MyParse semantic markdown
    optionally attach high-confidence LaTeXML artifacts
```

### Step 5: Markdown-aware chunker

新增 chunk 策略：

```text
chunk_strategy = markdown_hierarchical_v0
```

输出：

- small chunks
- parent chunks
- `parent_id`
- `section_path`
- `block_type`
- `source_anchor`

### Step 6: 检索返回策略

```text
向量检索 small chunks
  -> group by parent_id
  -> rerank parent or neighboring chunks
  -> 返回 parent chunk + matched small chunk + artifact metadata
```

## 11. 当前阶段结论

当前 parser benchmark 的结论不应停留在“选 MyParse 还是 LaTeXML”。

更合理的设计是：

```text
LaTeXML 提供科学结构能力。
MyParse 提供稳定正文兜底。
semantic_markdown 提供语义分块边界。
markdown_hierarchical chunking 提供小 chunk 精召回 + 大 chunk 上下文返回。
```

因此，后续路线应从“纯文本 canonical_text chunking”升级为：

```text
parser selection/fallback
  -> semantic_markdown
  -> markdown_hierarchical chunks
  -> small-to-parent retrieval
```

这条链路既能利用 Markdown 的天然语义边界，也不会放弃 XML / structured artifacts 带来的科学文档精度。
