# v1 当前阶段总结

本文档记录 v1 当前真实状态。注意：v1 已经打通第一条真实 dense retrieval baseline，但 v1 评测阶段尚未结束。

## 当前结论

```text
v1 工程链路已跑通。
真实 BAAI/bge-m3 embedding 已接入并完成一次 dense retrieval 评测。
当前 query 数量仍很少，只能作为 smoke eval，不能作为稳定 benchmark 结论。
当前固定 512 字符分块暴露出明显局限，尤其是语义截断和 Tika 文档无 section 问题。
```

## 已完成

```text
Chunk schema
fixed_512_overlap_80 分块
chunk JSONL 输出
EmbeddingProvider 抽象
HashEmbeddingProvider fallback
BgeM3EmbeddingProvider
BAAI/bge-m3 模型下载与本地 embedding
dense retrieval
smoke query 标注
retrieval metrics
query review HTML
人工逐 rank relevance judgment
pytest
```

## 当前实现状态

当前正式 baseline：

```text
chunk_strategy: fixed_512_overlap_80
embedding: BAAI/bge-m3 dense embedding
embedding_dim: 1024
retriever: dense_numpy cosine similarity
top_k: 10
```

当前 fallback：

```text
HashEmbeddingProvider 仅用于模型不可用时的链路烟测。
Hash 结果不能作为正式指标结论。
```

## 当前产物

```text
data/chunks/chunks.fixed_512_overlap_80.v1.jsonl
data/embeddings/embeddings.bge_m3.v1.jsonl
eval/queries.v1.smoke.jsonl
eval/judgments.v1.manual.jsonl
results/retrieval.v1.dense.jsonl
results/metrics.v1.dense.json
results/v1_query_review.html
```

说明：

```text
当前 embedding 结果仍存放在本地 JSONL 文件中，尚未写入 Qdrant 或其他向量数据库。
data/indexes/vector_index.v1/ 仍只是预留目录。
```

## 当前样本

```text
7 个文档
164 个 chunk
5 条 smoke query
```

## 当前指标

基于 `eval/queries.v1.smoke.jsonl` 的预设 gold：

```text
recall@5      = 1.0
recall@10     = 1.0
mrr@10        = 0.9
ndcg@10       = 0.8043932723369387
precision@5  = 0.4
precision@10 = 0.2
```

注意：

```text
这些指标来自 5 条 smoke query，不能代表稳定性能。
后续需要扩充 query 数量，并基于人工 judgments 重新计算更真实的 NDCG / MRR。
```

## 当前人工观察

人工评估来源：

```text
docs/ai_context/关于每个 query 命中的chunk相关性评价.md
eval/judgments.v1.manual.jsonl
```

主要问题：

```text
Q1:
  相关内容被固定 512 字符分块切到多个相邻 chunk 中。

Q2:
  检索找到了正确区域，但完整答案 chunk 排在 rank5。

Q3:
  dense retrieval 表现较好，top10 基本来自正确文档。

Q4:
  docx 由 Tika 解析后没有 section，固定分块导致 Agent 相关内容被切断。
  Tika 文本中出现“流式”被解析成“流怯”的噪声。

Q5:
  rank1 精准命中，后续结果多为同文档上下文或无关内容。
```

## v1 是否结束

当前判断：

```text
v1 工程基线完成。
v1 评测实验未完成。
```

v1 后续还需要：

```text
扩充 query set
补 factual / keyword 两类 query
用人工 judgments 重新计算指标
做分块策略对比
记录参数实验结果
```

详细后续计划见：

```text
docs/ai_context/v1_next_steps.md
```
