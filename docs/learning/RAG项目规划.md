# 通用文档 RAG 检索评测项目规划

## 当前实现状态说明

本文是学习路线总规划，里面的阶段编号偏“长期路线”。当前仓库中的实际阶段命名是：

```text
docs/ai_context/v0.md
  文档解析与 Tika / Markdown 基建。

docs/ai_context/v1.md
  fixed chunk + BAAI/bge-m3 dense embedding + 本地 dense retrieval smoke eval。
```

截至 2026-06-23，当前项目事实是：

```text
v0 解析基建已完成。
v1 工程链路已跑通，真实 BAAI/bge-m3 embedding 已生成。
当前 embedding 存在 data/embeddings/embeddings.bge_m3.v1.jsonl，不在向量数据库。
当前 query 只有 5 条 smoke query，不能代表稳定 benchmark。
当前主要问题是 fixed chunk 语义截断和 Tika 文档 section 缺失。
下一步应先扩充 query set，并比较分块策略，再决定是否上 reranker。
```

因此阅读本文时，以 `docs/ai_context/v1_summary.md` 和 `docs/ai_context/v1_next_steps.md` 为当前执行状态的准确信息来源。

## 1. 项目目标

本项目是一个学习型 RAG 项目，目标不是先做一个“能聊天”的应用，而是完整打通文档解析、分块、向量化、检索、混合召回、重排和评测链路，并用指标说明每个环节带来的收益和代价。

核心问题：

```text
对于一批个人项目文档、构建思路、技术笔记和补充资料，系统能否把回答问题所需的证据 chunk 找回来，并排在足够靠前的位置？
```

项目优先评测检索质量，而不是生成质量。生成回答可以作为后续阶段加入，但早期主线应放在 retrieval benchmark 上。

本项目所有工程工作都要服务于指标测算。每次引入新的解析方式、分块策略、embedding 模型、召回算法、reranker 或生成策略，都必须能回答三个问题：

```text
它改善了哪个指标？
改善幅度是多少？
它带来了什么代价？
```

## 2. 数据范围

目标文档类型：

- Word：`.doc`、`.docx`
- Markdown：`.md`
- PDF：`.pdf`
- HTML：`.html`
- 纯文本：`.txt`
- 可选扩展：`.pptx`、`.xlsx`、`.rtf`

内容领域：

- 个人项目文档、阶段规划、实现记录、复盘总结
- 架构设计、构建思路、技术选型、实验记录
- AI / LLM / RAG / Agent / Retrieval 相关技术笔记、博客、报告、课程材料
- 论文可以作为补充语料，但不是默认主语料
- 中英文混合文档，以自己的 Markdown / Word / PDF 项目信息为主

第一阶段建议规模：

- 10 到 30 篇文档做解析和链路调试
- 50 到 100 篇文档做第一版 benchmark
- 30 到 50 条人工确认 query 作为 v0 评测集

## 3. 技术栈决策

### 3.1 核心语言

使用 Python 3.12。

原因：

- embedding / rerank / IR 评测生态成熟
- 便于调用本地模型和向量数据库
- 适合快速写实验 runner 和指标脚本

### 3.2 文档解析

主解析器使用 Apache Tika。

推荐版本：

```text
Apache Tika 3.3.1
Java 11+
```

原因：

- Tika 3.3.1 是当前稳定版本。
- Tika 2.x 分支已经结束支持，不建议新项目继续绑定 2.9.1。
- Tika 支持 Office、PDF、HTML、RTF、纯文本、压缩包等多种格式，适合作为通用文档解析入口。

使用方式：

```text
Python pipeline
  -> 调用本地 Tika Server
  -> 获取 text / xhtml / metadata
  -> 归一化为 ParsedDocument schema
```

Markdown 单独处理，不完全依赖 Tika。

原因：

- Markdown 的标题、列表、代码块、表格、引用块对分块很有价值。
- 如果只抽成 plain text，会丢失天然结构边界。

建议：

```text
.md -> markdown-it-py / mistune / markdown parser
其他常见格式 -> Apache Tika
```

### 3.3 ParsedDocument 统一 schema

解析后的文档统一保存为 JSONL：

```json
{
  "doc_id": "doc_0001",
  "source_path": "data/raw/project_plan.md",
  "file_type": "md",
  "parser": "tika_3.3.1",
  "title": "RAG 项目规划",
  "metadata": {},
  "canonical_text": "...",
  "sections": [
    {
      "section_id": "doc_0001::s001",
      "section_path": ["技术栈决策", "文档解析"],
      "start_char": 0,
      "end_char": 1200,
      "text": "..."
    }
  ],
  "parse_warnings": []
}
```

设计原则：

- `canonical_text` 是后续分块、embedding 和检索的主文本。
- `sections` 尽量保留结构边界。这里的 section 不是论文专用章节，而是任意文档的标题层级，例如“项目目标 / 技术栈决策 / v0 实施计划”。
- `metadata` 保留 Tika 抽取到的标题、作者、创建时间、页数、MIME type 等信息。
- `parse_warnings` 记录空文本、疑似扫描 PDF、乱码、过短文本、解析异常等问题。

### 3.4 分块策略

分块从简单到复杂逐步演进。

v0 固定分块：

```text
512 token
80 token overlap
```

v1 结构感知分块：

```text
按 Markdown heading / 文档 section 切分
section 太长时再按 token 切
```

v2 父子分块：

```text
小 chunk 用于 embedding 和召回
parent chunk 用于返回给 LLM 或人工查看
```

chunk schema：

```json
{
  "chunk_id": "doc_0001::fixed_512::c001",
  "doc_id": "doc_0001",
  "parent_id": "doc_0001::s001",
  "chunk_strategy": "fixed_512_overlap_80",
  "chunk_type": "paragraph",
  "section_path": ["v0 实施计划", "Markdown 解析"],
  "start_char": 0,
  "end_char": 1500,
  "token_start": 0,
  "token_end": 512,
  "text": "..."
}
```

## 4. Embedding 模型路线

### 4.1 默认模型

第一版推荐使用：

```text
BAAI/bge-m3
```

原因：

- 支持中英文和多语言，适合中英文技术文档混合场景。
- 支持 dense retrieval、sparse lexical retrieval、multi-vector retrieval。
- 支持最长 8192 token，后续可做长 chunk 或 parent chunk 实验。
- 对 AI / RAG / LLM 等通用技术语义较友好。

第一阶段只使用 dense embedding，降低复杂度。

```text
chunk text -> bge-m3 dense vector -> Qdrant
query -> bge-m3 dense vector -> top-k vector search
```

### 4.2 模型对照

如果后续语料里论文、paper summary、title/abstract 类型内容明显增多，可以对照：

```text
allenai/specter2
allenai/specter2_adhoc_query
```

定位：

- SPECTER2 更偏科学论文表征，尤其适合 title + abstract、论文相似度、 citation/proximity 类任务。
- 本项目主语料是个人项目文档和技术笔记，query 多半是自然语言问题，因此 SPECTER2 不是默认优先模型。
- 是否引入 SPECTER2，应取决于后续是否有足够多论文型文档，并用评测数据验证。

建议实验：

```text
v5_model_compare:
  bge-m3 vs specter2 vs specter2_adhoc_query
```

主看：

- Recall@10 / Recall@20
- MRR@10
- NDCG@10
- 构建速度
- 显存占用
- query latency

## 5. 检索与召回设计

### 5.1 v0：纯向量召回

```text
query
  -> bge-m3 query embedding
  -> Qdrant KNN search
  -> top-k chunks
```

目标：

- 建立最小可用 baseline。
- 评估 embedding 是否能找回语义相关证据。

主看指标：

```text
Recall@10
Recall@20
MRR@10
NDCG@10
```

### 5.2 v1：BM25 + 向量混合召回

加入 BM25：

```text
query
  -> vector search top-50
  -> BM25 search top-50
  -> RRF fusion
  -> top-20
```

BM25 作用：

- 擅长关键词、术语、缩写、方法名、项目名、模块名、指标名、代码名。
- 对 “RRF”、“LoRA”、“HNSW”、“NDCG”、“Transformer-XL” 这类精确词很有帮助。

向量召回作用：

- 擅长语义相近但词面不同的问题。
- 用户没有写出原文关键词时仍可能召回相关段落。

融合算法使用 RRF：

```text
score(d) = sum(1 / (k + rank_i(d)))
```

默认：

```text
k = 60
```

第一版建议手写 RRF，帮助理解；后续可与 Qdrant hybrid query 的 RRF 做对照。

### 5.3 v2：Reranker 重排

候选召回后加入重排模型：

```text
hybrid retrieval top-50
  -> reranker(query, chunk)
  -> reranked top-10
```

候选模型：

```text
BAAI/bge-reranker-v2-m3
```

reranker 的定位：

- 不负责扩大搜索范围。
- 负责对已经召回的候选 chunk 重新排序。
- 目标是把最相关证据排到更前面。

主看指标：

```text
MRR@10
NDCG@10
Precision@10
```

注意：

```text
如果 rerank 后 Recall@50 不变，这是正常的。
因为 reranker 没有找新文档，只是在候选集内部排序。
```

## 6. 向量数据库与索引

推荐：

```text
Qdrant
```

使用方式：

- v0 可用本地 `:memory:` 或本地文件存储。
- v1/v2 使用 Docker / 本地服务。
- collection 中保存 dense vector、chunk metadata、chunk text。
- BM25 初期用本地 `rank-bm25` 单独维护，便于理解。
- 后续可尝试 Qdrant dense+sparse hybrid query。

## 7. 指标体系与评测集设计

### 7.1 指标体系

RAG 评测分为两层：检索层和生成层。

前期主要评估检索层，因为如果正确证据没有被召回，后续 LLM 很难可靠回答。

检索层核心指标：

| 指标 | 作用 | 主要用于评估 |
| --- | --- | --- |
| `Recall@k` | 正确证据是否出现在前 k 个结果中 | 向量召回、BM25、混合召回、分块策略 |
| `MRR@k` | 第一个相关证据排得多靠前 | rerank、排序策略、融合策略 |
| `NDCG@k` | 高相关证据是否整体排在前面 | rerank、分块策略、模型对比 |
| `Precision@k` | 前 k 个结果中相关内容占比 | 噪声控制、上下文组装 |

阶段重点：

```text
v0 纯向量召回：重点看 Recall@10 / Recall@20
v1 混合召回：重点看 Recall 是否提升
v2 rerank：重点看 MRR@10 / NDCG@10 是否提升
v3 分块策略：同时看 Recall、MRR、NDCG 的变化
v4 embedding 对比：重点看 Recall 和 NDCG，以及延迟/显存代价
```

生成层指标在加入 LLM 回答后再引入：

| 指标 | 作用 | 主要用于评估 |
| --- | --- | --- |
| `Faithfulness` | 回答是否忠实于检索上下文，是否编造 | 生成答案可信度 |
| `Answer Relevancy` | 回答是否切题 | prompt 与答案质量 |
| `Context Precision` | 排在前面的上下文是否真的有用 | 检索排序与上下文选择 |
| `Context Recall` | 上下文是否覆盖回答所需证据 | 检索召回与证据覆盖 |
| `Answer Correctness` | 答案事实是否正确 | 端到端问答效果 |

生成阶段的指标用于回答：

```text
检索到了正确证据后，LLM 是否真的基于证据回答？
回答是否切题？
有没有幻觉？
```

因此本项目的指标优先级为：

```text
第一优先级：Recall@k
第二优先级：MRR@k / NDCG@k
第三优先级：Faithfulness / Answer Relevancy / Context Precision / Context Recall
```

一句话区分：

```text
Recall 关注“找没找到证据”。
MRR / NDCG 关注“证据排得好不好”。
Faithfulness 关注“回答有没有忠实于证据”。
```

### 7.2 评测集设计

评测集不评答案文本，先评证据 chunk。

JSONL schema：

```json
{
  "query_id": "q001",
  "query": "为什么这个项目要引入混合召回？",
  "query_type": "factual",
  "relevant_chunks": [
    {
      "chunk_id": "doc_0003::fixed_512::c014",
      "doc_id": "doc_0003",
      "section_path": ["检索方案", "混合召回"],
      "relevance": 2,
      "notes": "这个 chunk 直接解释了向量召回和 BM25 融合的原因。"
    }
  ]
}
```

query 类型：

- `factual`：单点事实或概念解释。
- `comparative`：比较两个方法或系统。
- `multi-hop`：需要多个 chunk 组合回答。

relevance 分级：

- `0`：不相关。
- `1`：部分相关，只能提供背景。
- `2`：高度相关，可以直接作为核心证据。

检索指标规则：

- Recall / MRR：默认 `relevance >= 1` 算命中。
- strict Recall：只有 `relevance = 2` 算命中。
- NDCG：使用 0/1/2 等级相关性。

后续加入生成评测时，每条 query 可扩展参考答案字段：

```json
{
  "reference_answer": "...",
  "answer_key_points": ["...", "..."]
}
```

这些字段用于 `Faithfulness`、`Answer Relevancy` 和 `Answer Correctness` 的人工或自动评估。

## 8. 实验版本路线

### 阶段 0：解析和数据基建

目标：

- 接入 Tika Server。
- 单独处理 Markdown。
- 输出 ParsedDocument JSONL。
- 做 parse quality 检查。

交付物：

```text
data/parsed/docs.v0.jsonl
results/parse_quality.v0.json
```

验收标准：

- 每个文档有非空 `canonical_text`。
- file type、MIME type、parser version 可追踪。
- 解析失败不会中断批处理。
- 能识别扫描 PDF、空文本、乱码、超短文本。

### 阶段 1：v1 纯向量 baseline

目标：

- 固定分块。
- bge-m3 dense embedding。
- 本地 numpy KNN 检索，后续再迁移到 Qdrant。
- 跑第一版评测。

交付物：

```text
data/chunks/chunks.fixed_512_overlap_80.v1.jsonl
data/embeddings/embeddings.bge_m3.v1.jsonl
results/metrics.v1.dense.json
```

当前状态：

```text
工程链路已完成。
评测实验未完成，仍需扩充 query、人工 judgment 和分块策略对比。
```

### 阶段 2：v2 混合召回

目标：

- 加 BM25。
- 实现 RRF。
- 对比 v0 与 v1。

交付物：

```text
results/v1_hybrid_rrf.json
experiments.md 中记录 v0 -> v1 增益
```

重点观察：

- 哪些 query 是 BM25 找回、向量漏掉的。
- 哪些 query 是向量找回、BM25 漏掉的。

### 阶段 3：v3 rerank

目标：

- 对 hybrid top-50 加 reranker。
- 观察排序质量变化。
- 记录延迟成本。

交付物：

```text
results/v2_hybrid_rerank.json
experiments.md 中记录 v1 -> v2 增益
```

重点观察：

- MRR 是否提高。
- NDCG 是否提高。
- reranker 把哪些高相关 chunk 顶到了前面。

### 阶段 4：v4 分块策略对比

目标：

- fixed chunk vs heading-aware chunk vs parent-child chunk。
- 观察分块对 Recall/MRR/NDCG 的影响。

交付物：

```text
results/v3_chunk_compare.json
```

### 阶段 5：v5 embedding 模型对比

目标：

- bge-m3 与其他通用 embedding 模型对比。
- 如果论文型文档占比足够，再加入 SPECTER2 系列。
- 验证个人项目文档场景下，不同 embedding 模型是否有实际收益。

交付物：

```text
results/v4_embedding_compare.json
```

### 阶段 6：v6 生成质量评测

目标：

- 在检索链路稳定后加入 LLM 生成回答。
- 评估回答是否基于检索上下文，而不是只看答案是否流畅。
- 区分检索失败和生成失败。

交付物：

```text
results/v5_generation_eval.json
```

重点观察：

- `Faithfulness` 是否足够高。
- `Answer Relevancy` 是否稳定。
- `Context Precision` 是否受 rerank 提升影响。
- `Context Recall` 是否能定位检索漏证据问题。
- 失败 case 是检索没找回，还是 LLM 没用好上下文。

## 9. 目录结构

```text
RAG-comparison/
├── data/
│   ├── raw/
│   ├── parsed/
│   ├── chunks/
│   ├── embeddings/
│   └── indexes/
├── pipeline/
│   ├── schemas.py
│   ├── parse_tika.py
│   ├── parse_markdown.py
│   ├── normalize.py
│   ├── chunk.py
│   ├── embed.py
│   ├── retrieve.py
│   ├── rerank.py
│   └── generate.py
├── eval/
│   ├── dataset.jsonl
│   ├── metrics.py
│   └── runner.py
├── configs/
│   ├── v0_dense.yaml
│   ├── v1_hybrid.yaml
│   └── v2_rerank.yaml
├── results/
│   ├── parse_quality.v0.json
│   ├── v0_dense.json
│   ├── v1_hybrid_rrf.json
│   └── v2_hybrid_rerank.json
├── docs/
│   └── learning/
├── experiments.md
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

## 10. 推荐依赖

核心依赖：

```text
httpx
pydantic
pyyaml
tqdm
tiktoken
qdrant-client
rank-bm25
sentence-transformers
FlagEmbedding
transformers
torch
```

Markdown：

```text
markdown-it-py
beautifulsoup4
```

评测：

```text
pytest
ranx
matplotlib
```

生成评测可选：

```text
ragas
datasets
```

服务可选：

```text
fastapi
uvicorn
```

## 11. 实验记录规范

每个版本写入 `experiments.md`：

```text
## v1_hybrid_rrf

配置：
- parser: tika_3.3.1 + markdown_parser
- chunk: fixed_512_overlap_80
- embedding: BAAI/bge-m3 dense
- vector_top_k: 50
- bm25_top_k: 50
- fusion: RRF k=60

指标：
- Recall@10:
- Recall@20:
- MRR@10:
- NDCG@10:
- Precision@10:

相对 v0：
- Recall@20 +x.xx
- MRR@10 +x.xx

典型 case：
- q007: BM25 找回了包含精确术语的 chunk
- q014: 向量召回找回了同义表达

代价：
- 平均检索延迟:
- 索引构建时间:

结论：
- 是否值得保留该组件
```

加入生成后额外记录：

```text
生成指标：
- Faithfulness:
- Answer Relevancy:
- Context Precision:
- Context Recall:
- Answer Correctness:

失败归因：
- 检索未召回正确证据
- 召回了但排序靠后
- 上下文组装丢失关键内容
- LLM 没有忠实使用上下文
```

## 12. 项目边界

当前不做：

- 大规模生产系统。
- 权限管理、多租户、复杂前端。
- OCR 作为第一阶段主线。
- 生成质量评测作为第一阶段主线。
- 微调 embedding 模型。

后续可做：

- Tika OCR / Tesseract 处理扫描 PDF。
- RAGAS 等生成质量评测，重点观察 Faithfulness、Answer Relevancy、Context Precision、Context Recall。
- Query rewrite / HyDE / multi-hop retrieval。
- 检索可视化前端。

## 13. 一句话路线

```text
先用 Tika 和 Markdown parser 把普通文档稳定转成可评测文本；
再用 bge-m3 建立纯向量 baseline；
然后加入 BM25 + RRF 验证混合召回；
再加入 reranker 验证排序收益；
最后用分块策略、embedding 模型对比和 Faithfulness 等生成指标做项目深度。
```
